"""Blender 5.3 headless verification suite for SketchUp 2021 Loose Geometry & Line/Eraser parity.

Covers all 5 live SketchUp 2021 Loose Geometry scenarios (Bloco A) + all 10 live SketchUp 2021
Line/Eraser/Divide/VCB tests (Bloco B):
- S1: Disconnected loose boxes spawn independent LOOSE objects at Identity in SKP_Loose_Geometry
- S2: Drawing touching a face OR single corner vertex [2,2,0] sticks into existing LOOSE object
- S3: Bridge edge connecting A <-> B merges into ONE LOOSE object
- S4: Erasing the bridge separates them back into 2 independent LOOSE objects
- S5: Closed Group/Component stays 100% intact when drawing on its face or corner
- S6: Baked Identity matrix on LOOSE gives global AABB in Scale vs local OBB on rotated Group
- L1a: Horizontal 4-edge auto-face
- L1b: 45-degree inclined 3D coplanar auto-face
- L1c: Non-coplanar 4-edge loop (0 faces) + diagonal closing BOTH triangles (2F/5E/4V)
- L3a: Sequential collinear lines 0..2m + 2..4m preserve middle vertex (2E/3V)
- L3b: Erasing T-branch auto-heals collinear valency-2 vertex back to 1E/2V
- L3c: Overlapping edge 1..3m on 0..4m splits into 3 clean segments (0 duplicates)
- L4: Deleting 1 face of cube + retracing 1 border edge heals 6th face (5->6F, 12E)
- DIV: divide_edge splits edge into N equal segments
- VCB: parse_coords for [x, y, z] absolute and <x; y; z> relative coordinates

Run with isolated config:
  flatpak run --env=BLENDER_USER_CONFIG=/tmp/skp-test-cfg org.blender.Blender \
      -b --factory-startup --python tests/test_loose_and_line_parity.py
"""

from __future__ import annotations

import math
import sys
import traceback
from pathlib import Path

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import blenderskp  # noqa: E402
from blenderskp.tools import cad_geometry as cg  # noqa: E402
from blenderskp.tools import tool_eraser  # noqa: E402
from blenderskp.tools import tool_scale  # noqa: E402
from blenderskp.vcb import parse_coords  # noqa: E402


def _reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    ctx = bpy.context
    ctx.preferences.use_preferences_save = False
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for me in list(bpy.data.meshes):
        bpy.data.meshes.remove(me)
    for coll in list(bpy.data.collections):
        bpy.data.collections.remove(coll)
    ctx.view_layer.update()
    return ctx


def _is_identity(mw: Matrix, tol: float = 1e-5) -> bool:
    for r in range(4):
        for c in range(4):
            expected = 1.0 if r == c else 0.0
            if abs(mw[r][c] - expected) > tol:
                return False
    return True


def _make_loose_box(ctx, x0: float, y0: float, size: float = 2.0, height: float = 2.0):
    corners = [
        Vector((x0, y0, 0.0)),
        Vector((x0 + size, y0, 0.0)),
        Vector((x0 + size, y0 + size, 0.0)),
        Vector((x0, y0 + size, 0.0)),
    ]
    obj = cg.add_polygon_face(ctx, corners, desired_normal=Vector((0.0, 0.0, 1.0)), preferred_obj=None)
    assert cg.pushpull_face(obj, 0, height)
    ctx.view_layer.update()
    return obj


def _loose_objects():
    return [o for o in bpy.data.objects if o.type == 'MESH' and cg.is_loose_mesh(o)]


