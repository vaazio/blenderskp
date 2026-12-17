"""SketchUp-style BMesh CAD geometry engine.

Provides real polygon-splitting "Sticky Geometry" for the Line/Pencil tool
(edge-to-edge, vertex-to-edge, diagonal, multi-segment L-cuts, X-crossings,
and non-overlapping internal loop cutouts), true world-space Push/Pull with
coplanar split-face support, Ctrl new-face mode, push-through window cutouts,
world-space mitered Offset, and SketchUp Groups/Components.
"""

from __future__ import annotations

import math
from collections import deque
from typing import Optional

import bmesh
import bpy
from bpy.types import Operator
from mathutils import Matrix, Vector
from mathutils.geometry import intersect_line_line, tessellate_polygon

from ..materials import (
    apply_world_scale_uvs_bm,
    get_default_material,
    is_textured_material,
    setup_container_material_slot,
)
from ..vcb import OVERLAY_STATE


# ---------------------------------------------------------------------------
# Mesh / BMesh lifecycle helpers
# ---------------------------------------------------------------------------

def _default_arch_material() -> bpy.types.Material:
    """Return SketchUp 2021 default two-sided material: White front (#FFFFFF), Blue-grey back (#A2B7C6)."""
    return get_default_material()


LOOSE_COLLECTION_NAME = "SKP_Loose_Geometry"
BRIDGE_EDGE_LAYER_NAME = "skp_bridge_edge"


# ---------------------------------------------------------------------------
# Virtual Face + Hidden Bridge Edges (skp_bridge_edge) Core Helpers
# ---------------------------------------------------------------------------

def get_bridge_edge_layer(bm: bmesh.types.BMesh, create: bool = False):
    """Return the BMesh int edge layer ``skp_bridge_edge`` (optionally creating it).

    NOTE: Creating a new edge customdata layer reallocates BMEdge structs (BMVert/BMFace stay valid).
    Always call ``get_bridge_edge_layer(bm, create=True)`` BEFORE holding BMEdge references!
    """
    layer = bm.edges.layers.int.get(BRIDGE_EDGE_LAYER_NAME)
    if layer is None and create:
        layer = bm.edges.layers.int.new(BRIDGE_EDGE_LAYER_NAME)
    return layer


def is_bridge_edge_bm(edge: bmesh.types.BMEdge, bridge_layer) -> bool:
    if bridge_layer is None or edge is None or not edge.is_valid:
        return False
    return edge[bridge_layer] != 0


def is_bridge_edge_mesh(mesh: bpy.types.Mesh, edge_index: int) -> bool:
    if mesh is None or edge_index < 0:
        return False
    attr = mesh.attributes.get(BRIDGE_EDGE_LAYER_NAME)
    if attr is None or attr.domain != 'EDGE' or edge_index >= len(attr.data):
        return False
    return attr.data[edge_index].value != 0


def get_bridge_edge_mask(mesh: bpy.types.Mesh):
    """Return a 1D numpy boolean array of length ``len(mesh.edges)`` marking hidden bridge edges."""
    import numpy as np
    n_edges = len(mesh.edges)
    if n_edges == 0:
        return np.zeros(0, dtype=bool)
    attr = mesh.attributes.get(BRIDGE_EDGE_LAYER_NAME)
    if attr is None or attr.domain != 'EDGE' or len(attr.data) != n_edges:
        return np.zeros(n_edges, dtype=bool)
    vals = np.empty(n_edges, dtype=np.int32)
    attr.data.foreach_get('value', vals)
    return vals != 0


def get_virtual_face(
    seed_face: bmesh.types.BMFace,
    bridge_layer=None,
    bm: Optional[bmesh.types.BMesh] = None,
) -> list[bmesh.types.BMFace]:
    """Return all coplanar BMFaces forming the logical SketchUp Virtual Face containing ``seed_face``.

    Traverses ONLY manifold edges tagged ``skp_bridge_edge != 0`` between coplanar faces.
    Always returns ``seed_face`` first.
    """
    if seed_face is None or not seed_face.is_valid:
        return []
    if bridge_layer is None and bm is not None:
        bridge_layer = bm.edges.layers.int.get(BRIDGE_EDGE_LAYER_NAME)
    if bridge_layer is None:
        return [seed_face]

    seed_face.normal_update()
    seed_n = seed_face.normal.copy()
    if seed_n.length < 1e-7:
        return [seed_face]
    seed_origin = seed_face.verts[0].co

    visited: set[bmesh.types.BMFace] = {seed_face}
    result: list[bmesh.types.BMFace] = [seed_face]
    q: deque[bmesh.types.BMFace] = deque([seed_face])
    while q:
        curr = q.popleft()
        for e in curr.edges:
            if not e.is_valid or e[bridge_layer] == 0 or len(e.link_faces) != 2:
                continue
            nf = e.link_faces[0] if e.link_faces[1] == curr else e.link_faces[1]
            if not nf.is_valid or nf.hide or nf in visited:
                continue
            nf.normal_update()
            if nf.normal.length < 1e-7:
                continue
            if abs(nf.normal.dot(seed_n)) < 0.998:
                continue
            if abs((nf.verts[0].co - seed_origin).dot(seed_n)) > 2e-3:
                continue
            visited.add(nf)
            result.append(nf)
            q.append(nf)
    return result


def get_virtual_face_indices(obj: bpy.types.Object, face_index: int) -> list[int]:
    """Return all BMFace indices belonging to the Virtual Face of ``face_index``."""
    if obj is None or obj.type != 'MESH' or face_index < 0:
        return []
    bm, is_edit = _open_bm(obj)
    try:
        if face_index >= len(bm.faces):
            return []
        bm.faces.index_update()
        bridge_layer = get_bridge_edge_layer(bm, create=False)
        vfaces = get_virtual_face(bm.faces[face_index], bridge_layer=bridge_layer)
        return [f.index for f in vfaces if f.is_valid]
    finally:
        if not is_edit:
            bm.free()


def get_virtual_face_loops_bm(
    vfaces: list[bmesh.types.BMFace],
) -> tuple[list[list[bmesh.types.BMVert]], list[list[bmesh.types.BMVert]]]:
    """Extract true outer and hole vertex loops of a Virtual Face (ignoring internal bridge edges).

    Returns ``(outer_loops_ccw, hole_loops_ccw)`` ordered in the virtual face's ``(u, v)`` plane.
    """
    valid_faces = [f for f in vfaces if f is not None and f.is_valid]
    if not valid_faces:
        return [], []

    vset = set(valid_faces)
    ref = valid_faces[0]
    origin, u, v, ref_n = _face_plane(ref)

    # Collect directed boundary half-edges (skip edges shared by 2 faces inside vset!)
    dir_edges: set[tuple[bmesh.types.BMVert, bmesh.types.BMVert]] = set()
    for f in valid_faces:
        f.normal_update()
        flip = (f.normal.dot(ref_n) < 0.0)
        for l in f.loops:
            e = l.edge
            in_count = sum(1 for lf in e.link_faces if lf in vset)
            if in_count >= 2:
                continue
            va = l.vert
            vb = l.link_loop_next.vert
            if flip:
                va, vb = vb, va
            if (vb, va) in dir_edges:
                dir_edges.remove((vb, va))
            else:
                dir_edges.add((va, vb))

    if not dir_edges:
        return [], []

    adj: dict[bmesh.types.BMVert, list[bmesh.types.BMVert]] = {}
    for va, vb in dir_edges:
        adj.setdefault(va, []).append(vb)

    unused = set(dir_edges)
    outer_loops: list[list[bmesh.types.BMVert]] = []
    hole_loops: list[list[bmesh.types.BMVert]] = []

    def _pick_next_v(prev_v: bmesh.types.BMVert, curr_v: bmesh.types.BMVert) -> Optional[bmesh.types.BMVert]:
        cands = [nxt for nxt in adj.get(curr_v, ()) if (curr_v, nxt) in unused]
        if not cands:
            return None
        if len(cands) == 1:
            return cands[0]
        pc = _to_2d(curr_v.co, origin, u, v)
        pp = _to_2d(prev_v.co, origin, u, v)
        in_ang = math.atan2(pp[1] - pc[1], pp[0] - pc[0])
        best_nxt = cands[0]
        best_turn = float("inf")
        for nxt in cands:
            pn = _to_2d(nxt.co, origin, u, v)
            out_ang = math.atan2(pn[1] - pc[1], pn[0] - pc[0])
            turn = (out_ang - in_ang) % (2.0 * math.pi)
            if turn < 1e-9:
                turn = 2.0 * math.pi
            if turn < best_turn:
                best_turn = turn
                best_nxt = nxt
        return best_nxt

    while unused:
        start_u, start_v = next(iter(unused))
        unused.remove((start_u, start_v))
        ring = [start_u, start_v]
        guard = 0
        while ring[-1] != start_u and guard < 2048:
            guard += 1
            nxt = _pick_next_v(ring[-2], ring[-1])
            if nxt is None:
                break
            unused.remove((ring[-1], nxt))
            ring.append(nxt)
        if ring[-1] == start_u and len(ring) >= 4:
            loop_verts = ring[:-1]
            area = _poly_signed_area_2d([_to_2d(vt.co, origin, u, v) for vt in loop_verts])
            if area > 1e-7:
                outer_loops.append(loop_verts)
            elif area < -1e-7:
                hole_loops.append(list(reversed(loop_verts)))

    return outer_loops, hole_loops


def get_virtual_face_world_loops(
    context: bpy.types.Context,
    obj: bpy.types.Object,
    face_index: int,
) -> tuple[list[list[Vector]], list[list[Vector]]]:
    """Return ``(face_polys_world, boundary_loops_world)`` for GPU hover/preview highlighting.

    - ``face_polys_world``: each underlying BMFace's world vertex ring (for solid translucent fill).
    - ``boundary_loops_world``: ONLY true non-bridge outer + hole loops (zero bridge edges drawn!).
    """
    if obj is None or obj.type != 'MESH' or face_index < 0:
        return [], []
    mw = obj.matrix_world
    bm, is_edit = _open_bm(obj)
    try:
        if face_index >= len(bm.faces):
            return [], []
        bridge_layer = get_bridge_edge_layer(bm, create=False)
        vfaces = get_virtual_face(bm.faces[face_index], bridge_layer=bridge_layer)
        face_polys = [[mw @ v.co for v in f.verts] for f in vfaces if f.is_valid]
        if len(vfaces) == 1:
            return face_polys, face_polys
        outer_loops, hole_loops = get_virtual_face_loops_bm(vfaces)
        boundary_loops = [[mw @ v.co for v in lp] for lp in (outer_loops + hole_loops)]
        return face_polys, boundary_loops
    finally:
        if not is_edit:
            bm.free()


def _rebuild_holed_virtual_face(
    bm: bmesh.types.BMesh,
    outer_verts: list[bmesh.types.BMVert],
    hole_verts_list: list[list[bmesh.types.BMVert]],
    orig_n: Vector,
    orig_mat: int,
) -> list[bmesh.types.BMFace]:
    """Build a manifold planar face with 0, 1, or N arbitrary holes via ``tessellate_polygon``.

    1. Triangulates ``[outer, hole1, ...]`` in the face's exact 2D ``(u, v)`` plane (native C).
    2. Greedily dissolves the longest internal diagonals whenever ``len(set(f1.verts) & set(f2.verts)) == 2``,
       reducing to minimal N-gons (e.g., 2 faces + 2 bridges for 1 hole; 2 faces + 4 bridges for 3 holes).
    3. Marks EVERY remaining artificial internal bridge edge with ``skp_bridge_edge = 1``.
    """
    outer = _dedup_vert_ring(outer_verts)
    if len(outer) < 3 or len(set(outer)) != len(outer):
        return []

    clean_holes: list[list[bmesh.types.BMVert]] = []
    for hv in hole_verts_list:
        ch = _dedup_vert_ring(hv)
        if len(ch) >= 3 and len(set(ch)) == len(ch):
            clean_holes.append(ch)

    # Zero holes -> 1 single clean BMFace with zero bridges!
    if not clean_holes:
        try:
            f = bm.faces.new(outer)
            f.material_index = orig_mat
            f.smooth = False
            f.normal_update()
            if orig_n.length > 1e-6 and f.normal.dot(orig_n) < 0.0:
                f.normal_flip()
                f.normal_update()
            return [f]
        except ValueError:
            return []

    # Ensure bridge layer exists BEFORE creating or referencing BMEdges!
    bridge_layer = get_bridge_edge_layer(bm, create=True)

    # Project outer & holes into exact 2D plane basis so tessellate_polygon works at ANY 3D tilt
    n_ref = orig_n.normalized() if orig_n.length > 1e-6 else Vector((0.0, 0.0, 1.0))
    origin = outer[0].co
    u, v, _ = make_plane_basis(n_ref)

    outer_2d = [_to_2d(vt.co, origin, u, v) for vt in outer]
    if _poly_signed_area_2d(outer_2d) < 0.0:
        outer.reverse()
        outer_2d.reverse()

    poly_vecs: list[list[Vector]] = [[Vector((p[0], p[1], 0.0)) for p in outer_2d]]
    all_verts: list[bmesh.types.BMVert] = list(outer)

    for ch in clean_holes:
        h_2d = [_to_2d(vt.co, origin, u, v) for vt in ch]
        # Reverse hole to CW relative to CCW outer for clean tessellation
        if _poly_signed_area_2d(h_2d) > 0.0:
            ch = list(reversed(ch))
            h_2d.reverse()
        poly_vecs.append([Vector((p[0], p[1], 0.0)) for p in h_2d])
        all_verts.extend(ch)

    tris = tessellate_polygon(poly_vecs)
    if not tris:
        return []

    created: set[bmesh.types.BMFace] = set()
    for i0, i1, i2 in tris:
        if i0 >= len(all_verts) or i1 >= len(all_verts) or i2 >= len(all_verts):
            continue
        tri_v = (all_verts[i0], all_verts[i1], all_verts[i2])
        if len(set(tri_v)) < 3:
            continue
        try:
            f = bm.faces.new(tri_v)
            f.material_index = orig_mat
            f.smooth = False
            f.normal_update()
            if orig_n.length > 1e-6 and f.normal.dot(orig_n) < 0.0:
                f.normal_flip()
                f.normal_update()
            created.add(f)
        except ValueError:
            pass

    if not created:
        return []

    boundary_pairs: set[frozenset] = set()
    for ring in [outer, *clean_holes]:
        nr = len(ring)
        for i in range(nr):
            boundary_pairs.add(frozenset((ring[i], ring[(i + 1) % nr])))

    # Greedily dissolve longest internal diagonals first -> minimal N-gons + shortest possible bridges
    failed_pairs: set[frozenset] = set()
    while True:
        cands: list[tuple[float, bmesh.types.BMEdge, bmesh.types.BMFace, bmesh.types.BMFace]] = []
        seen_e: set[bmesh.types.BMEdge] = set()
        for f in list(created):
            if not f.is_valid:
                created.discard(f)
                continue
            for e in f.edges:
                if not e.is_valid or e in seen_e:
                    continue
                seen_e.add(e)
                epair = frozenset(e.verts)
                if epair in boundary_pairs or epair in failed_pairs:
                    continue
                if len(e.link_faces) == 2:
                    f1, f2 = e.link_faces[0], e.link_faces[1]
                    if f1 in created and f2 in created and f1 != f2:
                        if len(set(f1.verts) & set(f2.verts)) == 2:
                            cands.append((e.calc_length(), e, f1, f2))
        if not cands:
            break
        cands.sort(key=lambda item: item[0], reverse=True)
        merged = False
        for _, e, f1, f2 in cands:
            epair = frozenset(e.verts)
            try:
                nf = bmesh.utils.face_join((f1, f2), True)
            except Exception:
                failed_pairs.add(epair)
                continue
            if nf is not None and nf.is_valid:
                nf.material_index = orig_mat
                nf.smooth = False
                nf.normal_update()
                if orig_n.length > 1e-6 and nf.normal.dot(orig_n) < 0.0:
                    nf.normal_flip()
                    nf.normal_update()
                created.discard(f1)
                created.discard(f2)
                created.add(nf)
                merged = True
                break
            failed_pairs.add(epair)
        if not merged:
            break

    # Mark EVERY remaining internal bridge edge with skp_bridge_edge = 1 and clear flag on real boundary edges
    valid_created = [f for f in created if f.is_valid]
    cset = set(valid_created)
    for f in valid_created:
        for e in f.edges:
            if not e.is_valid:
                continue
            epair = frozenset(e.verts)
            if epair in boundary_pairs:
                e[bridge_layer] = 0
            elif len(e.link_faces) == 2 and e.link_faces[0] in cset and e.link_faces[1] in cset:
                e[bridge_layer] = 1

    return valid_created


def auto_heal_bridge_edges(
    bm: bmesh.types.BMesh,
    candidate_edges: Optional[list[bmesh.types.BMEdge]] = None,
) -> int:
    """Auto-Heal orphaned or redundant ``skp_bridge_edge`` seams (e.g. after deleting/erasing a hole).

    - Removes 0-face orphan bridge edges.
    - Clears ``skp_bridge_edge`` on 1-face border edges or non-coplanar creases.
    - For any Virtual Face that has 0 remaining holes (e.g. hole was deleted/healed),
      dissolves ALL its internal bridge edges and restores 1 clean BMFace.
    """
    bridge_layer = get_bridge_edge_layer(bm, create=False)
    if bridge_layer is None:
        return 0

    healed = 0
    for _ in range(16):
        changed = False
        pool = list(candidate_edges) if candidate_edges is not None else list(bm.edges)
        candidate_edges = None

        # 1. Clean 0-face orphan bridges, 1-face border bridges, and non-coplanar creases
        vface_seeds: list[bmesh.types.BMFace] = []
        for e in pool:
            if not e.is_valid or e[bridge_layer] == 0:
                continue
            n_faces = len(e.link_faces)
            if n_faces == 0:
                verts = list(e.verts)
                bm.edges.remove(e)
                for v in verts:
                    if v.is_valid and not v.link_edges:
                        bm.verts.remove(v)
                healed += 1
                changed = True
                continue
            if n_faces == 1:
                e[bridge_layer] = 0
                changed = True
                continue
            if n_faces == 2:
                f1, f2 = e.link_faces[0], e.link_faces[1]
                if not f1.is_valid or not f2.is_valid or f1 == f2:
                    continue
                f1.normal_update()
                f2.normal_update()
                if f1.normal.dot(f2.normal) < 0.998:
                    e[bridge_layer] = 0
                    changed = True
                    continue
                if f1.material_index == f2.material_index:
                    vface_seeds.append(f1)

        # 2. Collapse any Virtual Face that now has 0 holes back into 1 clean BMFace!
        seen_vf: set[bmesh.types.BMFace] = set()
        for seed in vface_seeds:
            if not seed.is_valid or seed in seen_vf:
                continue
            vfaces = get_virtual_face(seed, bridge_layer=bridge_layer)
            seen_vf.update(vfaces)
            if len(vfaces) <= 1:
                continue
            outer_loops, hole_loops = get_virtual_face_loops_bm(vfaces)
            if len(hole_loops) == 0 and outer_loops:
                orig_n = seed.normal.copy()
                orig_mat = seed.material_index
                vset = set(vfaces)
                internal_edges = [
                    e for vf in vfaces for e in vf.edges
                    if e.is_valid and sum(1 for lf in e.link_faces if lf in vset) >= 2
                ]
                for vf in list(vfaces):
                    if vf.is_valid:
                        bm.faces.remove(vf)
                for ie in internal_edges:
                    if ie.is_valid and len(ie.link_faces) == 0:
                        iverts = list(ie.verts)
                        bm.edges.remove(ie)
                        for v in iverts:
                            if v.is_valid and not v.link_edges:
                                bm.verts.remove(v)
                for oloop in outer_loops:
                    _rebuild_holed_virtual_face(bm, oloop, [], orig_n, orig_mat)
                healed += 1
                changed = True

        if not changed:
            break
    return healed


def container_path(obj: Optional[bpy.types.Object]) -> tuple:
    """Marked mesh ancestors in opening order, including the hit container itself."""
    path = []
    while obj is not None:
        if obj.type == 'MESH' and (obj.get("skp_is_group") or obj.get("skp_is_component")):
            path.append(obj)
        obj = obj.parent
    return tuple(reversed(path))


def is_loose_mesh(obj: Optional[bpy.types.Object]) -> bool:
    """Only root geometry can receive sticky edits outside an edit context."""
    return obj is not None and obj.type == 'MESH' and obj.data is not None and not container_path(obj)


def _is_editable_sketch_target(obj: Optional[bpy.types.Object]) -> bool:
    """Return True if ``obj`` can receive direct SketchUp geometry edits.

    - Open Groups/Components in Edit Mode ARE editable.
    - Closed Groups and closed Components are strictly isolated.
    """
    if obj is None or obj.type != 'MESH':
        return False
    if obj.mode == 'EDIT':
        return True
    return is_loose_mesh(obj)


def _ensure_loose_collection(scene: bpy.types.Scene) -> bpy.types.Collection:
    coll = bpy.data.collections.get(LOOSE_COLLECTION_NAME)
    if coll is None:
        coll = bpy.data.collections.new(LOOSE_COLLECTION_NAME)
    if coll.name not in scene.collection.children:
        scene.collection.children.link(coll)
    return coll


