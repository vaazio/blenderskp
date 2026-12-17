"""SketchUp 2027 Select tool (Space) — Unified Click/Drag handler, 1x/2x/3x Click,
exact Window (L->R solid #000000) vs Crossing (R->L dashed #000000) Box Select on both
loose geometry (faces & edges) and closed Groups/Components, Ctrl/Shift/Ctrl+Shift modifiers,
and enriched Right-Click Context Menu.
"""

from __future__ import annotations

import math
import time
from collections import deque
from typing import Optional

import bmesh
import bpy
import gpu
import numpy as np
from bpy.types import Operator
from bpy_extras import view3d_utils
from gpu_extras.batch import batch_for_shader
from mathutils import Vector

from .. import cursors, mode_manager
from . import edit_context
from ..vcb import OVERLAY_STATE
from .cad_geometry import get_bridge_edge_layer, get_virtual_face, is_bridge_edge_bm, is_loose_mesh
from .inference import _find_screen_snap, raycast_scene

_last_click = None  # (target_ptr_pair, monotonic_time, (x, y), obj_ptr_or_None, click_count, kind)
_CONTEXT_FACE_INDEX = -1
_MARQUEE_STATE: dict = {"active": False, "start": (0, 0), "end": (0, 0), "crossing": False}
_MARQUEE_HANDLE = None
_DRAG_THRESHOLD_PX = 4.0


# ---------------------------------------------------------------------------
# 2D Window / Crossing Geometry & Authentic SketchUp 2027 Marquee Drawing
# ---------------------------------------------------------------------------

def _seg_intersects_rect_2d(
    x0: float, y0: float, x1: float, y1: float,
    xmin: float, ymin: float, xmax: float, ymax: float,
) -> bool:
    """Liang-Barsky exact 2D segment-AABB intersection test."""
    dx = x1 - x0
    dy = y1 - y0
    t0, t1 = 0.0, 1.0
    for p, q in (
        (-dx, x0 - xmin),
        (dx, xmax - x0),
        (-dy, y0 - ymin),
        (dy, ymax - y0),
    ):
        if abs(p) < 1e-10:
            if q < 0.0:
                return False
        else:
            r = q / p
            if p < 0.0:
                if r > t1:
                    return False
                if r > t0:
                    t0 = r
            else:
                if r < t0:
                    return False
                if r < t1:
                    t1 = r
    return t0 <= t1


def _pt_in_rect(px: float, py: float, xmin: float, ymin: float, xmax: float, ymax: float) -> bool:
    return xmin <= px <= xmax and ymin <= py <= ymax


def _pt_in_poly_2d(px: float, py: float, poly: list[tuple[float, float]]) -> bool:
    """Standard odd-even ray-casting 2D point-in-polygon test."""
    n = len(poly)
    if n < 3:
        return False
    inside = False
    x1, y1 = poly[-1]
    for x2, y2 in poly:
        if (y1 > py) != (y2 > py):
            x_int = x1 + (py - y1) * (x2 - x1) / (y2 - y1)
            if px < x_int:
                inside = not inside
        x1, y1 = x2, y2
    return inside


def _face_2d_hit_box(
    pts: list[Optional[tuple[float, float]]],
    xmin: float, ymin: float, xmax: float, ymax: float,
    is_crossing: bool,
) -> bool:
    """Exact SketchUp 2027 PickHelper#window_pick polygon test:
    - Window (L->R): EVERY vertex of the polygon must project inside the box.
    - Crossing (R->L): ANY vertex inside, OR ANY edge intersects the box, OR
      box center / any box corner lies strictly inside the projected polygon!
    """
    if not pts or any(p is None for p in pts):
        return False
    if not is_crossing:
        return all(_pt_in_rect(p[0], p[1], xmin, ymin, xmax, ymax) for p in pts)
    if any(_pt_in_rect(p[0], p[1], xmin, ymin, xmax, ymax) for p in pts):
        return True
    n = len(pts)
    for i in range(n):
        ax, ay = pts[i]
        bx, by = pts[(i + 1) % n]
        if _seg_intersects_rect_2d(ax, ay, bx, by, xmin, ymin, xmax, ymax):
            return True
    cx = 0.5 * (xmin + xmax)
    cy = 0.5 * (ymin + ymax)
    return (
        _pt_in_poly_2d(cx, cy, pts)
        or _pt_in_poly_2d(xmin, ymin, pts)
        or _pt_in_poly_2d(xmax, ymin, pts)
        or _pt_in_poly_2d(xmax, ymax, pts)
        or _pt_in_poly_2d(xmin, ymax, pts)
    )


def _object_2d_aabb_overlaps(
    region, rv3d, obj: bpy.types.Object,
    xmin: float, ymin: float, xmax: float, ymax: float,
) -> bool:
    """Fast O(1) 2D bounding-box rejection test (only skips when all 8 corners are in front of camera)."""
    mw = obj.matrix_world
    xs, ys = [], []
    for c in obj.bound_box:
        p = view3d_utils.location_3d_to_region_2d(region, rv3d, mw @ Vector(c))
        if p is None:
            return True  # Partially behind camera -> fall through to exact test
        xs.append(p.x)
        ys.append(p.y)
    if not xs:
        return False
    return not (max(xs) < xmin or min(xs) > xmax or max(ys) < ymin or min(ys) > ymax)


def _draw_marquee_2d():
    """SketchUp 2027 exact selection marquee:
    - Window (L -> R): crisp 1px SOLID #000000 border, zero interior tint
    - Crossing (R -> L): crisp 1px DASHED #000000 border, zero interior tint
    """
    if not _MARQUEE_STATE["active"]:
        return
    ctx = bpy.context
    if not mode_manager.is_sketchup_context(ctx):
        return
    x0, y0 = _MARQUEE_STATE["start"]
    x1, y1 = _MARQUEE_STATE["end"]
    xmin, xmax = min(x0, x1), max(x0, x1)
    ymin, ymax = min(y0, y1), max(y0, y1)
    if xmax - xmin < 2 and ymax - ymin < 2:
        return

    shader = gpu.shader.from_builtin('UNIFORM_COLOR')
    gpu.state.blend_set('ALPHA')
    border = (0.0, 0.0, 0.0, 0.95)
    gpu.state.line_width_set(1.0)
    shader.bind()
    shader.uniform_float("color", border)

    if not _MARQUEE_STATE["crossing"]:
        # Window Selection (L -> R): solid #000000 1px rectangle
        segs = [
            (xmin, ymin), (xmax, ymin),
            (xmax, ymin), (xmax, ymax),
            (xmax, ymax), (xmin, ymax),
            (xmin, ymax), (xmin, ymin),
        ]
        batch_for_shader(shader, 'LINES', {"pos": segs}).draw(shader)
    else:
        # Crossing Selection (R -> L): dashed #000000 1px rectangle
        dash, gap = 5.0, 4.0
        segs = []
        for (ax, ay), (bx, by) in (
            ((xmin, ymin), (xmax, ymin)),
            ((xmax, ymin), (xmax, ymax)),
            ((xmax, ymax), (xmin, ymax)),
            ((xmin, ymax), (xmin, ymin)),
        ):
            dist = math.hypot(bx - ax, by - ay)
            if dist < 1e-3:
                continue
            ux, uy = (bx - ax) / dist, (by - ay) / dist
            pos = 0.0
            while pos < dist:
                p_end = min(dist, pos + dash)
                segs.append((ax + ux * pos, ay + uy * pos))
                segs.append((ax + ux * p_end, ay + uy * p_end))
                pos += dash + gap
        if segs:
            batch_for_shader(shader, 'LINES', {"pos": segs}).draw(shader)

    gpu.state.blend_set('NONE')