def test_s1_s2_s3_s4_loose_islands():
    """SketchUp Scenarios 1, 2, 3 + Pegadinha 2 (split on bridge erase)."""
    ctx = _reset_scene()

    # S1: Two disconnected boxes spawn 2 independent LOOSE objects at Identity
    box_a = _make_loose_box(ctx, 0.0, 0.0, 2.0, 2.0)
    box_b = _make_loose_box(ctx, 5.0, 0.0, 2.0, 2.0)
    assert box_a != box_b, "Disconnected loose boxes must create independent objects"
    assert cg.is_loose_mesh(box_a) and cg.is_loose_mesh(box_b)
    assert _is_identity(box_a.matrix_world) and _is_identity(box_b.matrix_world)
    loose_coll = bpy.data.collections.get(cg.LOOSE_COLLECTION_NAME)
    assert loose_coll is not None
    assert box_a.name in loose_coll.objects and box_b.name in loose_coll.objects
    assert len(box_a.data.polygons) == 6 and len(box_b.data.polygons) == 6

    # S2a: Drawing a rectangle on top face of Box A sticks into Box A, leaving B untouched
    rect_top = [
        Vector((0.5, 0.5, 2.0)),
        Vector((1.5, 0.5, 2.0)),
        Vector((1.5, 1.5, 2.0)),
        Vector((0.5, 1.5, 2.0)),
    ]
    target_top = cg.add_polygon_face(ctx, rect_top, desired_normal=Vector((0.0, 0.0, 1.0)), preferred_obj=None)
    assert target_top == box_a, f"Face on top of A should stick to A, got {target_top.name}"
    assert len(box_b.data.polygons) == 6

    # S2b: Drawing Box C touching ONLY single corner vertex [2, 2, 0] of A sticks to A!
    corner_rect = [
        Vector((2.0, 2.0, 0.0)),
        Vector((3.0, 2.0, 0.0)),
        Vector((3.0, 3.0, 0.0)),
        Vector((2.0, 3.0, 0.0)),
    ]
    target_corner = cg.add_polygon_face(ctx, corner_rect, desired_normal=Vector((0.0, 0.0, 1.0)), preferred_obj=None)
    assert target_corner == box_a, f"Corner-touching face at [2,2,0] should stick to A, got {target_corner.name}"
    assert len(_loose_objects()) == 2, f"Expected 2 loose islands (A+C and B), got {len(_loose_objects())}"

    # S3: Bridge line from A [2, 0, 0] to B [5, 0, 0] merges A & B into ONE LOOSE object!
    merged_obj, closed = cg.add_line_segment(ctx, Vector((2.0, 0.0, 0.0)), Vector((5.0, 0.0, 0.0)), preferred_obj=None)
    assert not closed
    assert len(_loose_objects()) == 1, f"Bridge should fuse A and B into 1 object, got {len(_loose_objects())}"
    assert _is_identity(merged_obj.matrix_world)

    # S4 (Pegadinha 2): Erasing the bridge edge separates them back into 2 independent LOOSE objects!
    bridge_idx = None
    for ei, e in enumerate(merged_obj.data.edges):
        v0 = merged_obj.data.vertices[e.vertices[0]].co
        v1 = merged_obj.data.vertices[e.vertices[1]].co
        pts = sorted([(round(v0.x, 3), round(v0.y, 3), round(v0.z, 3)),
                      (round(v1.x, 3), round(v1.y, 3), round(v1.z, 3))])
        if pts == [(2.0, 0.0, 0.0), (5.0, 0.0, 0.0)]:
            bridge_idx = ei
            break
    assert bridge_idx is not None, "Bridge edge (2,0,0)-(5,0,0) not found in merged object"
    tool_eraser._erase_or_soften_edge(merged_obj, bridge_idx, soften=False, context=ctx)
    loose_after = _loose_objects()
    assert len(loose_after) == 2, f"Erasing bridge must split back into 2 loose objects, got {len(loose_after)}"
    for o in loose_after:
        assert _is_identity(o.matrix_world), f"Split island {o.name} must have Identity matrix"
    print("  [PASS] S1-S4: Loose islands create/stick/merge/split cleanly")