def bake_loose_transform_to_mesh(obj: bpy.types.Object) -> bool:
    """Bake ``obj.matrix_world`` into mesh vertices so loose islands always stay at Identity.

    Guarantees:
    - Scale Tool uses global AABB on loose geometry vs local OBB on Groups/Components.
    - Merging two touched loose islands requires zero matrix conversion.
    - Negative (-1) mirror flips normals cleanly on the baked mesh.
    """
    if not is_loose_mesh(obj) or obj.mode != 'OBJECT' or obj.data.users > 1:
        return False
    mw = obj.matrix_world
    diff = sum(abs(mw[r][c] - (1.0 if r == c else 0.0)) for r in range(4) for c in range(4))
    if diff < 1e-6:
        return False
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.transform(bm, matrix=mw, verts=bm.verts)
    if mw.to_3x3().determinant() < 0.0:
        for f in bm.faces:
            f.normal_flip()
    bm.normal_update()
    bm.to_mesh(obj.data)
    bm.free()
    obj.matrix_world = Matrix.Identity(4)
    obj.data.update()
    obj.update_tag()
    return True


def _create_new_loose_object(context: bpy.types.Context, name: str = "SketchUp_Model") -> bpy.types.Object:
    """Create a fresh independent LOOSE mesh object at Identity inside SKP_Loose_Geometry."""
    me = bpy.data.meshes.new(name)
    obj = bpy.data.objects.new(name, me)
    obj["skp_is_loose"] = True
    obj.show_wire = False
    coll = _ensure_loose_collection(context.scene)
    coll.objects.link(obj)
    obj.data.materials.append(_default_arch_material())
    if context.mode == 'OBJECT':
        for sel in list(context.selected_objects):
            sel.select_set(False)
        obj.select_set(True)
        context.view_layer.objects.active = obj
    return obj


def _object_touched_by_geometry(
    obj: bpy.types.Object,
    points_world: list[Vector],
    segments_world: list[tuple[Vector, Vector]],
    tol: float = 1e-3,
) -> bool:
    """Return True if ANY point or segment touches/intersects any vertex, edge, or face of ``obj``."""
    me = obj.data
    if not me or len(me.vertices) == 0:
        return False

    mw = obj.matrix_world
    bb_w = [mw @ Vector(c) for c in obj.bound_box]
    bmin = Vector((min(p.x for p in bb_w), min(p.y for p in bb_w), min(p.z for p in bb_w)))
    bmax = Vector((max(p.x for p in bb_w), max(p.y for p in bb_w), max(p.z for p in bb_w)))
    pmin = Vector((min(p.x for p in points_world), min(p.y for p in points_world), min(p.z for p in points_world)))
    pmax = Vector((max(p.x for p in points_world), max(p.y for p in points_world), max(p.z for p in points_world)))
    margin = max(tol * 5.0, 2e-3)
    if (
        pmax.x < bmin.x - margin or pmin.x > bmax.x + margin
        or pmax.y < bmin.y - margin or pmin.y > bmax.y + margin
        or pmax.z < bmin.z - margin or pmin.z > bmax.z + margin
    ):
        return False

    inv = mw.inverted()
    pts_l = [inv @ p for p in points_world]
    segs_l = [(inv @ a, inv @ b) for a, b in segments_world]
    s_min = min(abs(c) for c in mw.to_scale())
    tol_l = max(1e-4, min(5e-3, tol / max(s_min, 1e-3)))

    verts_co = [v.co for v in me.vertices]

    # 1. Vertex contact (including single corner vertex touch, SketchUp Scenario 2!)
    for p in pts_l:
        for vco in verts_co:
            if (vco - p).length <= tol_l:
                return True

    # 2. Existing vertex lying on any new segment
    for a, b in segs_l:
        for vco in verts_co:
            dist, _, _ = _closest_point_on_segment_3d(vco, a, b)
            if dist <= tol_l:
                return True

    # 3. Point on existing edge or segment crossing existing edge
    for e in me.edges:
        ea, eb = verts_co[e.vertices[0]], verts_co[e.vertices[1]]
        for p in pts_l:
            dist, _, _ = _closest_point_on_segment_3d(p, ea, eb)
            if dist <= tol_l:
                return True
        for a, b in segs_l:
            res = intersect_line_line(a, b, ea, eb)
            if res is None:
                continue
            q1, q2 = res
            if (q1 - q2).length <= tol_l:
                ab = b - a
                eab = eb - ea
                if ab.length_squared > 1e-12 and eab.length_squared > 1e-12:
                    q = 0.5 * (q1 + q2)
                    t = (q - a).dot(ab) / ab.length_squared
                    u = (q - ea).dot(eab) / eab.length_squared
                    if -1e-3 <= t <= 1.0 + 1e-3 and -1e-3 <= u <= 1.0 + 1e-3:
                        return True

    # 4. Point or polygon overlapping an existing face
    for poly in me.polygons:
        if len(poly.vertices) < 3:
            continue
        fverts = [verts_co[vi] for vi in poly.vertices]
        fn = poly.normal
        if fn.length < 1e-6:
            continue
        fo = fverts[0]
        u_f, v_f, _ = make_plane_basis(fn)
        f_2d = [_to_2d(fv, fo, u_f, v_f) for fv in fverts]
        for p in pts_l:
            if abs((p - fo).dot(fn)) <= tol_l * 2.0:
                if _point_in_poly_2d(_to_2d(p, fo, u_f, v_f), f_2d, tol=tol_l, strict=False):
                    return True
        if len(pts_l) >= 3 and all(abs((p - fo).dot(fn)) <= tol_l * 2.0 for p in pts_l):
            p_2d = [_to_2d(p, fo, u_f, v_f) for p in pts_l]
            if _polygons_overlap_2d(p_2d, f_2d, tol=tol_l):
                return True

    return False


def _detect_touched_loose_objects(
    context: bpy.types.Context,
    points_world: list[Vector],
    segments_world: Optional[list[tuple[Vector, Vector]]] = None,
    tol: float = 1e-3,
) -> list[bpy.types.Object]:
    """Return all visible LOOSE mesh objects touched by ``points_world`` / ``segments_world``."""
    if not points_world:
        return []
    segs = segments_world if segments_world is not None else []
    candidates = list(context.visible_objects) if context.visible_objects else list(context.scene.objects)
    touched: list[bpy.types.Object] = []
    for obj in candidates:
        if not is_loose_mesh(obj) or obj.hide_viewport:
            continue
        if _object_touched_by_geometry(obj, points_world, segs, tol=tol):
            touched.append(obj)
    return touched


def _merge_loose_objects(target: bpy.types.Object, others: list[bpy.types.Object]):
    """Merge disconnected LOOSE objects into ``target`` when a bridge connects them (Scenario 3)."""
    if not others:
        return
    bake_loose_transform_to_mesh(target)
    bm_target = bmesh.new()
    bm_target.from_mesh(target.data)
    target_bridge = get_bridge_edge_layer(bm_target, create=False)
    target_mats = list(target.data.materials)

    for other in others:
        if other == target or other.name not in bpy.data.objects:
            continue
        bake_loose_transform_to_mesh(other)
        mat_remap: dict[int, int] = {}
        for idx, mat in enumerate(other.data.materials):
            if mat is None:
                continue
            if mat in target_mats:
                mat_remap[idx] = target_mats.index(mat)
            else:
                target.data.materials.append(mat)
                target_mats.append(mat)
                mat_remap[idx] = len(target_mats) - 1

        bm_other = bmesh.new()
        bm_other.from_mesh(other.data)
        other_bridge = get_bridge_edge_layer(bm_other, create=False)
        if other_bridge is not None and target_bridge is None:
            target_bridge = get_bridge_edge_layer(bm_target, create=True)
        v_map: dict[bmesh.types.BMVert, bmesh.types.BMVert] = {}
        for v in bm_other.verts:
            v_map[v] = bm_target.verts.new(v.co)
        for e in bm_other.edges:
            va, vb = v_map[e.verts[0]], v_map[e.verts[1]]
            if bm_target.edges.get((va, vb)) is None:
                ne = bm_target.edges.new((va, vb))
                ne.smooth = e.smooth
                if other_bridge is not None and target_bridge is not None and e[other_bridge] != 0:
                    ne[target_bridge] = e[other_bridge]
        for f in bm_other.faces:
            try:
                nf = bm_target.faces.new([v_map[v] for v in f.verts])
                nf.smooth = f.smooth
                nf.material_index = mat_remap.get(f.material_index, 0)
            except ValueError:
                pass
        bm_other.free()
        other_mesh = other.data
        bpy.data.objects.remove(other, do_unlink=True)
        if other_mesh and other_mesh.users == 0:
            bpy.data.meshes.remove(other_mesh)

    bm_target.to_mesh(target.data)
    bm_target.free()
    target.data.update()
    target.update_tag()


def split_disconnected_loose_islands(
    context: bpy.types.Context,
    obj: bpy.types.Object,
) -> list[bpy.types.Object]:
    """Split a LOOSE object into independent LOOSE objects if deleting a bridge disconnected islands."""
    if not is_loose_mesh(obj) or obj.mode != 'OBJECT' or obj.data.users > 1:
        return [obj] if obj is not None else []

    bake_loose_transform_to_mesh(obj)
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.verts.ensure_lookup_table()

    if len(bm.verts) == 0:
        bm.free()
        me = obj.data
        bpy.data.objects.remove(obj, do_unlink=True)
        if me and me.users == 0:
            bpy.data.meshes.remove(me)
        return []

    visited: set[bmesh.types.BMVert] = set()
    components: list[set[bmesh.types.BMVert]] = []
    for start in bm.verts:
        if start in visited:
            continue
        comp: set[bmesh.types.BMVert] = set()
        q: deque[bmesh.types.BMVert] = deque([start])
        visited.add(start)
        while q:
            curr = q.popleft()
            comp.add(curr)
            for e in curr.link_edges:
                nxt = e.other_vert(curr)
                if nxt not in visited:
                    visited.add(nxt)
                    q.append(nxt)
        components.append(comp)

    if len(components) <= 1:
        bm.free()
        return [obj]

    components.sort(key=len, reverse=True)
    result_objs = [obj]
    src_mats = list(obj.data.materials)
    src_bridge = get_bridge_edge_layer(bm, create=False)

    for comp in components[1:]:
        new_obj = _create_new_loose_object(context, name="SketchUp_Model")
        new_obj.data.materials.clear()
        for m in src_mats:
            new_obj.data.materials.append(m)

        bm_sub = bmesh.new()
        sub_bridge = get_bridge_edge_layer(bm_sub, create=True) if src_bridge is not None else None
        v_map: dict[bmesh.types.BMVert, bmesh.types.BMVert] = {}
        for v in comp:
            v_map[v] = bm_sub.verts.new(v.co)
        comp_edges = {e for v in comp for e in v.link_edges if e.verts[0] in comp and e.verts[1] in comp}
        for e in comp_edges:
            ne = bm_sub.edges.new((v_map[e.verts[0]], v_map[e.verts[1]]))
            ne.smooth = e.smooth
            if src_bridge is not None and sub_bridge is not None and e[src_bridge] != 0:
                ne[sub_bridge] = e[src_bridge]
        comp_faces = {f for v in comp for f in v.link_faces if all(fv in comp for fv in f.verts)}
        for f in comp_faces:
            try:
                nf = bm_sub.faces.new([v_map[v] for v in f.verts])
                nf.smooth = f.smooth
                nf.material_index = f.material_index
            except ValueError:
                pass
        bm_sub.normal_update()
        bm_sub.to_mesh(new_obj.data)
        bm_sub.free()
        new_obj.data.update()
        result_objs.append(new_obj)

        for v in list(comp):
            if v.is_valid:
                bm.verts.remove(v)

    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()
    obj.update_tag()
    return result_objs


def auto_heal_collinear_verts(
    bm: bmesh.types.BMesh,
    candidate_verts: list[bmesh.types.BMVert],
) -> int:
    """SketchUp L3b Auto-Heal: dissolve valency-2 collinear vertices left after erasing a T-branch."""
    healed = 0
    for v in list(candidate_verts):
        if not v.is_valid or len(v.link_edges) != 2:
            continue
        e1, e2 = v.link_edges[0], v.link_edges[1]
        d1 = e1.other_vert(v).co - v.co
        d2 = e2.other_vert(v).co - v.co
        if d1.length < 1e-7 or d2.length < 1e-7:
            continue
        if d1.normalized().dot(d2.normalized()) < -0.9999 and set(e1.link_faces) == set(e2.link_faces):
            try:
                bmesh.ops.dissolve_verts(bm, verts=[v])
                healed += 1
            except Exception:
                pass
    return healed


def resolve_sketch_target(
    context: bpy.types.Context,
    points_world: list[Vector],
    segments_world: Optional[list[tuple[Vector, Vector]]] = None,
    preferred_obj: Optional[bpy.types.Object] = None,
) -> bpy.types.Object:
    """Resolve the SketchUp target object according to SketchUp 2021 Loose-Island semantics:

    1. In ``EDIT_MESH`` -> always draw inside ``context.edit_object`` (open Group/Component/Mesh).
    2. When ``preferred_obj`` is explicitly given and editable: use it, and if the geometry
       also touches another LOOSE object (bridge connecting A <-> B), merge B into it!
    3. When ``preferred_obj`` is None (interactive drawing in empty space or over closed Group):
       - 0 touched LOOSE objects -> spawn a brand-new independent LOOSE object (Identity).
       - 1 touched LOOSE object  -> draw directly into it (sticky).
       - 2+ touched LOOSE objects -> merge them into one LOOSE object (bridge fuses islands).
    """
    if context.mode == 'EDIT_MESH' and context.edit_object and context.edit_object.type == 'MESH':
        return context.edit_object

    touched = _detect_touched_loose_objects(context, points_world, segments_world)

    if _is_editable_sketch_target(preferred_obj):
        if preferred_obj.get("skp_is_loose"):
            others = [o for o in touched if o != preferred_obj and o.get("skp_is_loose")]
            if others:
                _merge_loose_objects(preferred_obj, others)
        return preferred_obj

    if not touched:
        return _create_new_loose_object(context)

    target = touched[0]
    if len(touched) > 1 and target.get("skp_is_loose"):
        others = [o for o in touched[1:] if o.get("skp_is_loose")]
        if others:
            _merge_loose_objects(target, others)
    return target


def get_or_create_sketch_object(
    context: bpy.types.Context,
    preferred_obj: Optional[bpy.types.Object] = None,
) -> bpy.types.Object:
    """Return the active SketchUp edit context (Edit Mode object, preferred loose mesh, or new loose mesh)."""
    if context.mode == 'EDIT_MESH' and context.edit_object and context.edit_object.type == 'MESH':
        return context.edit_object
    if _is_editable_sketch_target(preferred_obj):
        return preferred_obj
    if _is_editable_sketch_target(context.active_object):
        return context.active_object

    existing = context.scene.objects.get("SketchUp_Model")
    if _is_editable_sketch_target(existing):
        return existing

    return _create_new_loose_object(context)


def _open_bm(obj: bpy.types.Object) -> tuple[bmesh.types.BMesh, bool]:
    """Open a BMesh for obj (handles both Edit Mode and Object Mode cleanly)."""
    is_edit = (obj.mode == 'EDIT')
    if is_edit:
        bm = bmesh.from_edit_mesh(obj.data)
    else:
        bm = bmesh.new()
        bm.from_mesh(obj.data)
    bm.verts.ensure_lookup_table()
    bm.edges.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    return bm, is_edit


def _close_bm(obj: bpy.types.Object, bm: bmesh.types.BMesh, is_edit: bool):
    """Write BMesh back to mesh data, refreshing real-meter UVs for textured materials."""
    if any(is_textured_material(s.material) for s in obj.material_slots):
        apply_world_scale_uvs_bm(bm, obj, respect_pins=True)
    if is_edit:
        bmesh.update_edit_mesh(obj.data, loop_triangles=True, destructive=True)
    else:
        bm.to_mesh(obj.data)
        bm.free()
        obj.data.update()
    obj.update_tag()


def _find_or_create_vert(bm: bmesh.types.BMesh, co: Vector, tol: float = 1e-4) -> bmesh.types.BMVert:
    best_v = None
    best_d = tol
    for v in bm.verts:
        if not v.is_valid:
            continue
        d = (v.co - co).length
        if d <= best_d:
            best_d = d
            best_v = v
    if best_v is not None:
        return best_v
    return bm.verts.new(co)


# ---------------------------------------------------------------------------
# 2D / 3D Planar Geometry Primitives
# ---------------------------------------------------------------------------

def make_plane_basis(normal: Vector) -> tuple[Vector, Vector, Vector]:
    """Return orthonormal (u, v, n) basis for any plane normal."""
    n = normal.normalized()
    if abs(n.z) > 0.95:
        u = Vector((1.0, 0.0, 0.0))
        v = n.cross(u).normalized()
        u = v.cross(n).normalized()
    else:
        u = Vector((0.0, 0.0, 1.0)).cross(n).normalized()
        v = n.cross(u).normalized()
    return u, v, n


def _face_plane(face: bmesh.types.BMFace) -> tuple[Vector, Vector, Vector, Vector]:
    face.normal_update()
    origin = face.verts[0].co.copy()
    u, v, n = make_plane_basis(face.normal)
    return origin, u, v, n


def _to_2d(pt: Vector, origin: Vector, u: Vector, v: Vector) -> tuple[float, float]:
    d = pt - origin
    return (d.dot(u), d.dot(v))


def _poly_signed_area_2d(pts: list[tuple[float, float]]) -> float:
    n = len(pts)
    if n < 3:
        return 0.0
    area2 = 0.0
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        area2 += x1 * y2 - x2 * y1
    return 0.5 * area2


def _point_on_seg_2d(
    p: tuple[float, float],
    a: tuple[float, float],
    b: tuple[float, float],
    tol: float = 1e-5,
) -> bool:
    dx, dy = b[0] - a[0], b[1] - a[1]
    l2 = dx * dx + dy * dy
    if l2 < 1e-12:
        return math.hypot(p[0] - a[0], p[1] - a[1]) <= tol
    t = ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / l2
    if t < -tol or t > 1.0 + tol:
        return False
    t_clamped = max(0.0, min(1.0, t))
    px, py = a[0] + t_clamped * dx, a[1] + t_clamped * dy
    return math.hypot(p[0] - px, p[1] - py) <= tol


def _point_in_poly_2d(
    pt: tuple[float, float],
    poly: list[tuple[float, float]],
    tol: float = 1e-5,
    strict: bool = False,
) -> bool:
    """Test whether 2D point ``pt`` lies inside simple polygon ``poly``."""
    n = len(poly)
    if n < 3:
        return False
    for i in range(n):
        if _point_on_seg_2d(pt, poly[i], poly[(i + 1) % n], tol=tol):
            return not strict
    x, y = pt
    inside = False
    j = n - 1
    for i in range(n):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if ((yi > y) != (yj > y)) and (x < (xj - xi) * (y - yi) / (yj - yi + 1e-30) + xi):
            inside = not inside
        j = i
    return inside


def _cross_2d(o: tuple[float, float], a: tuple[float, float], b: tuple[float, float]) -> float:
    return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])


def _segments_intersect_strict_2d(
    a1: tuple[float, float],
    a2: tuple[float, float],
    b1: tuple[float, float],
    b2: tuple[float, float],
    tol: float = 1e-6,
) -> bool:
    """Return True if 2D segments (a1, a2) and (b1, b2) intersect (excluding shared endpoints)."""
    # Exclude shared endpoints
    for pa in (a1, a2):
        for pb in (b1, b2):
            if math.hypot(pa[0] - pb[0], pa[1] - pb[1]) <= tol:
                return False

    d1 = _cross_2d(a1, a2, b1)
    d2 = _cross_2d(a1, a2, b2)
    d3 = _cross_2d(b1, b2, a1)
    d4 = _cross_2d(b1, b2, a2)

    if ((d1 > tol and d2 < -tol) or (d1 < -tol and d2 > tol)) and (
        (d3 > tol and d4 < -tol) or (d3 < -tol and d4 > tol)
    ):
        return True

    # Endpoint touching interior of the other segment
    if abs(d1) <= tol and _point_on_seg_2d(b1, a1, a2, tol):
        return True
    if abs(d2) <= tol and _point_on_seg_2d(b2, a1, a2, tol):
        return True
    if abs(d3) <= tol and _point_on_seg_2d(a1, b1, b2, tol):
        return True
    if abs(d4) <= tol and _point_on_seg_2d(a2, b1, b2, tol):
        return True
    return False


def _closest_point_on_segment_3d(p: Vector, a: Vector, b: Vector) -> tuple[float, float, Vector]:
    ab = b - a
    l2 = ab.length_squared
    if l2 < 1e-12:
        return (p - a).length, 0.0, a.copy()
    t = max(0.0, min(1.0, (p - a).dot(ab) / l2))
    q = a + ab * t
    return (p - q).length, t, q


def _dedup_vert_ring(verts: list[bmesh.types.BMVert]) -> list[bmesh.types.BMVert]:
    out: list[bmesh.types.BMVert] = []
    for v in verts:
        if not out or out[-1] != v:
            out.append(v)
    if len(out) >= 2 and out[0] == out[-1]:
        out.pop()
    return out