def _apply_modifier_state(current: bool, matched: bool, ctrl: bool, shift: bool) -> bool:
    """SketchUp selection modifier truth table:
    - None:       replace (matched)
    - Ctrl only:  Add (+) -> current or matched
    - Shift only: Toggle (+/-) -> (not current) if matched else current
    - Ctrl+Shift: Subtract (-) -> False if matched else current
    """
    if ctrl and shift:
        return False if matched else current
    if ctrl:
        return True if matched else current
    if shift:
        return (not current) if matched else current
    return matched


# ---------------------------------------------------------------------------
# Loose Mesh Sub-Element Selection Helpers (Object Mode == SketchUp top-level)
# ---------------------------------------------------------------------------

def clear_loose_subselection(context: bpy.types.Context, *, exclude_obj=None) -> None:
    """Clear poly/edge/vert sub-selection on all visible loose meshes in Object Mode."""
    for o in context.visible_objects:
        if o == exclude_obj or not is_loose_mesh(o) or o.data is None:
            continue
        me = o.data
        if len(me.polygons):
            me.polygons.foreach_set('select', np.zeros(len(me.polygons), dtype=bool))
        if len(me.edges):
            me.edges.foreach_set('select', np.zeros(len(me.edges), dtype=bool))
        if len(me.vertices):
            me.vertices.foreach_set('select', np.zeros(len(me.vertices), dtype=bool))


def set_all_loose_subselection(context: bpy.types.Context, action: str) -> None:
    """Sync Object Mode Select All / None / Inverse on both Groups/Components and Loose meshes."""
    for o in context.visible_objects:
        if o.hide_select or o.hide_viewport or o.type != 'MESH' or o.data is None:
            continue
        if not is_loose_mesh(o):
            if action == 'SELECT':
                o.select_set(True)
            elif action == 'DESELECT':
                o.select_set(False)
            elif action == 'INVERT':
                o.select_set(not o.select_get())
            continue

        me = o.data
        n_p, n_e, n_v = len(me.polygons), len(me.edges), len(me.vertices)
        b_mask = np.zeros(n_e, dtype=bool)
        if n_e > 0:
            b_attr = me.attributes.get('skp_bridge_edge')
            if b_attr and b_attr.domain == 'EDGE' and len(b_attr.data) == n_e:
                bv = np.empty(n_e, dtype=np.int32)
                b_attr.data.foreach_get('value', bv)
                b_mask = (bv != 0)

        if action == 'SELECT':
            if n_p:
                me.polygons.foreach_set('select', np.ones(n_p, dtype=bool))
            if n_e:
                me.edges.foreach_set('select', ~b_mask)
            if n_v:
                me.vertices.foreach_set('select', np.ones(n_v, dtype=bool))
            o.select_set(bool(n_p or n_e))
        elif action == 'DESELECT':
            if n_p:
                me.polygons.foreach_set('select', np.zeros(n_p, dtype=bool))
            if n_e:
                me.edges.foreach_set('select', np.zeros(n_e, dtype=bool))
            if n_v:
                me.vertices.foreach_set('select', np.zeros(n_v, dtype=bool))
            o.select_set(False)
        elif action == 'INVERT':
            p_sel = np.empty(n_p, dtype=bool)
            e_sel = np.empty(n_e, dtype=bool)
            if n_p:
                me.polygons.foreach_get('select', p_sel)
                p_sel = ~p_sel
                me.polygons.foreach_set('select', p_sel)
            if n_e:
                me.edges.foreach_get('select', e_sel)
                e_sel = (~e_sel) & (~b_mask)
                me.edges.foreach_set('select', e_sel)
            _sync_mesh_vert_sel(me, p_sel, e_sel)
            o.select_set(bool((n_p and p_sel.any()) or (n_e and e_sel.any())))


def _sync_mesh_vert_sel(me: bpy.types.Mesh, p_sel: np.ndarray, e_sel: np.ndarray) -> None:
    """Keep Mesh.vertices.select synced with selected polygons & edges without altering face/edge flags."""
    n_v = len(me.vertices)
    if n_v == 0:
        return
    v_sel = np.zeros(n_v, dtype=bool)
    if len(p_sel) and p_sel.any():
        for i in np.flatnonzero(p_sel):
            for vi in me.polygons[int(i)].vertices:
                v_sel[vi] = True
    if len(e_sel) and e_sel.any():
        e_idx = np.empty((len(me.edges), 2), dtype=np.int32)
        me.edges.foreach_get('vertices', e_idx.ravel())
        v_sel[e_idx[e_sel].ravel()] = True
    me.vertices.foreach_set('select', v_sel)


def _sync_bm_vert_sel(bm: bmesh.types.BMesh) -> None:
    """Keep bm.verts.select synced with selected faces & edges WITHOUT flushing face->edge selection!"""
    for v in bm.verts:
        v.select = False
    for f in bm.faces:
        if f.is_valid and f.select and not f.hide:
            for v in f.verts:
                v.select = True
    for e in bm.edges:
        if e.is_valid and e.select and not e.hide:
            e.verts[0].select = True
            e.verts[1].select = True


def _mesh_has_subselection(me: bpy.types.Mesh) -> bool:
    if len(me.polygons):
        p_sel = np.empty(len(me.polygons), dtype=bool)
        me.polygons.foreach_get('select', p_sel)
        if p_sel.any():
            return True
    if len(me.edges):
        e_sel = np.empty(len(me.edges), dtype=bool)
        me.edges.foreach_get('select', e_sel)
        if e_sel.any():
            return True
    return False