def test_s5_s6_group_isolation_and_scale_aabb_vs_obb():
    """SketchUp Scenario 4 (Closed Group isolation) & Pegadinha 4 (LOOSE AABB vs Group OBB)."""
    ctx = _reset_scene()

    grp_box = _make_loose_box(ctx, 0.0, 0.0, 2.0, 2.0)
    bpy.ops.object.select_all(action='DESELECT')
    grp_box.select_set(True)
    ctx.view_layer.objects.active = grp_box
    assert bpy.ops.skp.make_group() == {'FINISHED'}
    assert grp_box.get("skp_is_group") is True
    assert not cg.is_loose_mesh(grp_box)
    loose_coll = bpy.data.collections.get(cg.LOOSE_COLLECTION_NAME)
    assert grp_box.name not in loose_coll.objects, "Group must be unlinked from SKP_Loose_Geometry"
    assert grp_box.name in ctx.scene.collection.objects

    orig_faces = len(grp_box.data.polygons)
    orig_edges = len(grp_box.data.edges)

    # S5a: Draw face directly on top lid of closed Group -> Group 100% untouched, spawns LOOSE object
    lid_rect = [
        Vector((0.2, 0.2, 2.0)),
        Vector((1.8, 0.2, 2.0)),
        Vector((1.8, 1.8, 2.0)),
        Vector((0.2, 1.8, 2.0)),
    ]
    loose_lid = cg.add_polygon_face(ctx, lid_rect, desired_normal=Vector((0.0, 0.0, 1.0)), preferred_obj=None)
    assert loose_lid != grp_box
    assert cg.is_loose_mesh(loose_lid)
    assert len(grp_box.data.polygons) == orig_faces and len(grp_box.data.edges) == orig_edges

    # S5b: Draw edge touching closed Group corner [2,2,0] -> Group untouched, spawns LOOSE object
    loose_edge_obj, _ = cg.add_line_segment(ctx, Vector((2.0, 2.0, 0.0)), Vector((3.0, 2.0, 0.0)), preferred_obj=None)
    assert loose_edge_obj != grp_box
    assert len(grp_box.data.polygons) == orig_faces and len(grp_box.data.edges) == orig_edges

    # S5c: Eraser cannot erase edges of a closed Group in Object Mode
    tool_eraser._erase_or_soften_edge(grp_box, 0, soften=False, context=ctx)
    assert len(grp_box.data.edges) == orig_edges, "Closed Group must resist Object-Mode Eraser"

    # S6: Rotated Group -> local OBB; Rotated & baked LOOSE -> global AABB
    grp_box.rotation_euler = Euler((0.0, 0.0, math.radians(45.0)), 'XYZ')
    ctx.view_layer.update()
    box_grp = tool_scale.compute_scale_box(ctx, [grp_box])
    assert box_grp is not None
    assert abs(box_grp.axes[0].dot(Vector((1.0, 0.0, 0.0))) - math.cos(math.radians(45.0))) < 1e-4, \
        "Rotated Group must use local OBB in Scale"

    loose_rot = _make_loose_box(ctx, 10.0, 0.0, 2.0, 2.0)
    loose_rot.rotation_euler = Euler((0.0, 0.0, math.radians(45.0)), 'XYZ')
    ctx.view_layer.update()
    assert cg.bake_loose_transform_to_mesh(loose_rot) is True
    assert _is_identity(loose_rot.matrix_world)
    box_loose = tool_scale.compute_scale_box(ctx, [loose_rot])
    assert box_loose is not None
    assert abs(box_loose.axes[0].dot(Vector((1.0, 0.0, 0.0))) - 1.0) < 1e-4, \
        "Baked LOOSE island must use global AABB in Scale"

    # Exploding Group returns it to LOOSE with Identity matrix in SKP_Loose_Geometry
    bpy.ops.object.select_all(action='DESELECT')
    grp_box.select_set(True)
    ctx.view_layer.objects.active = grp_box
    assert bpy.ops.skp.explode_group() == {'FINISHED'}
    assert cg.is_loose_mesh(grp_box)
    assert _is_identity(grp_box.matrix_world)
    assert grp_box.name in loose_coll.objects
    print("  [PASS] S5-S6: Closed Group isolation, OBB vs LOOSE AABB, Explode")