# ---------------------------------------------------------------------------
# Dynamic Coordinate-Revalidating Edge Split & Polygon Split Engine
# ---------------------------------------------------------------------------

def _resolve_or_split_point(
    bm: bmesh.types.BMesh,
    pt: Vector,
    tol: float = 1e-4,
    vert_hint_idx: int = -1,
    edge_hint_idx: int = -1,
) -> bmesh.types.BMVert:
    """Resolve ``pt`` against LIVE BMesh topology, splitting any edge it falls on.

    Hint indices are validated by coordinate distance before use; if topology
    has already changed (e.g. second split on the same edge), live scanning
    always locates the exact current sub-edge containing ``pt``.
    """
    bm.verts.ensure_lookup_table()
    if 0 <= vert_hint_idx < len(bm.verts):
        vh = bm.verts[vert_hint_idx]
        if vh.is_valid and (vh.co - pt).length <= tol:
            return vh

    # 1. Reuse any existing vertex within tolerance
    best_v = None
    best_d = tol
    for v in bm.verts:
        if not v.is_valid:
            continue
        d = (v.co - pt).length
        if d <= best_d:
            best_d = d
            best_v = v
    if best_v is not None:
        return best_v

    # 2. Check hinted edge first (only if coordinates still match it and it is NOT a hidden bridge edge)
    bm.edges.ensure_lookup_table()
    bridge_layer = get_bridge_edge_layer(bm, create=False)
    candidate_edge = None
    candidate_fac = 0.0
    if 0 <= edge_hint_idx < len(bm.edges):
        eh = bm.edges[edge_hint_idx]
        if eh.is_valid and not is_bridge_edge_bm(eh, bridge_layer):
            v0, v1 = eh.verts
            dist, fac, q = _closest_point_on_segment_3d(pt, v0.co, v1.co)
            if dist <= tol and (q - v0.co).length > tol and (q - v1.co).length > tol:
                candidate_edge = eh
                candidate_fac = fac

    # 3. Live scan all valid non-bridge edges (handles second split on an already-split edge)
    if candidate_edge is None:
        best_ed = tol
        for e in bm.edges:
            if not e.is_valid or is_bridge_edge_bm(e, bridge_layer):
                continue
            v0, v1 = e.verts
            dist, fac, q = _closest_point_on_segment_3d(pt, v0.co, v1.co)
            if dist <= best_ed and (q - v0.co).length > tol and (q - v1.co).length > tol:
                best_ed = dist
                candidate_edge = e
                candidate_fac = fac

    if candidate_edge is not None:
        v0 = candidate_edge.verts[0]
        _, v_new = bmesh.utils.edge_split(candidate_edge, v0, candidate_fac)
        return v_new

    return bm.verts.new(pt)


def _collect_segment_split_points(
    bm: bmesh.types.BMesh,
    p1: Vector,
    p2: Vector,
    tol: float = 1e-4,
) -> list[tuple[float, Vector]]:
    """Find all ordered points along (p1 -> p2) where it meets existing vertices or edges."""
    seg = p2 - p1
    seg_len = seg.length
    if seg_len < 1e-6:
        return []
    seg_l2 = seg.length_squared

    events: list[tuple[float, Vector]] = [(0.0, p1.copy()), (1.0, p2.copy())]

    # Existing vertices lying on segment (p1, p2)
    for v in bm.verts:
        if not v.is_valid:
            continue
        dist, t, _ = _closest_point_on_segment_3d(v.co, p1, p2)
        if dist <= tol and 0.0 <= t <= 1.0:
            events.append((t, v.co.copy()))

    # Transverse intersections with existing visible (non-bridge) edges (e.g. X-crossing!)
    bridge_layer = get_bridge_edge_layer(bm, create=False)
    for e in bm.edges:
        if not e.is_valid or is_bridge_edge_bm(e, bridge_layer):
            continue
        a, b = e.verts[0].co, e.verts[1].co
        ab = b - a
        ab_l2 = ab.length_squared
        if ab_l2 < 1e-12:
            continue
        res = intersect_line_line(p1, p2, a, b)
        if res is None:
            continue
        q1, q2 = res
        if (q1 - q2).length > tol:
            continue
        q = 0.5 * (q1 + q2)
        t = (q - p1).dot(seg) / seg_l2
        u = (q - a).dot(ab) / ab_l2
        if -1e-4 <= t <= 1.0 + 1e-4 and -1e-4 <= u <= 1.0 + 1e-4:
            t_c = max(0.0, min(1.0, t))
            if (q - a).length > tol and (q - b).length > tol:
                events.append((t_c, q))

    events.sort(key=lambda item: item[0])

    # Deduplicate consecutive points within tolerance
    merged: list[tuple[float, Vector]] = []
    for t, pt in events:
        if not merged or (pt - merged[-1][1]).length > tol:
            merged.append((t, pt))
    # Preserve exact endpoint if merged close to end
    if len(merged) == 1 and (p2 - merged[0][1]).length > tol:
        merged.append((1.0, p2.copy()))
    return merged


def _are_adjacent_on_face(face: bmesh.types.BMFace, va: bmesh.types.BMVert, vb: bmesh.types.BMVert) -> bool:
    verts = list(face.verts)
    n = len(verts)
    try:
        ia = verts.index(va)
        ib = verts.index(vb)
    except ValueError:
        return False
    return (ia + 1) % n == ib or (ib + 1) % n == ia


def _try_direct_face_split(
    bm: bmesh.types.BMesh,
    va: bmesh.types.BMVert,
    vb: bmesh.types.BMVert,
    tol: float = 1e-4,
) -> bool:
    """If ``va`` and ``vb`` are non-adjacent vertices on a shared face, split that face cleanly."""
    common_faces = [
        f for f in list(va.link_faces)
        if f.is_valid and f in vb.link_faces
    ]
    if not common_faces:
        return False

    did_split = False
    mid = 0.5 * (va.co + vb.co)

    for face in common_faces:
        if not face.is_valid or _are_adjacent_on_face(face, va, vb):
            continue
        origin, u, v, n = _face_plane(face)
        poly2d = [_to_2d(fv.co, origin, u, v) for fv in face.verts]
        pa = _to_2d(va.co, origin, u, v)
        pb = _to_2d(vb.co, origin, u, v)
        pm = _to_2d(mid, origin, u, v)

        # Ensure chord lies strictly inside face and does not cross any boundary edge
        if not _point_in_poly_2d(pm, poly2d, tol=tol, strict=True):
            continue
        crosses = False
        k = len(poly2d)
        for i in range(k):
            if _segments_intersect_strict_2d(pa, pb, poly2d[i], poly2d[(i + 1) % k], tol=1e-6):
                crosses = True
                break
        if crosses:
            continue

        orig_n = face.normal.copy()
        orig_mat = face.material_index
        try:
            f_new, _ = bmesh.utils.face_split(face, va, vb)
        except ValueError:
            continue

        for f_res in (face, f_new):
            if f_res and f_res.is_valid:
                f_res.material_index = orig_mat
                f_res.normal_update()
                if orig_n.length > 1e-6 and f_res.normal.dot(orig_n) < 0.0:
                    f_res.normal_flip()
        did_split = True

    return did_split


def _find_host_face_for_segment(
    bm: bmesh.types.BMesh,
    va: bmesh.types.BMVert,
    vb: bmesh.types.BMVert,
    tol_plane: float = 1e-3,
    tol_2d: float = 1e-4,
) -> Optional[bmesh.types.BMFace]:
    """Return a face containing ``va`` and ``vb`` coplanarly with midpoint strictly inside."""
    mid = 0.5 * (va.co + vb.co)
    for face in bm.faces:
        if not face.is_valid:
            continue
        origin, u, v, n = _face_plane(face)
        if abs((va.co - origin).dot(n)) > tol_plane or abs((vb.co - origin).dot(n)) > tol_plane:
            continue
        poly2d = [_to_2d(fv.co, origin, u, v) for fv in face.verts]
        pm = _to_2d(mid, origin, u, v)
        if _point_in_poly_2d(pm, poly2d, tol=tol_2d, strict=True):
            return face
    return None


def _split_face_by_chain(
    bm: bmesh.types.BMesh,
    face: bmesh.types.BMFace,
    chain: list[bmesh.types.BMVert],
) -> bool:
    """Split ``face`` along an interior vertex chain ``[b1, ..., b2]`` connecting two boundary verts."""
    if len(chain) < 2 or chain[0] == chain[-1]:
        return False
    ring = list(face.verts)
    try:
        i1 = ring.index(chain[0])
        i2 = ring.index(chain[-1])
    except ValueError:
        return False

    orig_area = face.calc_area()
    face.normal_update()
    orig_n = face.normal.copy()
    orig_mat = face.material_index
    origin, u, v, _ = _face_plane(face)

    k = len(ring)
    arc1 = []
    idx = i1
    while True:
        arc1.append(ring[idx])
        if idx == i2:
            break
        idx = (idx + 1) % k

    arc2 = []
    idx = i2
    while True:
        arc2.append(ring[idx])
        if idx == i1:
            break
        idx = (idx + 1) % k

    inner = chain[1:-1]
    poly1 = _dedup_vert_ring(arc1 + list(reversed(inner)))
    poly2 = _dedup_vert_ring(arc2 + inner)
    if len(poly1) < 3 or len(poly2) < 3:
        return False
    if len(set(poly1)) != len(poly1) or len(set(poly2)) != len(poly2):
        return False

    a1 = abs(_poly_signed_area_2d([_to_2d(vt.co, origin, u, v) for vt in poly1]))
    a2 = abs(_poly_signed_area_2d([_to_2d(vt.co, origin, u, v) for vt in poly2]))
    if a1 < 1e-6 or a2 < 1e-6:
        return False
    if abs((a1 + a2) - orig_area) > max(1e-4, orig_area * 1e-2):
        return False

    bm.faces.remove(face)
    created = []
    for verts in (poly1, poly2):
        try:
            f = bm.faces.new(verts)
            f.material_index = orig_mat
            f.normal_update()
            if orig_n.length > 1e-6 and f.normal.dot(orig_n) < 0.0:
                f.normal_flip()
            created.append(f)
        except ValueError:
            pass
    return len(created) == 2


def _cut_internal_loop_in_face(
    bm: bmesh.types.BMesh,
    face: bmesh.types.BMFace,
    loop_verts: list[bmesh.types.BMVert],
    create_inner_face: bool = True,
) -> bool:
    """Embed a closed loop inside ``face`` (or its full Virtual Face) using ``tessellate_polygon``
    + minimal diagonal dissolution + hidden ``skp_bridge_edge = 1`` bridges.

    Supports 1 or N arbitrary holes in the same face (H1, H2, H4) with ZERO overlap!
    """
    loop = _dedup_vert_ring(loop_verts)
    if len(loop) < 3 or not face.is_valid:
        return False

    bridge_layer = get_bridge_edge_layer(bm, create=False)
    vfaces = get_virtual_face(face, bridge_layer=bridge_layer)
    if not vfaces:
        return False

    face.normal_update()
    orig_n = face.normal.copy()
    orig_mat = face.material_index
    orig_area = sum(vf.calc_area() for vf in vfaces if vf.is_valid)
    origin, u, v, _ = _face_plane(face)

    loop_2d = [_to_2d(vt.co, origin, u, v) for vt in loop]
    loop_area = _poly_signed_area_2d(loop_2d)
    if abs(loop_area) < 1e-6:
        return False
    if loop_area < 0.0:
        loop.reverse()
        loop_2d.reverse()
        loop_area = -loop_area
    if loop_area >= orig_area - 1e-6:
        return False

    outer_loops, existing_holes = get_virtual_face_loops_bm(vfaces)
    if not outer_loops:
        return False

    # Find which outer loop encloses ``loop``
    l_center = (sum(p[0] for p in loop_2d) / len(loop_2d), sum(p[1] for p in loop_2d) / len(loop_2d))
    target_outer_idx = 0
    for oi, oloop in enumerate(outer_loops):
        o_2d = [_to_2d(vt.co, origin, u, v) for vt in oloop]
        if _point_in_poly_2d(l_center, o_2d, tol=1e-4, strict=False):
            target_outer_idx = oi
            break

    # Collect internal bridge edges of vfaces before removing faces so none leak as 0-face edges
    vset = set(vfaces)
    old_internal_edges = [
        e for vf in vfaces for e in vf.edges
        if e.is_valid and sum(1 for lf in e.link_faces if lf in vset) >= 2
    ]

    for vf in list(vfaces):
        if vf.is_valid:
            bm.faces.remove(vf)
    for e in old_internal_edges:
        if e.is_valid and len(e.link_faces) == 0:
            bm.edges.remove(e)

    # Rebuild each outer loop with its existing holes (+ the new hole for target_outer_idx)
    created_any = False
    for oi, oloop in enumerate(outer_loops):
        o_2d = [_to_2d(vt.co, origin, u, v) for vt in oloop]
        holes_for_o = [
            h for h in existing_holes
            if h and _point_in_poly_2d(
                (sum(_to_2d(vt.co, origin, u, v)[0] for vt in h) / len(h),
                 sum(_to_2d(vt.co, origin, u, v)[1] for vt in h) / len(h)),
                o_2d, tol=1e-4, strict=False,
            )
        ]
        if oi == target_outer_idx:
            holes_for_o.append(loop)
        rebuilt = _rebuild_holed_virtual_face(bm, oloop, holes_for_o, orig_n, orig_mat)
        if rebuilt:
            created_any = True

    if not created_any:
        return False

    if create_inner_face:
        try:
            f_in = bm.faces.new(loop)
            f_in.material_index = orig_mat
            f_in.normal_update()
            if orig_n.length > 1e-6 and f_in.normal.dot(orig_n) < 0.0:
                f_in.normal_flip()
                f_in.normal_update()
        except ValueError:
            pass

    return True


def _try_embed_or_cut_host_face(
    bm: bmesh.types.BMesh,
    host_face: bmesh.types.BMFace,
    va: bmesh.types.BMVert,
    vb: bmesh.types.BMVert,
    tol_plane: float = 1e-3,
    tol_2d: float = 1e-4,
) -> bool:
    """After adding an interior edge ``(va, vb)`` on ``host_face``, check for:
    1. Boundary-to-boundary interior chain (e.g. L-cut / U-cut) -> split face into 2.
    2. Closed internal loop inside ``host_face`` -> carve non-overlapping frame + inner face.
    """
    if not host_face.is_valid:
        return False

    bridge_layer = get_bridge_edge_layer(bm, create=False)
    vfaces = get_virtual_face(host_face, bridge_layer=bridge_layer)
    origin, u, v, n = _face_plane(host_face)

    if len(vfaces) > 1:
        outer_loops, hole_loops = get_virtual_face_loops_bm(vfaces)
        poly2d = [_to_2d(fv.co, origin, u, v) for fv in outer_loops[0]] if outer_loops else [_to_2d(fv.co, origin, u, v) for fv in host_face.verts]
        boundary_verts = {vt for lp in (outer_loops + hole_loops) for vt in lp}
    else:
        poly2d = [_to_2d(fv.co, origin, u, v) for fv in host_face.verts]
        boundary_verts = set(host_face.verts)

    # Gather all loose coplanar edges lying inside/on host_face
    adj: dict[bmesh.types.BMVert, list[bmesh.types.BMVert]] = {}
    for e in bm.edges:
        if not e.is_valid or len(e.link_faces) != 0:
            continue
        v0, v1 = e.verts
        if abs((v0.co - origin).dot(n)) > tol_plane or abs((v1.co - origin).dot(n)) > tol_plane:
            continue
        m2 = _to_2d(0.5 * (v0.co + v1.co), origin, u, v)
        if not _point_in_poly_2d(m2, poly2d, tol=tol_2d, strict=False):
            continue
        adj.setdefault(v0, []).append(v1)
        adj.setdefault(v1, []).append(v0)

    def _bfs_to_boundary(start: bmesh.types.BMVert, forbidden_edge_other: bmesh.types.BMVert, blocked: set) -> Optional[list[bmesh.types.BMVert]]:
        if start in boundary_verts and start not in blocked:
            return [start]
        q: deque[list[bmesh.types.BMVert]] = deque([[start]])
        seen = {start} | blocked
        while q:
            path = q.popleft()
            if len(path) > 32:
                continue
            curr = path[-1]
            for nxt in adj.get(curr, ()):
                if curr == start and nxt == forbidden_edge_other:
                    continue
                if nxt in seen:
                    continue
                new_path = path + [nxt]
                if nxt in boundary_verts:
                    return new_path
                seen.add(nxt)
                q.append(new_path)
        return None

    # 1. Check boundary-to-boundary interior chain through (va, vb)
    if len(vfaces) == 1:
        path_a = _bfs_to_boundary(va, vb, set())
        if path_a is not None:
            path_b = _bfs_to_boundary(vb, va, set(path_a))
            if path_b is not None:
                chain = list(reversed(path_a)) + path_b
                if _split_face_by_chain(bm, host_face, chain):
                    return True

    # 2. Check closed internal loop inside host_face through (va, vb)
    q_loop: deque[list[bmesh.types.BMVert]] = deque([[vb]])
    seen_loop = {vb}
    found_loop: Optional[list[bmesh.types.BMVert]] = None
    while q_loop:
        path = q_loop.popleft()
        if len(path) > 32:
            continue
        curr = path[-1]
        for nxt in adj.get(curr, ()):
            if curr == vb and nxt == va:
                continue
            if nxt == va and len(path) >= 2:
                found_loop = [va] + path
                break
            if nxt not in seen_loop:
                seen_loop.add(nxt)
                q_loop.append(path + [nxt])
        if found_loop is not None:
            break

    if found_loop is not None and len(found_loop) >= 3:
        # Ensure at most 1 vertex touches boundary (if >=2 touch boundary, step 1 already handled it)
        shared_count = sum(1 for vt in found_loop if vt in boundary_verts)
        if shared_count <= 1:
            if _cut_internal_loop_in_face(bm, host_face, found_loop, create_inner_face=True):
                return True

    return False


def _auto_close_coplanar_face(
    bm: bmesh.types.BMesh,
    v_start: bmesh.types.BMVert,
    v_end: bmesh.types.BMVert,
    obj_matrix: Optional[Matrix] = None,
) -> bool:
    """If edge (v_start, v_end) closes 1 or 2 minimal coplanar loops (e.g. L1a/L1b/L1c/L4), create them."""
    edge = bm.edges.get((v_start, v_end))
    if edge is None or len(edge.link_faces) >= 2:
        return False

    queue: deque[list[bmesh.types.BMVert]] = deque([[v_end]])
    visited_states = 0
    max_states = 512
    created_any = False

    while queue and visited_states < max_states:
        if not edge.is_valid or len(edge.link_faces) >= 2:
            break
        path = queue.popleft()
        visited_states += 1
        if len(path) > 32:
            continue
        curr = path[-1]
        path_set = set(path)
        for e in curr.link_edges:
            nxt = e.other_vert(curr)
            if curr == v_end and nxt == v_start:
                continue
            if nxt == v_start and len(path) >= 2:
                found_cycle = [v_start] + path
                if _try_make_coplanar_face_from_cycle(bm, found_cycle, obj_matrix=obj_matrix):
                    created_any = True
                    if len(edge.link_faces) >= 2:
                        return True
                continue
            if nxt not in path_set:
                queue.append(path + [nxt])
    return created_any


def _orient_new_face_sketchup(
    face: bmesh.types.BMFace,
    obj_matrix: Optional[Matrix] = None,
    desired_normal: Optional[Vector] = None,
):
    """Apply live SketchUp 2021 orientation rules (BF1 & BF3) to a newly created face.

    1. BF3 (Neighbor consistency): if sharing any manifold edge with an existing face,
       flip when both loops traverse the shared edge in the same direction (inconsistent).
    2. Explicit ``desired_normal``: align to caller's requested normal if no neighbor constrained it.
    3. BF1 (Ground plane z = 0): standalone faces on z = 0 always orient normal to [0, 0, -1]
       (backface #A2B7C6 facing up) for both CCW and CW input, so Push/Pull +Z starts outward.
    4. Off-ground (z != 0): preserve natural right-hand winding (CCW = +Z, CW = -Z).
    """
    face.normal_update()
    mw = obj_matrix if obj_matrix is not None else Matrix.Identity(4)

    # 1. BF3: Match neighbor face orientation across any shared manifold edge
    for l_new in face.loops:
        e = l_new.edge
        if len(e.link_faces) == 2:
            nbr = e.link_faces[0] if e.link_faces[1] == face else e.link_faces[1]
            if nbr.is_valid:
                l_nbr = next((l for l in nbr.loops if l.edge == e), None)
                if l_nbr is not None:
                    # Consistent manifold winding requires opposite traversal on the shared edge
                    if l_new.vert == l_nbr.vert:
                        face.normal_flip()
                        face.normal_update()
                    return

    # 2. Explicit desired_normal
    if desired_normal is not None:
        local_n = mw.to_3x3().transposed() @ desired_normal
        if local_n.length > 1e-6 and face.normal.dot(local_n.normalized()) < 0.0:
            face.normal_flip()
            face.normal_update()
        return

    # 3. BF1: Ground plane z = 0 -> always [0, 0, -1] (backface up)
    world_pts = [mw @ v.co for v in face.verts]
    if world_pts and all(abs(p.z) <= 1e-4 for p in world_pts):
        world_n = (mw.to_3x3().inverted_safe().transposed() @ face.normal).normalized()
        if world_n.z > 0.0:
            face.normal_flip()
            face.normal_update()