def _box_select_bmesh(
    bm: bmesh.types.BMesh,
    mw,
    region,
    rv3d,
    xmin: float, ymin: float, xmax: float, ymax: float,
    is_crossing: bool,
    ctrl: bool,
    shift: bool,
) -> int:
    """Evaluate exact SketchUp 2027 Window (L->R) / Crossing (R->L) on BMesh Virtual Faces & ALL non-bridge Edges.

    Matches live SketchUp 2027 PickHelper#window_pick:
    - Window (L->R): 1 full edge + partial face -> 0 faces, 1 edge.
    - Window (L->R): full face -> 1 face, 4 edges.
    - Crossing (R->L): box strictly inside face -> 1 face, 0 edges.
    - Crossing (R->L): box crossing 1 edge of face -> 1 face, 1 edge.
    - Crossing (R->L): box enclosing 1 corner vertex -> 1 face, 2 edges.
    """
    bm.verts.ensure_lookup_table()
    bm.edges.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    bridge_layer = get_bridge_edge_layer(bm, create=False)

    proj: dict[bmesh.types.BMVert, Optional[tuple[float, float]]] = {}
    for v in bm.verts:
        if not v.hide:
            p = view3d_utils.location_3d_to_region_2d(region, rv3d, mw @ v.co)
            proj[v] = (p.x, p.y) if p is not None else None

    matched_count = 0
    seen_vf: set[bmesh.types.BMFace] = set()
    for f in bm.faces:
        if f.hide or f in seen_vf:
            continue
        vfaces = get_virtual_face(f, bridge_layer=bridge_layer)
        seen_vf.update(vfaces)
        if not is_crossing:
            all_pts = [proj.get(v) for vf in vfaces for v in vf.verts]
            matched = bool(all_pts) and (not any(p is None for p in all_pts)) and all(
                _pt_in_rect(p[0], p[1], xmin, ymin, xmax, ymax) for p in all_pts
            )
        else:
            matched = False
            for vf in vfaces:
                pts = [proj.get(v) for v in vf.verts]
                if _face_2d_hit_box(pts, xmin, ymin, xmax, ymax, is_crossing=True):
                    matched = True
                    break
        if matched:
            matched_count += 1
        cur_sel = all(vf.select for vf in vfaces)
        new_sel = _apply_modifier_state(cur_sel, matched, ctrl, shift)
        for vf in vfaces:
            vf.select = new_sel

    # Evaluate EVERY non-hidden, non-bridge edge independently (including edges bordering faces!)
    for e in bm.edges:
        if e.hide or is_bridge_edge_bm(e, bridge_layer):
            e.select = False
            continue
        p0, p1 = proj.get(e.verts[0]), proj.get(e.verts[1])
        if p0 is None or p1 is None:
            matched = False
        elif not is_crossing:
            matched = (
                _pt_in_rect(p0[0], p0[1], xmin, ymin, xmax, ymax)
                and _pt_in_rect(p1[0], p1[1], xmin, ymin, xmax, ymax)
            )
        else:
            matched = _seg_intersects_rect_2d(p0[0], p0[1], p1[0], p1[1], xmin, ymin, xmax, ymax)
        if matched:
            matched_count += 1
        e.select = _apply_modifier_state(e.select, matched, ctrl, shift)

    _sync_bm_vert_sel(bm)
    return matched_count


def _box_select_loose_object(
    obj: bpy.types.Object,
    region,
    rv3d,
    xmin: float, ymin: float, xmax: float, ymax: float,
    is_crossing: bool,
    ctrl: bool,
    shift: bool,
) -> tuple[int, bool]:
    """Run exact Window/Crossing selection directly on a LOOSE mesh's polygons & edges in Object Mode."""
    me = obj.data
    n_p, n_e = len(me.polygons), len(me.edges)
    if n_p == 0 and n_e == 0:
        obj.select_set(False)
        return 0, False

    # Fast 2D AABB reject when marquee completely misses this loose island
    if not _object_2d_aabb_overlaps(region, rv3d, obj, xmin, ymin, xmax, ymax):
        if not ctrl and not shift:
            if n_p:
                me.polygons.foreach_set('select', np.zeros(n_p, dtype=bool))
            if n_e:
                me.edges.foreach_set('select', np.zeros(n_e, dtype=bool))
            if len(me.vertices):
                me.vertices.foreach_set('select', np.zeros(len(me.vertices), dtype=bool))
            obj.select_set(False)
            return 0, False
        return 0, obj.select_get()

    p_sel_exact = [p.select for p in me.polygons]
    e_sel_exact = [e.select for e in me.edges]
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.faces.ensure_lookup_table()
    bm.edges.ensure_lookup_table()
    for i, f in enumerate(bm.faces):
        if i < len(p_sel_exact):
            f.select = p_sel_exact[i]
    for i, e in enumerate(bm.edges):
        if i < len(e_sel_exact):
            e.select = e_sel_exact[i]
    matched = _box_select_bmesh(bm, obj.matrix_world, region, rv3d, xmin, ymin, xmax, ymax, is_crossing, ctrl, shift)

    # Write ONLY selection flags back onto me (zero mesh rebuild!)
    p_sel = np.array([f.select for f in bm.faces], dtype=bool)
    e_sel = np.array([e.select for e in bm.edges], dtype=bool)
    v_sel = np.array([v.select for v in bm.verts], dtype=bool)
    bm.free()

    if n_p == len(p_sel) and n_p > 0:
        me.polygons.foreach_set('select', p_sel)
    if n_e == len(e_sel) and n_e > 0:
        me.edges.foreach_set('select', e_sel)
    if len(me.vertices) == len(v_sel) and len(v_sel) > 0:
        me.vertices.foreach_set('select', v_sel)

    any_sel = bool((n_p > 0 and p_sel.any()) or (n_e > 0 and e_sel.any()))
    obj.select_set(any_sel)
    return matched, any_sel