def test_l1_auto_face_horizontal_inclined_and_noncoplanar_diagonal():
    """SketchUp L1a (horizontal), L1b (45 deg 3D), L1c (non-coplanar + diagonal -> 2 triangles)."""
    ctx = _reset_scene()

    # L1a: 4 horizontal edges -> auto-face (1F/4E/4V)
    pts_h = [Vector((0, 0, 0)), Vector((2, 0, 0)), Vector((2, 2, 0)), Vector((0, 2, 0))]
    obj_h = None
    closed = False
    for i in range(4):
        obj_h, closed = cg.add_line_segment(ctx, pts_h[i], pts_h[(i + 1) % 4], preferred_obj=None)
    assert closed and len(obj_h.data.polygons) == 1 and len(obj_h.data.edges) == 4 and len(obj_h.data.vertices) == 4

    # L1b: 45-degree inclined 3D loop -> auto-face (1F/4E/4V)
    pts_i = [Vector((5, 0, 0)), Vector((7, 0, 0)), Vector((7, 2, 2)), Vector((5, 2, 2))]
    obj_i = None
    for i in range(4):
        obj_i, closed = cg.add_line_segment(ctx, pts_i[i], pts_i[(i + 1) % 4], preferred_obj=None)
    assert obj_i != obj_h
    assert closed and len(obj_i.data.polygons) == 1 and len(obj_i.data.edges) == 4 and len(obj_i.data.vertices) == 4

    # L1c: Non-coplanar 4-edge loop -> 0 faces; adding diagonal closes BOTH triangles (2F/5E/4V)!
    p0 = Vector((10, 0, 0))
    p1 = Vector((12, 0, 0))
    p2 = Vector((12, 2, 1.0))  # raised corner -> non-coplanar!
    p3 = Vector((10, 2, 0))
    obj_nc = None
    for a, b in [(p0, p1), (p1, p2), (p2, p3), (p3, p0)]:
        obj_nc, closed = cg.add_line_segment(ctx, a, b, preferred_obj=None)
    assert len(obj_nc.data.polygons) == 0, f"Non-coplanar quad must stay 0 faces, got {len(obj_nc.data.polygons)}"
    assert len(obj_nc.data.edges) == 4 and len(obj_nc.data.vertices) == 4

    obj_nc, closed = cg.add_line_segment(ctx, p0, p2, preferred_obj=None)
    assert closed, "Diagonal across non-coplanar loop must close faces"
    assert len(obj_nc.data.polygons) == 2, f"Diagonal must close BOTH triangles (2F), got {len(obj_nc.data.polygons)}"
    assert len(obj_nc.data.edges) == 5 and len(obj_nc.data.vertices) == 4
    print("  [PASS] L1a/L1b/L1c: Horizontal, 45° 3D, and non-coplanar diagonal (2 triangles)")


def test_l3_collinear_auto_heal_and_overlap():
    """SketchUp L3a (intentional collinear vert), L3b (T-branch auto-heal), L3c (overlap split)."""
    ctx = _reset_scene()

    # L3a: Sequential collinear edges 0..2m + 2..4m -> 2 edges, 3 verts (preserves intentional vert)
    obj1, _ = cg.add_line_segment(ctx, Vector((0, 0, 0)), Vector((2, 0, 0)), preferred_obj=None)
    obj1, _ = cg.add_line_segment(ctx, Vector((2, 0, 0)), Vector((4, 0, 0)), preferred_obj=None)
    assert len(obj1.data.edges) == 2 and len(obj1.data.vertices) == 3, \
        f"L3a expected 2E/3V, got {len(obj1.data.edges)}E/{len(obj1.data.vertices)}V"

    # L3b: T-branch splits 0..4m edge -> erasing T-branch auto-heals back to 1E/2V!
    obj2, _ = cg.add_line_segment(ctx, Vector((0, 5, 0)), Vector((4, 5, 0)), preferred_obj=None)
    obj2, _ = cg.add_line_segment(ctx, Vector((2, 5, 0)), Vector((2, 7, 0)), preferred_obj=None)
    assert len(obj2.data.edges) == 3 and len(obj2.data.vertices) == 4, \
        f"T-junction expected 3E/4V, got {len(obj2.data.edges)}E/{len(obj2.data.vertices)}V"
    stem_idx = None
    for ei, e in enumerate(obj2.data.edges):
        v0 = obj2.data.vertices[e.vertices[0]].co
        v1 = obj2.data.vertices[e.vertices[1]].co
        if abs(v0.y - 7.0) < 1e-3 or abs(v1.y - 7.0) < 1e-3:
            stem_idx = ei
            break
    assert stem_idx is not None
    tool_eraser._erase_or_soften_edge(obj2, stem_idx, soften=False, context=ctx)
    assert len(obj2.data.edges) == 1 and len(obj2.data.vertices) == 2, \
        f"L3b Auto-Heal expected 1E/2V, got {len(obj2.data.edges)}E/{len(obj2.data.vertices)}V"

    # L3c: Overlapping edge 1..3m on 0..4m -> 3 clean segments [0..1], [1..3], [3..4], 0 duplicates
    obj3, _ = cg.add_line_segment(ctx, Vector((0, 10, 0)), Vector((4, 10, 0)), preferred_obj=None)
    obj3, _ = cg.add_line_segment(ctx, Vector((1, 10, 0)), Vector((3, 10, 0)), preferred_obj=None)
    assert len(obj3.data.edges) == 3 and len(obj3.data.vertices) == 4, \
        f"L3c overlap expected 3E/4V, got {len(obj3.data.edges)}E/{len(obj3.data.vertices)}V"
    xs = sorted(round(v.co.x, 4) for v in obj3.data.vertices)
    assert xs == [0.0, 1.0, 3.0, 4.0], f"Unexpected overlap vertices: {xs}"
    print("  [PASS] L3a/L3b/L3c: Collinear preservation, T-branch Auto-Heal, overlap split")


