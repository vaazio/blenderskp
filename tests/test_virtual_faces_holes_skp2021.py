"""Verification suite for SketchUp 2021 Virtual Face + Hidden Bridge Edges (skp_bridge_edge).

Covers all live SketchUp 2021 MCP scenarios (H1..H5) plus tool & GPU parity:
- H1: 2x2m inner rectangle inside 4x4m face -> 2 logical virtual faces, 8 visible edges, 8 verts, 2 hidden bridges.
- H4: Deleting inner face -> real 2D hole: 1 virtual face, 8 visible edges, 8 verts, 0 visible bridges.
- H5: Push/Pull +1m on H4 hollow frame -> 10 logical faces (2 virtual + 8 walls), 24 visible edges, 16 verts,
      0 coplanar wall seams, 0 bridge edges on vertical walls! Plus 3D stretch (+1m higher) keeps exact topology!
- H2: 3 holes on the same 6x6m face (2 rectangles + 1 24-seg circle) -> 1 virtual outer face + 3 inner faces
      (or 1 virtual face when emptied), 36 visible edges, 36 verts, 0 visible bridges!
- H3: 2x2m island inside 4x4m empty hole inside 6x6m frame -> 2 logical faces, 12 visible edges, 12 verts, 0 bridges on island.
- GPU edge extraction (`_split_edge_positions`, `_edge_positions`): 100% skips `skp_bridge_edge == 1`.
- Select (1x click on holed frame): selects ENTIRE Virtual Face (all underlying BMFaces).
- Paint Bucket (1x click on holed frame): paints ENTIRE Virtual Face together.
- Inference / Snap & Eraser: completely ignore `skp_bridge_edge == 1` (and Circle Center snap works on holed circles!).
- Auto-Heal: erasing all edges of an inner rectangle automatically dissolves redundant bridge edges,
  restoring 1 clean BMFace / 4 vertices / 4 edges!
- Offset rim + Push/Pull: Offset hides 4 miter seams and Push/Pull extrudes the full wall rim cleanly!
"""

import math
import os
import sys

import bmesh
import bpy
from mathutils import Vector

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO not in sys.path:
    sys.path.insert(0, REPO)

import blenderskp
from blenderskp import vcb
from blenderskp.materials import build_sketchup_material
from blenderskp.tools import cad_geometry as cad
from blenderskp.tools import inference, tool_eraser, tool_paint, tool_select


def _reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    ctx = bpy.context
    ctx.preferences.use_preferences_save = False


def _rect_pts(x0, y0, x1, y1, z=0.0):
    return [
        Vector((x0, y0, z)),
        Vector((x1, y0, z)),
        Vector((x1, y1, z)),
        Vector((x0, y1, z)),
    ]


def _circle_pts(cx, cy, r, segs=24, z=0.0):
    return [
        Vector((cx + r * math.cos(2.0 * math.pi * i / segs),
                cy + r * math.sin(2.0 * math.pi * i / segs), z))
        for i in range(segs)
    ]