def _box_hit_container_object(
    obj: bpy.types.Object,
    region,
    rv3d,
    xmin: float, ymin: float, xmax: float, ymax: float,
    is_crossing: bool,
) -> bool:
    """Exact SketchUp 2027 Window / Crossing hit test on a closed Group or Component:
    - Window (L->R): ALL mesh vertices must project inside the box.
    - Crossing (R->L): tests real internal vertices, edges, AND projected polygons
      (NEVER accepts an empty AABB corner of an L-shaped Group!).
    """
    if not _object_2d_aabb_overlaps(region, rv3d, obj, xmin, ymin, xmax, ymax):
        return False

    mw = obj.matrix_world
    me = obj.data if obj.type == 'MESH' else None
    if me is None or len(me.vertices) == 0 or len(me.vertices) > 50000:
        pts_w = [mw @ Vector(c) for c in obj.bound_box]
        pts_2d = [view3d_utils.location_3d_to_region_2d(region, rv3d, pw) for pw in pts_w]
        valid = [p for p in pts_2d if p is not None]
        if not valid:
            return False
        if not is_crossing:
            return len(valid) == len(pts_2d) and all(_pt_in_rect(p.x, p.y, xmin, ymin, xmax, ymax) for p in valid)
        if any(_pt_in_rect(p.x, p.y, xmin, ymin, xmax, ymax) for p in valid):
            return True
        edges_bb = (
            (0, 1), (1, 2), (2, 3), (3, 0),
            (4, 5), (5, 6), (6, 7), (7, 4),
            (0, 4), (1, 5), (2, 6), (3, 7),
        )
        return any(
            pts_2d[i] is not None and pts_2d[j] is not None
            and _seg_intersects_rect_2d(pts_2d[i].x, pts_2d[i].y, pts_2d[j].x, pts_2d[j].y, xmin, ymin, xmax, ymax)
            for i, j in edges_bb
        )

    pts_2d: list[Optional[tuple[float, float]]] = []
    for v in me.vertices:
        p = view3d_utils.location_3d_to_region_2d(region, rv3d, mw @ v.co)
        pts_2d.append((p.x, p.y) if p is not None else None)

    if not is_crossing:
        # Window (L -> R): EVERY vertex of the Group/Component must lie inside the box
        return bool(pts_2d) and all(
            p is not None and _pt_in_rect(p[0], p[1], xmin, ymin, xmax, ymax)
            for p in pts_2d
        )

    # Crossing (R -> L):
    # 1. Any real vertex inside the box
    for p in pts_2d:
        if p is not None and _pt_in_rect(p[0], p[1], xmin, ymin, xmax, ymax):
            return True

    # 2. Any real non-bridge edge intersects the box
    n_edges = len(me.edges)
    b_attr = me.attributes.get('skp_bridge_edge')
    b_vals = None
    if b_attr and b_attr.domain == 'EDGE' and len(b_attr.data) == n_edges:
        b_vals = np.empty(n_edges, dtype=np.int32)
        b_attr.data.foreach_get('value', b_vals)

    for idx, e in enumerate(me.edges):
        if b_vals is not None and b_vals[idx] != 0:
            continue
        p0, p1 = pts_2d[e.vertices[0]], pts_2d[e.vertices[1]]
        if p0 is not None and p1 is not None:
            if _seg_intersects_rect_2d(p0[0], p0[1], p1[0], p1[1], xmin, ymin, xmax, ymax):
                return True

    # 3. Box center or any corner lies strictly inside a projected real face of the Group/Component
    cx = 0.5 * (xmin + xmax)
    cy = 0.5 * (ymin + ymax)
    probes = ((cx, cy), (xmin, ymin), (xmax, ymin), (xmax, ymax), (xmin, ymax))
    for poly in me.polygons:
        poly_pts = [pts_2d[vi] for vi in poly.vertices]
        if len(poly_pts) < 3 or any(p is None for p in poly_pts):
            continue
        for px, py in probes:
            if _pt_in_poly_2d(px, py, poly_pts):
                return True
    return False


def apply_box_selection(
    context: bpy.types.Context,
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    *,
    crossing: Optional[bool] = None,
    ctrl: bool = False,
    shift: bool = False,
) -> int:
    """Execute SketchUp 2027 Window (L->R) or Crossing (R->L) box selection and return matched count."""
    region = context.region
    rv3d = context.region_data
    if region is None or rv3d is None:
        return 0
    is_crossing = (x1 < x0) if crossing is None else bool(crossing)
    xmin, xmax = min(x0, x1), max(x0, x1)
    ymin, ymax = min(y0, y1), max(y0, y1)

    if context.mode == 'EDIT_MESH' and context.edit_object and context.edit_object.type == 'MESH':
        obj = context.edit_object
        bm = bmesh.from_edit_mesh(obj.data)
        matched_count = _box_select_bmesh(
            bm, obj.matrix_world, region, rv3d, xmin, ymin, xmax, ymax, is_crossing, ctrl, shift
        )
        bmesh.update_edit_mesh(obj.data, loop_triangles=False, destructive=False)
        return matched_count

    # OBJECT mode: evaluate Closed Groups/Components as containers AND Loose Meshes at face/edge level!
    matched_count = 0
    last_selected = None
    for obj in list(context.visible_objects):
        if obj.hide_select or obj.hide_viewport:
            continue
        if is_loose_mesh(obj) and obj.data is not None:
            m_cnt, any_sel = _box_select_loose_object(
                obj, region, rv3d, xmin, ymin, xmax, ymax, is_crossing, ctrl, shift
            )
            matched_count += m_cnt
            if any_sel and m_cnt > 0:
                last_selected = obj
            continue

        matched = _box_hit_container_object(obj, region, rv3d, xmin, ymin, xmax, ymax, is_crossing)
        if matched:
            matched_count += 1
        new_sel = _apply_modifier_state(obj.select_get(), matched, ctrl, shift)
        obj.select_set(new_sel)
        if new_sel and matched:
            last_selected = obj

    if last_selected is not None:
        context.view_layer.objects.active = last_selected
    return matched_count


# ---------------------------------------------------------------------------
# Click Selection & Connected Helpers (1x / 2x / 3x Click)
# ---------------------------------------------------------------------------

def _select_connected(vertices, state: bool = True, bridge_layer=None):
    pending = list(vertices)
    visited = set(pending)
    while pending:
        vertex = pending.pop()
        for edge in vertex.link_edges:
            if edge.hide:
                continue
            if bridge_layer is None or edge[bridge_layer] == 0:
                edge.select = state
            other = edge.other_vert(vertex)
            if other not in visited:
                visited.add(other)
                pending.append(other)
        for neighbor in vertex.link_faces:
            if not neighbor.hide:
                neighbor.select = state


def _select_face(obj, index, linked, *, ctrl: bool = False, shift: bool = False):
    """Legacy-compatible Edit Mode face selector (used by tests & double-click Group entry)."""
    bm = bmesh.from_edit_mesh(obj.data)
    bm.faces.ensure_lookup_table()
    if not 0 <= index < len(bm.faces) or bm.faces[index].hide:
        return False
    face = bm.faces[index]
    bridge_layer = get_bridge_edge_layer(bm, create=False)
    vfaces = get_virtual_face(face, bridge_layer=bridge_layer)
    if not ctrl and not shift:
        bpy.ops.mesh.select_all(action='DESELECT')
    target_state = _apply_modifier_state(face.select, True, ctrl, shift)
    for vf in vfaces:
        vf.select_set(target_state)
    if target_state:
        bm.faces.active = face
    if linked:
        _select_connected([v for vf in vfaces for v in vf.verts], state=target_state, bridge_layer=bridge_layer)
        _sync_bm_vert_sel(bm)
    bmesh.update_edit_mesh(obj.data, loop_triangles=False, destructive=False)
    return True


