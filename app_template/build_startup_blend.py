"""Generate ``app_template/startup.blend`` programmatically using Blender 5.3.

Preferred (GUI mode — uses stepped ``screen.area_join`` ticks to produce a pure
single-viewport ``SketchUp`` workspace with ``SketchUp`` active on open and
native ``Layout`` 100% preserved):
    flatpak run --env=BLENDER_USER_CONFIG=/tmp/skp-build-cfg org.blender.Blender \\
        --factory-startup --python-exit-code 1 --python "$PWD/app_template/build_startup_blend.py"

Headless fallback (still saves with ``SketchUp`` active and ``Layout`` intact):
    flatpak run org.blender.Blender -b --factory-startup --python-exit-code 1 \\
        --python "$PWD/app_template/build_startup_blend.py"
"""

from __future__ import annotations

import math
from pathlib import Path

import bpy
from mathutils import Euler, Vector

OUT_BLEND = Path(__file__).resolve().parent / "startup.blend"


def _build_scale_figure(collection: bpy.types.Collection) -> bpy.types.Object:
    """Create a clean, flat 1.75m architectural human scale silhouette (like SketchUp's scale figure)."""
    # Original cut-paper figure, with a single mesh and materials for each part.
    parts = [
        ("Shoes", (0.03, 0.025, 0.02), [
            [(-.15,0), (-.035,0), (-.035,.075), (-.11,.075), (-.15,.035)],
            [(.06,0), (.22,0), (.21,.035), (.12,.08), (.05,.08)]]),
        ("Denim", (0.045, 0.12, 0.22), [
            [(-.11,.075), (-.035,.075), (.01,.71), (.05,.08), (.12,.08),
             (.14,.52), (.14,.94), (-.15,.94), (-.17,.54)]]),
        ("Skin", (.56, .245, .115), [
            [(-.055,1.44), (.06,1.44), (.06,1.51), (.11,1.53),
             (.12,1.65), (.055,1.72), (-.085,1.67), (-.055,1.54)],
            [(-.23,1.23), (-.27,1.09), (-.14,.92), (-.115,1), (-.19,1.11), (-.15,1.22)],
            [(.15,1.22), (.17,.95), (.145,.85), (.205,.84), (.235,1.1), (.22,1.23)]]),
        ("Hair", (.04, .017, .01), [
            [(-.105,1.48), (-.025,1.53), (-.035,1.61), (.01,1.6), (.02,1.66),
             (.105,1.65), (.13,1.69), (.065,1.745), (-.03,1.75), (-.115,1.69), (-.13,1.61)]]),
        ("Jacket", (.98, .53, .025), [
            [(-.15,.94), (.14,.94), (.145,1.22), (.24,1.22), (.20,1.41), (.06,1.48),
             (.01,1.43), (-.06,1.48), (-.20,1.42), (-.26,1.23), (-.15,1.22)]])
    ]
    me = bpy.data.meshes.new("Scale_Figure_Mesh")
    vertices, faces, indices = [], [], []
    for index, (name, color, shapes) in enumerate(parts):
        mat = bpy.data.materials.new("SKP_" + name)
        mat.diffuse_color = (*color, 1)
        mat.use_backface_culling = False
        if mat.node_tree:
            bsdf = next((n for n in mat.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'), None)
            if bsdf:
                bsdf.inputs["Base Color"].default_value = (*color, 1)
                bsdf.inputs["Roughness"].default_value = 1.0
                if "Specular IOR Level" in bsdf.inputs:
                    bsdf.inputs["Specular IOR Level"].default_value = 0.0
        me.materials.append(mat)
        for shape in shapes:
            faces.append(list(range(len(vertices), len(vertices) + len(shape))))
            vertices.extend((x, -index * .001, z) for x, z in shape)
            indices.append(index)
    me.from_pydata(vertices, [], faces)
    for face, index in zip(me.polygons, indices):
        face.material_index = index
    me.update()

    obj = bpy.data.objects.new("Scale_Figure", me)
    obj.location = Vector((-0.65, -0.45, 0.0))
    obj.rotation_euler.z = math.radians(35)
    obj["skp_is_component"] = True
    collection.objects.link(obj)
    return obj


def _configure_sketchup_viewport(screen: bpy.types.Screen):
    for area in screen.areas:
        if area.type != 'VIEW_3D':
            continue
        v3d = area.spaces.active
        v3d.clip_start = 0.05
        v3d.clip_end = 5000.0
        v3d.lens = 57.09
        # The extension draws the toolbar, menus and tray in the window region.
        v3d.show_region_toolbar = False
        v3d.show_region_tool_header = False
        v3d.show_region_header = False
        v3d.show_region_ui = False
        v3d.show_gizmo = False
        v3d.overlay.show_text = False
        v3d.overlay.show_stats = False
        v3d.overlay.show_relationship_lines = False
        v3d.overlay.show_axis_x = False
        v3d.overlay.show_axis_y = False
        v3d.overlay.show_axis_z = False
        v3d.shading.type = 'SOLID'
        v3d.shading.light = 'STUDIO'
        v3d.shading.color_type = 'MATERIAL'
        v3d.shading.show_shadows = False
        v3d.shading.shadow_intensity = 0.45
        v3d.shading.show_cavity = True
        v3d.shading.cavity_type = 'BOTH'
        v3d.shading.show_object_outline = True
        v3d.overlay.show_wireframes = False
        v3d.overlay.show_extras = False
        v3d.overlay.show_floor = False
        v3d.overlay.show_cursor = False
        v3d.overlay.show_object_origins = False
        rv3d = v3d.region_3d
        rv3d.view_location = Vector((2.05, 1.45, 0.85))
        rv3d.view_distance = 5.7
        rv3d.view_rotation = Euler((math.radians(72.5), 0.0, math.radians(35.0)), 'XYZ').to_quaternion()
        rv3d.view_perspective = 'PERSP'


def _area_center(area: bpy.types.Area) -> tuple[int, int]:
    return (area.x + area.width // 2, area.y + area.height // 2)


def _join_pair_by_type(win: bpy.types.Window, keep_type: str, drop_type: str) -> bool:
    """Join one adjacent pair ``keep_type <- drop_type`` inside ``win.screen``."""
    scr = win.screen
    keep = next((a for a in scr.areas if a.type == keep_type), None)
    drop = next((a for a in scr.areas if a.type == drop_type), None)
    if keep is None or drop is None:
        return False
    with bpy.context.temp_override(window=win, screen=scr, area=keep):
        res = bpy.ops.screen.area_join(source_xy=_area_center(keep), target_xy=_area_center(drop))
        return 'FINISHED' in res


def _prepare_scene_and_workspaces(win: bpy.types.Window):
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)

    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'
    scene.unit_settings.length_unit = 'METERS'

    sun_data = bpy.data.lights.new("SKP_Sun", type='SUN')
    sun_data.energy = 1.8
    sun_data.angle = math.radians(0.4)
    sun_data.use_shadow = True
    sun_obj = bpy.data.objects.new("SKP_Sun", sun_data)
    sun_obj.rotation_euler = Euler((math.radians(48.0), math.radians(15.0), math.radians(32.0)), 'XYZ')
    sun_obj["skp_managed_sun"] = True
    scene.collection.objects.link(sun_obj)

    ref_coll = bpy.data.collections.new("Scale Reference")
    scene.collection.children.link(ref_coll)
    _build_scale_figure(ref_coll)

    # Duplicate active 'Layout' so native Layout keeps all 4 editors untouched,
    # while the already-active workspace becomes 'SketchUp' synchronously.
    with bpy.context.temp_override(window=win, screen=win.screen):
        active_ws = win.workspace
        if active_ws.name != "SketchUp":
            prev_ws = set(bpy.data.workspaces.keys())
            bpy.ops.workspace.duplicate()
            new_ws = set(bpy.data.workspaces.keys()) - prev_ws
            dup_ws = bpy.data.workspaces[next(iter(new_ws))] if new_ws else None
            active_ws.name = "SketchUp"
            if dup_ws is not None:
                dup_ws.name = "Layout"


def _save_and_report(win: bpy.types.Window):
    _configure_sketchup_viewport(win.screen)
    OUT_BLEND.parent.mkdir(parents=True, exist_ok=True)
    with bpy.context.temp_override(window=win, screen=win.screen):
        bpy.context.preferences.filepaths.save_version = 0
        bpy.ops.wm.save_as_mainfile(filepath=str(OUT_BLEND))
    layout_ws = bpy.data.workspaces.get("Layout")
    layout_areas = [a.type for a in layout_ws.screens[0].areas] if layout_ws else []
    print(
        f"SUCCESS: Generated {OUT_BLEND} "
        f"(active={win.workspace.name}, skp_areas={[a.type for a in win.screen.areas]}, "
        f"layout_areas={layout_areas})",
        flush=True,
    )


def build():
    if bpy.app.background:
        win = bpy.context.window
        _prepare_scene_and_workspaces(win)
        _save_and_report(win)
        return

    # Stepped GUI timer: perform one area_join per tick so Blender's screen layout
    # updates cleanly between joins (zero crash, deterministic 1-area VIEW_3D).
    def _steps():
        wm = bpy.context.window_manager
        while not wm or not wm.windows:
            yield 0.2
            wm = bpy.context.window_manager
        win = wm.windows[0]
        _prepare_scene_and_workspaces(win)
        yield 0.3

        # duplicate() switches to the newly named Layout on the next redraw.
        # Never merge editors until the original screen is active again.
        target = bpy.data.workspaces["SketchUp"]
        if win.workspace != target:
            win.workspace = target
            yield 0.3

        for keep_t, drop_t in (
            ('VIEW_3D', 'DOPESHEET_EDITOR'),
            ('OUTLINER', 'PROPERTIES'),
            ('VIEW_3D', 'OUTLINER'),
            ('VIEW_3D', 'PROPERTIES'),
        ):
            if win.workspace != target:
                raise RuntimeError("Unexpected workspace while building template")
            if len(win.screen.areas) <= 1:
                break
            if _join_pair_by_type(win, keep_t, drop_t):
                yield 0.3

        if win.workspace != target or [a.type for a in win.screen.areas] != ['VIEW_3D']:
            raise RuntimeError("SketchUp viewport was not prepared")
        _save_and_report(win)
        bpy.ops.wm.quit_blender()

    gen = _steps()

    def _tick():
        try:
            delay = next(gen)
            return delay if delay is not None else 0.3
        except StopIteration:
            return None

    bpy.app.timers.register(_tick, first_interval=0.8)


if __name__ == "__main__":
    build()