def _try_make_coplanar_face_from_cycle(
    bm: bmesh.types.BMesh,
    found_cycle: list[bmesh.types.BMVert],
    obj_matrix: Optional[Matrix] = None,
) -> bool:
    if len(found_cycle) < 3:
        return False

    p0 = found_cycle[0].co
    normal = Vector((0.0, 0.0, 0.0))
    for i in range(1, len(found_cycle) - 1):
        normal += (found_cycle[i].co - p0).cross(found_cycle[i + 1].co - p0)
    if normal.length < 1e-6:
        return False
    normal.normalize()

    for v in found_cycle:
        if abs((v.co - p0).dot(normal)) > 2e-3:
            return False

    cyc_set = set(found_cycle)
    for f in found_cycle[0].link_faces:
        if set(f.verts) == cyc_set:
            return False

    try:
        face = bm.faces.new(found_cycle)
        _orient_new_face_sketchup(face, obj_matrix=obj_matrix, desired_normal=None)
        return True
    except ValueError:
        return False


# ---------------------------------------------------------------------------
# Public CAD Geometry API
# ---------------------------------------------------------------------------

def add_line_segment(
    context: bpy.types.Context,
    p1_world: Vector,
    p2_world: Vector,
    preferred_obj: Optional[bpy.types.Object] = None,
    hit1=None,
    hit2=None,
) -> tuple[bpy.types.Object, bool]:
    """Add a CAD line segment with real edge splitting, polygon splitting, and auto-face closing.

    Contract: ``(obj, face_closed)`` where ``face_closed`` is True whenever a
    new face was created OR an existing face was split/cut cleanly.
    ``hit1`` / ``hit2`` are optional ``InferenceHit`` hints whose indices are
    revalidated geometrically against live BMesh topology before use.
    """
    # Respect active Edit Mode context first; never draw into closed Groups/Components.
    # In Object Mode, disconnected geometry spawns an independent LOOSE object; touching 2+ LOOSE merges them.
    target_hint = preferred_obj if _is_editable_sketch_target(preferred_obj) else None
    if target_hint is None and not (context.mode == 'EDIT_MESH' and context.edit_object):
        for h in (hit1, hit2):
            h_obj = getattr(h, "obj", None)
            if _is_editable_sketch_target(h_obj):
                target_hint = h_obj
                break

    obj = resolve_sketch_target(
        context,
        [p1_world, p2_world],
        segments_world=[(p1_world, p2_world)],
        preferred_obj=target_hint,
    )
    inv = obj.matrix_world.inverted()
    p1 = inv @ p1_world
    p2 = inv @ p2_world
    if (p2 - p1).length < 1e-5:
        return obj, False

    # Scale tolerance safely into local space (supports non-uniform scale)
    s_min = min(abs(c) for c in obj.matrix_world.to_scale())
    tol = max(1e-5, min(1e-3, 1e-4 / max(s_min, 1e-3)))

    bm, is_edit = _open_bm(obj)

    # Extract optional index hints only when they belong to this exact object
    def _hint_indices(hit) -> tuple[int, int]:
        if hit is not None and getattr(hit, "obj", None) == obj:
            return int(getattr(hit, "vert_index", -1)), int(getattr(hit, "edge_index", -1))
        return -1, -1

    v1_hint, e1_hint = _hint_indices(hit1)
    v2_hint, e2_hint = _hint_indices(hit2)

    # 1. Collect all intersection/split points along (p1 -> p2) BEFORE mutating topology
    split_events = _collect_segment_split_points(bm, p1, p2, tol=tol)
    if len(split_events) < 2:
        _close_bm(obj, bm, is_edit)
        return obj, False

    # 2. Materialize vertices dynamically (revalidating live edges on every split!)
    ordered_verts: list[bmesh.types.BMVert] = []
    last_idx = len(split_events) - 1
    for i, (_, pt) in enumerate(split_events):
        vh = v1_hint if i == 0 else (v2_hint if i == last_idx else -1)
        eh = e1_hint if i == 0 else (e2_hint if i == last_idx else -1)
        v = _resolve_or_split_point(bm, pt, tol=tol, vert_hint_idx=vh, edge_hint_idx=eh)
        if not ordered_verts or ordered_verts[-1] != v:
            ordered_verts.append(v)

    face_closed = False

    # 3. Connect each consecutive sub-segment and split/cut/close faces cleanly
    for i in range(len(ordered_verts) - 1):
        va = ordered_verts[i]
        vb = ordered_verts[i + 1]
        if not va.is_valid or not vb.is_valid or va == vb:
            continue

        existing_edge = bm.edges.get((va, vb))
        if existing_edge is not None:
            # L4: Retracing a border edge (0 or 1 faces) heals a missing coplanar face without duplicating edges!
            if len(existing_edge.link_faces) <= 1:
                if _auto_close_coplanar_face(bm, va, vb, obj_matrix=obj.matrix_world):
                    face_closed = True
            continue

        # 3a. Direct face split (Edge->Edge, Vert->Vert, Vert->Edge, X-crossing)
        if _try_direct_face_split(bm, va, vb, tol=tol):
            face_closed = True
            continue

        # 3b. Check if this sub-segment lies inside a host face (L-cut or internal loop!)
        host_face = _find_host_face_for_segment(bm, va, vb, tol_plane=max(1e-3, tol * 5.0), tol_2d=tol)
        bm.edges.new((va, vb))

        if host_face is not None and host_face.is_valid:
            if _try_embed_or_cut_host_face(bm, host_face, va, vb, tol_plane=max(1e-3, tol * 5.0), tol_2d=tol):
                face_closed = True
                continue
        else:
            # 3c. Standalone edges: auto-close coplanar loops
            if _auto_close_coplanar_face(bm, va, vb, obj_matrix=obj.matrix_world):
                face_closed = True

    _close_bm(obj, bm, is_edit)
    return obj, face_closed


def _subdivide_poly_by_edges_2d(
    poly_2d: list[tuple[float, float]],
    ref_segs_2d: list[tuple[tuple[float, float], tuple[float, float]]],
    tol: float = 1e-5,
) -> list[tuple[float, float]]:
    """Insert any crossing/touching vertices from ``ref_segs_2d`` along ``poly_2d``'s perimeter."""
    n = len(poly_2d)
    ref_pts: list[tuple[float, float]] = []
    for c, d in ref_segs_2d:
        ref_pts.append(c)
        ref_pts.append(d)
    out: list[tuple[float, float]] = []
    for i in range(n):
        a = poly_2d[i]
        b = poly_2d[(i + 1) % n]
        dx, dy = b[0] - a[0], b[1] - a[1]
        l2 = dx * dx + dy * dy
        if l2 < 1e-12:
            continue
        ts = [0.0]
        for p in ref_pts:
            if _point_on_seg_2d(p, a, b, tol=tol):
                t = ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / l2
                if 1e-5 < t < 1.0 - 1e-5:
                    ts.append(t)
        for c, d in ref_segs_2d:
            res = _intersect_segments_2d_param(a, b, c, d, tol=1e-6)
            if res is not None and 1e-5 < res[0] < 1.0 - 1e-5:
                ts.append(res[0])
        ts.sort()
        for t in ts:
            pt = (a[0] + t * dx, a[1] + t * dy)
            if not out or math.hypot(pt[0] - out[-1][0], pt[1] - out[-1][1]) > tol:
                out.append(pt)
    if len(out) >= 2 and math.hypot(out[0][0] - out[-1][0], out[0][1] - out[-1][1]) <= tol:
        out.pop()
    return out


def add_polygon_face(
    context: bpy.types.Context,
    points_world: list[Vector],
    desired_normal: Optional[Vector] = None,
    preferred_obj: Optional[bpy.types.Object] = None,
) -> bpy.types.Object:
    """Create a closed planar polygon (Rectangle, Circle, etc.) in the SketchUp mesh.

    When drawn coplanarly on top of any existing face(s) — whether strictly interior,
    touching 1/2/3/4 edges, or spanning across adjacent coplanar faces — cleanly
    subtracts the polygon's footprint from the host face(s) and splits incident edges
    so the mesh remains 100% manifold, watertight, and free of overlapping faces.
    """
    segs_w = [(points_world[i], points_world[(i + 1) % len(points_world)]) for i in range(len(points_world))] if len(points_world) >= 2 else []
    obj = resolve_sketch_target(context, points_world, segments_world=segs_w, preferred_obj=preferred_obj)
    mw = obj.matrix_world
    inv = mw.inverted()
    s_min = min(abs(c) for c in mw.to_scale())
    tol_local = max(1e-5, min(1e-3, 1e-4 / max(s_min, 1e-3)))

    bm, is_edit = _open_bm(obj)
    raw_local = [inv @ p for p in points_world]
    local_pts: list[Vector] = []
    for lp in raw_local:
        if not local_pts or (lp - local_pts[-1]).length > tol_local:
            local_pts.append(lp)
    if len(local_pts) >= 2 and (local_pts[0] - local_pts[-1]).length <= tol_local:
        local_pts.pop()

    if len(local_pts) < 3:
        _close_bm(obj, bm, is_edit)
        return obj

    # Compute polygon's plane normal in local space
    p0 = local_pts[0]
    poly_n = Vector((0.0, 0.0, 0.0))
    for i in range(1, len(local_pts) - 1):
        poly_n += (local_pts[i] - p0).cross(local_pts[i + 1] - p0)
    if poly_n.length < 1e-7:
        _close_bm(obj, bm, is_edit)
        return obj
    poly_n.normalize()
    u_p, v_p, _ = make_plane_basis(poly_n)
    poly_2d = [_to_2d(lp, p0, u_p, v_p) for lp in local_pts]

    # Find ALL coplanar existing faces that overlap this polygon
    overlap_faces: list[bmesh.types.BMFace] = []
    for f in bm.faces:
        if not f.is_valid:
            continue
        f.normal_update()
        if abs(f.normal.dot(poly_n)) < 0.99:
            continue
        fo = f.verts[0].co
        if any(abs((lp - fo).dot(f.normal)) > 1e-3 for lp in local_pts):
            continue
        f_2d = [_to_2d(fv.co, p0, u_p, v_p) for fv in f.verts]
        if _polygons_overlap_2d(poly_2d, f_2d, tol=tol_local):
            overlap_faces.append(f)

    if overlap_faces:
        # Group overlapping faces into full SketchUp Virtual Faces (ignoring internal hidden bridges)
        bridge_layer = get_bridge_edge_layer(bm, create=False)
        vface_groups: list[list[bmesh.types.BMFace]] = []
        seen_vf: set[bmesh.types.BMFace] = set()
        for f in overlap_faces:
            if not f.is_valid or f in seen_vf:
                continue
            vf = get_virtual_face(f, bridge_layer=bridge_layer)
            seen_vf.update(vf)
            vface_groups.append(vf)

        # Preserve host orientation & material so closed solids keep outward normals!
        host_n = overlap_faces[0].normal.copy()
        host_mat = overlap_faces[0].material_index
        affected_verts: set[bmesh.types.BMVert] = set()
        ref_segs_2d: list[tuple[tuple[float, float], tuple[float, float]]] = []
        for vf in vface_groups:
            for f in vf:
                affected_verts.update(f.verts)
            o_loops, h_loops = get_virtual_face_loops_bm(vf)
            for loop_v in (o_loops + h_loops):
                nf = len(loop_v)
                for i in range(nf):
                    ref_segs_2d.append((
                        _to_2d(loop_v[i].co, p0, u_p, v_p),
                        _to_2d(loop_v[(i + 1) % nf].co, p0, u_p, v_p),
                    ))

        # Subdivide new polygon perimeter at any crossing points with TRUE host edges (zero T-junctions, ignoring bridges)
        sub_2d = _subdivide_poly_by_edges_2d(poly_2d, ref_segs_2d, tol=max(1e-5, tol_local * 0.5))
        sub_local = [p0 + u_p * p2[0] + v_p * p2[1] for p2 in sub_2d] if len(sub_2d) >= 3 else local_pts

        # Subtract new polygon footprint from every overlapping Virtual Face
        for vf in vface_groups:
            seed_f = next((f for f in vf if f.is_valid), None)
            if seed_f is not None:
                _apply_planar_face_subtraction(bm, seed_f, [sub_local], affected_verts, tol=tol_local)

        # Create the new polygon face cleanly inside the carved footprint
        new_verts = [
            _resolve_vert_in_pool(bm, lp, affected_verts, tol=tol_local, allow_edge_split=True)
            for lp in sub_local
        ]
        clean_verts = _dedup_vert_ring(new_verts)
        if len(clean_verts) >= 3 and len(set(clean_verts)) == len(clean_verts):
            try:
                f_new = bm.faces.new(clean_verts)
                f_new.material_index = host_mat
                f_new.normal_update()
                if host_n.length > 1e-6 and f_new.normal.dot(host_n) < 0.0:
                    f_new.normal_flip()
            except ValueError:
                pass

        # Local cleanup of any loose edges / orphan verts strictly in affected_verts
        valid_av = [v for v in affected_verts if v.is_valid]
        if len(valid_av) >= 2:
            bmesh.ops.remove_doubles(bm, verts=valid_av, dist=max(1e-5, tol_local * 0.25))
        affected_verts = {v for v in affected_verts if v.is_valid}
        reg_edges = {e for v in affected_verts for e in v.link_edges if e.is_valid}
        for e in list(reg_edges):
            if e.is_valid and len(e.link_faces) == 0 and e.verts[0] in affected_verts and e.verts[1] in affected_verts:
                bm.edges.remove(e)
        for v in list(affected_verts):
            if v.is_valid and len(v.link_edges) == 0:
                bm.verts.remove(v)

        _close_bm(obj, bm, is_edit)
        return obj

    # Standalone polygon (not overlapping any existing coplanar face)
    verts = [_resolve_or_split_point(bm, lp, tol=tol_local) for lp in local_pts]
    clean_verts = _dedup_vert_ring(verts)

    if len(clean_verts) >= 3:
        try:
            face = bm.faces.new(clean_verts)
            _orient_new_face_sketchup(face, obj_matrix=mw, desired_normal=desired_normal)
        except ValueError:
            for i in range(len(clean_verts)):
                a = clean_verts[i]
                b = clean_verts[(i + 1) % len(clean_verts)]
                if a != b and bm.edges.get((a, b)) is None:
                    bm.edges.new((a, b))

    _close_bm(obj, bm, is_edit)
    return obj


def add_polyline_edges(
    context: bpy.types.Context,
    points_world: list[Vector],
    preferred_obj: Optional[bpy.types.Object] = None,
) -> bpy.types.Object:
    """Create a sequence of connected edges (e.g., 2-Point Arc) with face splitting & auto-close."""
    segs_w = [(points_world[i], points_world[i + 1]) for i in range(len(points_world) - 1)]
    obj = resolve_sketch_target(context, points_world, segments_world=segs_w, preferred_obj=preferred_obj)
    for i in range(len(points_world) - 1):
        obj, _ = add_line_segment(context, points_world[i], points_world[i + 1], obj)
    return obj


def divide_edge(obj: bpy.types.Object, edge_index: int, segments: int = 2) -> bool:
    """SketchUp Divide command: split an edge into ``segments`` equal collinear segments."""
    if obj is None or obj.type != 'MESH' or segments < 2:
        return False
    bm, is_edit = _open_bm(obj)
    if edge_index < 0 or edge_index >= len(bm.edges):
        if not is_edit:
            bm.free()
        return False
    edge = bm.edges[edge_index]
    bmesh.ops.subdivide_edges(bm, edges=[edge], cuts=segments - 1, use_grid_fill=False)
    _close_bm(obj, bm, is_edit)
    return True


# ---------------------------------------------------------------------------
# Push/Pull v3 — Authentic SketchUp 2021 Engine (4 Laws + 2D Planar Subtraction)
# ---------------------------------------------------------------------------

def _intersect_segments_2d_param(
    a: tuple[float, float],
    b: tuple[float, float],
    c: tuple[float, float],
    d: tuple[float, float],
    tol: float = 1e-6,
) -> Optional[tuple[float, float]]:
    """Return ``(t, u)`` in ``[0, 1]`` if 2D segments ``(a, b)`` and ``(c, d)`` intersect properly."""
    dx1, dy1 = b[0] - a[0], b[1] - a[1]
    dx2, dy2 = d[0] - c[0], d[1] - c[1]
    det = dx1 * dy2 - dy1 * dx2
    if abs(det) < 1e-12:
        return None
    rx, ry = c[0] - a[0], c[1] - a[1]
    t = (rx * dy2 - ry * dx2) / det
    u = (rx * dy1 - ry * dx1) / det
    if -tol <= t <= 1.0 + tol and -tol <= u <= 1.0 + tol:
        return max(0.0, min(1.0, t)), max(0.0, min(1.0, u))
    return None


def _subtract_polygon_2d(
    outer_in: list[tuple[float, float]],
    cut_in: list[tuple[float, float]],
    tol: float = 1e-5,
) -> tuple[list[list[tuple[float, float]]], list[list[tuple[float, float]]]]:
    """Compute exact 2D planar difference ``outer \\ cut``.

    Returns ``(outer_loops_ccw, hole_loops_ccw)``.
    - Empty ``outer_loops_ccw`` means ``outer`` was completely wiped out.
    - Multiple ``outer_loops_ccw`` handles splitting (e.g. door splitting floor strip).
    - Non-empty ``hole_loops_ccw`` handles interior cutouts (e.g. window inside wall).
    """
    outer = list(outer_in)
    cut = list(cut_in)
    if len(outer) < 3 or len(cut) < 3:
        return ([outer] if len(outer) >= 3 else []), []

    if _poly_signed_area_2d(outer) < 0.0:
        outer.reverse()
    if _poly_signed_area_2d(cut) < 0.0:
        cut.reverse()

    no = len(outer)
    nc = len(cut)
    outer_segs = [(outer[i], outer[(i + 1) % no]) for i in range(no)]
    # Reverse cut polygon (CW) so remaining material (outer \ cut) lies strictly on the LEFT
    cut_segs = [(cut[(i + 1) % nc], cut[i]) for i in range(nc)]

    def _split_segs(segs, other_pts, other_segs):
        atomic = []
        for a, b in segs:
            dx, dy = b[0] - a[0], b[1] - a[1]
            l2 = dx * dx + dy * dy
            if l2 < 1e-12:
                continue
            ts = [0.0, 1.0]
            for p in other_pts:
                if _point_on_seg_2d(p, a, b, tol=tol):
                    t = ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / l2
                    ts.append(max(0.0, min(1.0, t)))
            for c, d in other_segs:
                res = _intersect_segments_2d_param(a, b, c, d, tol=1e-6)
                if res is not None:
                    ts.append(res[0])
            ts.sort()
            pts = []
            for t in ts:
                pt = (a[0] + t * dx, a[1] + t * dy)
                if not pts or math.hypot(pt[0] - pts[-1][0], pt[1] - pts[-1][1]) > tol:
                    pts.append(pt)
            for k in range(len(pts) - 1):
                atomic.append((pts[k], pts[k + 1]))
        return atomic

    a_outer = _split_segs(outer_segs, cut, cut_segs)
    a_cut = _split_segs(cut_segs, outer, outer_segs)

    all_lens = [
        math.hypot(q[0] - p[0], q[1] - p[1])
        for p, q in (a_outer + a_cut)
        if math.hypot(q[0] - p[0], q[1] - p[1]) > tol
    ]
    if not all_lens:
        return [], []
    eps = max(1e-5, min(1e-3, 0.2 * min(all_lens)))

    # Deduplicated 2D vertex pool
    v_pool: list[tuple[float, float]] = []

    def _vid(pt: tuple[float, float]) -> int:
        for i, vp in enumerate(v_pool):
            if math.hypot(vp[0] - pt[0], vp[1] - pt[1]) <= tol:
                return i
        v_pool.append(pt)
        return len(v_pool) - 1

    edge_set: set[tuple[int, int]] = set()

    def _add_edge(p, q):
        u_id, v_id = _vid(p), _vid(q)
        if u_id == v_id:
            return
        if (v_id, u_id) in edge_set:
            edge_set.remove((v_id, u_id))
            return
        edge_set.add((u_id, v_id))

    for p, q in a_outer:
        dx, dy = q[0] - p[0], q[1] - p[1]
        seg_l = math.hypot(dx, dy)
        if seg_l <= tol:
            continue
        nl = (-dy / seg_l, dx / seg_l)
        m_left = (0.5 * (p[0] + q[0]) + nl[0] * eps, 0.5 * (p[1] + q[1]) + nl[1] * eps)
        if _point_in_poly_2d(m_left, outer, tol=1e-6, strict=False) and not _point_in_poly_2d(
            m_left, cut, tol=1e-6, strict=False
        ):
            _add_edge(p, q)

    for p, q in a_cut:
        dx, dy = q[0] - p[0], q[1] - p[1]
        seg_l = math.hypot(dx, dy)
        if seg_l <= tol:
            continue
        nl = (-dy / seg_l, dx / seg_l)
        m_left = (0.5 * (p[0] + q[0]) + nl[0] * eps, 0.5 * (p[1] + q[1]) + nl[1] * eps)
        if _point_in_poly_2d(m_left, outer, tol=1e-6, strict=True) and not _point_in_poly_2d(
            m_left, cut, tol=1e-6, strict=False
        ):
            _add_edge(p, q)

    if not edge_set:
        return [], []

    # Trace directed edges into minimal non-crossing simple loops
    adj: dict[int, list[int]] = {}
    for u_id, v_id in edge_set:
        adj.setdefault(u_id, []).append(v_id)

    unused = set(edge_set)
    outer_loops: list[list[tuple[float, float]]] = []
    hole_loops: list[list[tuple[float, float]]] = []

    def _pick_next(prev_id: int, curr_id: int) -> Optional[int]:
        cands = [nxt for nxt in adj.get(curr_id, ()) if (curr_id, nxt) in unused]
        if not cands:
            return None
        if len(cands) == 1:
            return cands[0]
        pc = v_pool[curr_id]
        pp = v_pool[prev_id]
        in_ang = math.atan2(pp[1] - pc[1], pp[0] - pc[0])
        best_nxt = cands[0]
        best_turn = float("inf")
        for nxt in cands:
            pn = v_pool[nxt]
            out_ang = math.atan2(pn[1] - pc[1], pn[0] - pc[0])
            turn = (out_ang - in_ang) % (2.0 * math.pi)
            if turn < 1e-9:
                turn = 2.0 * math.pi
            if turn < best_turn:
                best_turn = turn
                best_nxt = nxt
        return best_nxt

    while unused:
        start_u, start_v = next(iter(unused))
        unused.remove((start_u, start_v))
        ring_ids = [start_u, start_v]
        guard = 0
        while ring_ids[-1] != start_u and guard < 256:
            guard += 1
            nxt = _pick_next(ring_ids[-2], ring_ids[-1])
            if nxt is None:
                break
            unused.remove((ring_ids[-1], nxt))
            ring_ids.append(nxt)
        if ring_ids[-1] == start_u and len(ring_ids) >= 4:
            loop_pts = [v_pool[i] for i in ring_ids[:-1]]
            area = _poly_signed_area_2d(loop_pts)
            if area > 1e-6:
                outer_loops.append(loop_pts)
            elif area < -1e-6:
                hole_loops.append(list(reversed(loop_pts)))

    return outer_loops, hole_loops