def test_l4_heal_face_divide_and_vcb_coords():
    """SketchUp L4 (retrace heals missing face), Divide Edge, and VCB [x,y,z] / <x,y,z>."""
    ctx = _reset_scene()

    # L4: Cube 6F/12E -> remove top face (5F/12E) -> retrace 1 border edge -> heals back to 6F/12E!
    cube = _make_loose_box(ctx, 0.0, 0.0, 2.0, 2.0)
    bm = bmesh.new()
    bm.from_mesh(cube.data)
    top_f = max(bm.faces, key=lambda f: f.calc_center_median().z)
    bm.faces.remove(top_f)
    bm.to_mesh(cube.data)
    bm.free()
    cube.data.update()
    assert len(cube.data.polygons) == 5 and len(cube.data.edges) == 12

    cube_out, healed = cg.add_line_segment(ctx, Vector((0, 0, 2)), Vector((2, 0, 2)), preferred_obj=None)
    assert cube_out == cube
    assert healed, "Retracing border edge of open cube face must heal the missing face"
    assert len(cube.data.polygons) == 6 and len(cube.data.edges) == 12, \
        f"L4 expected 6F/12E, got {len(cube.data.polygons)}F/{len(cube.data.edges)}E"

    # Divide Edge: divide single 4m edge into 4 equal segments
    line_obj, _ = cg.add_line_segment(ctx, Vector((0, 15, 0)), Vector((4, 15, 0)), preferred_obj=None)
    assert cg.divide_edge(line_obj, 0, 4) is True
    assert len(line_obj.data.edges) == 4 and len(line_obj.data.vertices) == 5
    xs = sorted(round(v.co.x, 4) for v in line_obj.data.vertices)
    assert xs == [0.0, 1.0, 2.0, 3.0, 4.0], f"Unexpected Divide Edge coords: {xs}"

    # VCB parse_coords: [x, y, z] absolute & <x; y; z> relative with units
    c_abs = parse_coords("[1, 2.5, 3]", ctx.scene)
    assert c_abs is not None and c_abs[0] == 'ABS' and (c_abs[1] - Vector((1.0, 2.5, 3.0))).length < 1e-5
    c_rel = parse_coords("<200cm; 150cm; 50cm>", ctx.scene)
    assert c_rel is not None and c_rel[0] == 'REL' and (c_rel[1] - Vector((2.0, 1.5, 0.5))).length < 1e-5
    c_2d = parse_coords("[4m, 2m]", ctx.scene)
    assert c_2d is not None and c_2d[0] == 'ABS' and (c_2d[1] - Vector((4.0, 2.0, 0.0))).length < 1e-5
    assert parse_coords("2.5m", ctx.scene) is None
    print("  [PASS] L4 + Divide Edge + VCB [x,y,z] / <x,y,z>")


def main():
    blenderskp.register()
    tests = [
        test_s1_s2_s3_s4_loose_islands,
        test_s5_s6_group_isolation_and_scale_aabb_vs_obb,
        test_l1_auto_face_horizontal_inclined_and_noncoplanar_diagonal,
        test_l3_collinear_auto_heal_and_overlap,
        test_l4_heal_face_divide_and_vcb_coords,
    ]
    failed = 0
    print("=== Running SketchUp 2021 Loose Geometry & Line Parity Suite ===")
    for fn in tests:
        try:
            fn()
        except Exception:
            failed += 1
            print(f"  [FAIL] {fn.__name__}")
            traceback.print_exc()

    blenderskp.unregister()
    if failed:
        print(f"FAILED: {failed}/{len(tests)} test(s)")
        sys.exit(1)
    print(f"ALL {len(tests)}/{len(tests)} LOOSE & LINE PARITY TESTS PASSED!")


if __name__ == "__main__":
    main()