def _apply_click_on_bmesh(
    bm: bmesh.types.BMesh,
    *,
    kind: str,
    index: int,
    click_count: int,
    ctrl: bool,
    shift: bool,
) -> bool:
    """Authentic SketchUp 2027 1x/2x/3x click semantics on a BMesh (works for both Edit Mode and Loose Object Mode):
    - Face 1x: Virtual Face ONLY (0 edges selected -> pure #0001FF stipple, black edges!)
    - Face 2x: Virtual Face + its non-bridge boundary edges
    - Face 3x: All connected faces & non-bridge edges
    - Edge 1x: Edge ONLY (0 faces selected -> pure #0001FF 2.2px edge!)
    - Edge 2x: Edge + its adjacent Virtual Faces
    - Edge 3x: All connected faces & non-bridge edges
    """
    bm.verts.ensure_lookup_table()
    bm.edges.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    bridge_layer = get_bridge_edge_layer(bm, create=False)

    if not ctrl and not shift:
        for f in bm.faces:
            f.select = False
        for e in bm.edges:
            e.select = False
        for v in bm.verts:
            v.select = False

    if kind == 'EDGE':
        if not (0 <= index < len(bm.edges)) or bm.edges[index].hide:
            return False
        edge = bm.edges[index]
        if is_bridge_edge_bm(edge, bridge_layer):
            return False
        target_state = _apply_modifier_state(edge.select, True, ctrl, shift) if click_count == 1 else (
            False if (ctrl and shift) else True
        )
        edge.select = target_state
        if click_count == 2:
            for lf in edge.link_faces:
                if not lf.hide:
                    for vf in get_virtual_face(lf, bridge_layer=bridge_layer):
                        vf.select = target_state
        elif click_count >= 3:
            _select_connected(edge.verts, state=target_state, bridge_layer=bridge_layer)
        _sync_bm_vert_sel(bm)
        return True

    # kind == 'FACE'
    if not (0 <= index < len(bm.faces)) or bm.faces[index].hide:
        return False
    face = bm.faces[index]
    vfaces = get_virtual_face(face, bridge_layer=bridge_layer)
    cur_sel = all(vf.select for vf in vfaces)
    target_state = _apply_modifier_state(cur_sel, True, ctrl, shift) if click_count == 1 else (
        False if (ctrl and shift) else True
    )
    for vf in vfaces:
        vf.select = target_state
    if target_state:
        bm.faces.active = face
    if click_count == 2:
        vset = set(vfaces)
        for vf in vfaces:
            for e in vf.edges:
                if e.hide or is_bridge_edge_bm(e, bridge_layer):
                    continue
                # True boundary edge of the Virtual Face
                if sum(1 for lf in e.link_faces if lf.is_valid and lf in vset) == 1:
                    e.select = target_state
    elif click_count >= 3:
        _select_connected([v for vf in vfaces for v in vf.verts], state=target_state, bridge_layer=bridge_layer)
    _sync_bm_vert_sel(bm)
    return True


def _click_loose_object(
    context: bpy.types.Context,
    obj: bpy.types.Object,
    *,
    kind: str,
    index: int,
    click_count: int,
    ctrl: bool,
    shift: bool,
) -> bool:
    """Apply 1x/2x/3x click directly to a LOOSE mesh in Object Mode without forcing Edit Mode."""
    me = obj.data
    if me is None:
        return False
    if not ctrl and not shift:
        for o in list(context.selected_objects):
            if o != obj:
                o.select_set(False)
        clear_loose_subselection(context, exclude_obj=obj)

    p_sel_exact = [p.select for p in me.polygons]
    e_sel_exact = [e.select for e in me.edges]
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.faces.ensure_lookup_table()
    bm.edges.ensure_lookup_table()
    for i, f in enumerate(bm.faces):
        if i < len(p_sel_exact):
            f.select = p_sel_exact[i]
    for i, e in enumerate(bm.edges):
        if i < len(e_sel_exact):
            e.select = e_sel_exact[i]
    ok = _apply_click_on_bmesh(bm, kind=kind, index=index, click_count=click_count, ctrl=ctrl, shift=shift)
    if not ok:
        bm.free()
        return False

    p_sel = np.array([f.select for f in bm.faces], dtype=bool)
    e_sel = np.array([e.select for e in bm.edges], dtype=bool)
    v_sel = np.array([v.select for v in bm.verts], dtype=bool)
    bm.free()

    if len(me.polygons) == len(p_sel) and len(p_sel) > 0:
        me.polygons.foreach_set('select', p_sel)
    if len(me.edges) == len(e_sel) and len(e_sel) > 0:
        me.edges.foreach_set('select', e_sel)
    if len(me.vertices) == len(v_sel) and len(v_sel) > 0:
        me.vertices.foreach_set('select', v_sel)

    any_sel = bool((len(p_sel) and p_sel.any()) or (len(e_sel) and e_sel.any()))
    obj.select_set(any_sel)
    if any_sel:
        context.view_layer.objects.active = obj
    return True


def _exit_edit():
    global _last_click
    _last_click = None
    edit_context.leave(bpy.context)
    OVERLAY_STATE.clear_preview()
    return {'FINISHED'}


class SKP_OT_exit_edit_context(Operator):
    """Leave the current group or mesh while Select is active"""

    bl_idname = "skp.exit_edit_context"
    bl_label = "Exit Edit Context"

    @classmethod
    def poll(cls, context):
        return (context.mode == 'EDIT_MESH' and mode_manager.is_sketchup_context(context)
                and context.scene.skp.active_tool == 'SELECT'
                and context.area is not None and context.area.type == 'VIEW_3D')

    def execute(self, context):
        return _exit_edit()


class SKP_OT_box_select(Operator):
    """SketchUp Window (L->R solid) vs Crossing (R->L dashed) Box Selection with Ctrl/Shift modifiers"""

    bl_idname = "skp.box_select"
    bl_label = "SketchUp Box Select"
    bl_options = {'UNDO', 'INTERNAL'}

    @classmethod
    def poll(cls, context):
        return (context.mode in {'OBJECT', 'EDIT_MESH'} and context.region
                and context.region.type == 'WINDOW' and context.region_data is not None
                and context.scene.skp.active_tool == 'SELECT'
                and mode_manager.is_sketchup_context(context))

    def invoke(self, context, event):
        from ..ui.toolbar import route
        if route(context, event):
            return {'FINISHED'}
        xy = (event.mouse_region_x, event.mouse_region_y)
        self.start = xy
        _MARQUEE_STATE["active"] = True
        _MARQUEE_STATE["start"] = xy
        _MARQUEE_STATE["end"] = xy
        _MARQUEE_STATE["crossing"] = False
        cursors.update_pointer(context, event, in_canvas=True)
        context.window_manager.modal_handler_add(self)
        if context.area:
            context.area.tag_redraw()
        return {'RUNNING_MODAL'}

    def _clear(self, context):
        _MARQUEE_STATE["active"] = False
        if context.area:
            context.area.tag_redraw()

    def modal(self, context, event):
        cursors.update_pointer(context, event, in_canvas=True)
        xy = (event.mouse_region_x, event.mouse_region_y)
        if event.type == 'MOUSEMOVE':
            _MARQUEE_STATE["end"] = xy
            _MARQUEE_STATE["crossing"] = (xy[0] < self.start[0])
            if context.area:
                context.area.tag_redraw()
            return {'RUNNING_MODAL'}
        if event.type == 'LEFTMOUSE' and event.value == 'RELEASE':
            self._clear(context)
            apply_box_selection(
                context,
                self.start[0], self.start[1], xy[0], xy[1],
                crossing=(xy[0] < self.start[0]),
                ctrl=bool(event.ctrl),
                shift=bool(event.shift),
            )
            if context.area:
                context.area.tag_redraw()
            return {'FINISHED'}
        if event.type in {'RIGHTMOUSE', 'ESC', 'WINDOW_DEACTIVATE'}:
            self._clear(context)
            return {'CANCELLED'}
        return {'RUNNING_MODAL'}