def _resolve_vert_in_pool(
    bm: bmesh.types.BMesh,
    pt: Vector,
    pool: set[bmesh.types.BMVert],
    tol: float = 1e-4,
    allow_edge_split: bool = True,
) -> bmesh.types.BMVert:
    """Resolve ``pt`` strictly within ``pool`` (or edges incident to ``pool``) — never touches unrelated islands."""
    best_v = None
    best_d = tol
    for v in pool:
        if not v.is_valid:
            continue
        d = (v.co - pt).length
        if d <= best_d:
            best_d = d
            best_v = v
    if best_v is not None:
        return best_v

    if allow_edge_split:
        bridge_layer = get_bridge_edge_layer(bm, create=False)
        cand_edges: set[bmesh.types.BMEdge] = set()
        for v in pool:
            if v.is_valid:
                cand_edges.update(v.link_edges)
        best_e = None
        best_ed = tol
        best_fac = 0.0
        for e in cand_edges:
            if not e.is_valid or is_bridge_edge_bm(e, bridge_layer):
                continue
            v0, v1 = e.verts
            dist, fac, q = _closest_point_on_segment_3d(pt, v0.co, v1.co)
            if dist <= best_ed and (q - v0.co).length > tol and (q - v1.co).length > tol:
                best_ed = dist
                best_e = e
                best_fac = fac
        if best_e is not None:
            _, v_new = bmesh.utils.edge_split(best_e, best_e.verts[0], best_fac)
            pool.add(v_new)
            return v_new

    v_new = bm.verts.new(pt)
    pool.add(v_new)
    return v_new


def _poly_strictly_inside_outer_and_disjoint_holes(
    cut_2d: list[tuple[float, float]],
    outer_2d: list[tuple[float, float]],
    holes_2d: list[list[tuple[float, float]]],
    tol: float = 1e-4,
) -> bool:
    """Return True if ``cut_2d`` lies strictly inside ``outer_2d`` and strictly outside all ``holes_2d``."""
    nc = len(cut_2d)
    no = len(outer_2d)
    if nc < 3 or no < 3:
        return False
    # All vertices and midpoints of cut_2d must lie strictly inside outer_2d
    for i in range(nc):
        p = cut_2d[i]
        q = cut_2d[(i + 1) % nc]
        if not _point_in_poly_2d(p, outer_2d, tol=tol, strict=True):
            return False
        m = (0.5 * (p[0] + q[0]), 0.5 * (p[1] + q[1]))
        if not _point_in_poly_2d(m, outer_2d, tol=tol, strict=True):
            return False
        for j in range(no):
            if _segments_intersect_strict_2d(p, q, outer_2d[j], outer_2d[(j + 1) % no], tol=1e-6):
                return False
    # Must not overlap or touch any existing hole
    for h in holes_2d:
        nh = len(h)
        if nh < 3:
            continue
        if _polygons_overlap_2d(cut_2d, h, tol=tol):
            return False
        for i in range(nc):
            for j in range(nh):
                if _point_on_seg_2d(cut_2d[i], h[j], h[(j + 1) % nh], tol=tol):
                    return False
                if _point_on_seg_2d(h[j], cut_2d[i], cut_2d[(i + 1) % nc], tol=tol):
                    return False
    return True


def _simplify_collinear_2d(poly: list[tuple[float, float]], tol: float = 1e-5) -> list[tuple[float, float]]:
    """Remove duplicate and collinear intermediate vertices from a 2D polygon ring."""
    pts: list[tuple[float, float]] = []
    for p in poly:
        if not pts or math.hypot(p[0] - pts[-1][0], p[1] - pts[-1][1]) > tol:
            pts.append(p)
    if len(pts) >= 2 and math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) <= tol:
        pts.pop()
    changed = True
    while changed and len(pts) >= 3:
        changed = False
        n = len(pts)
        for i in range(n):
            a = pts[(i - 1) % n]
            b = pts[i]
            c = pts[(i + 1) % n]
            ux, uy = b[0] - a[0], b[1] - a[1]
            vx, vy = c[0] - b[0], c[1] - b[1]
            lu, lv = math.hypot(ux, uy), math.hypot(vx, vy)
            if lu <= tol or lv <= tol:
                pts.pop(i)
                changed = True
                break
            cross = abs(ux * vy - uy * vx) / (lu * lv)
            dot = (ux * vx + uy * vy) / (lu * lv)
            if cross < 1e-5 and dot > 0.0:
                pts.pop(i)
                changed = True
                break
    return pts


def _polys_touch_or_overlap_2d(
    a: list[tuple[float, float]],
    b: list[tuple[float, float]],
    tol: float = 1e-4,
) -> bool:
    """Return True if two 2D polygons overlap OR share any vertex/edge segment."""
    if _polygons_overlap_2d(a, b, tol=tol):
        return True
    na, nb = len(a), len(b)
    for i in range(na):
        for j in range(nb):
            if _point_on_seg_2d(a[i], b[j], b[(j + 1) % nb], tol=tol):
                return True
            if _point_on_seg_2d(b[j], a[i], a[(i + 1) % na], tol=tol):
                return True
    return False


def _union_polygons_2d(
    poly_a: list[tuple[float, float]],
    poly_b: list[tuple[float, float]],
    tol: float = 1e-4,
) -> Optional[list[tuple[float, float]]]:
    """Exact 2D planar union (``poly_a ∪ poly_b``) for touching or overlapping simple polygons.

    Returns the merged CCW outer boundary ring with shared internal seams cancelled out
    and collinear vertices simplified.
    """
    a = list(poly_a)
    b = list(poly_b)
    if len(a) < 3 or len(b) < 3:
        return None
    if _poly_signed_area_2d(a) < 0.0:
        a.reverse()
    if _poly_signed_area_2d(b) < 0.0:
        b.reverse()

    na, nb = len(a), len(b)
    a_segs = [(a[i], a[(i + 1) % na]) for i in range(na)]
    b_segs = [(b[i], b[(i + 1) % nb]) for i in range(nb)]

    def _split_segs(segs, other_pts, other_segs):
        atomic = []
        for p0, p1 in segs:
            dx, dy = p1[0] - p0[0], p1[1] - p0[1]
            l2 = dx * dx + dy * dy
            if l2 < 1e-12:
                continue
            ts = [0.0, 1.0]
            for pt in other_pts:
                if _point_on_seg_2d(pt, p0, p1, tol=tol):
                    t = ((pt[0] - p0[0]) * dx + (pt[1] - p0[1]) * dy) / l2
                    ts.append(max(0.0, min(1.0, t)))
            for c, d in other_segs:
                res = _intersect_segments_2d_param(p0, p1, c, d, tol=1e-6)
                if res is not None:
                    ts.append(res[0])
            ts.sort()
            pts = []
            for t in ts:
                pt = (p0[0] + t * dx, p0[1] + t * dy)
                if not pts or math.hypot(pt[0] - pts[-1][0], pt[1] - pts[-1][1]) > tol:
                    pts.append(pt)
            for k in range(len(pts) - 1):
                atomic.append((pts[k], pts[k + 1]))
        return atomic

    a_atom = _split_segs(a_segs, b, b_segs)
    b_atom = _split_segs(b_segs, a, a_segs)
    all_lens = [
        math.hypot(q[0] - p[0], q[1] - p[1])
        for p, q in (a_atom + b_atom)
        if math.hypot(q[0] - p[0], q[1] - p[1]) > tol
    ]
    if not all_lens:
        return None
    eps = max(1e-5, min(1e-3, 0.2 * min(all_lens)))

    v_pool: list[tuple[float, float]] = []

    def _vid(pt: tuple[float, float]) -> int:
        for i, vp in enumerate(v_pool):
            if math.hypot(vp[0] - pt[0], vp[1] - pt[1]) <= tol:
                return i
        v_pool.append(pt)
        return len(v_pool) - 1

    edge_set: set[tuple[int, int]] = set()

    def _add_edge(p, q):
        u_id, v_id = _vid(p), _vid(q)
        if u_id == v_id:
            return
        if (v_id, u_id) in edge_set:
            edge_set.remove((v_id, u_id))
            return
        edge_set.add((u_id, v_id))

    # For CCW union A ∪ B: keep directed sub-segment (p -> q) iff its RIGHT side is outside BOTH A and B!
    for p, q in a_atom + b_atom:
        dx, dy = q[0] - p[0], q[1] - p[1]
        seg_l = math.hypot(dx, dy)
        if seg_l <= tol:
            continue
        nr = (dy / seg_l, -dx / seg_l)
        m_right = (0.5 * (p[0] + q[0]) + nr[0] * eps, 0.5 * (p[1] + q[1]) + nr[1] * eps)
        if (
            not _point_in_poly_2d(m_right, a, tol=1e-6, strict=False)
            and not _point_in_poly_2d(m_right, b, tol=1e-6, strict=False)
        ):
            _add_edge(p, q)

    if not edge_set:
        return None

    adj: dict[int, list[int]] = {}
    for u_id, v_id in edge_set:
        adj.setdefault(u_id, []).append(v_id)

    unused = set(edge_set)
    outers: list[list[tuple[float, float]]] = []

    def _pick_next(prev_id: int, curr_id: int) -> Optional[int]:
        cands = [nxt for nxt in adj.get(curr_id, ()) if (curr_id, nxt) in unused]
        if not cands:
            return None
        if len(cands) == 1:
            return cands[0]
        pc, pp = v_pool[curr_id], v_pool[prev_id]
        in_ang = math.atan2(pp[1] - pc[1], pp[0] - pc[0])
        best_nxt, best_turn = cands[0], float("inf")
        for nxt in cands:
            pn = v_pool[nxt]
            out_ang = math.atan2(pn[1] - pc[1], pn[0] - pc[0])
            turn = (out_ang - in_ang) % (2.0 * math.pi)
            if turn < 1e-9:
                turn = 2.0 * math.pi
            if turn < best_turn:
                best_turn = turn
                best_nxt = nxt
        return best_nxt

    while unused:
        start_u, start_v = next(iter(unused))
        unused.remove((start_u, start_v))
        ring_ids = [start_u, start_v]
        guard = 0
        while ring_ids[-1] != start_u and guard < 256:
            guard += 1
            nxt = _pick_next(ring_ids[-2], ring_ids[-1])
            if nxt is None:
                break
            unused.remove((ring_ids[-1], nxt))
            ring_ids.append(nxt)
        if ring_ids[-1] == start_u and len(ring_ids) >= 4:
            pts = _simplify_collinear_2d([v_pool[i] for i in ring_ids[:-1]], tol=tol)
            if len(pts) >= 3 and _poly_signed_area_2d(pts) > 1e-6:
                outers.append(pts)

    if not outers:
        return None
    outers.sort(key=_poly_signed_area_2d, reverse=True)
    return outers[0]


def _apply_planar_face_subtraction(
    bm: bmesh.types.BMesh,
    host_face: bmesh.types.BMFace,
    cut_polys_local: list[list[Vector]],
    affected_verts: set[bmesh.types.BMVert],
    tol: float = 1e-4,
) -> list[bmesh.types.BMFace]:
    """Subtract one or more coplanar local polygons from ``host_face`` (expanding its full Virtual Face)
    and rebuild clean manifold faces with hidden ``skp_bridge_edge = 1`` bridges for 1 or N holes."""
    if not host_face.is_valid or not cut_polys_local:
        return []

    bridge_layer = get_bridge_edge_layer(bm, create=False)
    vfaces = get_virtual_face(host_face, bridge_layer=bridge_layer)
    if not vfaces:
        return []

    host_face.normal_update()
    orig_n = host_face.normal.copy()
    orig_mat = host_face.material_index
    origin, u, v, _ = _face_plane(host_face)

    for vf in vfaces:
        for fv in vf.verts:
            affected_verts.add(fv)

    # Extract true outer loops and existing hole loops of this Virtual Face
    if len(vfaces) > 1:
        outer_bm, holes_bm = get_virtual_face_loops_bm(vfaces)
        outer_list = [[_to_2d(fv.co, origin, u, v) for fv in lp] for lp in outer_bm]
        hole_list = [[_to_2d(fv.co, origin, u, v) for fv in lp] for lp in holes_bm]
    else:
        outer_list = [[_to_2d(fv.co, origin, u, v) for fv in host_face.verts]]
        hole_list = []

    for cut_3d in cut_polys_local:
        cut_2d = [_to_2d(pt, origin, u, v) for pt in cut_3d]
        if abs(_poly_signed_area_2d(cut_2d)) < 1e-7:
            continue
        if _poly_signed_area_2d(cut_2d) < 0.0:
            cut_2d.reverse()

        # First merge cut_2d with any existing hole(s) it touches or overlaps (e.g. pulling a wall
        # standing on a holed base sheet forward -> expands the single hole or merges cleanly to border!)
        merged_tol = max(1e-5, tol * 0.5)
        merged_any = True
        while merged_any:
            merged_any = False
            for idx_h, h in enumerate(list(hole_list)):
                if _polys_touch_or_overlap_2d(cut_2d, h, tol=merged_tol):
                    u_poly = _union_polygons_2d(cut_2d, h, tol=merged_tol)
                    if u_poly is not None:
                        cut_2d = u_poly
                        hole_list.pop(idx_h)
                        merged_any = True
                        break

        # Fast & exact multi-hole path: cut_2d is strictly inside an outer loop and disjoint from remaining holes!
        added_as_pure_hole = False
        for poly in outer_list:
            if _poly_strictly_inside_outer_and_disjoint_holes(cut_2d, poly, hole_list, tol=merged_tol):
                hole_list.append(cut_2d)
                added_as_pure_hole = True
                break
        if added_as_pure_hole:
            continue

        # General 2D planar subtraction (cut crosses outer boundary, e.g. U-shaped base cutout!)
        prev_holes = list(hole_list)
        next_outers: list[list[tuple[float, float]]] = []
        next_holes: list[list[tuple[float, float]]] = []
        for poly in outer_list:
            out_loops, new_holes = _subtract_polygon_2d(poly, cut_2d, tol=merged_tol)
            next_outers.extend(out_loops)
            next_holes.extend(new_holes)
        outer_list = next_outers
        hole_list = next_holes
        # Re-apply any pre-existing holes against the updated outer loops
        for ph in prev_holes:
            kept_as_hole = False
            for poly in outer_list:
                if _poly_strictly_inside_outer_and_disjoint_holes(ph, poly, hole_list, tol=merged_tol):
                    hole_list.append(ph)
                    kept_as_hole = True
                    break
            if not kept_as_hole:
                re_outers: list[list[tuple[float, float]]] = []
                for poly in outer_list:
                    o_l, h_l = _subtract_polygon_2d(poly, ph, tol=merged_tol)
                    re_outers.extend(o_l)
                    hole_list.extend(h_l)
                outer_list = re_outers

    # Remove all faces of the old Virtual Face and any now-orphaned internal bridge edges
    vset = set(vfaces)
    old_internal_edges = [
        e for vf in vfaces for e in vf.edges
        if e.is_valid and sum(1 for lf in e.link_faces if lf in vset) >= 2
    ]
    for vf in list(vfaces):
        if vf.is_valid:
            bm.faces.remove(vf)
    for e in old_internal_edges:
        if e.is_valid and len(e.link_faces) == 0:
            bm.edges.remove(e)

    created: list[bmesh.types.BMFace] = []

    def _to_3d(p2: tuple[float, float]) -> Vector:
        return origin + u * p2[0] + v * p2[1]

    # Rebuild each outer loop together with ALL holes enclosed by it via _rebuild_holed_virtual_face!
    for loop_2d in outer_list:
        verts = [_resolve_vert_in_pool(bm, _to_3d(p2), affected_verts, tol=tol) for p2 in loop_2d]
        clean_outer = _dedup_vert_ring(verts)
        if len(clean_outer) < 3 or len(set(clean_outer)) != len(clean_outer):
            continue

        holes_for_outer: list[list[bmesh.types.BMVert]] = []
        for h_2d in hole_list:
            if len(h_2d) < 3:
                continue
            # Use first vertex or interior check (works even for concave holes!)
            if all(_point_in_poly_2d(hp, loop_2d, tol=tol, strict=False) for hp in h_2d):
                h_verts = [_resolve_vert_in_pool(bm, _to_3d(p2), affected_verts, tol=tol) for p2 in h_2d]
                h_clean = _dedup_vert_ring(h_verts)
                if len(h_clean) >= 3 and len(set(h_clean)) == len(h_clean):
                    holes_for_outer.append(h_clean)

        rebuilt = _rebuild_holed_virtual_face(bm, clean_outer, holes_for_outer, orig_n, orig_mat)
        for nf in rebuilt:
            if nf.is_valid:
                created.append(nf)
                for nv in nf.verts:
                    affected_verts.add(nv)

    return created


def _polygons_overlap_2d(
    poly_a: list[tuple[float, float]],
    poly_b: list[tuple[float, float]],
    tol: float = 1e-4,
) -> bool:
    """Return True if two 2D polygons (convex OR concave!) have non-trivial interior overlap."""
    if len(poly_a) < 3 or len(poly_b) < 3:
        return False
    ca = (sum(p[0] for p in poly_a) / len(poly_a), sum(p[1] for p in poly_a) / len(poly_a))
    cb = (sum(p[0] for p in poly_b) / len(poly_b), sum(p[1] for p in poly_b) / len(poly_b))
    # Only test centroid against the other polygon when that centroid actually lies inside its own polygon
    # (prevents false positives on concave U-shaped holed-frame N-gons like SketchUp H3!)
    if _point_in_poly_2d(ca, poly_a, tol=tol, strict=True) and _point_in_poly_2d(ca, poly_b, tol=tol, strict=False):
        return True
    if _point_in_poly_2d(cb, poly_b, tol=tol, strict=True) and _point_in_poly_2d(cb, poly_a, tol=tol, strict=False):
        return True
    if any(_point_in_poly_2d(p, poly_b, tol=tol, strict=True) for p in poly_a):
        return True
    if any(_point_in_poly_2d(p, poly_a, tol=tol, strict=True) for p in poly_b):
        return True
    # Check edge midpoints (both directions!) and strict crossings
    na, nb = len(poly_a), len(poly_b)
    for i in range(na):
        ma = (0.5 * (poly_a[i][0] + poly_a[(i + 1) % na][0]), 0.5 * (poly_a[i][1] + poly_a[(i + 1) % na][1]))
        if _point_in_poly_2d(ma, poly_b, tol=tol, strict=True):
            return True
        for j in range(nb):
            if _segments_intersect_strict_2d(poly_a[i], poly_a[(i + 1) % na], poly_b[j], poly_b[(j + 1) % nb]):
                return True
    for j in range(nb):
        mb = (0.5 * (poly_b[j][0] + poly_b[(j + 1) % nb][0]), 0.5 * (poly_b[j][1] + poly_b[(j + 1) % nb][1]))
        if _point_in_poly_2d(mb, poly_a, tol=tol, strict=True):
            return True
    return False


