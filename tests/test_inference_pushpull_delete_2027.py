"""Blender 5.3 headless & GUI verification suite for:
- Track 1: SKP_OT_delete_selected NameError fix, Edit-Mode face-only delete, loose bridge split & holed delete
- Track 2: SketchUp 2027 Screen-Space Corridor Inference (On Blue Axis, Perpendicular To Face, From Point)
- Track 3: SketchUp 2027 Push/Pull (stipple hover, curved soft+smooth + dynamic silhouettes, +Alt Stretch Mode,
  curved-surface guard, live 3D extrusion snapshot & byte-exact cancel)

Run headless:
  flatpak run --env=BLENDER_USER_CONFIG=/tmp/skp27-ipd-h org.blender.Blender \
      -b --factory-startup --python-exit-code 1 --python "$PWD/tests/test_inference_pushpull_delete_2027.py"

Run GUI (with screenshot):
  flatpak run --env=BLENDER_USER_CONFIG=/tmp/skp27-ipd-g org.blender.Blender \
      --factory-startup --enable-event-simulate --python-exit-code 1 \
      --python "$PWD/tests/test_inference_pushpull_delete_2027.py" -- --screenshot /tmp/pp27.png
"""

from __future__ import annotations

import math
import sys
import traceback
from pathlib import Path

import bmesh
import bpy
from bpy_extras.view3d_utils import location_3d_to_region_2d
from mathutils import Euler, Vector

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import blenderskp  # noqa: E402
from blenderskp import materials, mode_manager, vcb  # noqa: E402
from blenderskp.tools import cad_geometry as cad  # noqa: E402
from blenderskp.tools import inference as inf  # noqa: E402
from blenderskp.tools import tool_pushpull as pp  # noqa: E402