class SKP_OT_select_click(Operator):
    """Unified SketchUp 2027 Select: Click (1x/2x/3x) OR Drag L->R Window / R->L Crossing (Ctrl=Add, Shift=Toggle, Ctrl+Shift=Subtract)"""

    bl_idname = "skp.select_click"
    bl_label = "Select SketchUp Geometry"
    bl_options = {'UNDO', 'INTERNAL'}

    @classmethod
    def poll(cls, context):
        return (context.mode in {'OBJECT', 'EDIT_MESH'} and context.region
                and context.region.type == 'WINDOW' and context.region_data is not None
                and context.scene.skp.active_tool == 'SELECT'
                and mode_manager.is_sketchup_context(context))

    def _clear_marquee(self, context):
        _MARQUEE_STATE["active"] = False
        if context.area:
            context.area.tag_redraw()

    def _handle_click(self, context, xy: tuple[int, int], now: float, ctrl: bool, shift: bool):
        global _last_click
        previous = _last_click
        _last_click = None

        target = (context.window.as_pointer(), context.area.as_pointer())
        dc_sec = max(0.30, context.preferences.inputs.mouse_double_click_time / 1000.0)
        is_repeat = (
            previous is not None
            and previous[0] == target
            and (now - previous[1]) <= dc_sec
            and ((previous[2][0] - xy[0]) ** 2 + (previous[2][1] - xy[1]) ** 2) <= 49
        )
        click_count = min(3, previous[4] + 1) if is_repeat else 1

        hit, _, _, fidx, obj, *_ = raycast_scene(context, xy)
        edge_hit = _find_screen_snap(context, xy, pixel_radius=6)
        edge_target = bool(
            edge_hit is not None
            and edge_hit.edge_index >= 0
            and edge_hit.obj is not None
            and edge_hit.obj.type == 'MESH'
            and not edge_hit.obj.get("skp_is_group")
            and not edge_hit.obj.get("skp_is_component")
        )
        # In Edit Mode, allow edge snap on the active edit_object even if it is a Group/Component
        if (
            not edge_target
            and context.mode == 'EDIT_MESH'
            and edge_hit is not None
            and edge_hit.edge_index >= 0
            and edge_hit.obj == context.edit_object
        ):
            edge_target = True

        # A ray can hit a nested mesh before its outer container.
        picked = obj if hit else edge_hit.obj if edge_target else None
        current = context.edit_object if context.mode == 'EDIT_MESH' else None
        closed = edit_context.boundary(picked, current)
        if closed is not None and (current is not None or closed != picked):
            if not edit_context.can_open(context, closed):
                return
            repeated = is_repeat and previous[3] == closed.as_pointer() and previous[5] == 'CONTAINER'
            if repeated and not (ctrl or shift):
                edit_context.enter(context, closed)
                return
            if current is None:
                if not ctrl and not shift:
                    for selected in list(context.selected_objects):
                        selected.select_set(False)
                    clear_loose_subselection(context)
                closed.select_set(_apply_modifier_state(closed.select_get(), True, ctrl, shift))
                if closed.select_get():
                    context.view_layer.objects.active = closed
            else:
                closed.select_set(True)
            _last_click = (target, now, xy, closed.as_pointer(), 1, 'CONTAINER')
            return

        # --- EDIT MODE ---
        if context.mode == 'EDIT_MESH':
            edit_obj = context.edit_object
            hit_edit = (hit and obj == edit_obj and fidx >= 0)
            edge_edit = (edge_target and edge_hit.obj == edit_obj)
            if not hit_edit and not edge_edit:
                if not ctrl and not shift:
                    _exit_edit()
                return

            bm = bmesh.from_edit_mesh(edit_obj.data)
            if edge_edit and (not hit_edit or (previous and is_repeat and previous[5] == 'EDGE') or edge_hit.kind in {'ENDPOINT', 'MIDPOINT', 'EDGE'}):
                # Prefer edge pick when cursor is directly on an edge (within 6px)
                kind = 'EDGE'
                idx = edge_hit.edge_index
                # If user already started double/triple-clicking on a face right near an edge, stay on FACE
                if is_repeat and previous and previous[5] == 'FACE' and hit_edit:
                    kind = 'FACE'
                    idx = fidx
            else:
                kind = 'FACE'
                idx = fidx

            if _apply_click_on_bmesh(bm, kind=kind, index=idx, click_count=click_count, ctrl=ctrl, shift=shift):
                bmesh.update_edit_mesh(edit_obj.data, loop_triangles=False, destructive=False)
                _last_click = (target, now, xy, edit_obj.as_pointer(), click_count, kind)
            return

        # --- OBJECT MODE ---
        # Empty space click
        if not hit and not edge_target:
            if not ctrl and not shift:
                for o in list(context.selected_objects):
                    o.select_set(False)
                clear_loose_subselection(context)
            return

        # Decide whether edge snap or face hit wins
        if edge_target and (not hit or obj == edge_hit.obj or is_loose_mesh(edge_hit.obj)):
            # If user hit a closed Group in front, don't let a loose edge behind steal focus
            if not (hit and obj is not None and (obj.get("skp_is_group") or obj.get("skp_is_component")) and obj != edge_hit.obj):
                target_obj = edge_hit.obj
                if is_loose_mesh(target_obj):
                    # If repeating a FACE click on the same object, keep kind='FACE'
                    if is_repeat and previous and previous[3] == target_obj.as_pointer() and previous[5] == 'FACE' and hit and obj == target_obj and fidx >= 0:
                        if _click_loose_object(context, target_obj, kind='FACE', index=fidx, click_count=click_count, ctrl=ctrl, shift=shift):
                            _last_click = (target, now, xy, target_obj.as_pointer(), click_count, 'FACE')
                        return
                    if _click_loose_object(context, target_obj, kind='EDGE', index=edge_hit.edge_index, click_count=click_count, ctrl=ctrl, shift=shift):
                        _last_click = (target, now, xy, target_obj.as_pointer(), click_count, 'EDGE')
                    return

        if not hit or obj is None or obj.hide_select or not obj.visible_get(viewport=context.space_data):
            return

        is_container = bool(obj.get("skp_is_group") or obj.get("skp_is_component"))

        # Closed Group / Component in Object Mode
        if is_container or obj.type != 'MESH':
            if (click_count >= 2 and previous[3] == obj.as_pointer()
                    and edit_context.can_open(context, obj)):
                # 2x click enters Group/Component Edit Mode!
                clear_loose_subselection(context)
                edit_context.enter(context, obj)
                bm = bmesh.from_edit_mesh(obj.data)
                if fidx >= 0:
                    _apply_click_on_bmesh(bm, kind='FACE', index=fidx, click_count=1, ctrl=False, shift=False)
                    bmesh.update_edit_mesh(obj.data, loop_triangles=False, destructive=False)
                _last_click = (target, now, xy, obj.as_pointer(), 2, 'FACE')
                return

            # 1x click selects container (Group/Component)
            if not ctrl and not shift:
                for o in list(context.selected_objects):
                    o.select_set(False)
                clear_loose_subselection(context)
                obj.select_set(True)
                context.view_layer.objects.active = obj
            else:
                new_s = _apply_modifier_state(obj.select_get(), True, ctrl, shift)
                obj.select_set(new_s)
                if new_s:
                    context.view_layer.objects.active = obj
            _last_click = (target, now, xy, obj.as_pointer(), 1, 'CONTAINER')
            return

        # LOOSE mesh face click in Object Mode (never forces Edit Mode!)
        if fidx >= 0:
            if _click_loose_object(context, obj, kind='FACE', index=fidx, click_count=click_count, ctrl=ctrl, shift=shift):
                _last_click = (target, now, xy, obj.as_pointer(), click_count, 'FACE')

    def invoke(self, context, event):
        from ..ui.toolbar import route
        result = route(context, event)
        if result:
            return result
        cursors.update_pointer(context, event, in_canvas=True)
        self._start_xy = (event.mouse_region_x, event.mouse_region_y)
        self._ctrl = bool(event.ctrl)
        self._shift = bool(event.shift)
        self._press_time = time.monotonic()
        self._dragging = False
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def modal(self, context, event):
        cursors.update_pointer(context, event, in_canvas=True)
        xy = (event.mouse_region_x, event.mouse_region_y)

        if event.type == 'MOUSEMOVE':
            if not self._dragging:
                if math.hypot(xy[0] - self._start_xy[0], xy[1] - self._start_xy[1]) >= _DRAG_THRESHOLD_PX:
                    self._dragging = True
                    _MARQUEE_STATE["active"] = True
                    _MARQUEE_STATE["start"] = self._start_xy
            if self._dragging:
                _MARQUEE_STATE["end"] = xy
                _MARQUEE_STATE["crossing"] = (xy[0] < self._start_xy[0])
                if context.area:
                    context.area.tag_redraw()
            return {'RUNNING_MODAL'}

        if event.type == 'LEFTMOUSE' and event.value == 'RELEASE':
            if self._dragging:
                self._clear_marquee(context)
                apply_box_selection(
                    context,
                    self._start_xy[0], self._start_xy[1], xy[0], xy[1],
                    crossing=(xy[0] < self._start_xy[0]),
                    ctrl=bool(event.ctrl),
                    shift=bool(event.shift),
                )
            else:
                self._handle_click(
                    context,
                    self._start_xy,
                    self._press_time,
                    ctrl=bool(self._ctrl or event.ctrl),
                    shift=bool(self._shift or event.shift),
                )
            if context.area:
                context.area.tag_redraw()
            return {'FINISHED'}

        if event.type in {'RIGHTMOUSE', 'ESC'} and event.value == 'PRESS':
            self._clear_marquee(context)
            return {'CANCELLED'}
        if event.type == 'WINDOW_DEACTIVATE':
            self._clear_marquee(context)
            return {'CANCELLED'}
        return {'RUNNING_MODAL'}