def compute_pushpull_limit(obj: bpy.types.Object, face_index: int) -> Optional[float]:
    """Compute SketchUp Push/Pull inward Offset Limit (nearest overlapping opposite-facing wall).

    Returns a negative world distance (e.g. ``-0.2`` for a 20 cm wall) or ``None`` if unbounded.
    """
    if obj is None or obj.type != 'MESH':
        return None
    mat3 = obj.matrix_world.to_3x3()
    if abs(mat3.determinant()) < 1e-10:
        return None
    inv_mat3 = mat3.inverted()

    bm, is_edit = _open_bm(obj)
    try:
        if face_index < 0 or face_index >= len(bm.faces):
            return None
        face = bm.faces[face_index]
        bridge_layer = get_bridge_edge_layer(bm, create=False)
        vfaces = get_virtual_face(face, bridge_layer=bridge_layer)
        vset = set(vfaces)
        face.normal_update()
        world_n = (inv_mat3.transposed() @ face.normal).normalized()
        origin_w = obj.matrix_world @ face.verts[0].co
        u_w, v_w, _ = make_plane_basis(world_n)
        vface_2ds = [[_to_2d(obj.matrix_world @ fv.co, origin_w, u_w, v_w) for fv in vf.verts] for vf in vfaces]

        closest_neg: Optional[float] = None
        for other in bm.faces:
            if not other.is_valid or other in vset:
                continue
            other.normal_update()
            other_n = (inv_mat3.transposed() @ other.normal).normalized()
            if other_n.dot(world_n) > -0.999:
                continue
            other_origin_w = obj.matrix_world @ other.verts[0].co
            signed_d = (other_origin_w - origin_w).dot(world_n)
            if signed_d >= -1e-4:
                continue
            if closest_neg is not None and signed_d < closest_neg - 1e-4:
                continue
            other_2d = [_to_2d(obj.matrix_world @ ov.co, origin_w, u_w, v_w) for ov in other.verts]
            if any(_polygons_overlap_2d(f2d, other_2d, tol=1e-4) for f2d in vface_2ds):
                if closest_neg is None or signed_d > closest_neg:
                    closest_neg = signed_d
        return closest_neg
    finally:
        if not is_edit:
            bm.free()


def _edge_inward_in_face(face: bmesh.types.BMFace, va: bmesh.types.BMVert, vb: bmesh.types.BMVert) -> Vector:
    """Return unit local vector in ``face``'s plane perpendicular to ``(va, vb)`` pointing INTO ``face``."""
    face.normal_update()
    ed = vb.co - va.co
    if ed.length < 1e-8:
        return Vector((0.0, 0.0, 0.0))
    cand = face.normal.cross(ed.normalized()).normalized()
    origin, u, v, _ = _face_plane(face)
    poly2d = [_to_2d(fv.co, origin, u, v) for fv in face.verts]
    mid = 0.5 * (va.co + vb.co)
    eps = max(1e-5, min(1e-3, 0.1 * ed.length))
    if _point_in_poly_2d(_to_2d(mid + cand * eps, origin, u, v), poly2d, tol=1e-6, strict=True):
        return cand
    if _point_in_poly_2d(_to_2d(mid - cand * eps, origin, u, v), poly2d, tol=1e-6, strict=True):
        return -cand
    # Fallback using centroid direction
    if (face.calc_center_median() - mid).dot(cand) < 0.0:
        return -cand
    return cand


def _post_clean_pushpull_region(
    bm: bmesh.types.BMesh,
    affected_verts: set[bmesh.types.BMVert],
    world_n: Vector,
    inv_mat3,
    create_new_face: bool,
    tol_merge: float = 1e-5,
):
    """Apply SketchUp 2021 Push/Pull post-cleanup Laws 1, 3, and 4 strictly inside ``affected_verts``."""
    # 1. Local remove_doubles strictly on affected_verts (never touches unrelated islands!)
    valid_verts = [v for v in affected_verts if v.is_valid]
    if len(valid_verts) >= 2:
        bmesh.ops.remove_doubles(bm, verts=valid_verts, dist=tol_merge)
    affected_verts = {v for v in affected_verts if v.is_valid}

    # Expand 1 ring of adjacent faces/verts created by merges
    region_faces: set[bmesh.types.BMFace] = set()
    for v in list(affected_verts):
        for f in v.link_faces:
            if f.is_valid:
                region_faces.add(f)

    # 2. Delete degenerate faces (area ~0) in region
    for f in list(region_faces):
        if f.is_valid and (len(f.verts) < 3 or f.calc_area() < 1e-7):
            bm.faces.remove(f)
    region_faces = {f for f in region_faces if f.is_valid}

    # 3. Delete coincident opposite-normal face pairs (identical vertex sets)
    by_vset: dict[frozenset, list[bmesh.types.BMFace]] = {}
    for f in region_faces:
        by_vset.setdefault(frozenset(f.verts), []).append(f)
    for flist in by_vset.values():
        if len(flist) >= 2:
            for f in flist:
                if f.is_valid:
                    bm.faces.remove(f)

    # 4. Delete loose edges (0 faces) & orphan verts strictly inside affected_verts
    region_edges = {e for v in affected_verts if v.is_valid for e in v.link_edges if e.is_valid}
    for e in list(region_edges):
        if e.is_valid and len(e.link_faces) == 0 and e.verts[0] in affected_verts and e.verts[1] in affected_verts:
            bm.edges.remove(e)
    for v in list(affected_verts):
        if v.is_valid and len(v.link_edges) == 0:
            bm.verts.remove(v)
    affected_verts = {v for v in affected_verts if v.is_valid}

    # 5. Law 1: Dissolve ONLY coplanar lateral edges (parallel to extrusion vector) with same material.
    #    Preserves ALL edges on perpendicular/destination planes (Law 3: D1, H, D2, J1/J2, L2)!
    if not create_new_face:
        inv_t = inv_mat3.transposed()
        for _ in range(4):
            cand_edges = {
                e for v in affected_verts if v.is_valid
                for e in v.link_edges if e.is_valid and len(e.link_faces) == 2
            }
            bridge_layer = get_bridge_edge_layer(bm, create=False)
            to_dissolve: list[bmesh.types.BMEdge] = []
            for e in cand_edges:
                if is_bridge_edge_bm(e, bridge_layer):
                    continue
                f1, f2 = e.link_faces[0], e.link_faces[1]
                if not f1.is_valid or not f2.is_valid or f1 == f2:
                    continue
                if f1.material_index != f2.material_index:
                    continue
                f1.normal_update()
                f2.normal_update()
                n1 = (inv_t @ f1.normal).normalized()
                n2 = (inv_t @ f2.normal).normalized()
                # Both faces must be lateral walls (parallel to extrusion vector)
                if abs(n1.dot(world_n)) >= 1e-3 or abs(n2.dot(world_n)) >= 1e-3:
                    continue
                if n1.dot(n2) > 0.9999:
                    # Keep face boundary edges that are part of an interior hole bridge
                    if len(set(f1.verts) & set(f2.verts)) >= 2:
                        to_dissolve.append(e)
            if not to_dissolve:
                break
            try:
                bmesh.ops.dissolve_edges(bm, edges=to_dissolve, use_verts=True, use_face_split=False)
            except Exception:
                break
            affected_verts = {v for v in affected_verts if v.is_valid}

        # Auto-heal orphaned skp_bridge_edge seams (e.g., when pushing a wall completely away
        # closes its base hole back into a clean 1-face / 4-edge rectangle!).
        auto_heal_bridge_edges(bm)
        affected_verts = {v for v in affected_verts if v.is_valid}

    # 6. Law 4: Dissolve ALL valency-2 collinear vertices in affected neighborhood (collinear_verts == 0!)
    #    Also check immediate neighbors of affected_verts (e.g. endpoints of dissolved lateral seams)
    check_pool = set(affected_verts)
    for v in list(affected_verts):
        if v.is_valid:
            for e in v.link_edges:
                check_pool.add(e.other_vert(v))

    for _ in range(8):
        collinear: list[bmesh.types.BMVert] = []
        for v in list(check_pool):
            if not v.is_valid or len(v.link_edges) != 2:
                continue
            e1, e2 = v.link_edges[0], v.link_edges[1]
            v1 = e1.other_vert(v)
            v2 = e2.other_vert(v)
            d1 = v1.co - v.co
            d2 = v2.co - v.co
            if d1.length < 1e-7 or d2.length < 1e-7:
                continue
            if d1.normalized().dot(d2.normalized()) < -0.9999:
                # Only dissolve if both incident edges share the same linked faces
                if set(e1.link_faces) == set(e2.link_faces):
                    collinear.append(v)
        if not collinear:
            break
        try:
            bmesh.ops.dissolve_verts(bm, verts=collinear)
        except Exception:
            break
        check_pool = {v for v in check_pool if v.is_valid}

    # 7. Auto-Heal any orphaned or now-redundant bridge edges in the affected region
    reg_bridges = [
        e for v in check_pool if v.is_valid
        for e in v.link_edges if e.is_valid
    ]
    auto_heal_bridge_edges(bm, candidate_edges=reg_bridges)


def _pushpull_virtual_face(
    bm: bmesh.types.BMesh,
    vfaces: list[bmesh.types.BMFace],
    mw: Matrix,
    inv_mat3,
    inv_t,
    tol_local: float,
    distance: float,
    create_new_face: bool,
    allow_cutout: bool,
) -> bool:
    """Extrude a multi-BMFace Virtual Face (holed face with hidden ``skp_bridge_edge``) as one logical region.

    Replicates SketchUp 2021 H5:
    - Outer & hole boundary edges build clean walls (or stretch existing perpendicular walls).
    - Internal ``skp_bridge_edge == 1`` edges NEVER generate vertical walls!
    - Base & cap preserve hidden ``skp_bridge_edge = 1`` cleanly with zero coplanar wall seams.
    """
    vfaces = [f for f in vfaces if f.is_valid]
    if not vfaces:
        return False

    vset = set(vfaces)
    ref = vfaces[0]
    ref.normal_update()
    orig_local_n = ref.normal.copy()
    orig_mat = ref.material_index
    world_n = (inv_t @ orig_local_n).normalized()
    local_delta = inv_mat3 @ (world_n * distance)
    delta_len = local_delta.length
    if delta_len < 1e-6:
        return False
    delta_dir_local = local_delta / delta_len

    # Ensure bridge layer exists BEFORE caching edge references
    bridge_layer = get_bridge_edge_layer(bm, create=True)

    # Collect all true boundary directed half-edges (skipping internal shared/bridge edges!)
    boundary_half_edges: list[tuple[bmesh.types.BMVert, bmesh.types.BMVert, bmesh.types.BMEdge]] = []
    all_vface_verts_list: list[bmesh.types.BMVert] = []
    seen_v: set[bmesh.types.BMVert] = set()
    for vf in vfaces:
        vf.normal_update()
        flip = (vf.normal.dot(orig_local_n) < 0.0)
        for v in vf.verts:
            if v not in seen_v:
                seen_v.add(v)
                all_vface_verts_list.append(v)
        for l in vf.loops:
            e = l.edge
            in_cnt = sum(1 for lf in e.link_faces if lf.is_valid and lf in vset)
            if in_cnt >= 2:
                continue
            va = l.vert
            vb = l.link_loop_next.vert
            if flip:
                va, vb = vb, va
            boundary_half_edges.append((va, vb, e))

    if not boundary_half_edges:
        return False

    # --- Fast Path H5-Standalone: 2D holed sheet -> clean hollow solid (0 walls on bridge edges!) ---
    is_standalone = all(
        all(lf in vset for lf in e.link_faces if lf.is_valid)
        for _, _, e in boundary_half_edges
    )
    if is_standalone:
        base_bridge_pairs = {
            frozenset(e.verts)
            for vf in vfaces for e in vf.edges
            if e.is_valid and e[bridge_layer] != 0
        }
        v_map: dict[bmesh.types.BMVert, bmesh.types.BMVert] = {
            v: bm.verts.new(v.co + local_delta) for v in all_vface_verts_list
        }

        side_faces: list[bmesh.types.BMFace] = []
        for va, vb, _ in boundary_half_edges:
            quad = (va, vb, v_map[vb], v_map[va])
            if len(set(quad)) == 4:
                try:
                    sf = bm.faces.new(quad)
                    sf.material_index = orig_mat
                    sf.smooth = False
                    sf.normal_update()
                    side_faces.append(sf)
                except ValueError:
                    pass

        top_faces: list[bmesh.types.BMFace] = []
        for vf in vfaces:
            try:
                tf = bm.faces.new([v_map[v] for v in vf.verts])
                tf.material_index = vf.material_index
                tf.smooth = False
                tf.normal_update()
                top_faces.append(tf)
            except ValueError:
                pass

        # Preserve skp_bridge_edge = 1 on both base and cap bridges (zero on walls!)
        for pair in base_bridge_pairs:
            u_b, w_b = tuple(pair)
            e_base = bm.edges.get((u_b, w_b))
            if e_base is not None:
                e_base[bridge_layer] = 1
            e_top = bm.edges.get((v_map[u_b], v_map[w_b]))
            if e_top is not None:
                e_top[bridge_layer] = 1

        touched = list(vfaces) + side_faces + top_faces
        if touched:
            bmesh.ops.recalc_face_normals(bm, faces=touched)
            # BF4 outward solid normal guarantee (signed world volume > 0)
            vol = 0.0
            for tf in touched:
                if not tf.is_valid or len(tf.verts) < 3:
                    continue
                v0 = mw @ tf.verts[0].co
                for k in range(1, len(tf.verts) - 1):
                    v1 = mw @ tf.verts[k].co
                    v2 = mw @ tf.verts[k + 1].co
                    vol += v0.dot(v1.cross(v2)) / 6.0
            if vol < 0.0:
                for tf in touched:
                    if tf.is_valid:
                        tf.normal_flip()
                        tf.normal_update()
            _soften_curved_extrusion_sides(touched, world_n, inv_t)
        return True

    # --- Classify each true boundary half-edge (Law 1: STRETCH vs SLIDE_INTO vs BUILD_SIDE) ---
    affected_verts: set[bmesh.types.BMVert] = set(all_vface_verts_list)
    for v in all_vface_verts_list:
        for f in v.link_faces:
            if f.is_valid:
                affected_verts.update(f.verts)

    recess_walls: dict[bmesh.types.BMFace, list[list[Vector]]] = {}
    edge_records: list[tuple[Vector, Vector, str, Optional[bmesh.types.BMFace]]] = []
    all_pure_extend = (not create_new_face)

    for va, vb, e in boundary_half_edges:
        other_faces = [f for f in e.link_faces if f.is_valid and f not in vset]
        slide_wall: Optional[bmesh.types.BMFace] = None
        extend_wall: Optional[bmesh.types.BMFace] = None
        if not create_new_face and len(other_faces) == 1:
            of = other_faces[0]
            of.normal_update()
            of_world_n = (inv_t @ of.normal).normalized()
            if abs(of_world_n.dot(world_n)) < 1e-3:
                w_in = _edge_inward_in_face(of, va, vb)
                d_dot = w_in.dot(delta_dir_local)
                if d_dot > 0.5:
                    slide_wall = of
                elif d_dot < -0.5:
                    extend_wall = of

        if slide_wall is not None:
            rect = [va.co.copy(), vb.co.copy(), vb.co + local_delta, va.co + local_delta]
            recess_walls.setdefault(slide_wall, []).append(rect)
            edge_records.append((va.co.copy(), vb.co.copy(), 'SLIDE_INTO', slide_wall))
            all_pure_extend = False
            affected_verts.update(slide_wall.verts)
        else:
            edge_records.append((va.co.copy(), vb.co.copy(), 'BUILD_SIDE', extend_wall))
            if extend_wall is None:
                all_pure_extend = False

    # --- Fast Path A2 for Virtual Face: Pure Stretch (e.g. pulling top of H5 hollow box +1m higher!) ---
    if all_pure_extend:
        perp_set = {w for _, _, _, w in edge_records if w is not None}
        if all(all(f in vset or f in perp_set for f in v.link_faces) for v in all_vface_verts_list):
            bmesh.ops.translate(bm, verts=all_vface_verts_list, vec=local_delta)
            for f in perp_set:
                if f.is_valid:
                    f.normal_update()
            for vf in vfaces:
                if vf.is_valid:
                    vf.normal_update()
            return True

    # Capture true outer & hole loops before mutating faces
    outer_loops_bm, hole_loops_bm = get_virtual_face_loops_bm(vfaces)
    outer_cos_list = [[v.co.copy() for v in lp] for lp in outer_loops_bm]
    hole_cos_list = [[v.co.copy() for v in lp] for lp in hole_loops_bm]
    moved_outer_cos = [[co + local_delta for co in lp] for lp in outer_cos_list]
    moved_hole_cos = [[co + local_delta for co in lp] for lp in hole_cos_list]

    # Detect opposite-facing faces at destination plane (Law 2)
    opp_faces: list[bmesh.types.BMFace] = []
    u_w, v_w, _ = make_plane_basis(world_n)
    ref_moved_w = mw @ (all_vface_verts_list[0].co + local_delta)
    moved_outers_2d = [[_to_2d(mw @ mc, ref_moved_w, u_w, v_w) for mc in lp] for lp in moved_outer_cos]
    tol_plane_w = 2e-3

    for f in bm.faces:
        if not f.is_valid or f in vset or f in recess_walls:
            continue
        f.normal_update()
        f_world_n = (inv_t @ f.normal).normalized()
        ndot = f_world_n.dot(world_n)
        if abs(ndot) < 0.99:
            continue
        f_orig_w = mw @ f.verts[0].co
        if abs((ref_moved_w - f_orig_w).dot(f_world_n)) > tol_plane_w:
            continue
        f_2d_w = [_to_2d(mw @ fv.co, ref_moved_w, u_w, v_w) for fv in f.verts]
        if ndot < -0.99 and allow_cutout and not create_new_face and distance < 0.0:
            if any(_polygons_overlap_2d(mo2d, f_2d_w, tol=1e-4) for mo2d in moved_outers_2d):
                opp_faces.append(f)
                affected_verts.update(f.verts)
        elif ndot > 0.99:
            affected_verts.update(f.verts)

    has_solid_context = bool(recess_walls or opp_faces)
    if not has_solid_context and distance < 0.0:
        for v in all_vface_verts_list:
            for f in v.link_faces:
                if f.is_valid and f not in vset:
                    f.normal_update()
                    if abs((inv_t @ f.normal).normalized().dot(world_n)) < 0.5:
                        has_solid_context = True
                        break
            if has_solid_context:
                break

    # Remove old Virtual Face BMFaces + internal bridges unless Ctrl keeps starting face
    if not create_new_face:
        old_internal = [
            e for vf in vfaces for e in vf.edges
            if e.is_valid and sum(1 for lf in e.link_faces if lf in vset) >= 2
        ]
        for vf in vfaces:
            if vf.is_valid:
                bm.faces.remove(vf)
        for e in old_internal:
            if e.is_valid and len(e.link_faces) == 0:
                bm.edges.remove(e)

    # Carve recess walls
    for wall_f, rects in recess_walls.items():
        if wall_f.is_valid:
            _apply_planar_face_subtraction(bm, wall_f, rects, affected_verts, tol=tol_local)

    # Build side quads strictly on true boundary edges (ZERO walls on bridge edges!)
    flip_side_for_open_down = (distance < 0.0 and not has_solid_context)
    for co_a, co_b, mode, adj_wall in edge_records:
        if mode != 'BUILD_SIDE':
            continue
        va_b = _resolve_vert_in_pool(bm, co_a, affected_verts, tol=tol_local, allow_edge_split=True)
        vb_b = _resolve_vert_in_pool(bm, co_b, affected_verts, tol=tol_local, allow_edge_split=True)
        va_m = _resolve_vert_in_pool(bm, co_a + local_delta, affected_verts, tol=tol_local, allow_edge_split=True)
        vb_m = _resolve_vert_in_pool(bm, co_b + local_delta, affected_verts, tol=tol_local, allow_edge_split=True)
        quad = (vb_b, va_b, va_m, vb_m) if flip_side_for_open_down else (va_b, vb_b, vb_m, va_m)
        if len(set(quad)) < 4:
            continue
        try:
            sf = bm.faces.new(quad)
            sf.material_index = adj_wall.material_index if (adj_wall is not None and adj_wall.is_valid) else orig_mat
            sf.normal_update()
            # Align coplanar lateral extension normal to adj_wall so Law 1 heals the seam cleanly!
            if adj_wall is not None and adj_wall.is_valid:
                adj_wall.normal_update()
                if abs(sf.normal.dot(adj_wall.normal)) > 0.99 and sf.normal.dot(adj_wall.normal) < 0.0:
                    sf.normal_flip()
                    sf.normal_update()
        except ValueError:
            pass

    # Punch through opposite wall(s) OR rebuild holed destination cap Virtual Face!
    if opp_faces:
        for opp_f in opp_faces:
            if opp_f.is_valid:
                _apply_planar_face_subtraction(bm, opp_f, moved_outer_cos, affected_verts, tol=tol_local)
    else:
        expected_cap_n = -orig_local_n if flip_side_for_open_down else orig_local_n
        cap_u, cap_v, _ = make_plane_basis(expected_cap_n)
        for o_cos in moved_outer_cos:
            if len(o_cos) < 3:
                continue
            cap_orig = o_cos[0]
            o_2d = [_to_2d(c, cap_orig, cap_u, cap_v) for c in o_cos]
            o_verts = [_resolve_vert_in_pool(bm, c, affected_verts, tol=tol_local, allow_edge_split=True) for c in o_cos]
            h_verts_list: list[list[bmesh.types.BMVert]] = []
            for h_cos in moved_hole_cos:
                if len(h_cos) < 3:
                    continue
                if all(_point_in_poly_2d(_to_2d(hc, cap_orig, cap_u, cap_v), o_2d, tol=tol_local, strict=False) for hc in h_cos):
                    hv = [_resolve_vert_in_pool(bm, hc, affected_verts, tol=tol_local, allow_edge_split=True) for hc in h_cos]
                    h_verts_list.append(hv)
            _rebuild_holed_virtual_face(bm, o_verts, h_verts_list, expected_cap_n, orig_mat)

    _post_clean_pushpull_region(
        bm,
        affected_verts,
        world_n,
        inv_mat3,
        create_new_face=create_new_face,
        tol_merge=max(1e-5, tol_local * 0.25),
    )
    _soften_curved_extrusion_sides(
        {f for v in affected_verts if v.is_valid for f in v.link_faces if f.is_valid},
        world_n,
        inv_t,
    )
    return True