def _mesh_stats(obj):
    """Return (logical_vfaces, bm_faces, visible_edges, bridge_edges, verts, coplanar_wall_edges)."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.verts.ensure_lookup_table()
    bm.edges.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    bl = cad.get_bridge_edge_layer(bm, create=False)

    seen = set()
    vfaces = []
    for f in bm.faces:
        if f in seen:
            continue
        vf = cad.get_virtual_face(f, bridge_layer=bl)
        seen.update(vf)
        vfaces.append(vf)

    bridge_cnt = sum(1 for e in bm.edges if cad.is_bridge_edge_bm(e, bl))
    vis_edges = len(bm.edges) - bridge_cnt

    # Check wall edges: no vertical/lateral face should ever contain a bridge edge or coplanar seam
    copl_walls = 0
    wall_bridges = 0
    for e in bm.edges:
        if len(e.link_faces) == 2:
            f1, f2 = e.link_faces[0], e.link_faces[1]
            f1.normal_update()
            f2.normal_update()
            if abs(f1.normal.z) < 0.1 and abs(f2.normal.z) < 0.1:
                if cad.is_bridge_edge_bm(e, bl):
                    wall_bridges += 1
                elif f1.normal.dot(f2.normal) > 0.999:
                    copl_walls += 1

    res = (len(vfaces), len(bm.faces), vis_edges, bridge_cnt, len(bm.verts), copl_walls, wall_bridges)
    bm.free()
    return res


def _find_face_at(obj, pt_world: Vector) -> int:
    """Return BMFace index containing ``pt_world`` (in local/world XY)."""
    inv = obj.matrix_world.inverted()
    p_l = inv @ pt_world
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.faces.ensure_lookup_table()
    best_idx = -1
    for i, f in enumerate(bm.faces):
        origin, u, v, n = cad._face_plane(f)
        if abs((p_l - origin).dot(n)) > 1e-3:
            continue
        p2 = cad._to_2d(p_l, origin, u, v)
        poly2 = [cad._to_2d(vt.co, origin, u, v) for vt in f.verts]
        if cad._point_in_poly_2d(p2, poly2, tol=1e-4, strict=True):
            best_idx = i
            break
    bm.free()
    return best_idx


def test_h1_h4_h5():
    print("--- Test H1, H4, H5 (Inner rect -> Hole -> Push/Pull hollow solid + 3D stretch) ---")
    _reset_scene()
    ctx = bpy.context

    # H1: 4x4m outer face + 2x2m inner rectangle
    obj = cad.add_polygon_face(ctx, _rect_pts(0, 0, 4, 4))
    obj = cad.add_polygon_face(ctx, _rect_pts(1, 1, 3, 3), preferred_obj=obj)

    vf, bmf, vis_e, br_e, n_v, _, _ = _mesh_stats(obj)
    assert vf == 2, f"H1: expected 2 virtual faces (frame + inner), got {vf}"
    assert vis_e == 8, f"H1: expected 8 visible edges, got {vis_e}"
    assert n_v == 8, f"H1: expected 8 vertices, got {n_v}"
    assert br_e == 2, f"H1: expected 2 minimal hidden bridges, got {br_e}"
    assert bmf == 3, f"H1: expected 3 underlying BMFaces (2 frame + 1 inner), got {bmf}"

    # Verify GPU edge extractor returns EXACTLY 8 edges (16 vertices), skipping all 2 bridge edges!
    graph = ctx.evaluated_depsgraph_get()
    norm_pos, prof_pos = vcb._split_edge_positions(obj, graph, skip_soft_smooth=True)
    gpu_edge_count = (len(norm_pos) + len(prof_pos)) // 2
    assert gpu_edge_count == 8, f"H1 GPU: expected 8 visible edges rendered, got {gpu_edge_count}"
    back_pos = vcb._edge_positions(obj, graph)
    assert len(back_pos) // 2 == 8, f"H1 Back Edges: expected 8 edges, got {len(back_pos) // 2}"

    # Verify Paint Bucket 1x click paints the ENTIRE outer frame virtual face (both BMFaces!)
    frame_idx = _find_face_at(obj, Vector((0.5, 2.0, 0.0)))
    assert frame_idx >= 0, "Could not locate outer frame face"
    red = build_sketchup_material("SKP_Test_Red", (0.85, 0.12, 0.12, 1.0))
    painted = tool_paint.paint_target(ctx, obj, frame_idx, red)
    assert painted == 2, f"Paint Bucket should paint both BMFaces of H1 outer Virtual Face, got {painted}"

    # Verify Select 1x click on outer frame selects BOTH BMFaces of the virtual face!
    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    ctx.view_layer.objects.active = obj
    bpy.ops.object.mode_set(mode='EDIT')
    ctx.tool_settings.mesh_select_mode = (False, False, True)
    assert tool_select._select_face(obj, frame_idx, linked=False)
    bm = bmesh.from_edit_mesh(obj.data)
    sel_faces = [f for f in bm.faces if f.select]
    assert len(sel_faces) == 2, f"Select 1x click should select full Virtual Face (2 BMFaces), got {len(sel_faces)}"

    # H4: Select ONLY inner 2x2m face and delete via skp.delete_selected -> clean 2D hole!
    inner_idx = _find_face_at(obj, Vector((2.0, 2.0, 0.0)))
    assert inner_idx >= 0
    assert tool_select._select_face(obj, inner_idx, linked=False)
    bpy.ops.skp.delete_selected()
    bpy.ops.object.mode_set(mode='OBJECT')

    vf, bmf, vis_e, br_e, n_v, _, _ = _mesh_stats(obj)
    assert vf == 1, f"H4: expected 1 virtual face, got {vf}"
    assert vis_e == 8, f"H4: expected 8 visible edges, got {vis_e}"
    assert n_v == 8, f"H4: expected 8 vertices, got {n_v}"
    assert br_e == 2, f"H4: expected 2 hidden bridges, got {br_e}"
    assert bmf == 2, f"H4: expected 2 BMFaces, got {bmf}"

    # H5: Push/Pull +1m (in +Z; note z=0 face normal is -Z per BF1, so distance=-1.0 pulls into +Z!)
    frame_idx = _find_face_at(obj, Vector((0.5, 2.0, 0.0)))
    assert cad.pushpull_face(obj, frame_idx, -1.0), "H5 Push/Pull failed"
    vf, bmf, vis_e, br_e, n_v, copl_w, wall_br = _mesh_stats(obj)
    assert vf == 10, f"H5: expected 10 logical faces (2 virtual + 8 walls), got {vf}"
    assert vis_e == 24, f"H5: expected 24 visible edges, got {vis_e}"
    assert n_v == 16, f"H5: expected 16 vertices, got {n_v}"
    assert br_e == 4, f"H5: expected 4 hidden bridges (2 base + 2 top), got {br_e}"
    assert copl_w == 0, f"H5: expected 0 coplanar wall edges, got {copl_w}"
    assert wall_br == 0, f"H5: expected 0 bridge edges on vertical walls, got {wall_br}"

    # Verify GPU renders EXACTLY 24 edges for H5!
    graph = ctx.evaluated_depsgraph_get()
    norm_pos, prof_pos = vcb._split_edge_positions(obj, graph, skip_soft_smooth=True)
    assert (len(norm_pos) + len(prof_pos)) // 2 == 24, f"H5 GPU edge count mismatch: {(len(norm_pos)+len(prof_pos))//2}"

    # Verify 3D Pure Stretch on top holed face (+1.0m higher -> z=2.0m, ZERO extra loops!)
    top_idx = _find_face_at(obj, Vector((0.5, 2.0, 1.0)))
    assert top_idx >= 0
    assert cad.pushpull_face(obj, top_idx, 1.0), "H5 3D stretch failed"
    vf2, _, vis_e2, br_e2, n_v2, copl_w2, wall_br2 = _mesh_stats(obj)
    max_z = max(v.co.z for v in obj.data.vertices)
    assert math.isclose(max_z, 2.0, abs_tol=1e-4), f"H5 stretch max_z expected 2.0, got {max_z}"
    assert (vf2, vis_e2, br_e2, n_v2, copl_w2, wall_br2) == (10, 24, 4, 16, 0, 0), (
        f"H5 3D stretch topology changed unexpectedly: {(vf2, vis_e2, br_e2, n_v2, copl_w2, wall_br2)}"
    )
    print("  [PASS] H1, H4, H5, GPU hiding, Select, Paint Bucket & 3D Stretch verified!")


def test_h2_three_holes_and_circle_center():
    print("--- Test H2 (3 holes: 2 rectangles + 1 24-seg circle on same 6x6m face) ---")
    _reset_scene()
    ctx = bpy.context

    obj = cad.add_polygon_face(ctx, _rect_pts(0, 0, 6, 6))
    obj = cad.add_polygon_face(ctx, _rect_pts(0.5, 0.5, 2.0, 2.0), preferred_obj=obj)
    obj = cad.add_polygon_face(ctx, _rect_pts(3.5, 0.5, 5.0, 2.0), preferred_obj=obj)
    obj = cad.add_polygon_face(ctx, _circle_pts(3.0, 4.2, 0.8, segs=24), preferred_obj=obj)

    vf, bmf, vis_e, br_e, n_v, _, _ = _mesh_stats(obj)
    assert vf == 4, f"H2 (filled): expected 4 virtual faces (1 outer + 3 inner), got {vf}"
    assert vis_e == 36, f"H2: expected 36 visible edges (4+4+4+24), got {vis_e}"
    assert n_v == 36, f"H2: expected 36 vertices, got {n_v}"
    assert br_e > 0, "H2: expected hidden bridge edges"

    # Empty all 3 holes (H2 pure 3-hole face!)
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.faces.ensure_lookup_table()
    for pt in (Vector((1.25, 1.25, 0)), Vector((4.25, 1.25, 0)), Vector((3.0, 4.2, 0))):
        for f in list(bm.faces):
            if not f.is_valid:
                continue
            origin, u, v, n = cad._face_plane(f)
            if cad._point_in_poly_2d(cad._to_2d(pt, origin, u, v), [cad._to_2d(vt.co, origin, u, v) for vt in f.verts], strict=True):
                bm.faces.remove(f)
                break
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()

    vf, bmf, vis_e, br_e, n_v, _, _ = _mesh_stats(obj)
    assert vf == 1, f"H2 (3 empty holes): expected 1 virtual face, got {vf}"
    assert vis_e == 36, f"H2 (3 empty holes): expected 36 visible edges, got {vis_e}"
    assert n_v == 36, f"H2 (3 empty holes): expected 36 vertices, got {n_v}"

    # Verify Circle Center inference works on the 24-seg hole edge EVEN WITH hidden bridge edges attached!
    me = obj.data
    bridge_mask = cad.get_bridge_edge_mask(me)
    circle_edge_idx = next(
        e.index for e in me.edges
        if not bridge_mask[e.index] and (me.vertices[e.vertices[0]].co - Vector((3.0, 4.2, 0.0))).length < 1.0
    )
    dummy_hit = inference.InferenceHit(Vector((3.8, 4.2, 0.0)), Vector((0, 0, 1)), "EDGE", obj=obj, edge_index=circle_edge_idx)
    center = inference._arc_center(dummy_hit)
    assert center is not None and (center - Vector((3.0, 4.2, 0.0))).length < 1e-3, (
        f"Expected circle hole center (3.0, 4.2, 0.0), got {center}"
    )

    # Extrude 3-hole face (+0.5m) -> 2 virtual faces + 4 outer + 4 + 4 + 24 inner walls = 38 logical faces!
    frame_idx = _find_face_at(obj, Vector((0.2, 5.5, 0.0)))
    assert cad.pushpull_face(obj, frame_idx, -0.5), "H2 Push/Pull failed"
    vf3, _, vis_e3, _, n_v3, copl_w3, wall_br3 = _mesh_stats(obj)
    assert vf3 == 38, f"H2 extruded: expected 38 logical faces, got {vf3}"
    assert vis_e3 == 108, f"H2 extruded: expected 108 visible edges (36*3), got {vis_e3}"
    assert n_v3 == 72, f"H2 extruded: expected 72 vertices (36*2), got {n_v3}"
    assert copl_w3 == 0 and wall_br3 == 0, f"H2 extruded: wall defects copl={copl_w3}, wall_br={wall_br3}"
    print("  [PASS] H2 (3 holes + 24-seg circle + Circle Center snap + 3-hole Push/Pull) verified!")


def test_h3_island_inside_hole():
    print("--- Test H3 (2x2m island inside 4x4m hole inside 6x6m frame) ---")
    _reset_scene()
    ctx = bpy.context

    obj = cad.add_polygon_face(ctx, _rect_pts(0, 0, 6, 6))
    obj = cad.add_polygon_face(ctx, _rect_pts(1, 1, 5, 5), preferred_obj=obj)

    # Delete 4x4m inner face -> empty 4x4m hole
    inner_idx = _find_face_at(obj, Vector((3.0, 3.0, 0.0)))
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.faces.ensure_lookup_table()
    bm.faces.remove(bm.faces[inner_idx])
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()

    # Draw 2x2m island strictly inside the empty 4x4m void (same mesh via preferred_obj)
    obj = cad.add_polygon_face(ctx, _rect_pts(2, 2, 4, 4), preferred_obj=obj)
    vf, bmf, vis_e, br_e, n_v, _, _ = _mesh_stats(obj)
    assert vf == 2, f"H3: expected 2 logical faces (frame + island), got {vf}"
    assert vis_e == 12, f"H3: expected 12 visible edges (4+4+4), got {vis_e}"
    assert n_v == 12, f"H3: expected 12 vertices, got {n_v}"
    assert br_e == 2, f"H3: expected only 2 hidden bridges on outer frame (0 on island), got {br_e}"
    print("  [PASS] H3 (island inside hole, concave overlap safety) verified!")


def test_auto_heal_and_eraser_safety():
    print("--- Test Auto-Heal (erasing hole restores 1 clean BMFace / 4 verts) + Eraser bridge ignore ---")
    _reset_scene()
    ctx = bpy.context

    obj = cad.add_polygon_face(ctx, _rect_pts(0, 0, 4, 4))
    obj = cad.add_polygon_face(ctx, _rect_pts(1, 1, 3, 3), preferred_obj=obj)

    # 1. Attempting to erase a hidden bridge edge directly MUST be ignored (no-op)!
    bridge_mask = cad.get_bridge_edge_mask(obj.data)
    bridge_idx = int(next(i for i, is_b in enumerate(bridge_mask) if is_b))
    before_stats = _mesh_stats(obj)
    tool_eraser._erase_or_soften_edge(obj, bridge_idx, soften=False, context=ctx)
    assert _mesh_stats(obj) == before_stats, "Eraser must completely ignore skp_bridge_edge == 1!"

    # 2. Erase all 4 visible edges of the inner 2x2m rectangle -> Auto-Heal MUST dissolve all bridges
    #    and restore the exact clean 4x4m rectangle (1 BMFace / 4 visible edges / 0 bridges / 4 verts)!
    for _ in range(4):
        me = obj.data
        bmask = cad.get_bridge_edge_mask(me)
        inner_ei = -1
        for e in me.edges:
            if bmask[e.index]:
                continue
            v0, v1 = me.vertices[e.vertices[0]].co, me.vertices[e.vertices[1]].co
            # Inner edges have coordinates strictly between (0.5, 3.5)
            if 0.5 < v0.x < 3.5 and 0.5 < v0.y < 3.5 and 0.5 < v1.x < 3.5 and 0.5 < v1.y < 3.5:
                inner_ei = e.index
                break
        if inner_ei < 0:
            break
        tool_eraser._erase_or_soften_edge(obj, inner_ei, soften=False, context=ctx)

    vf, bmf, vis_e, br_e, n_v, _, _ = _mesh_stats(obj)
    assert (vf, bmf, vis_e, br_e, n_v) == (1, 1, 4, 0, 4), (
        f"Auto-Heal expected clean (1 vface, 1 BMFace, 4 edges, 0 bridges, 4 verts), got {(vf, bmf, vis_e, br_e, n_v)}"
    )
    print("  [PASS] Auto-Heal & Eraser bridge immunity verified!")


def test_offset_rim_hidden_miters_and_pushpull():
    print("--- Test Offset rim (hidden miter bridges + 1-shot Push/Pull wall extrusion) ---")
    _reset_scene()
    ctx = bpy.context

    obj = cad.add_polygon_face(ctx, _rect_pts(0, 0, 4, 4))
    assert cad.offset_face(obj, 0, 0.25)
    vf, bmf, vis_e, br_e, n_v, _, _ = _mesh_stats(obj)
    assert bmf == 5, f"Offset BMFace count should stay 5, got {bmf}"
    assert vf == 2, f"Offset should expose 2 logical Virtual Faces (rim + inner), got {vf}"
    assert vis_e == 8, f"Offset should have 8 visible edges (4 miter diagonals hidden!), got {vis_e}"
    assert br_e == 4, f"Offset should have 4 hidden miter bridges, got {br_e}"

    # Extrude the offset rim up by 2.5m -> entire 4-wall perimeter extrudes cleanly as 1 hollow room!
    rim_idx = _find_face_at(obj, Vector((0.1, 2.0, 0.0)))
    assert rim_idx >= 0
    assert cad.pushpull_face(obj, rim_idx, -2.5), "Push/Pull on offset rim failed"
    vf2, _, vis_e2, _, n_v2, copl_w2, wall_br2 = _mesh_stats(obj)
    assert copl_w2 == 0 and wall_br2 == 0, f"Offset rim extrusion wall defects: copl={copl_w2}, wall_br={wall_br2}"
    assert max(v.co.z for v in obj.data.vertices) > 2.49
    print("  [PASS] Offset hidden miter seams & 1-shot wall rim extrusion verified!")


def main():
    blenderskp.register()
    try:
        test_h1_h4_h5()
        test_h2_three_holes_and_circle_center()
        test_h3_island_inside_hole()
        test_auto_heal_and_eraser_safety()
        test_offset_rim_hidden_miters_and_pushpull()
        print("PASS: ALL SKETCHUP 2021 VIRTUAL FACE & HIDDEN BRIDGE TESTS (H1-H5 + AUTO-HEAL)")
    finally:
        blenderskp.unregister()


if __name__ == "__main__":
    main()