class SKP_OT_tool_select(Operator):
    """Select Tool (Space) — Click to select, drag L->R (Window) or R->L (Crossing), Double-click to edit"""

    bl_idname = "skp.tool_select"
    bl_label = "Select (Space)"

    @classmethod
    def poll(cls, context):
        return mode_manager.is_sketchup_context(context) and context.area is not None and context.area.type == 'VIEW_3D'

    def execute(self, context):
        OVERLAY_STATE.clear_preview()
        skp = context.scene.skp
        skp.active_tool = "SELECT"
        skp.vcb_label = "Measurements"
        skp.vcb_value = ""
        skp.vcb_buffer = ""
        skp.vcb_hint = "Select objects. Shift to extend select. Drag mouse to select multiple."
        try:
            bpy.ops.wm.tool_set_by_id(name="builtin.select_box")
        except Exception:
            pass
        if context.area:
            context.area.tag_redraw()
        return {'FINISHED'}


# ---------------------------------------------------------------------------
# Context Menu Extra Actions (Make Unique, Flip Along, Lock/Unlock)
# ---------------------------------------------------------------------------

class SKP_OT_make_unique(Operator):
    """Make Unique — Break link so this Component instance has its own independent definition"""

    bl_idname = "skp.make_unique"
    bl_label = "Make Unique"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        obj = context.active_object
        if obj is None or obj.type != 'MESH' or obj.data.users <= 1:
            return {'CANCELLED'}
        obj.data = obj.data.copy()
        obj.data.name = f"{obj.name}_Unique"
        self.report({'INFO'}, f"Made '{obj.name}' unique")
        return {'FINISHED'}