def _soften_curved_extrusion_sides(
    faces,
    world_n: Vector,
    inv_t,
    max_angle_deg: float = 45.0,
) -> None:
    """SketchUp 2027 curved extrusion shading: mark smooth vertical edges between curved side walls
    as soft+smooth (``e.smooth = True``, ``f.smooth = True``) while keeping flat caps & 90 deg corners sharp."""
    valid_faces = [f for f in faces if f.is_valid]
    if not valid_faces:
        return
    max_rad = math.radians(max_angle_deg)
    side_normals: dict[bmesh.types.BMFace, Vector] = {}
    for f in valid_faces:
        f.normal_update()
        fn_w = (inv_t @ f.normal)
        if fn_w.length < 1e-8:
            continue
        fn_w.normalize()
        if abs(fn_w.dot(world_n)) < 0.25:
            side_normals[f] = fn_w
        elif abs(fn_w.dot(world_n)) > 0.90:
            # Flat cap / wall faces parallel to extrusion plane MUST stay crisp flat!
            f.smooth = False
            for e in f.edges:
                if e.is_valid:
                    e.smooth = False

    if len(side_normals) < 2:
        return

    seen_edges: set[bmesh.types.BMEdge] = set()
    for f, fn_w in side_normals.items():
        for e in f.edges:
            if not e.is_valid or e in seen_edges:
                continue
            seen_edges.add(e)
            if len(e.link_faces) != 2:
                continue
            f0, f1 = e.link_faces[0], e.link_faces[1]
            if f0 not in side_normals or f1 not in side_normals:
                continue
            n0, n1 = side_normals[f0], side_normals[f1]
            ang = n0.angle(n1, 0.0)
            if 1e-3 < ang <= max_rad:
                e.smooth = True
                f0.smooth = True
                f1.smooth = True
            elif ang > max_rad:
                e.smooth = False


def is_face_curved_or_smoothed(obj: Optional[bpy.types.Object], face_index: int) -> bool:
    """Return True if ``face_index`` belongs to a curved/smoothed surface (SketchUp Push/Pull guard)."""
    if obj is None or obj.type != 'MESH' or obj.data is None or face_index < 0:
        return False
    if obj.mode == 'EDIT':
        bm = bmesh.from_edit_mesh(obj.data)
        bm.faces.ensure_lookup_table()
        if face_index >= len(bm.faces):
            return False
        f = bm.faces[face_index]
        if not f.is_valid or not f.smooth:
            return False
        f.normal_update()
        for e in f.edges:
            if e.is_valid and e.smooth and len(e.link_faces) == 2:
                other = e.link_faces[0] if e.link_faces[1] == f else e.link_faces[1]
                if other.is_valid and other.smooth:
                    other.normal_update()
                    if f.normal.angle(other.normal, 0.0) > math.radians(1.0):
                        return True
        return False

    me = obj.data
    if face_index >= len(me.polygons):
        return False
    poly = me.polygons[face_index]
    if not poly.use_smooth:
        return False
    sharp_attr = me.attributes.get('sharp_edge')
    poly_edges = {me.loops[li].edge_index for li in poly.loop_indices}
    n_ref = poly.normal
    for op in me.polygons:
        if op.index == face_index or not op.use_smooth:
            continue
        shared = [me.loops[li].edge_index for li in op.loop_indices if me.loops[li].edge_index in poly_edges]
        if not shared:
            continue
        for ei in shared:
            if sharp_attr and sharp_attr.domain == 'EDGE' and ei < len(sharp_attr.data) and sharp_attr.data[ei].value:
                continue
            if n_ref.angle(op.normal, 0.0) > math.radians(1.0):
                return True
    return False


def pushpull_face(
    obj: bpy.types.Object,
    face_index: int,
    distance: float,
    create_new_face: bool = False,
    allow_cutout: bool = True,
    stretch_mode: bool = False,
) -> bool:
    """Perform SketchUp 2021-faithful Push/Pull on ``face_index`` along its true world normal.

    Implements all 4 SketchUp Push/Pull topological laws:
    - Law 1: Stretch flush lateral walls without loops; dissolve coplanar lateral seams (same material).
    - Law 2: Punch cleanly through opposite-facing walls when distance lands flush (windows, doors, L/corner cuts).
    - Law 3: Park flush on same-normal faces cleanly while preserving the destination contour seam.
    - Law 4: Dissolve collinear valency-2 vertices strictly inside the affected neighborhood.
    - Preserves unrelated disconnected mesh islands and handles non-uniform scale & rotation.
    """
    if abs(distance) < 1e-5 or obj.type != 'MESH':
        return False

    mw = obj.matrix_world
    mat3 = mw.to_3x3()
    if abs(mat3.determinant()) < 1e-10:
        return False
    inv_mat3 = mat3.inverted()
    inv_t = inv_mat3.transposed()

    s_min = min(abs(c) for c in mw.to_scale())
    tol_local = max(1e-5, min(1e-3, 1e-4 / max(s_min, 1e-3)))

    bm, is_edit = _open_bm(obj)
    if face_index < 0 or face_index >= len(bm.faces):
        if not is_edit:
            bm.free()
        return False

    face = bm.faces[face_index]
    bridge_layer = get_bridge_edge_layer(bm, create=False)
    vfaces = get_virtual_face(face, bridge_layer=bridge_layer)

    # SketchUp 2027 +Alt Stretch Mode: move face along normal continuously stretching connected sloped faces!
    if stretch_mode and not create_new_face:
        face.normal_update()
        world_n_s = (inv_t @ face.normal).normalized()
        local_delta_s = inv_mat3 @ (world_n_s * distance)
        vset_s = set(vfaces)
        vf_verts = list({v for vf in vfaces for v in vf.verts if v.is_valid})
        has_adjacent = any(
            any(lf.is_valid and lf not in vset_s for lf in v.link_faces)
            for v in vf_verts
        )
        if has_adjacent and local_delta_s.length >= 1e-6:
            bmesh.ops.translate(bm, verts=vf_verts, vec=local_delta_s)
            for v in vf_verts:
                for lf in v.link_faces:
                    if lf.is_valid:
                        lf.normal_update()
            _close_bm(obj, bm, is_edit)
            return True

    if len(vfaces) > 1:
        ok = _pushpull_virtual_face(
            bm,
            vfaces,
            mw,
            inv_mat3,
            inv_t,
            tol_local,
            distance,
            create_new_face=create_new_face,
            allow_cutout=allow_cutout,
        )
        if ok:
            _close_bm(obj, bm, is_edit)
            return True
        if not is_edit:
            bm.free()
        return False

    face.normal_update()
    orig_local_n = face.normal.copy()
    orig_mat = face.material_index
    world_n = (inv_t @ orig_local_n).normalized()
    local_delta = inv_mat3 @ (world_n * distance)
    delta_len = local_delta.length
    if delta_len < 1e-6:
        if not is_edit:
            bm.free()
        return False
    delta_dir_local = local_delta / delta_len

    # --- Fast Path A1: Standalone 2D face (all boundary edges) -> closed 6-faced solid ---
    is_standalone = all(len(e.link_faces) <= 1 for e in face.edges)
    if is_standalone:
        res = bmesh.ops.extrude_face_region(bm, geom=[face])
        extruded_verts = [g for g in res["geom"] if isinstance(g, bmesh.types.BMVert)]
        bmesh.ops.translate(bm, verts=extruded_verts, vec=local_delta)
        touched_faces = list({
            f for v in extruded_verts if v.is_valid for f in v.link_faces
        } | ({face} if face.is_valid else set()))
        if touched_faces:
            bmesh.ops.recalc_face_normals(bm, faces=touched_faces)
            # BF4 guarantee: verify signed world volume > 0 so 100% of extruded solids are outward!
            vol = 0.0
            for tf in touched_faces:
                if not tf.is_valid or len(tf.verts) < 3:
                    continue
                v0 = mw @ tf.verts[0].co
                for k in range(1, len(tf.verts) - 1):
                    v1 = mw @ tf.verts[k].co
                    v2 = mw @ tf.verts[k + 1].co
                    vol += v0.dot(v1.cross(v2)) / 6.0
            if vol < 0.0:
                for tf in touched_faces:
                    if tf.is_valid:
                        tf.normal_flip()
                        tf.normal_update()
            _soften_curved_extrusion_sides(touched_faces, world_n, inv_t)
        _close_bm(obj, bm, is_edit)
        return True

    # --- Classify each boundary loop edge of ``face`` ---
    loops = list(face.loops)
    orig_verts = [l.vert for l in loops]
    orig_cos = [v.co.copy() for v in orig_verts]
    moved_cos = [co + local_delta for co in orig_cos]

    # Collect local neighborhood vertices for strictly-scoped cleanup
    affected_verts: set[bmesh.types.BMVert] = set(orig_verts)
    for v in orig_verts:
        for f in v.link_faces:
            if f.is_valid:
                affected_verts.update(f.verts)

    recess_walls: dict[bmesh.types.BMFace, list[list[Vector]]] = {}
    edge_modes: list[tuple[str, Optional[bmesh.types.BMFace]]] = []  # ('SLIDE_INTO' | 'BUILD_SIDE', adj_wall_or_None)
    all_pure_extend = (not create_new_face)

    for i, l in enumerate(loops):
        va = l.vert
        vb = l.link_loop_next.vert
        e = l.edge
        other_faces = [f for f in e.link_faces if f.is_valid and f != face]

        slide_wall: Optional[bmesh.types.BMFace] = None
        extend_wall: Optional[bmesh.types.BMFace] = None
        if not create_new_face and len(other_faces) == 1:
            of = other_faces[0]
            of.normal_update()
            of_world_n = (inv_t @ of.normal).normalized()
            if abs(of_world_n.dot(world_n)) < 1e-3:
                w_in = _edge_inward_in_face(of, va, vb)
                d_dot = w_in.dot(delta_dir_local)
                if d_dot > 0.5:
                    slide_wall = of
                elif d_dot < -0.5:
                    extend_wall = of

        if slide_wall is not None:
            rect = [va.co.copy(), vb.co.copy(), vb.co + local_delta, va.co + local_delta]
            recess_walls.setdefault(slide_wall, []).append(rect)
            edge_modes.append(('SLIDE_INTO', slide_wall))
            all_pure_extend = False
            affected_verts.update(slide_wall.verts)
        else:
            edge_modes.append(('BUILD_SIDE', extend_wall))
            if extend_wall is None:
                all_pure_extend = False

    # --- Fast Path A2: Pure Stretch (e.g. top of cube +1m without Ctrl) ---
    if all_pure_extend:
        # Verify every vertex of face belongs ONLY to face + its adjacent perpendicular walls
        perp_set = {w for _, w in edge_modes if w is not None}
        if all(all(f == face or f in perp_set for f in v.link_faces) for v in orig_verts):
            bmesh.ops.translate(bm, verts=orig_verts, vec=local_delta)
            for f in perp_set:
                if f.is_valid:
                    f.normal_update()
            face.normal_update()
            _close_bm(obj, bm, is_edit)
            return True

    # --- Detect opposite-facing faces at destination plane (Law 2: punch_through) ---
    opp_faces: list[bmesh.types.BMFace] = []
    park_faces: list[bmesh.types.BMFace] = []
    u_w, v_w, _ = make_plane_basis(world_n)
    moved_origin_w = mw @ moved_cos[0]
    moved_2d_w = [_to_2d(mw @ mc, moved_origin_w, u_w, v_w) for mc in moved_cos]
    tol_plane_w = 2e-3

    for f in bm.faces:
        if not f.is_valid or f == face or f in recess_walls:
            continue
        f.normal_update()
        f_world_n = (inv_t @ f.normal).normalized()
        ndot = f_world_n.dot(world_n)
        if abs(ndot) < 0.99:
            continue
        f_orig_w = mw @ f.verts[0].co
        if any(abs(((mw @ mc) - f_orig_w).dot(f_world_n)) > tol_plane_w for mc in moved_cos):
            continue
        f_2d_w = [_to_2d(mw @ fv.co, moved_origin_w, u_w, v_w) for fv in f.verts]
        if ndot < -0.99:
            if allow_cutout and not create_new_face and distance < 0.0:
                if _polygons_overlap_2d(moved_2d_w, f_2d_w, tol=1e-4):
                    opp_faces.append(f)
                    affected_verts.update(f.verts)
        elif ndot > 0.99:
            # Same-normal parking face (Law 3): include its verts in resolution pool
            park_faces.append(f)
            affected_verts.update(f.verts)

    # Determine whether this inward move is a recess into a solid vs downward pull of an open 2D sheet
    has_solid_context = bool(recess_walls or opp_faces)
    if not has_solid_context and distance < 0.0:
        for v in orig_verts:
            for f in v.link_faces:
                if f.is_valid and f != face:
                    f.normal_update()
                    if abs((inv_t @ f.normal).normalized().dot(world_n)) < 0.5:
                        has_solid_context = True
                        break
            if has_solid_context:
                break
        # Also check if face is completely surrounded by coplanar faces on a closed shell (e.g. Case B1/B2 window!)
        if not has_solid_context and all(len(e.link_faces) >= 2 for e in face.edges):
            # Check if any face exists behind face along -world_n
            for f in bm.faces:
                if not f.is_valid or f == face:
                    continue
                f.normal_update()
                if (inv_t @ f.normal).normalized().dot(world_n) < -0.5:
                    if ((mw @ f.verts[0].co) - (mw @ orig_cos[0])).dot(world_n) < -1e-4:
                        has_solid_context = True
                        break

    # Cache adj_wall materials & normals BEFORE Step 4c mutates faces
    adj_wall_info: list[tuple[Optional[int], Optional[Vector]]] = []
    for mode, adj_wall in edge_modes:
        if mode == 'BUILD_SIDE' and adj_wall is not None and adj_wall.is_valid:
            adj_wall.normal_update()
            adj_wall_info.append((adj_wall.material_index, adj_wall.normal.copy()))
        else:
            adj_wall_info.append((None, None))

    # --- Remove original face unless Ctrl (create_new_face=True) keeps it as divider ---
    if not create_new_face and face.is_valid:
        bm.faces.remove(face)

    # --- Step 4c: Carve swept rectangles from all recess_walls (SLIDE_INTO) ---
    for wall_f, rects in recess_walls.items():
        if wall_f.is_valid:
            _apply_planar_face_subtraction(bm, wall_f, rects, affected_verts, tol=tol_local)

    # --- Step 4d: Resolve base & moved vertices inside local pool and build BUILD_SIDE quads ---
    # Re-resolve base vertices (some may have been replaced/preserved by wall subtraction)
    base_verts = [
        _resolve_vert_in_pool(bm, co, affected_verts, tol=tol_local, allow_edge_split=True)
        for co in orig_cos
    ]
    moved_verts = [
        _resolve_vert_in_pool(bm, mco, affected_verts, tol=tol_local, allow_edge_split=True)
        for mco in moved_cos
    ]

    # Side walls face outward: (va_b, vb_b, vb_m, va_m) for outward extrusion OR inward recess into solid;
    # reversed only when pulling an open flat 2D split sheet downward with no solid below it.
    flip_side_for_open_down = (distance < 0.0 and not has_solid_context)
    k = len(orig_cos)
    new_side_faces: list[bmesh.types.BMFace] = []
    for i in range(k):
        mode, adj_wall = edge_modes[i]
        if mode != 'BUILD_SIDE':
            continue
        j = (i + 1) % k
        va_b, vb_b = base_verts[i], base_verts[j]
        va_m, vb_m = moved_verts[i], moved_verts[j]
        quad = (vb_b, va_b, va_m, vb_m) if flip_side_for_open_down else (va_b, vb_b, vb_m, va_m)
        if len(set(quad)) < 4:
            continue
        try:
            sf = bm.faces.new(quad)
            # Inherit existing lateral wall's material & normal when extending an existing wall (Case H + Base Sheet!)
            adj_mat, adj_n = adj_wall_info[i]
            sf.material_index = adj_mat if adj_mat is not None else orig_mat
            sf.normal_update()
            if adj_n is not None and adj_n.length > 1e-6 and abs(sf.normal.dot(adj_n)) > 0.99:
                if sf.normal.dot(adj_n) < 0.0:
                    sf.normal_flip()
                    sf.normal_update()
            new_side_faces.append(sf)
        except ValueError:
            pass

    # --- Step 4e: Punch through opposite wall(s) (Law 2) OR create moved cap face ---
    if opp_faces:
        for opp_f in opp_faces:
            if opp_f.is_valid:
                _apply_planar_face_subtraction(bm, opp_f, [moved_cos], affected_verts, tol=tol_local)
    else:
        clean_cap = _dedup_vert_ring(moved_verts)
        if len(clean_cap) >= 3 and len(set(clean_cap)) == len(clean_cap):
            try:
                cap_face = bm.faces.new(clean_cap)
                cap_face.material_index = orig_mat
                cap_face.normal_update()
                expected_cap_n = -orig_local_n if flip_side_for_open_down else orig_local_n
                if expected_cap_n.length > 1e-6 and cap_face.normal.dot(expected_cap_n) < 0.0:
                    cap_face.normal_flip()
                    cap_face.normal_update()
            except ValueError:
                pass

    # --- Step 5: Post-cleanup strictly on affected neighborhood (Laws 1, 3 & 4) ---
    _post_clean_pushpull_region(
        bm,
        affected_verts,
        world_n,
        inv_mat3,
        create_new_face=create_new_face,
        tol_merge=max(1e-5, tol_local * 0.25),
    )
    _soften_curved_extrusion_sides(
        {f for v in affected_verts if v.is_valid for f in v.link_faces if f.is_valid},
        world_n,
        inv_t,
    )

    _close_bm(obj, bm, is_edit)
    return True


# ---------------------------------------------------------------------------
# World-Space Mitered Offset
# ---------------------------------------------------------------------------

def _world_planar_offset_positions(
    verts_world: list[Vector],
    world_normal: Vector,
    signed_distance: float,
) -> list[Vector]:
    """Compute mitered world-space planar offset points.

    ``signed_distance > 0`` moves inward; ``signed_distance < 0`` moves outward.
    """
    k = len(verts_world)
    n = world_normal.normalized()
    out_pts: list[Vector] = []
    for i in range(k):
        p_prev = verts_world[(i - 1) % k]
        p_curr = verts_world[i]
        p_next = verts_world[(i + 1) % k]
        e1 = p_curr - p_prev
        e2 = p_next - p_curr
        if e1.length < 1e-6 or e2.length < 1e-6:
            out_pts.append(p_curr.copy())
            continue
        in1 = n.cross(e1.normalized()).normalized()
        in2 = n.cross(e2.normalized()).normalized()
        bis = in1 + in2
        if bis.length < 1e-5:
            step = in1 * signed_distance
        else:
            bis.normalize()
            denom = max(0.25, bis.dot(in1))
            step = bis * (signed_distance / denom)
        out_pts.append(p_curr + step)
    return out_pts


