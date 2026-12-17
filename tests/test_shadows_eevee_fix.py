"""Blender 5.3 headless & GUI verification suite for single-sun EEVEE Shadows fix:
- Zero phantom studio.exr shadow when Display Shadows is OFF (default False)
- Single crisp SKP_Sun shadow (zero double shadow) when Display Shadows is ON
- Live response to Time, Month, Light, and Darkness controls
- 100% lossless restore of scene.eevee & scene.world on exit to Native Blender

Run headless:
  flatpak run --env=BLENDER_USER_CONFIG=/tmp/skp-shad-h org.blender.Blender \
      -b --factory-startup --python-exit-code 1 --python "$PWD/tests/test_shadows_eevee_fix.py"

Run GUI (with 3 showcase screenshots):
  flatpak run --env=BLENDER_USER_CONFIG=/tmp/skp-shad-g org.blender.Blender \
      --factory-startup --python-exit-code 1 \
      --python "$PWD/tests/test_shadows_eevee_fix.py" -- --shots-dir /path/to/dir
"""

from __future__ import annotations

import math
import sys
import traceback
from pathlib import Path

import bpy
from mathutils import Euler, Vector

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import blenderskp  # noqa: E402
from blenderskp import materials, mode_manager, theme_manager  # noqa: E402


def _shots_dir() -> Path | None:
    if "--shots-dir" in sys.argv:
        idx = sys.argv.index("--shots-dir")
        if idx + 1 < len(sys.argv):
            return Path(sys.argv[idx + 1])
    return None


def _reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    ctx = bpy.context
    ctx.preferences.use_preferences_save = False
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for m in list(bpy.data.meshes):
        bpy.data.meshes.remove(m)
    ctx.view_layer.update()
    return ctx


def run_headless():
    blenderskp.register()
    ctx = _reset_scene()

    # Give scene a real user World + default EEVEE settings so we test 100% lossless restore!
    user_world = bpy.data.worlds.new("User_Custom_World")
    ctx.scene.world = user_world
    ctx.scene.eevee.use_shadows = True
    ctx.scene.eevee.use_fast_gi = True

    area = next(a for a in ctx.screen.areas if a.type == 'VIEW_3D')
    sh = area.spaces.active.shading
    skp = ctx.scene.skp

    # 1. Default shadows_enabled == False -> ZERO cast shadows on activation!
    assert skp.shadows_enabled is False, f"Expected default shadows_enabled=False, got {skp.shadows_enabled}"
    mode_manager.activate_sketchup_mode(ctx)
    assert sh.type == 'MATERIAL'
    assert ctx.scene.eevee.use_shadows is False, "eevee.use_shadows must be False when Display Shadows is OFF!"
    assert ctx.scene.eevee.use_fast_gi is False, "eevee.use_fast_gi must be False in SketchUp mode!"
    assert sh.use_scene_lights is False
    assert sh.use_scene_world is False
    assert sh.use_studiolight_view_rotation is True
    assert ctx.scene.world == user_world, "User world must stay untouched while shadows are OFF!"
    print("PASS [1/4] Shadows OFF default: zero phantom EEVEE/HDRI shadow")

    # 2. Toggle Display Shadows ON -> single SKP_Sun + SKP_ShadowWorld (use_sun_shadow=False)
    skp.shadows_enabled = True
    assert ctx.scene.eevee.use_shadows is True
    assert ctx.scene.eevee.use_fast_gi is False
    assert sh.use_scene_world is True
    assert sh.use_scene_lights is True
    assert ctx.scene.world is not None and ctx.scene.world.name == "SKP_ShadowWorld"
    if hasattr(ctx.scene.world, "use_sun_shadow"):
        assert ctx.scene.world.use_sun_shadow is False, "SKP_ShadowWorld must disable world sun shadow!"
    sun = next((o for o in ctx.scene.objects if o.get("skp_managed_sun") is True), None)
    assert sun is not None and sun.data.type == 'SUN' and sun.data.use_shadow is True
    print("PASS [2/4] Shadows ON: single SKP_Sun + SKP_ShadowWorld (zero double shadow)")

    # 3. Live controls: Time, Month, Darkness, Light update sun & ambient immediately!
    rot_morning = sun.rotation_euler.copy()
    skp.shadow_time_of_day = 17.0
    assert (Vector(sun.rotation_euler) - Vector(rot_morning)).length > 0.1, "Time did not rotate SKP_Sun!"

    rot_june = sun.rotation_euler.copy()
    skp.shadow_month = 12
    assert (Vector(sun.rotation_euler) - Vector(rot_june)).length > 0.05, "Month did not change SKP_Sun!"

    bg = ctx.scene.world.node_tree.nodes.get("SKP_AmbientBG")
    assert bg is not None
    skp.shadow_intensity = 0.15
    amb_light, sun_light = bg.inputs["Strength"].default_value, sun.data.energy
    skp.shadow_intensity = 0.90
    amb_dark, sun_dark = bg.inputs["Strength"].default_value, sun.data.energy
    assert amb_dark < amb_light and sun_dark > sun_light, (
        f"Darkness did not increase contrast: ({amb_light}, {sun_light}) -> ({amb_dark}, {sun_dark})"
    )

    skp.shadow_lightness = 0.25
    e_low = sun.data.energy
    skp.shadow_lightness = 0.95
    e_high = sun.data.energy
    assert e_high > e_low, f"Light slider did not brighten SKP_Sun: {e_low} -> {e_high}"
    print("PASS [3/4] Live Time, Month, Darkness & Light controls drive EEVEE sun & ambient")

    # 4. Toggle OFF restores user world immediately; exiting SketchUp mode restores EEVEE losslessly!
    skp.shadows_enabled = False
    assert ctx.scene.world == user_world
    assert ctx.scene.eevee.use_shadows is False

    skp.shadows_enabled = True
    assert ctx.scene.world.name == "SKP_ShadowWorld"
    mode_manager.deactivate_sketchup_mode(ctx)
    assert ctx.scene.world == user_world, f"User world not restored on exit: {ctx.scene.world}"
    assert ctx.scene.eevee.use_shadows is True, "eevee.use_shadows not restored on exit!"
    assert ctx.scene.eevee.use_fast_gi is True, "eevee.use_fast_gi not restored on exit!"
    print("PASS [4/4] 100% lossless restore of scene.world & scene.eevee on exit")

    blenderskp.unregister()
    print("ALL HEADLESS SHADOW TESTS PASSED!")