class SKP_OT_flip_along(Operator):
    """Flip Along — Mirror active selection along Red (X), Green (Y), or Blue (Z) axis"""

    bl_idname = "skp.flip_along"
    bl_label = "Flip Along"
    bl_options = {'REGISTER', 'UNDO'}

    axis: bpy.props.EnumProperty(
        items=[('X', "Red (X)", ""), ('Y', "Green (Y)", ""), ('Z', "Blue (Z)", "")],
        default='X',
    )

    def execute(self, context):
        idx = {'X': 0, 'Y': 1, 'Z': 2}[self.axis]
        if context.mode == 'EDIT_MESH' and context.edit_object:
            bm = bmesh.from_edit_mesh(context.edit_object.data)
            sel_v = [v for v in bm.verts if v.select]
            if not sel_v:
                return {'CANCELLED'}
            center = sum((v.co for v in sel_v), Vector()) / len(sel_v)
            for v in sel_v:
                v.co[idx] = 2.0 * center[idx] - v.co[idx]
            for f in bm.faces:
                if f.select:
                    f.normal_flip()
            bm.normal_update()
            bmesh.update_edit_mesh(context.edit_object.data, loop_triangles=True, destructive=False)
            return {'FINISHED'}

        sel = [o for o in context.selected_objects if o.type == 'MESH']
        if not sel:
            return {'CANCELLED'}
        from .cad_geometry import bake_loose_transform_to_mesh
        for obj in sel:
            obj.scale[idx] *= -1.0
            context.view_layer.update()
            if is_loose_mesh(obj):
                bake_loose_transform_to_mesh(obj)
        return {'FINISHED'}


class SKP_OT_toggle_lock(Operator):
    """Lock / Unlock — Prevent or allow transform edits on selected objects"""

    bl_idname = "skp.toggle_lock"
    bl_label = "Lock / Unlock"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        sel = [o for o in context.selected_objects]
        if not sel:
            return {'CANCELLED'}
        target = not sel[0].lock_location[0]
        for o in sel:
            o.lock_location = (target, target, target)
            o.lock_rotation = (target, target, target)
            o.lock_scale = (target, target, target)
        self.report({'INFO'}, "Locked selection" if target else "Unlocked selection")
        return {'FINISHED'}


class VIEW3D_MT_skp_context(bpy.types.Menu):
    """SketchUp Right-Click Context Menu (official English SketchUp commands)"""

    bl_idname = "VIEW3D_MT_skp_context"
    bl_label = "SketchUp Context"

    def draw(self, context):
        layout = self.layout
        obj = context.active_object

        op_rev = layout.operator("skp.reverse_faces", text="Reverse Faces", icon='NORMALS_FACE')
        op_rev.face_index = _CONTEXT_FACE_INDEX
        op_ori = layout.operator("skp.orient_faces", text="Orient Faces", icon='ORIENTATION_NORMAL')
        op_ori.face_index = _CONTEXT_FACE_INDEX
        layout.separator()

        op_prj = layout.operator("skp.toggle_projected_texture", text="Projected Texture", icon='UV')
        op_prj.projected = True
        layout.operator("skp.divide_edge", text="Divide", icon='MOD_SUBSURF')
        layout.operator("skp.soften_edges", text="Soften/Smooth Edges", icon='MOD_SMOOTH')
        layout.separator()

        layout.operator("skp.make_group", text="Make Group", icon='GROUP')
        layout.operator("skp.make_component", text="Make Component", icon='LINKED')
        if obj and obj.type == 'MESH' and obj.data and obj.data.users > 1:
            layout.operator("skp.make_unique", text="Make Unique", icon='DUPLICATE')
        layout.operator("skp.explode_group", text="Explode", icon='MOD_EXPLODE')
        layout.separator()

        for axis_key, label in (('X', "Flip Along Red"), ('Y', "Flip Along Green"), ('Z', "Flip Along Blue")):
            op_fl = layout.operator("skp.flip_along", text=label, icon='MOD_MIRROR')
            op_fl.axis = axis_key
        lock_lbl = "Unlock" if (obj and obj.lock_location[0]) else "Lock"
        layout.operator("skp.toggle_lock", text=lock_lbl, icon='LOCKED' if (obj and obj.lock_location[0]) else 'UNLOCKED')
        layout.separator()
        layout.operator("skp.delete_selected", text="Erase", icon='X')


class SKP_OT_context_menu(Operator):
    """Open SketchUp Right-Click Context Menu (auto-selects unselected clicked item first)"""

    bl_idname = "skp.context_menu"
    bl_label = "SketchUp Context Menu"
    bl_options = {'INTERNAL'}

    @classmethod
    def poll(cls, context):
        return (context.mode in {'OBJECT', 'EDIT_MESH'} and context.region
                and context.region.type == 'WINDOW' and context.region_data is not None
                and context.scene.skp.active_tool == 'SELECT'
                and mode_manager.is_sketchup_context(context))

    def invoke(self, context, event):
        global _CONTEXT_FACE_INDEX
        from ..ui.toolbar import route
        if route(context, event):
            return {'FINISHED'}
        from .tool_pushpull import _pick_face
        xy = (event.mouse_region_x, event.mouse_region_y)
        hit, _, _, fidx, obj = _pick_face(context, xy)
        _CONTEXT_FACE_INDEX = -1
        if hit and obj is not None and obj.type == 'MESH' and fidx >= 0:
            if context.mode == 'OBJECT':
                if is_loose_mesh(obj):
                    already_sel = (fidx < len(obj.data.polygons) and obj.data.polygons[fidx].select)
                    if not already_sel:
                        _click_loose_object(context, obj, kind='FACE', index=fidx, click_count=1, ctrl=False, shift=False)
                else:
                    if not obj.select_get():
                        for o in list(context.selected_objects):
                            o.select_set(False)
                        clear_loose_subselection(context)
                        obj.select_set(True)
                    context.view_layer.objects.active = obj
                _CONTEXT_FACE_INDEX = fidx
            elif obj == context.edit_object:
                bm = bmesh.from_edit_mesh(obj.data)
                bm.faces.ensure_lookup_table()
                if fidx < len(bm.faces) and not bm.faces[fidx].select:
                    _apply_click_on_bmesh(bm, kind='FACE', index=fidx, click_count=1, ctrl=False, shift=False)
                    bmesh.update_edit_mesh(obj.data, loop_triangles=False, destructive=False)
                _CONTEXT_FACE_INDEX = fidx
        bpy.ops.wm.call_menu(name=VIEW3D_MT_skp_context.bl_idname)
        return {'FINISHED'}


CLASSES = (
    SKP_OT_exit_edit_context,
    SKP_OT_tool_select,
    SKP_OT_box_select,
    SKP_OT_select_click,
    SKP_OT_make_unique,
    SKP_OT_flip_along,
    SKP_OT_toggle_lock,
    VIEW3D_MT_skp_context,
    SKP_OT_context_menu,
)


def register():
    global _MARQUEE_HANDLE
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    if not bpy.app.background and _MARQUEE_HANDLE is None:
        _MARQUEE_HANDLE = bpy.types.SpaceView3D.draw_handler_add(_draw_marquee_2d, (), 'WINDOW', 'POST_PIXEL')


def unregister():
    global _last_click, _MARQUEE_HANDLE
    _last_click = None
    _MARQUEE_STATE["active"] = False
    if _MARQUEE_HANDLE is not None:
        bpy.types.SpaceView3D.draw_handler_remove(_MARQUEE_HANDLE, 'WINDOW')
        _MARQUEE_HANDLE = None
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