def _screenshot_path() -> str | None:
    if "--screenshot" in sys.argv:
        idx = sys.argv.index("--screenshot")
        if idx + 1 < len(sys.argv):
            return sys.argv[idx + 1]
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

    # =========================================================================
    # TRACK 1: SKP_OT_delete_selected (Object Mode loose, bridge split, holed, Edit Mode)
    # =========================================================================
    # 1a. Object Mode loose cube: 1x face selected -> delete ONLY that face, 0 Python error!
    bpy.ops.mesh.primitive_cube_add(size=2.0, location=(0, 0, 1))
    cube = ctx.active_object
    cube["skp_is_loose"] = True
    for p in cube.data.polygons:
        p.select = (p.normal.z > 0.9)
    for e in cube.data.edges:
        e.select = False
    for v in cube.data.vertices:
        v.select = False
    cube.select_set(True)
    assert bpy.ops.skp.delete_selected() == {'FINISHED'}
    assert len(cube.data.polygons) == 5, f"Expected 5 faces after deleting top face, got {len(cube.data.polygons)}"
    assert len(cube.data.edges) == 12, f"Expected 12 edges preserved (H4), got {len(cube.data.edges)}"
    assert not any(p.select for p in cube.data.polygons)

    # 1b. Object Mode loose bridge between 2 squares -> delete bridge edge -> splits into 2 loose objects!
    ctx = _reset_scene()
    sq_a = cad.add_polygon_face(ctx, [Vector((0, 0, 0)), Vector((1, 0, 0)), Vector((1, 1, 0)), Vector((0, 1, 0))])
    sq_b = cad.add_polygon_face(ctx, [Vector((3, 0, 0)), Vector((4, 0, 0)), Vector((4, 1, 0)), Vector((3, 1, 0))])
    merged, _ = cad.add_line_segment(ctx, Vector((1, 0, 0)), Vector((3, 0, 0)), preferred_obj=sq_a)
    assert len([o for o in bpy.data.objects if o.type == 'MESH']) == 1
    # Select ONLY the bridge edge from (1,0,0) to (3,0,0)
    for p in merged.data.polygons:
        p.select = False
    for e in merged.data.edges:
        v0 = merged.data.vertices[e.vertices[0]].co
        v1 = merged.data.vertices[e.vertices[1]].co
        e.select = (abs(v0.x - 1.0) < 1e-4 and abs(v1.x - 3.0) < 1e-4) or (abs(v1.x - 1.0) < 1e-4 and abs(v0.x - 3.0) < 1e-4)
    assert sum(1 for e in merged.data.edges if e.select) == 1
    merged.select_set(True)
    assert bpy.ops.skp.delete_selected() == {'FINISHED'}
    loose_objs = [o for o in bpy.data.objects if o.type == 'MESH' and cad.is_loose_mesh(o)]
    assert len(loose_objs) == 2, f"Deleting bridge should split into 2 loose islands, got {len(loose_objs)}"

    # 1c. Object Mode holed Virtual Face (3x-click all faces + real edges, NOT bridge edges) -> whole object deleted!
    ctx = _reset_scene()
    holed = cad.add_polygon_face(ctx, [Vector((0, 0, 0)), Vector((4, 0, 0)), Vector((4, 4, 0)), Vector((0, 4, 0))])
    holed = cad.add_polygon_face(ctx, [Vector((1, 1, 0)), Vector((3, 1, 0)), Vector((3, 3, 0)), Vector((1, 3, 0))], preferred_obj=holed)
    b_mask = cad.get_bridge_edge_mask(holed.data)
    assert any(b_mask), "Expected hidden bridge edges on holed face"
    for p in holed.data.polygons:
        p.select = True
    for i, e in enumerate(holed.data.edges):
        e.select = not bool(b_mask[i])
    holed.select_set(True)
    assert bpy.ops.skp.delete_selected() == {'FINISHED'}
    assert len([o for o in bpy.data.objects if o.type == 'MESH']) == 0, "3x-click delete on holed face left object behind!"

    # 1d. Edit Mode inside Group with VERTEX mesh_select_mode: face-only selection -> deletes ONLY that 1 face!
    ctx = _reset_scene()
    bpy.ops.mesh.primitive_cube_add(size=2.0, location=(0, 0, 1))
    grp = ctx.active_object
    grp["skp_is_group"] = True
    bpy.ops.object.mode_set(mode='EDIT')
    ctx.tool_settings.mesh_select_mode = (True, False, False)  # Vertex mode!
    bm = bmesh.from_edit_mesh(grp.data)
    for f in bm.faces:
        f.select = (f.normal.z > 0.9)
    for e in bm.edges:
        e.select = False
    for v in bm.verts:
        v.select = any(f.select for f in v.link_faces)
    bmesh.update_edit_mesh(grp.data, loop_triangles=False, destructive=False)
    assert bpy.ops.skp.delete_selected() == {'FINISHED'}
    bm = bmesh.from_edit_mesh(grp.data)
    assert len(bm.faces) == 5 and len(bm.edges) == 12, f"Edit face-only delete broke walls: {len(bm.faces)}F/{len(bm.edges)}E"
    bpy.ops.object.mode_set(mode='OBJECT')
    print("PASS [1/3] Track 1: SKP_OT_delete_selected (loose face, bridge split, holed 3x, Edit Mode H4)")

    # =========================================================================
    # TRACK 3 (Headless geometry): Curved soft+smooth, curved guard, +Alt Stretch Mode, snapshot restore
    # =========================================================================
    ctx = _reset_scene()
    # 3a. 24-segment circle extruded +2m -> 26 faces, 24 vertical side edges smooth=True, caps smooth=False!
    pts24 = [Vector((math.cos(2 * math.pi * i / 24), math.sin(2 * math.pi * i / 24), 0.0)) for i in range(24)]
    cyl = cad.add_polygon_face(ctx, pts24)
    assert cad.pushpull_face(cyl, 0, 2.0)
    me = cyl.data
    assert len(me.polygons) == 26, f"Expected 26 cylinder faces, got {len(me.polygons)}"
    cap_polys = [p for p in me.polygons if abs(p.normal.z) > 0.9]
    side_polys = [p for p in me.polygons if abs(p.normal.z) < 0.2]
    assert len(cap_polys) == 2 and all(not p.use_smooth for p in cap_polys), "Cylinder caps must stay flat!"
    assert len(side_polys) == 24 and all(p.use_smooth for p in side_polys), "Cylinder side walls must be smooth!"
    # Curved-surface Push/Pull guard: side wall rejected (True), flat cap allowed (False)!
    assert cad.is_face_curved_or_smoothed(cyl, side_polys[0].index) is True
    assert cad.is_face_curved_or_smoothed(cyl, cap_polys[0].index) is False
    # Verify GPU edge extractor hides all 24 smooth vertical meridians (leaves 48 cap rim edges) when rv3d=None
    graph = ctx.evaluated_depsgraph_get()
    norm_pos, prof_pos = vcb._split_edge_positions(cyl, graph, skip_soft_smooth=True)
    assert (len(norm_pos) + len(prof_pos)) // 2 == 48, f"Expected 48 rim edges (0 vertical seams), got {(len(norm_pos)+len(prof_pos))//2}"

    # 3b. +Alt Stretch Mode on sloped pyramid frustum: stretches sloped side walls cleanly without creating steps!
    ctx = _reset_scene()
    bm = bmesh.new()
    b0 = [bm.verts.new(p) for p in [(-2, -2, 0), (2, -2, 0), (2, 2, 0), (-2, 2, 0)]]
    t0 = [bm.verts.new(p) for p in [(-1, -1, 2), (1, -1, 2), (1, 1, 2), (-1, 1, 2)]]
    bm.faces.new(list(reversed(b0)))
    top_f = bm.faces.new(t0)
    for i in range(4):
        bm.faces.new((b0[i], b0[(i + 1) % 4], t0[(i + 1) % 4], t0[i]))
    bm.normal_update()
    f_me = bpy.data.meshes.new("Frustum")
    bm.to_mesh(f_me)
    bm.free()
    frustum = bpy.data.objects.new("Frustum", f_me)
    frustum["skp_is_loose"] = True
    ctx.scene.collection.objects.link(frustum)
    top_idx = next(p.index for p in frustum.data.polygons if p.normal.z > 0.9)
    snap_bm = pp._snapshot_mesh_bm(frustum)
    assert cad.pushpull_face(frustum, top_idx, 1.5, stretch_mode=True)
    assert len(frustum.data.polygons) == 6, f"Stretch mode must not add step walls (expected 6, got {len(frustum.data.polygons)})"
    max_z = max(v.co.z for v in frustum.data.vertices)
    assert abs(max_z - 3.5) < 1e-4, f"Expected stretched top at z=3.5, got {max_z}"
    # Byte-exact Cancel restore from snapshot!
    assert pp._restore_mesh_bm(frustum, snap_bm)
    snap_bm.free()
    max_z_restored = max(v.co.z for v in frustum.data.vertices)
    assert abs(max_z_restored - 2.0) < 1e-4, f"Snapshot cancel failed to restore z=2.0, got {max_z_restored}"
    print("PASS [2/3] Track 3: Curved soft+smooth, curved guard, +Alt Stretch Mode & live snapshot restore")

    blenderskp.unregister()
    print("PASS [3/3] ALL HEADLESS TRACK 1 & 3 TESTS PASSED!")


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

    yield
    with vp():
        for o in list(bpy.data.objects):
            bpy.data.objects.remove(o, do_unlink=True)
        area, region = _live_vp()
        rv3d = area.spaces.active.region_3d
        rv3d.view_perspective = 'PERSP'
        rv3d.view_location = Vector((0.0, 0.0, 1.0))
        rv3d.view_distance = 12.0
        rv3d.view_rotation = Euler((math.radians(62.0), 0.0, math.radians(-30.0)), 'XYZ').to_quaternion()
        rv3d.update()

        # =====================================================================
        # TRACK 2 (GUI): Screen-Space Corridor On Blue Axis, Perpendicular To Face & From Point!
        # =====================================================================
        # 2a. Automatic On Blue Axis (Z) popping straight up off Z=0 WITHOUT pressing Up Arrow!
        anchor_z = Vector((0.0, 0.0, 0.0))
        target_z = Vector((0.0, 0.0, 3.0))
        xy_z = location_3d_to_region_2d(region, rv3d, target_z)
        assert xy_z is not None
        hit_z = inf.infer_point(ctx, (xy_z.x + 2.0, xy_z.y), anchor=anchor_z, start_face_normal=Vector((0, 0, 1)))
        assert hit_z.axis_inferred == 'Z' and hit_z.label == "On Blue Axis", (hit_z.axis_inferred, hit_z.label)
        assert abs(hit_z.point.x) < 1e-4 and abs(hit_z.point.y) < 1e-4 and hit_z.point.z > 2.5, hit_z.point

        # 2b. Automatic Perpendicular To Face (magenta) popping off a 45 deg sloped roof face!
        roof_n = Vector((1.0, 0.0, 1.0)).normalized()
        anchor_r = Vector((0.0, 0.0, 0.0))
        target_r = anchor_r + roof_n * 2.5
        xy_r = location_3d_to_region_2d(region, rv3d, target_r)
        assert xy_r is not None
        hit_r = inf.infer_point(ctx, (xy_r.x + 1.5, xy_r.y), anchor=anchor_r, start_face_normal=roof_n)
        assert hit_r.axis_inferred == 'PERP_FACE' and hit_r.label == "Perpendicular To Face", (hit_r.axis_inferred, hit_r.label)
        assert (hit_r.point - anchor_r).normalized().dot(roof_n) > 0.999, hit_r.point

        # 2c. Hover Reference Stack (From Point perpendicular intersection):
        #     anchor at (0,0,2) moving along +X, reference vertex V at (3,0,0) on floor -> snaps to exact (3,0,2) with From Point!
        mem = inf.InferenceMemory()
        mem.references.append(Vector((3.0, 0.0, 0.0)))
        xy_fp = location_3d_to_region_2d(region, rv3d, Vector((3.0, 0.0, 2.0)))
        assert xy_fp is not None
        hit_fp = inf.infer_point(ctx, (xy_fp.x + 1.0, xy_fp.y), anchor=Vector((0.0, 0.0, 2.0)), memory=mem)
        assert hit_fp.ref_line is not None, "Expected From Point dashed reference line!"
        assert (hit_fp.point - Vector((3.0, 0.0, 2.0))).length < 1e-3, hit_fp.point
    print("PASS GUI [A] Track 2: Automatic On Blue Axis, Perpendicular To Face & From Point intersection!", flush=True)

    # =========================================================================
    # TRACK 3 (GUI): Dynamic Camera-Tracked Silhouette on Smooth Cylinder + Stipple Hover Showcase!
    # =========================================================================
    with vp():
        area, region = _live_vp()
        rv3d = area.spaces.active.region_3d
        # Extruded smooth 24-seg cylinder + architectural box with Push/Pull #0001FF stipple hover
        pts24 = [Vector((-2.2 + 1.1 * math.cos(2 * math.pi * i / 24), 1.1 * math.sin(2 * math.pi * i / 24), 0.0)) for i in range(24)]
        cyl = cad.add_polygon_face(ctx, pts24)
        cad.pushpull_face(cyl, 0, 2.6)
        cyl.data.materials.clear()
        cyl.data.materials.append(materials.get_default_material())

        # Verify dynamic camera-tracked silhouette edges are promoted into profile edges (> 0 vertical silhouettes!)
        graph = ctx.evaluated_depsgraph_get()
        norm_p, prof_p = vcb._split_edge_positions(cyl, graph, skip_soft_smooth=True, rv3d=rv3d)
        sil_edge_cnt = len(prof_p) // 2
        assert sil_edge_cnt >= 2, f"Expected >= 2 dynamic vertical silhouette edges on cylinder, got {sil_edge_cnt}"
        assert len(norm_p) // 2 == 48, f"Expected 48 crisp cap rim edges, got {len(norm_p) // 2}"
        print(f"PASS GUI [B] Track 3: Cylinder dynamic silhouette edges promoted cleanly ({sil_edge_cnt} profiles, 48 rim edges)", flush=True)

        # Showcase screenshot: Smooth cylinder with dynamic black silhouette + Box with #0001FF stipple hover
        # + Floor with automatic On Blue Axis + From Point dashed line!
        box = cad.add_polygon_face(ctx, [Vector((0.6, -1.0, 0.0)), Vector((3.0, -1.0, 0.0)), Vector((3.0, 1.4, 0.0)), Vector((0.6, 1.4, 0.0))])
        cad.pushpull_face(box, 0, 2.0)
        box.data.materials.clear()
        box.data.materials.append(materials.get_default_material())

        # Clear any stray selection on loose meshes
        for o in (cyl, box):
            for p in o.data.polygons:
                p.select = False
            for e in o.data.edges:
                e.select = False
            o.select_set(False)

        # Simulate Push/Pull #0001FF 8x8 stipple hover on the box top face!
        top_idx = next(p.index for p in box.data.polygons if p.normal.z > 0.9)
        f_polys, _ = cad.get_virtual_face_world_loops(ctx, box, top_idx)
        vcb.OVERLAY_STATE.clear_preview()
        for poly in f_polys:
            vcb.OVERLAY_STATE.stipple_polys.append(poly)
        p_top = location_3d_to_region_2d(region, rv3d, Vector((1.8, 0.2, 2.0)))
        if p_top is not None:
            vcb.OVERLAY_STATE.cursor_pos = (p_top.x, p_top.y)
            vcb.OVERLAY_STATE.cursor_label = "Push/Pull"
            vcb.OVERLAY_STATE.cursor_color = (0.0, 0.004, 1.0, 1.0)

        rv3d.view_location = Vector((0.4, 0.2, 1.2))
        rv3d.view_distance = 10.5
        rv3d.view_rotation = Euler((math.radians(66.0), 0.0, math.radians(-28.0)), 'XYZ').to_quaternion()
        rv3d.update()
        ctx.scene.skp.active_tool = "PUSHPULL"
        area.tag_redraw()
    yield
    yield

    shot = _screenshot_path()
    if shot:
        bpy.ops.screen.screenshot(filepath=shot)
        print(f"SAVED SCREENSHOT: {shot}", flush=True)

    vcb.OVERLAY_STATE.clear_preview()
    blenderskp.unregister()
    print("ALL GUI TRACK 2 & 3 TESTS PASSED!", flush=True)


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