def offset_face(obj: bpy.types.Object, face_index: int, distance: float) -> bool:
    """Perform SketchUp Offset on ``face_index`` (positive = inward inset, negative = outward).

    Computes true world-space mitered offsets even under non-uniform object scale.
    """
    if abs(distance) < 1e-5 or obj.type != 'MESH':
        return False

    mw = obj.matrix_world
    mat3 = mw.to_3x3()
    if abs(mat3.determinant()) < 1e-10:
        return False
    inv_mw = mw.inverted()
    inv_mat3 = mat3.inverted()

    bm, is_edit = _open_bm(obj)
    if face_index < 0 or face_index >= len(bm.faces):
        if not is_edit:
            bm.free()
        return False

    face = bm.faces[face_index]
    bridge_layer = get_bridge_edge_layer(bm, create=True)
    face.normal_update()
    world_n = (inv_mat3.transposed() @ face.normal).normalized()
    orig_verts = list(face.verts)
    orig_world = [mw @ v.co for v in orig_verts]

    signed_area = 0.0
    p0 = orig_world[0]
    for i in range(1, len(orig_world) - 1):
        signed_area += (orig_world[i] - p0).cross(orig_world[i + 1] - p0).dot(world_n)
    eff_n = world_n if signed_area >= 0.0 else -world_n

    if distance > 0.0:
        target_world = _world_planar_offset_positions(orig_world, eff_n, distance)
        orig_co_map = {v: (inv_mw @ tw) for v, tw in zip(orig_verts, target_world)}
        res = bmesh.ops.inset_individual(
            bm,
            faces=[face],
            thickness=1e-4,
            depth=0.0,
            use_even_offset=True,
            use_relative_offset=False,
        )
        rim_faces = [f for f in res.get("faces", []) if f.is_valid]
        if face.is_valid:
            for iv in face.verts:
                neighbor_orig = next((e.other_vert(iv) for e in iv.link_edges if e.other_vert(iv) in orig_co_map), None)
                if neighbor_orig is not None:
                    iv.co = orig_co_map[neighbor_orig]
        touched = list(rim_faces)
        if face.is_valid:
            touched.append(face)
        if touched:
            bmesh.ops.recalc_face_normals(bm, faces=touched)
        # Hide the 4 radial miter seams between rim quads so Offset looks 100% SketchUp-clean
        # and Push/Pull extrudes the entire offset rim as ONE Virtual Face!
        rim_set = set(rim_faces)
        for rf in rim_faces:
            for e in rf.edges:
                if e.is_valid and len(e.link_faces) == 2 and e.link_faces[0] in rim_set and e.link_faces[1] in rim_set:
                    e[bridge_layer] = 1
    else:
        target_world = _world_planar_offset_positions(orig_world, eff_n, distance)
        out_verts = [bm.verts.new(inv_mw @ tw) for tw in target_world]
        k = len(orig_verts)
        new_faces = []
        for i in range(k):
            a, b = orig_verts[i], orig_verts[(i + 1) % k]
            c, e = out_verts[(i + 1) % k], out_verts[i]
            try:
                new_faces.append(bm.faces.new((a, b, c, e)))
            except ValueError:
                pass
        if new_faces:
            bmesh.ops.recalc_face_normals(bm, faces=new_faces + [face])
            rim_set = set(new_faces)
            for rf in new_faces:
                for e in rf.edges:
                    if e.is_valid and len(e.link_faces) == 2 and e.link_faces[0] in rim_set and e.link_faces[1] in rim_set:
                        e[bridge_layer] = 1

    _close_bm(obj, bm, is_edit)
    return True


# ---------------------------------------------------------------------------
# SketchUp Group / Component / Explode / Delete / Clear Guides Operators
# ---------------------------------------------------------------------------

class SKP_OT_make_group(Operator):
    """Wrap selected geometry or objects into a SketchUp Group (Ctrl+G)"""

    bl_idname = "skp.make_group"
    bl_label = "Make Group"
    bl_options = {'REGISTER', 'UNDO'}

    @staticmethod
    def _promote_to_group(context, obj):
        obj["skp_is_group"] = True
        obj["skp_is_component"] = False
        obj["skp_is_loose"] = False
        setup_container_material_slot(obj)
        loose_coll = bpy.data.collections.get(LOOSE_COLLECTION_NAME)
        if loose_coll and obj.name in loose_coll.objects:
            loose_coll.objects.unlink(obj)
            if obj.name not in context.scene.collection.objects:
                context.scene.collection.objects.link(obj)

    def execute(self, context):
        if context.mode == 'EDIT_MESH' and context.edit_object:
            prev = set(bpy.data.objects.keys())
            bpy.ops.mesh.separate(type='SELECTED')
            bpy.ops.object.mode_set(mode='OBJECT')
            created = [bpy.data.objects[k] for k in (set(bpy.data.objects.keys()) - prev)]
            if created:
                grp = created[0]
                grp.name = "Group"
                self._promote_to_group(context, grp)
                bpy.ops.object.select_all(action='DESELECT')
                grp.select_set(True)
                context.view_layer.objects.active = grp
                bpy.ops.object.origin_set(type='ORIGIN_GEOMETRY', center='BOUNDS')
                self.report({'INFO'}, f"Created Group '{grp.name}'")
                return {'FINISHED'}

        sel = [o for o in context.selected_objects if o.type == 'MESH']
        if not sel:
            self.report({'WARNING'}, "Select geometry or objects to group")
            return {'CANCELLED'}
        if len(sel) == 1:
            obj0 = sel[0]
            # Partial sub-selection on a LOOSE mesh in Object Mode -> separate selected faces/edges into a Group!
            if is_loose_mesh(obj0) and obj0.data and len(obj0.data.polygons) > 0:
                n_p = len(obj0.data.polygons)
                sel_p = sum(1 for p in obj0.data.polygons if p.select)
                sel_e = sum(1 for e in obj0.data.edges if e.select)
                if 0 < sel_p < n_p or (sel_p == 0 and 0 < sel_e < len(obj0.data.edges)):
                    prev = set(bpy.data.objects.keys())
                    context.view_layer.objects.active = obj0
                    bpy.ops.object.mode_set(mode='EDIT')
                    bpy.ops.mesh.separate(type='SELECTED')
                    bpy.ops.object.mode_set(mode='OBJECT')
                    created = [bpy.data.objects[k] for k in (set(bpy.data.objects.keys()) - prev)]
                    if created:
                        grp = created[0]
                        grp.name = "Group"
                        self._promote_to_group(context, grp)
                        bpy.ops.object.select_all(action='DESELECT')
                        grp.select_set(True)
                        context.view_layer.objects.active = grp
                        bpy.ops.object.origin_set(type='ORIGIN_GEOMETRY', center='BOUNDS')
                        self.report({'INFO'}, f"Created Group '{grp.name}'")
                        return {'FINISHED'}
            self._promote_to_group(context, obj0)
            if not obj0.name.startswith("Group"):
                obj0.name = f"Group_{obj0.name}"
            self.report({'INFO'}, f"Marked '{obj0.name}' as Group")
        else:
            bpy.ops.object.join()
            active = context.active_object
            self._promote_to_group(context, active)
            active.name = "Group"
            bpy.ops.object.origin_set(type='ORIGIN_GEOMETRY', center='BOUNDS')
            self.report({'INFO'}, f"Grouped into '{active.name}'")
        return {'FINISHED'}


class SKP_OT_make_component(Operator):
    """Create a SketchUp Component (linked multi-user mesh data block) (G)"""

    bl_idname = "skp.make_component"
    bl_label = "Make Component"
    bl_options = {'REGISTER', 'UNDO'}

    component_name: bpy.props.StringProperty(name="Definition Name", default="Component")

    def invoke(self, context, event):
        if context.active_object:
            self.component_name = f"Component_{context.active_object.name}"
        return context.window_manager.invoke_props_dialog(self)

    def execute(self, context):
        obj = context.active_object
        if obj is None or obj.type != 'MESH':
            self.report({'WARNING'}, "Select a mesh to convert into a Component")
            return {'CANCELLED'}
        if context.mode == 'EDIT_MESH':
            bpy.ops.object.mode_set(mode='OBJECT')
        obj.name = self.component_name
        obj.data.name = f"{self.component_name}_Def"
        obj["skp_is_component"] = True
        obj["skp_is_group"] = False
        obj["skp_is_loose"] = False
        setup_container_material_slot(obj)
        loose_coll = bpy.data.collections.get(LOOSE_COLLECTION_NAME)
        if loose_coll and obj.name in loose_coll.objects:
            loose_coll.objects.unlink(obj)
            if obj.name not in context.scene.collection.objects:
                context.scene.collection.objects.link(obj)
        self.report({'INFO'}, f"Created Component '{obj.name}' (Alt+D or Move+Ctrl creates linked instances)")
        return {'FINISHED'}


class SKP_OT_explode_group(Operator):
    """Explode a SketchUp Group/Component back into editable loose geometry"""

    bl_idname = "skp.explode_group"
    bl_label = "Explode"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        obj = context.active_object
        if obj is None or obj.type != 'MESH':
            return {'CANCELLED'}
        if context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        if obj.data.users > 1:
            obj.data = obj.data.copy()
        obj["skp_is_group"] = False
        obj["skp_is_component"] = False
        obj["skp_is_loose"] = True
        bake_loose_transform_to_mesh(obj)
        loose_coll = _ensure_loose_collection(context.scene)
        if obj.name not in loose_coll.objects:
            loose_coll.objects.link(obj)
        if obj.name in context.scene.collection.objects:
            context.scene.collection.objects.unlink(obj)
        self.report({'INFO'}, f"Exploded '{obj.name}' into loose editable geometry")
        return {'FINISHED'}


class SKP_OT_divide_edge(Operator):
    """Divide selected edge(s) into N equal segments (SketchUp Divide)"""

    bl_idname = "skp.divide_edge"
    bl_label = "Divide Edge"
    bl_options = {'REGISTER', 'UNDO'}

    segments: bpy.props.IntProperty(name="Segments", default=2, min=2, max=64)

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self)

    def execute(self, context):
        obj = context.edit_object if context.mode == 'EDIT_MESH' else context.active_object
        if obj is None or obj.type != 'MESH':
            return {'CANCELLED'}
        bm, is_edit = _open_bm(obj)
        edges = [e for e in bm.edges if e.select] if is_edit else list(bm.edges)
        if not edges:
            if not is_edit:
                bm.free()
            self.report({'WARNING'}, "Select one or more edges to divide")
            return {'CANCELLED'}
        bmesh.ops.subdivide_edges(bm, edges=edges, cuts=self.segments - 1, use_grid_fill=False)
        _close_bm(obj, bm, is_edit)
        self.report({'INFO'}, f"Divided {len(edges)} edge(s) into {self.segments} segments")
        return {'FINISHED'}


def _delete_bmesh_selection(bm: bmesh.types.BMesh, *, face_mode_edit: bool = False) -> bool:
    """Shared SketchUp H4 face/edge deletion in BMesh (consistent across Object Mode LOOSE & Edit Mode).

    - Face-only selection (``sel_faces`` and no ``sel_edges``) OR Blender Face-select mode with a
      proper subset of faces selected: deletes ONLY the selected Virtual Faces, preserving surrounding
      boundary edges (SketchUp H4).
    - Edge or Face+Edge selection: deletes selected faces & non-bridge edges, cleans orphaned bridge edges
      and isolated vertices.
    - Always runs ``auto_heal_bridge_edges`` + ``auto_heal_collinear_verts`` and clears selection flags.
    """
    bm.faces.ensure_lookup_table()
    bm.edges.ensure_lookup_table()
    bm.verts.ensure_lookup_table()
    bridge_layer = get_bridge_edge_layer(bm, create=False)

    sel_faces = [f for f in bm.faces if f.is_valid and f.select and not f.hide]
    sel_edges = [
        e for e in bm.edges
        if e.is_valid and e.select and not e.hide and not is_bridge_edge_bm(e, bridge_layer)
    ]
    if not sel_faces and not sel_edges:
        return False

    face_only = bool(sel_faces and (not sel_edges or (face_mode_edit and len(sel_faces) < len(bm.faces))))
    if face_only:
        to_rem: set[bmesh.types.BMFace] = set()
        for f in sel_faces:
            to_rem.update(get_virtual_face(f, bridge_layer=bridge_layer))
        for f in list(to_rem):
            if f.is_valid:
                bm.faces.remove(f)
    else:
        for f in list(sel_faces):
            if f.is_valid:
                bm.faces.remove(f)
        for e in list(sel_edges):
            if e.is_valid:
                bm.edges.remove(e)
        # Clean orphaned artificial bridge edges left with 0 faces
        if bridge_layer is not None:
            for e in [e for e in bm.edges if e.is_valid and e[bridge_layer] != 0 and len(e.link_faces) == 0]:
                bm.edges.remove(e)
        for v in [v for v in bm.verts if v.is_valid and not v.link_edges]:
            bm.verts.remove(v)

    auto_heal_bridge_edges(bm)
    auto_heal_collinear_verts(bm, [v for v in bm.verts if v.is_valid and len(v.link_edges) == 2])
    for f in bm.faces:
        if f.is_valid:
            f.select = False
    for e in bm.edges:
        if e.is_valid:
            e.select = False
    for v in bm.verts:
        if v.is_valid:
            v.select = False
    return True


class SKP_OT_delete_selected(Operator):
    """Delete selected objects or faces/edges (Delete / Backspace) with SketchUp H4 hole & Auto-Heal"""

    bl_idname = "skp.delete_selected"
    bl_label = "Delete Selected"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        if context.mode == 'EDIT_MESH':
            edit_obj = context.edit_object
            if edit_obj and edit_obj.type == 'MESH':
                bm = bmesh.from_edit_mesh(edit_obj.data)
                sel_mode = tuple(context.tool_settings.mesh_select_mode)
                if _delete_bmesh_selection(bm, face_mode_edit=(sel_mode == (False, False, True))):
                    bmesh.update_edit_mesh(edit_obj.data, loop_triangles=True, destructive=True)
                else:
                    bpy.ops.mesh.delete(type='VERT')
            else:
                bpy.ops.mesh.delete(type='VERT')
        else:
            # Object Mode: delete partial sub-selection on LOOSE meshes (H4 face-only / edge delete),
            # and remove whole objects for Groups/Components or fully-selected LOOSE meshes.
            whole_delete: list[bpy.types.Object] = []
            for obj in list(context.selected_objects):
                if obj.type == 'MESH' and obj.data and is_loose_mesh(obj):
                    me = obj.data
                    n_p = len(me.polygons)
                    b_mask = get_bridge_edge_mask(me)
                    real_n_e = int(sum(1 for i in range(len(me.edges)) if not b_mask[i]))
                    sel_p_cnt = sum(1 for p in me.polygons if p.select)
                    sel_e_cnt = sum(1 for i, e in enumerate(me.edges) if e.select and not b_mask[i])
                    has_partial = (
                        (sel_p_cnt > 0 or sel_e_cnt > 0)
                        and not (sel_p_cnt == n_p and (real_n_e == 0 or sel_e_cnt >= real_n_e))
                    )
                    if has_partial:
                        p_sel_exact = [p.select for p in me.polygons]
                        e_sel_exact = [e.select for e in me.edges]
                        bm = bmesh.new()
                        bm.from_mesh(me)
                        # Blender's bm.from_mesh() flushes poly.select down to incident bm.edges!
                        # Restore the exact independent SketchUp face vs edge selection flags:
                        bm.faces.ensure_lookup_table()
                        bm.edges.ensure_lookup_table()
                        for i, f in enumerate(bm.faces):
                            if i < len(p_sel_exact):
                                f.select = p_sel_exact[i]
                        for i, e in enumerate(bm.edges):
                            if i < len(e_sel_exact):
                                e.select = e_sel_exact[i]
                        _delete_bmesh_selection(bm)
                        if len(bm.verts) == 0:
                            bm.free()
                            whole_delete.append(obj)
                        else:
                            bm.to_mesh(me)
                            bm.free()
                            me.update()
                            obj.select_set(False)
                            split_disconnected_loose_islands(context, obj)
                        continue
                whole_delete.append(obj)

            if whole_delete:
                for o in list(context.selected_objects):
                    if o not in whole_delete:
                        o.select_set(False)
                for o in whole_delete:
                    o.select_set(True)
                bpy.ops.object.delete(use_global=False)

        if context.window_manager:
            for win in context.window_manager.windows:
                for area in win.screen.areas:
                    if area.type == 'VIEW_3D':
                        area.tag_redraw()
        return {'FINISHED'}


def reverse_faces(obj: bpy.types.Object, face_indices: Optional[list[int]] = None) -> int:
    """SketchUp BF5 Reverse Faces: flip face normals (expanding Virtual Faces; front/back materials rotate)."""
    if obj is None or obj.type != 'MESH' or obj.data is None:
        return 0
    bm, is_edit = _open_bm(obj)
    bridge_layer = get_bridge_edge_layer(bm, create=False)
    if face_indices is not None:
        raw = [bm.faces[i] for i in face_indices if 0 <= i < len(bm.faces) and bm.faces[i].is_valid]
        expanded: list[bmesh.types.BMFace] = []
        seen: set[bmesh.types.BMFace] = set()
        for f in raw:
            for vf in get_virtual_face(f, bridge_layer=bridge_layer):
                if vf not in seen:
                    seen.add(vf)
                    expanded.append(vf)
        targets = expanded
    elif is_edit or (is_loose_mesh(obj) and any(f.select for f in bm.faces if f.is_valid and not f.hide)):
        raw = [f for f in bm.faces if f.is_valid and f.select and not f.hide]
        expanded = []
        seen = set()
        for f in raw:
            for vf in get_virtual_face(f, bridge_layer=bridge_layer):
                if vf not in seen:
                    seen.add(vf)
                    expanded.append(vf)
        targets = expanded
    else:
        targets = [f for f in bm.faces if f.is_valid and not f.hide]
    for f in targets:
        f.normal_flip()
        f.normal_update()
    if targets:
        _close_bm(obj, bm, is_edit)
    elif not is_edit:
        bm.free()
    return len(targets)


def orient_faces(obj: bpy.types.Object, seed_face_index: int = -1) -> int:
    """SketchUp BF5 Orient Faces: propagate the reference face's winding across its connected island."""
    if obj is None or obj.type != 'MESH' or obj.data is None:
        return 0
    bm, is_edit = _open_bm(obj)
    if len(bm.faces) == 0:
        if not is_edit:
            bm.free()
        return 0

    seed = None
    if 0 <= seed_face_index < len(bm.faces) and bm.faces[seed_face_index].is_valid:
        seed = bm.faces[seed_face_index]
    elif is_edit:
        if bm.faces.active and bm.faces.active.is_valid and bm.faces.active.select:
            seed = bm.faces.active
        else:
            seed = next((f for f in bm.faces if f.is_valid and f.select and not f.hide), None)
    else:
        seed = next((f for f in bm.faces if f.is_valid and f.select and not f.hide), None)
        if seed is None:
            seed = next((f for f in bm.faces if f.is_valid and not f.hide), None)

    if seed is None:
        if not is_edit:
            bm.free()
        return 0

    visited = {seed}
    queue = deque([seed])
    flipped = 0
    while queue:
        curr = queue.popleft()
        for l_curr in curr.loops:
            e = l_curr.edge
            if len(e.link_faces) != 2:
                continue
            nbr = e.link_faces[0] if e.link_faces[1] == curr else e.link_faces[1]
            if not nbr.is_valid or nbr.hide or nbr in visited:
                continue
            l_nbr = next((l for l in nbr.loops if l.edge == e), None)
            if l_nbr is not None and l_curr.vert == l_nbr.vert:
                nbr.normal_flip()
                nbr.normal_update()
                flipped += 1
            visited.add(nbr)
            queue.append(nbr)

    _close_bm(obj, bm, is_edit)
    return flipped


class SKP_OT_reverse_faces(Operator):
    """Reverse Faces — Flip selected face normals (front/back materials rotate with the normal)"""

    bl_idname = "skp.reverse_faces"
    bl_label = "Reverse Faces"
    bl_options = {'REGISTER', 'UNDO'}

    face_index: bpy.props.IntProperty(default=-1, options={'HIDDEN', 'SKIP_SAVE'})

    def execute(self, context):
        obj = context.edit_object if context.mode == 'EDIT_MESH' else context.active_object
        if obj is None or obj.type != 'MESH':
            self.report({'WARNING'}, "Select a face or mesh first")
            return {'CANCELLED'}
        indices = [self.face_index] if self.face_index >= 0 else None
        count = reverse_faces(obj, face_indices=indices)
        if count == 0:
            self.report({'WARNING'}, "No faces selected to reverse")
            return {'CANCELLED'}
        self.report({'INFO'}, f"Reversed {count} face(s)")
        return {'FINISHED'}


class SKP_OT_orient_faces(Operator):
    """Orient Faces — Match connected faces to the orientation of the active face"""

    bl_idname = "skp.orient_faces"
    bl_label = "Orient Faces"
    bl_options = {'REGISTER', 'UNDO'}

    face_index: bpy.props.IntProperty(default=-1, options={'HIDDEN', 'SKIP_SAVE'})

    def execute(self, context):
        obj = context.edit_object if context.mode == 'EDIT_MESH' else context.active_object
        if obj is None or obj.type != 'MESH':
            self.report({'WARNING'}, "Select a face or mesh first")
            return {'CANCELLED'}
        flipped = orient_faces(obj, seed_face_index=self.face_index)
        self.report({'INFO'}, f"Oriented faces ({flipped} flipped to match)")
        return {'FINISHED'}


class SKP_OT_clear_guides(Operator):
    """Delete all Tape Measure construction guides (Edit > Delete Guides)"""

    bl_idname = "skp.clear_guides"
    bl_label = "Delete Guides"

    def execute(self, context):
        OVERLAY_STATE.guides.clear()
        if context.area:
            context.area.tag_redraw()
        self.report({'INFO'}, "Cleared all construction guides")
        return {'FINISHED'}


CLASSES = (
    SKP_OT_make_group,
    SKP_OT_make_component,
    SKP_OT_explode_group,
    SKP_OT_divide_edge,
    SKP_OT_reverse_faces,
    SKP_OT_orient_faces,
    SKP_OT_delete_selected,
    SKP_OT_clear_guides,
)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
