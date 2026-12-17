"""Automated verification of all 14 live SketchUp 2021.1.332 Push/Pull benchmarks.

Run with:
    flatpak run --env=BLENDER_USER_CONFIG=/tmp/skp-pp21 --filesystem="$PWD:ro" \\
        org.blender.Blender -b --factory-startup --python-exit-code 1 \\
        --python "$PWD/tests/test_pushpull_sketchup2021.py"
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from blenderskp.tools import cad_geometry as cad

ctx = bpy.context
ctx.preferences.use_preferences_save = False


def _clear_scene():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for m in list(bpy.data.meshes):
        bpy.data.meshes.remove(m, do_unlink=True)


def _make_box(dx: float, dy: float, dz: float, name: str = "Box") -> bpy.types.Object:
    """Create an axis-aligned box from (0, 0, 0) to (dx, dy, dz) with outward normals."""
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    v0 = bm.verts.new(Vector((0, 0, 0)))
    v1 = bm.verts.new(Vector((dx, 0, 0)))
    v2 = bm.verts.new(Vector((dx, dy, 0)))
    v3 = bm.verts.new(Vector((0, dy, 0)))
    v4 = bm.verts.new(Vector((0, 0, dz)))
    v5 = bm.verts.new(Vector((dx, 0, dz)))
    v6 = bm.verts.new(Vector((dx, dy, dz)))
    v7 = bm.verts.new(Vector((0, dy, dz)))
    bm.faces.new((v0, v3, v2, v1))  # bottom (-Z)
    bm.faces.new((v4, v5, v6, v7))  # top (+Z)
    bm.faces.new((v0, v1, v5, v4))  # front (-Y)
    bm.faces.new((v2, v3, v7, v6))  # back (+Y)
    bm.faces.new((v3, v0, v4, v7))  # left (-X)
    bm.faces.new((v1, v2, v6, v5))  # right (+X)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    me.update()
    obj = bpy.data.objects.new(name, me)
    ctx.collection.objects.link(obj)
    ctx.view_layer.objects.active = obj
    obj.select_set(True)
    return obj


def _make_plane_2d(dx: float, dy: float, name: str = "Plane2D") -> bpy.types.Object:
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    verts = [bm.verts.new(Vector((0, 0, 0))), bm.verts.new(Vector((dx, 0, 0))),
             bm.verts.new(Vector((dx, dy, 0))), bm.verts.new(Vector((0, dy, 0)))]
    bm.faces.new(verts)
    bm.to_mesh(me)
    bm.free()
    me.update()
    obj = bpy.data.objects.new(name, me)
    ctx.collection.objects.link(obj)
    ctx.view_layer.objects.active = obj
    obj.select_set(True)
    return obj


def _metrics(obj: bpy.types.Object) -> dict:
    obj.data.update()
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    try:
        bm.normal_update()
        copl = 0
        for e in bm.edges:
            if len(e.link_faces) == 2:
                f1, f2 = e.link_faces
                if f1.normal.dot(f2.normal) > 0.9999:
                    copl += 1
        colin = 0
        for v in bm.verts:
            if len(v.link_edges) == 2:
                e1, e2 = v.link_edges
                d1 = (e1.other_vert(v).co - v.co).normalized()
                d2 = (e2.other_vert(v).co - v.co).normalized()
                if d1.dot(d2) < -0.9999:
                    colin += 1
        loose_edges = sum(1 for e in bm.edges if len(e.link_faces) == 0)
        manifold = all(e.is_manifold for e in bm.edges)
        contiguous = all(e.is_contiguous for e in bm.edges)
        vol = bm.calc_volume(signed=True)
        return dict(
            faces=len(bm.faces),
            edges=len(bm.edges),
            verts=len(bm.verts),
            copl=copl,
            colin=colin,
            loose_edges=loose_edges,
            manifold=manifold,
            contiguous=contiguous,
            vol=vol,
        )
    finally:
        bm.free()


def _find_face(obj: bpy.types.Object, normal_target: Vector, pred=None) -> int:
    obj.data.update()
    for p in obj.data.polygons:
        if p.normal.dot(normal_target) > 0.99:
            if pred is None or pred(p):
                return p.index
    raise AssertionError(f"Face not found for normal {normal_target}")


def _assert_solid(label: str, m: dict, faces: int, edges: int, copl: int, vol: float, check_manifold: bool = True):
    assert m["colin"] == 0, f"{label}: collinear_verts={m['colin']} ({m})"
    assert m["loose_edges"] == 0, f"{label}: loose_edges={m['loose_edges']} ({m})"
    assert m["faces"] == faces, f"{label}: expected {faces} faces, got {m}"
    assert m["edges"] == edges, f"{label}: expected {edges} edges, got {m}"
    assert m["copl"] == copl, f"{label}: expected {copl} coplanar edges, got {m}"
    if check_manifold:
        assert m["manifold"] and m["contiguous"], f"{label}: non-manifold/inconsistent normals ({m})"
        assert math.isclose(m["vol"], vol, abs_tol=1e-4), f"{label}: expected volume {vol}, got {m['vol']}"
    print(f"  [PASS] {label}: {m['faces']}F/{m['edges']}E copl={m['copl']} colin={m['colin']} vol={m['vol']:.3f}")


def run_all():
    # --- A1: 2D face 2x2m -> +1m ---
    _clear_scene()
    obj = _make_plane_2d(2, 2)
    assert cad.pushpull_face(obj, 0, 1.0)
    _assert_solid("A1 (2D 2x2 -> +1m)", _metrics(obj), faces=6, edges=12, copl=0, vol=4.0)

    # --- A2: Cube 2x2x2m top -> +1m (stretch without loop) ---
    _clear_scene()
    obj = _make_box(2, 2, 2)
    top = _find_face(obj, Vector((0, 0, 1)))
    assert cad.pushpull_face(obj, top, 1.0)
    _assert_solid("A2 (cube 2x2x2 top +1m)", _metrics(obj), faces=6, edges=12, copl=0, vol=12.0)

    # --- E: Cube 2x2x2m top -> +1m with Ctrl (create_new_face=True) ---
    _clear_scene()
    obj = _make_box(2, 2, 2)
    top = _find_face(obj, Vector((0, 0, 1)))
    assert cad.pushpull_face(obj, top, 1.0, create_new_face=True)
    m_e = _metrics(obj)
    assert m_e["faces"] == 11 and m_e["edges"] == 20 and m_e["copl"] == 0 and m_e["colin"] == 0 and m_e["loose_edges"] == 0, m_e
    print(f"  [PASS] E  (cube top +1m Ctrl): {m_e['faces']}F/{m_e['edges']}E copl={m_e['copl']} colin={m_e['colin']}")

    # --- B1: 1x1m window inside 4x0.2x3m wall -> -0.2m exact punch-through + Offset Limit ---
    _clear_scene()
    obj = _make_box(4, 0.2, 3)
    win_ring = [Vector((1.5, 0, 1.0)), Vector((2.5, 0, 1.0)), Vector((2.5, 0, 2.0)), Vector((1.5, 0, 2.0))]
    for i in range(4):
        cad.add_line_segment(ctx, win_ring[i], win_ring[(i + 1) % 4], obj)
    win_f = _find_face(obj, Vector((0, -1, 0)), lambda p: abs(p.area - 1.0) < 0.05 and abs(p.center.x - 2.0) < 0.1)
    lim = cad.compute_pushpull_limit(obj, win_f)
    assert lim is not None and math.isclose(lim, -0.2, abs_tol=1e-4), f"B1 limit: {lim}"
    assert cad.pushpull_face(obj, win_f, -0.2)
    m_b1 = _metrics(obj)
    # Note: BMesh represents each wall face with an interior hole via 2 bridge edges (2 frame faces per side = +2 faces vs SketchUp multi-loop face)
    assert m_b1["colin"] == 0 and m_b1["loose_edges"] == 0 and m_b1["manifold"] and m_b1["contiguous"], m_b1
    # Wall volume = 4*0.2*3 - 1*1*0.2 = 2.4 - 0.2 = 2.2 m^3
    assert math.isclose(m_b1["vol"], 2.2, abs_tol=1e-4), m_b1
    print(f"  [PASS] B1 (window -0.2m exact cutout, limit={lim:.2f}): {m_b1['faces']}F/{m_b1['edges']}E manifold={m_b1['manifold']} vol={m_b1['vol']:.3f}")

    # --- B2: Same window -> -0.3m past back wall (does NOT punch through!) ---
    _clear_scene()
    obj = _make_box(4, 0.2, 3)
    for i in range(4):
        cad.add_line_segment(ctx, win_ring[i], win_ring[(i + 1) % 4], obj)
    win_f = _find_face(obj, Vector((0, -1, 0)), lambda p: abs(p.area - 1.0) < 0.05 and abs(p.center.x - 2.0) < 0.1)
    assert cad.pushpull_face(obj, win_f, -0.3)
    m_b2 = _metrics(obj)
    # Window cap still exists protruding at y=0.3 (not punched through!)
    assert any(abs(p.center.y - 0.3) < 1e-4 and abs(p.area - 1.0) < 1e-4 for p in obj.data.polygons), "B2 should protrude to y=0.3"
    assert m_b2["colin"] == 0 and m_b2["loose_edges"] == 0, m_b2
    print(f"  [PASS] B2 (window -0.3m past back, no punch): {m_b2['faces']}F/{m_b2['edges']}E colin={m_b2['colin']}")

    # --- I: Door 1x2.1m touching floor z=0 in 4x0.2x3m wall -> -0.2m (clean cutout, 10F/24E, 0 copl, 0 colin) ---
    _clear_scene()
    obj = _make_box(4, 0.2, 3)
    cad.add_line_segment(ctx, Vector((1.5, 0, 0)), Vector((1.5, 0, 2.1)), obj)
    cad.add_line_segment(ctx, Vector((1.5, 0, 2.1)), Vector((2.5, 0, 2.1)), obj)
    cad.add_line_segment(ctx, Vector((2.5, 0, 2.1)), Vector((2.5, 0, 0)), obj)
    door_f = _find_face(obj, Vector((0, -1, 0)), lambda p: abs(p.area - 2.1) < 0.05 and abs(p.center.x - 2.0) < 0.1)
    lim_i = cad.compute_pushpull_limit(obj, door_f)
    assert lim_i is not None and math.isclose(lim_i, -0.2, abs_tol=1e-4), f"I limit: {lim_i}"
    assert cad.pushpull_face(obj, door_f, -0.2)
    # Volume = 4*0.2*3 - 1*2.1*0.2 = 2.4 - 0.42 = 1.98 m^3
    _assert_solid("I  (door z=0 -0.2m cutout)", _metrics(obj), faces=10, edges=24, copl=0, vol=1.98)

    # --- C1: 4x2x2m block split on top at x=2 -> right half -1m (L-step: 8F/18E, 0 copl, 0 colin) ---
    _clear_scene()
    obj = _make_box(4, 2, 2)
    cad.add_line_segment(ctx, Vector((2, 0, 2)), Vector((2, 2, 2)), obj)
    right_top = _find_face(obj, Vector((0, 0, 1)), lambda p: p.center.x > 2.5)
    lim_c = cad.compute_pushpull_limit(obj, right_top)
    assert lim_c is not None and math.isclose(lim_c, -2.0, abs_tol=1e-4), f"C limit: {lim_c}"
    assert cad.pushpull_face(obj, right_top, -1.0)
    _assert_solid("C1 (4x2x2 split -> -1m L-step)", _metrics(obj), faces=8, edges=18, copl=0, vol=12.0)

    # --- D1: Push C1 step BACK UP +1m flush -> 7F/15E, 1 copl (top x=2 preserved!), 0 colin ---
    step_top = _find_face(obj, Vector((0, 0, 1)), lambda p: p.center.x > 2.5 and abs(p.center.z - 1.0) < 1e-4)
    assert cad.pushpull_face(obj, step_top, 1.0)
    _assert_solid("D1 (C1 step back +1m flush)", _metrics(obj), faces=7, edges=15, copl=1, vol=16.0)

    # --- H: Same as D1 but with different material on step top -> 7F/15E, 1 copl, 0 colin ---
    _clear_scene()
    obj = _make_box(4, 2, 2)
    obj.data.materials.append(bpy.data.materials.new("MatWall"))
    obj.data.materials.append(bpy.data.materials.new("MatTop"))
    cad.add_line_segment(ctx, Vector((2, 0, 2)), Vector((2, 2, 2)), obj)
    right_top = _find_face(obj, Vector((0, 0, 1)), lambda p: p.center.x > 2.5)
    obj.data.polygons[right_top].material_index = 1
    assert cad.pushpull_face(obj, right_top, -1.0)
    step_top = _find_face(obj, Vector((0, 0, 1)), lambda p: p.center.x > 2.5 and abs(p.center.z - 1.0) < 1e-4)
    assert cad.pushpull_face(obj, step_top, 1.0)
    _assert_solid("H  (D1 different material)", _metrics(obj), faces=7, edges=15, copl=1, vol=16.0)

    # --- J1: Close C1 L-step sideways (push riser x=2 -> +2m to x=4) -> 7F/15E, 1 copl, 0 colin ---
    _clear_scene()
    obj = _make_box(4, 2, 2)
    cad.add_line_segment(ctx, Vector((2, 0, 2)), Vector((2, 2, 2)), obj)
    right_top = _find_face(obj, Vector((0, 0, 1)), lambda p: p.center.x > 2.5)
    assert cad.pushpull_face(obj, right_top, -1.0)
    riser = _find_face(obj, Vector((1, 0, 0)), lambda p: abs(p.center.x - 2.0) < 1e-4)
    assert cad.pushpull_face(obj, riser, 2.0)
    _assert_solid("J1 (close L-step sideways)", _metrics(obj), faces=7, edges=15, copl=1, vol=16.0)

    # --- C2: 4x2x2m split top -> right half -2m to base -> 6F/12E perfect 2x2x2m cube! ---
    _clear_scene()
    obj = _make_box(4, 2, 2)
    cad.add_line_segment(ctx, Vector((2, 0, 2)), Vector((2, 2, 2)), obj)
    right_top = _find_face(obj, Vector((0, 0, 1)), lambda p: p.center.x > 2.5)
    assert cad.pushpull_face(obj, right_top, -2.0)
    _assert_solid("C2 (4x2x2 split -> -2m cube)", _metrics(obj), faces=6, edges=12, copl=0, vol=8.0)

    # --- G1: 1x1m corner on 2x2x2m cube -> -1m -> 9F/21E, 0 copl, 0 colin ---
    _clear_scene()
    obj = _make_box(2, 2, 2)
    cad.add_line_segment(ctx, Vector((1, 0, 2)), Vector((1, 1, 2)), obj)
    cad.add_line_segment(ctx, Vector((1, 1, 2)), Vector((2, 1, 2)), obj)
    corner_f = _find_face(obj, Vector((0, 0, 1)), lambda p: p.center.x > 1.2 and p.center.y < 0.8)
    assert cad.pushpull_face(obj, corner_f, -1.0)
    _assert_solid("G1 (1x1 corner -> -1m)", _metrics(obj), faces=9, edges=21, copl=0, vol=7.0)

    # --- G2: 1x1m corner on 2x2x2m cube -> -2m to base -> 8F/18E perfect L-solid! ---
    _clear_scene()
    obj = _make_box(2, 2, 2)
    cad.add_line_segment(ctx, Vector((1, 0, 2)), Vector((1, 1, 2)), obj)
    cad.add_line_segment(ctx, Vector((1, 1, 2)), Vector((2, 1, 2)), obj)
    corner_f = _find_face(obj, Vector((0, 0, 1)), lambda p: p.center.x > 1.2 and p.center.y < 0.8)
    assert cad.pushpull_face(obj, corner_f, -2.0)
    _assert_solid("G2 (1x1 corner -> -2m L-solid)", _metrics(obj), faces=8, edges=18, copl=0, vol=6.0)

    # --- L & L2: T-wall 0.2m strip pulled +2m (10F/24E, 0 copl) & pushed back -2m (8F/18E, 2 copl) ---
    _clear_scene()
    obj = _make_box(4, 0.2, 2.5)
    cad.add_line_segment(ctx, Vector((1.9, 0, 0)), Vector((1.9, 0, 2.5)), obj)
    cad.add_line_segment(ctx, Vector((2.1, 0, 0)), Vector((2.1, 0, 2.5)), obj)
    strip_f = _find_face(obj, Vector((0, -1, 0)), lambda p: abs(p.center.x - 2.0) < 0.05)
    assert cad.pushpull_face(obj, strip_f, 2.0)
    # Volume = 4*0.2*2.5 + 0.2*2.0*2.5 = 2.0 + 1.0 = 3.0 m^3
    _assert_solid("L  (T-wall strip +2m)", _metrics(obj), faces=10, edges=24, copl=0, vol=3.0)

    tip_f = _find_face(obj, Vector((0, -1, 0)), lambda p: abs(p.center.y + 2.0) < 1e-4)
    assert cad.pushpull_face(obj, tip_f, -2.0)
    _assert_solid("L2 (T-wall back -2m flush)", _metrics(obj), faces=8, edges=18, copl=2, vol=2.0)

    # --- D2: 2x2m island on 4x4x1m slab pulled +1m then pushed back -1m flush ---
    _clear_scene()
    obj = _make_box(4, 4, 1)
    isl_ring = [Vector((1, 1, 1)), Vector((3, 1, 1)), Vector((3, 3, 1)), Vector((1, 3, 1))]
    for i in range(4):
        cad.add_line_segment(ctx, isl_ring[i], isl_ring[(i + 1) % 4], obj)
    isl_f = _find_face(obj, Vector((0, 0, 1)), lambda p: abs(p.area - 4.0) < 0.05 and abs(p.center.x - 2.0) < 0.1)
    assert cad.pushpull_face(obj, isl_f, 1.0)
    m_up = _metrics(obj)
    assert m_up["colin"] == 0 and m_up["manifold"] and math.isclose(m_up["vol"], 20.0, abs_tol=1e-4), m_up
    isl_top = _find_face(obj, Vector((0, 0, 1)), lambda p: abs(p.center.z - 2.0) < 1e-4)
    assert cad.pushpull_face(obj, isl_top, -1.0)
    m_d2 = _metrics(obj)
    assert m_d2["colin"] == 0 and m_d2["loose_edges"] == 0 and m_d2["manifold"] and m_d2["contiguous"], m_d2
    assert math.isclose(m_d2["vol"], 16.0, abs_tol=1e-4), m_d2
    # Must preserve the 2x2m inner square on top (area 4.0 at z=1.0) and delete all 4 collapsed side walls!
    assert any(abs(p.area - 4.0) < 1e-4 and abs(p.center.z - 1.0) < 1e-4 for p in obj.data.polygons), "D2 lost top island"
    assert not any(abs(p.normal.z) < 0.5 and 0.5 < p.center.x < 3.5 and 0.5 < p.center.y < 3.5 for p in obj.data.polygons), "D2 left collapsed wall"
    print(f"  [PASS] D2 (island +1m then -1m flush): {m_d2['faces']}F/{m_d2['edges']}E copl={m_d2['copl']} colin={m_d2['colin']} vol={m_d2['vol']:.3f}")

    # --- Sequential Rectangle-on-face + Push/Pull building test (regression for shadow/manifold bug) ---
    _clear_scene()
    obj = cad.add_polygon_face(ctx, [Vector((0, 0, 0)), Vector((6, 0, 0)), Vector((6, 2, 0)), Vector((0, 2, 0))], Vector((0, 0, 1)))
    assert cad.pushpull_face(obj, 0, 2.0)
    # Corner tower via Rectangle touching 3 edges of roof
    cad.add_polygon_face(ctx, [Vector((0, 0, 2)), Vector((2, 0, 2)), Vector((2, 2, 2)), Vector((0, 2, 2))], Vector((0, 0, 1)), obj)
    tower_f = _find_face(obj, Vector((0, 0, 1)), lambda p: p.center.x < 1.5)
    assert cad.pushpull_face(obj, tower_f, 2.0)
    # Front lower wing via Rectangle on L-shaped front wall
    cad.add_polygon_face(ctx, [Vector((0, 0, 0)), Vector((2, 0, 0)), Vector((2, 0, 1)), Vector((0, 0, 1))], Vector((0, -1, 0)), obj)
    wing_f = _find_face(obj, Vector((0, -1, 0)), lambda p: p.center.x < 1.5 and p.center.z < 0.8)
    assert cad.pushpull_face(obj, wing_f, 1.5)
    # Upper step on front wing
    cad.add_polygon_face(ctx, [Vector((0, -1.5, 1)), Vector((1, -1.5, 1)), Vector((1, 0, 1)), Vector((0, 0, 1))], Vector((0, 0, 1)), obj)
    step_f = _find_face(obj, Vector((0, 0, 1)), lambda p: p.center.y < -0.2 and p.center.x < 0.8)
    assert cad.pushpull_face(obj, step_f, 0.5)
    m_seq = _metrics(obj)
    assert m_seq["manifold"] and m_seq["contiguous"] and m_seq["colin"] == 0 and m_seq["loose_edges"] == 0, m_seq
    assert math.isclose(m_seq["vol"], 35.75, abs_tol=1e-4), m_seq
    print(f"  [PASS] Sequential R+P building (zero shadows/non-manifold): {m_seq['faces']}F/{m_seq['edges']}E vol={m_seq['vol']:.3f}")

    # =========================================================================
    # Cases W1..W4: Wall standing on a 2D holed base sheet (SketchUp 2027 live parity!)
    # Base sheet 0..10 x 0..20 at z=0 (n=(0,0,-1)), inner wall 3..7 x 8..14 pulled +8m
    # =========================================================================
    def _make_wall_on_base():
        _clear_scene()
        b = cad.add_polygon_face(ctx, [Vector((0, 0, 0)), Vector((10, 0, 0)), Vector((10, 20, 0)), Vector((0, 20, 0))])
        b = cad.add_polygon_face(ctx, [Vector((3, 8, 0)), Vector((7, 8, 0)), Vector((7, 14, 0)), Vector((3, 14, 0))], preferred_obj=b)
        inner_idx = _find_face(b, Vector((0, 0, -1)), lambda p: len(p.vertices) == 4 and abs(p.area - 24.0) < 0.5)
        assert cad.pushpull_face(b, inner_idx, -8.0)  # Pull upward +Z along -normal!
        front_idx = _find_face(b, Vector((0, -1, 0)), lambda p: abs(p.center.y - 8.0) < 0.1)
        return b, front_idx

    def _base_stats(o):
        bm = bmesh.new()
        bm.from_mesh(o.data)
        bm.faces.ensure_lookup_table()
        bm.edges.ensure_lookup_table()
        bl = cad.get_bridge_edge_layer(bm, create=False)
        vis_e = sum(1 for e in bm.edges if bl is None or e[bl] == 0)
        br_e = sum(1 for e in bm.edges if bl is not None and e[bl] != 0)
        z0_faces = [f for f in bm.faces if abs(f.calc_center_median().z) < 1e-3]
        z0_area = sum(f.calc_area() for f in z0_faces)
        z0_normals = {tuple(round(c, 2) for c in f.normal) for f in z0_faces}
        seen = set()
        vfaces = 0
        for f in bm.faces:
            if f not in seen:
                vf = cad.get_virtual_face(f, bridge_layer=bl)
                seen.update(vf)
                vfaces += 1
        bm.free()
        return vfaces, vis_e, br_e, z0_area, z0_normals

    # W1: Pull FORWARD +4m (y=8 -> y=4, inside base sheet) -> 6 VF / 16 visible edges, area=160 m2, 0 spikes!
    b1, f1 = _make_wall_on_base()
    assert cad.pushpull_face(b1, f1, 4.0)
    vf, vis_e, br_e, z0_area, z0_norms = _base_stats(b1)
    assert vf == 6 and vis_e == 16, (vf, vis_e, br_e, z0_area, z0_norms)
    assert math.isclose(z0_area, 160.0, abs_tol=1e-2), z0_area
    assert z0_norms == {(0.0, 0.0, -1.0)}, z0_norms
    print(f"  [PASS] W1 (Wall on base, pull +4m forward): {vf}VF/{vis_e}E z0_area={z0_area:.1f}m2")

    # W2: Push BACKWARD -3m (y=8 -> y=11, shortening wall) -> 6 VF / 16 visible edges, area=188 m2, 0 white patch!
    b2, f2 = _make_wall_on_base()
    assert cad.pushpull_face(b2, f2, -3.0)
    vf, vis_e, br_e, z0_area, z0_norms = _base_stats(b2)
    assert vf == 6 and vis_e == 16, (vf, vis_e, br_e, z0_area, z0_norms)
    assert math.isclose(z0_area, 188.0, abs_tol=1e-2), z0_area
    assert z0_norms == {(0.0, 0.0, -1.0)}, z0_norms
    print(f"  [PASS] W2 (Wall on base, push -3m backward): {vf}VF/{vis_e}E z0_area={z0_area:.1f}m2")

    # W3: Pull FORWARD +10m (y=8 -> y=-2, past border y=0) -> clean U-shaped base (144 m2, 0 bridges, 0 spikes)!
    b3, f3 = _make_wall_on_base()
    assert cad.pushpull_face(b3, f3, 10.0)
    vf, vis_e, br_e, z0_area, z0_norms = _base_stats(b3)
    assert br_e == 0, f"W3 U-shape should have 0 bridge edges, got {br_e}"
    assert math.isclose(z0_area, 144.0, abs_tol=1e-2), z0_area
    assert z0_norms == {(0.0, 0.0, -1.0)}, z0_norms
    print(f"  [PASS] W3 (Wall on base, pull +10m past border -> U-base): {vf}VF/{vis_e}E z0_area={z0_area:.1f}m2")

    # W4: Push BACKWARD -6m exact (y=8 -> y=14, flush to back wall) -> wall vanishes 100%, 1F/4E, 200 m2!
    b4, f4 = _make_wall_on_base()
    assert cad.pushpull_face(b4, f4, -6.0)
    vf, vis_e, br_e, z0_area, z0_norms = _base_stats(b4)
    assert vf == 1 and vis_e == 4 and br_e == 0, (vf, vis_e, br_e, z0_area, z0_norms)
    assert math.isclose(z0_area, 200.0, abs_tol=1e-2), z0_area
    assert z0_norms == {(0.0, 0.0, -1.0)}, z0_norms
    print(f"  [PASS] W4 (Wall on base, push -6m flush -> healed 1F/4E): {vf}VF/{vis_e}E z0_area={z0_area:.1f}m2")

    print("\nALL 18 SKETCHUP 2021/2027 PUSH/PULL BENCHMARKS PASSED!")


if __name__ == "__main__":
    run_all()
