"""Blender 5.3 headless & GUI verification suite for SketchUp 2021 Mouse Actions,
Transparent 3D Navigation, Dynamic Auto-Clip, 35° FOV (57.09mm), Window/Crossing Selection & Modifiers.

Run headless:
  flatpak run --env=BLENDER_USER_CONFIG=/tmp/skp-nav-h org.blender.Blender \
      -b --factory-startup --python-exit-code 1 --python tests/test_navigation_and_selection_skp2021.py

Run GUI (--enable-event-simulate):
  flatpak run --env=BLENDER_USER_CONFIG=/tmp/skp-nav-g org.blender.Blender \
      --factory-startup --enable-event-simulate --python-exit-code 1 \
      --python tests/test_navigation_and_selection_skp2021.py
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
from blenderskp import mode_manager  # noqa: E402
from blenderskp.tools import cad_geometry as cg  # noqa: E402
from blenderskp.tools import tool_navigation as nav  # noqa: E402
from blenderskp.tools import tool_select as sel  # noqa: E402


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

    # 1. Exact 35 deg vertical FOV = 57.089mm & VCB parser
    assert abs(nav.lens_from_vfov_deg(35.0) - 57.0894) < 1e-2
    assert abs(nav.vfov_deg_from_lens(57.0894) - 35.0) < 1e-2
    assert abs(nav.parse_fov_vcb("35 deg") - 57.0894) < 1e-2
    assert abs(nav.parse_fov_vcb("50mm") - 50.0) < 1e-4
    assert abs(nav.parse_fov_vcb("60°") - nav.lens_from_vfov_deg(60.0)) < 1e-4

    # 2. Dynamic Auto-Clip math (Perspective macro/urban + 100k Z-buffer cap + Parallel Projection)
    area = next(a for a in ctx.screen.areas if a.type == 'VIEW_3D')
    v3d = area.spaces.active
    rv3d = v3d.region_3d

    # Small cube at origin
    bpy.ops.mesh.primitive_cube_add(size=2.0, location=(0, 0, 0))
    ctx.view_layer.update()

    rv3d.view_perspective = 'PERSP'
    rv3d.view_location = Vector((0, 0, 0))
    rv3d.view_distance = 0.2  # 20 cm macro zoom
    cs, ce = nav.update_dynamic_clip(ctx, space=v3d, rv3d=rv3d)
    assert cs >= 0.005 and ce >= 5000.0 and (ce / cs) <= 100_000.5, (cs, ce)

    # Distant huge urban object at 3000m -> clip_end expands > 7500m and ratio stays <= 100,000!
    bpy.ops.mesh.primitive_cube_add(size=10.0, location=(3000, 0, 0))
    ctx.view_layer.update()
    rv3d.view_distance = 80.0
    cs2, ce2 = nav.update_dynamic_clip(ctx, space=v3d, rv3d=rv3d)
    assert ce2 > 7500.0 and (ce2 / cs2) <= 100_000.5, (cs2, ce2)

    # Parallel Projection (Orthographic) -> wide linear Z-buffer range
    rv3d.view_perspective = 'ORTHO'
    cs3, ce3 = nav.update_dynamic_clip(ctx, space=v3d, rv3d=rv3d)
    assert cs3 == 0.01 and ce3 >= 80.0 + 3000.0 * 4.0, (cs3, ce3)

    # 3. Lossless snapshot & restore of prefs.inputs + camera lens/clip
    inp = ctx.preferences.inputs
    orig_zoom_mouse = inp.use_zoom_to_mouse
    orig_auto_depth = inp.use_mouse_depth_navigate
    orig_rot_method = inp.view_rotate_method
    v3d.lens = 50.0
    v3d.clip_start = 0.1
    v3d.clip_end = 1000.0

    mode_manager.activate_sketchup_mode(ctx)
    assert inp.use_zoom_to_mouse is True
    assert inp.use_mouse_depth_navigate is True
    assert inp.view_rotate_method == 'TURNTABLE'
    assert abs(v3d.lens - nav.SKP_DEFAULT_LENS_MM) < 0.05

    mode_manager.deactivate_sketchup_mode(ctx)
    assert inp.use_zoom_to_mouse == orig_zoom_mouse
    assert inp.use_mouse_depth_navigate == orig_auto_depth
    assert inp.view_rotate_method == orig_rot_method
    assert abs(v3d.lens - 50.0) < 1e-4
    assert abs(v3d.clip_start - 0.1) < 1e-4
    assert abs(v3d.clip_end - 1000.0) < 1e-2

    # 4. Context menu extra actions: Make Unique, Flip Along, Lock/Unlock
    ctx = _reset_scene()
    bpy.ops.mesh.primitive_cube_add(size=2.0, location=(0, 0, 0))
    c1 = ctx.active_object
    c2 = bpy.data.objects.new("Cube_Inst", c1.data)
    ctx.scene.collection.objects.link(c2)
    assert c1.data == c2.data and c1.data.users == 2
    bpy.ops.object.select_all(action='DESELECT')
    c2.select_set(True)
    ctx.view_layer.objects.active = c2
    assert bpy.ops.skp.make_unique() == {'FINISHED'}
    assert c2.data != c1.data
    assert bpy.ops.skp.toggle_lock() == {'FINISHED'}
    assert all(c2.lock_location) and all(c2.lock_rotation) and all(c2.lock_scale)
    assert bpy.ops.skp.toggle_lock() == {'FINISHED'}
    assert not any(c2.lock_location)

    # 5. Pure modifier truth table verification (Ctrl=Add, Shift=Toggle, Ctrl+Shift=Subtract)
    assert sel._apply_modifier_state(False, True, False, False) is True
    assert sel._apply_modifier_state(True, False, False, False) is False
    assert sel._apply_modifier_state(True, False, True, False) is True     # Ctrl preserves existing
    assert sel._apply_modifier_state(False, True, True, False) is True     # Ctrl adds
    assert sel._apply_modifier_state(True, True, False, True) is False     # Shift toggles OFF
    assert sel._apply_modifier_state(False, True, False, True) is True     # Shift toggles ON
    assert sel._apply_modifier_state(True, True, True, True) is False      # Ctrl+Shift subtracts
    assert sel._apply_modifier_state(True, False, True, True) is True      # Ctrl+Shift keeps unmatched

    blenderskp.unregister()
    print("PASS Navigation, Auto-Clip, FOV & Selection Headless!")


def run_gui():
    from bpy_extras.view3d_utils import location_3d_to_region_2d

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

    yield
    with vp():
        area, region = _live_vp()
        bpy.ops.object.select_all(action='SELECT')
        bpy.ops.object.delete()
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(-1.5, 0.0, 0.0))
        cube_a = ctx.active_object
        cube_a.name = "CubeA"
        cube_a["skp_is_group"] = True
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(1.5, 0.0, 0.0))
        cube_b = ctx.active_object
        cube_b.name = "CubeB"
        cube_b["skp_is_group"] = True

        rv3d = ctx.region_data
        rv3d.view_rotation = Euler((math.radians(75.0), 0.0, 0.0), 'XYZ').to_quaternion()
        rv3d.view_location = Vector((0.0, 0.0, 0.0))
        rv3d.view_distance = 10.0
        rv3d.view_perspective = 'PERSP'
        rv3d.update()
    yield

    # 1. Window Selection (L->R) vs Crossing Selection (R->L) + Ctrl/Shift/Ctrl+Shift modifiers
    with vp():
        area, region = _live_vp()
        rv3d = ctx.region_data
        pa_min = location_3d_to_region_2d(region, rv3d, Vector((-2.2, -0.6, -0.8)))
        pa_max = location_3d_to_region_2d(region, rv3d, Vector((-0.8, 0.6, 0.8)))
        pb_mid = location_3d_to_region_2d(region, rv3d, Vector((1.5, 0.0, 0.0)))
        assert pa_min and pa_max and pb_mid

        # Box spanning ALL of CubeA and only HALF of CubeB (x from pa_min.x to pb_mid.x)
        x_left = min(pa_min.x, pa_max.x) - 10
        x_right = pb_mid.x
        y_bot = min(pa_min.y, pa_max.y) - 20
        y_top = max(pa_min.y, pa_max.y) + 20

        # L -> R (Window): ONLY CubeA is 100% inside!
        sel.apply_box_selection(ctx, x_left, y_bot, x_right, y_top)
        assert cube_a.select_get() is True and cube_b.select_get() is False, (
            cube_a.select_get(), cube_b.select_get()
        )

        # R -> L (Crossing): BOTH CubeA and CubeB are touched!
        sel.apply_box_selection(ctx, x_right, y_top, x_left, y_bot)
        assert cube_a.select_get() is True and cube_b.select_get() is True

        # Ctrl+Shift (Subtract) on Window over CubeA -> removes CubeA, keeps CubeB!
        sel.apply_box_selection(ctx, x_left, y_bot, x_right, y_top, ctrl=True, shift=True)
        assert cube_a.select_get() is False and cube_b.select_get() is True

        # Ctrl (Add) on Window over CubeA -> adds CubeA back, keeps CubeB!
        sel.apply_box_selection(ctx, x_left, y_bot, x_right, y_top, ctrl=True, shift=False)
        assert cube_a.select_get() is True and cube_b.select_get() is True

        # Shift (Toggle) on Window over CubeA -> toggles CubeA OFF, keeps CubeB ON!
        sel.apply_box_selection(ctx, x_left, y_bot, x_right, y_top, ctrl=False, shift=True)
        assert cube_a.select_get() is False and cube_b.select_get() is True
    print("PASS GUI Window vs Crossing + Ctrl/Shift/Ctrl+Shift", flush=True)
    yield

    # 2. Transparent MMB Orbit + MMB+LMB Pan while LINE tool stays active!
    with vp():
        assert bpy.ops.skp.tool_line('INVOKE_REGION_WIN') == {'RUNNING_MODAL'}
    yield
    assert ctx.scene.skp.active_tool == 'LINE'
    cx, cy = region.x + region.width // 2, region.y + region.height // 2
    rot_before = rv3d.view_rotation.copy()
    win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=cx, y=cy)
    win.event_simulate(type='MIDDLEMOUSE', value='PRESS', x=cx, y=cy)
    win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=cx + 80, y=cy + 30)
    yield
    # Orbit changed rotation, kept Z-up horizon level (cam_x.z ≈ 0), and LINE tool stayed active!
    assert (rv3d.view_rotation.to_euler().z != rot_before.to_euler().z)
    cam_x = rv3d.view_rotation @ Vector((1, 0, 0))
    assert abs(cam_x.z) < 1e-4, f"Turntable Z-up orbit rolled camera: cam_x={cam_x}"
    assert ctx.scene.skp.active_tool == 'LINE'

    # Now press LMB while STILL holding MMB -> switches dynamically to Pan!
    rot_pan_start = rv3d.view_rotation.copy()
    loc_pan_start = rv3d.view_location.copy()
    win.event_simulate(type='LEFTMOUSE', value='PRESS', x=cx + 80, y=cy + 30)
    win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=cx + 160, y=cy + 60)
    win.event_simulate(type='LEFTMOUSE', value='RELEASE', x=cx + 160, y=cy + 60)
    win.event_simulate(type='MIDDLEMOUSE', value='RELEASE', x=cx + 160, y=cy + 60)
    yield
    assert (rv3d.view_location - loc_pan_start).length > 0.05, "MMB+LMB did not pan!"
    assert abs(rv3d.view_rotation.rotation_difference(rot_pan_start).angle) < 1e-4, "MMB+LMB rotated during pan!"
    assert ctx.scene.skp.active_tool == 'LINE', "Transparent MMB navigation cancelled active LINE tool!"
    print("PASS GUI Transparent MMB Orbit + MMB+LMB Pan during Line tool", flush=True)

    # 3. Scroll Zoom toward cursor + Dynamic Auto-Clip update
    dist_before = rv3d.view_distance
    win.event_simulate(type='WHEELUPMOUSE', value='PRESS', x=cx, y=cy)
    yield
    assert rv3d.view_distance < dist_before, "Scroll wheel did not zoom in!"
    assert ctx.scene.skp.active_tool == 'LINE'

    # 4. Double-click MMB centers camera on CubeA!
    win.event_simulate(type='ESC', value='PRESS', x=cx, y=cy)
    yield
    with vp():
        p_a = location_3d_to_region_2d(region, rv3d, Vector((-1.5, 0.0, 0.0)))
    assert p_a is not None
    ax, ay = region.x + round(p_a.x), region.y + round(p_a.y)
    win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=ax, y=ay)
    win.event_simulate(type='MIDDLEMOUSE', value='PRESS', x=ax, y=ay)
    win.event_simulate(type='MIDDLEMOUSE', value='RELEASE', x=ax, y=ay)
    win.event_simulate(type='MIDDLEMOUSE', value='PRESS', x=ax, y=ay)
    win.event_simulate(type='MIDDLEMOUSE', value='RELEASE', x=ax, y=ay)
    yield
    assert (rv3d.view_location - Vector((-1.5, 0.0, 0.0))).length < 1.0, rv3d.view_location
    print("PASS GUI Scroll Zoom + 2x MMB Center", flush=True)

    blenderskp.unregister()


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