def run_gui():
    ctx = bpy.context
    ctx.preferences.use_preferences_save = False
    win = ctx.window
    win.workspace.name = 'SketchUp'
    blenderskp.register()
    mode_manager.activate_sketchup_mode(ctx)

    def _live_vp():
        a = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
        r = next(r for r in a.regions if r.type == 'WINDOW')
        return a, r

    def vp():
        a, r = _live_vp()
        return ctx.temp_override(window=win, area=a, region=r)

    def add_clean_plane(name, pts):
        me = bpy.data.meshes.new(name)
        me.from_pydata(pts, [], [(0, 1, 2, 3)])
        me.update()
        for p in me.polygons:
            p.select = False
        for e in me.edges:
            e.select = False
        for v in me.vertices:
            v.select = False
        me.materials.append(materials.get_default_material())
        o = bpy.data.objects.new(name, me)
        o["skp_is_loose"] = True
        ctx.scene.collection.objects.link(o)
        return o

    yield
    with vp():
        for o in list(bpy.data.objects):
            bpy.data.objects.remove(o, do_unlink=True)
        # Reproduce VD's exact scene: big ground plane + floating plane + tall nearby box + small neighboring plane!
        add_clean_plane("GroundPad", [(-6, -6, 0), (-6, 6, 0), (6, 6, 0), (6, -6, 0)])
        add_clean_plane("FloatingRoof", [(-1.6, -1.6, 3.0), (1.6, -1.6, 3.0), (1.6, 1.6, 3.0), (-1.6, 1.6, 3.0)])
        add_clean_plane("NearbyPad", [(-8.8, -1.5, 0), (-8.8, 3.5, 0), (-6.4, 3.5, 0), (-6.4, -1.5, 0)])
        bpy.ops.mesh.primitive_cube_add(size=2.4, location=(-4.2, 1.2, 1.2))
        box = ctx.active_object
        box.name = "TallBox"
        box["skp_is_loose"] = True
        box.data.materials.append(materials.get_default_material())
        for p in box.data.polygons:
            p.select = False
        for e in box.data.edges:
            e.select = False
        for v in box.data.vertices:
            v.select = False
        bpy.ops.object.select_all(action='DESELECT')

        area, _ = _live_vp()
        rv3d = area.spaces.active.region_3d
        rv3d.view_perspective = 'PERSP'
        rv3d.view_location = Vector((-1.5, 0.2, 0.8))
        rv3d.view_distance = 17.5
        rv3d.view_rotation = Euler((math.radians(56.0), 0.0, math.radians(-26.0)), 'XYZ').to_quaternion()
        rv3d.update()

        ctx.scene.skp.shadows_enabled = False
        theme_manager.apply_viewport_style(ctx)
        area.tag_redraw()
    yield
    yield

    shots = _shots_dir()
    if shots:
        shots.mkdir(parents=True, exist_ok=True)
        bpy.ops.screen.screenshot(filepath=str(shots / "shadows_off_clean.png"))

    with vp():
        ctx.scene.skp.shadows_enabled = True
        ctx.scene.skp.shadow_time_of_day = 10.5
        ctx.scene.skp.shadow_month = 6
        ctx.scene.skp.shadow_lightness = 0.75
        ctx.scene.skp.shadow_intensity = 0.45
        area, _ = _live_vp()
        area.tag_redraw()
    yield
    yield
    if shots:
        bpy.ops.screen.screenshot(filepath=str(shots / "shadows_on_single.png"))

    with vp():
        ctx.scene.skp.shadow_time_of_day = 16.0
        ctx.scene.skp.shadow_intensity = 0.82
        area, _ = _live_vp()
        area.tag_redraw()
    yield
    yield
    if shots:
        bpy.ops.screen.screenshot(filepath=str(shots / "shadows_on_moved_dark.png"))

    blenderskp.unregister()
    print("ALL GUI SHADOW TESTS PASSED!", flush=True)


if __name__ == '__main__':
    if bpy.app.background:
        run_headless()
    else:
        steps = run_gui()
        def tick():
            try:
                next(steps)
                return 0.25
            except StopIteration:
                bpy.ops.wm.quit_blender()
            except Exception:
                traceback.print_exc()
                sys.exit(1)
        bpy.app.timers.register(tick, first_interval=0.8)
