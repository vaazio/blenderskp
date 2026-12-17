"""SketchUp-style 3D Inference Engine (Endpoints, Midpoints, On Face, RGB Axes)."""

from __future__ import annotations

import math
import time
from dataclasses import dataclass
from typing import Optional

import bmesh
import bpy
from bpy_extras import view3d_utils
from mathutils import Vector
from mathutils.geometry import intersect_line_line, intersect_line_plane

from ..vcb import OVERLAY_STATE

# SketchUp authentic inference badge/marker colors
COL_ENDPOINT = (0.0, 0.65, 0.0, 1.0)
COL_MIDPOINT = (0.0, 0.85, 0.85, 1.0)
COL_ORIGIN = (1.0, 0.82, 0.0, 1.0)
COL_ON_EDGE = (1.0, 0.0, 0.0, 1.0)
COL_ON_FACE = (0.0, 0.12, 1.0, 1.0)
COL_GUIDE = (0.0, 0.0, 0.0, 1.0)
COL_MAGENTA = (1.0, 0.0, 1.0, 1.0)
COL_GROUND = (0.35, 0.35, 0.38, 0.95)
COL_AXIS_X = COL_ON_EDGE
COL_AXIS_Y = COL_ENDPOINT
COL_AXIS_Z = (0.0, 0.0, 1.0, 1.0)
SHAPES = {"EDGE": "SQUARE", "ON_FACE": "DIAMOND", "INTERSECTION": "CROSS_X",
          "GUIDE": "CROSS_X", "GUIDE_POINT": "CROSS_X"}


@dataclass
class InferenceHit:
    point: Vector
    normal: Vector
    kind: str = "GROUND"
    label: str = ""
    color: tuple[float, float, float, float] = COL_GROUND
    obj: Optional[bpy.types.Object] = None
    face_index: int = -1
    axis_inferred: Optional[str] = None
    vert_index: int = -1
    edge_index: int = -1
    edge_t: float = 0.0
    marker_shape: str = "CIRCLE"
    ref_line: Optional[tuple[Vector, Vector, tuple]] = None
    edge_direction: Optional[Vector] = None

    def __post_init__(self):
        self.marker_shape = SHAPES.get(self.kind, self.marker_shape)


def view_ray(context: bpy.types.Context, mouse_xy: tuple[float, float]) -> tuple[Vector, Vector]:
    region = context.region
    rv3d = context.region_data
    origin = view3d_utils.region_2d_to_origin_3d(region, rv3d, mouse_xy)
    direction = view3d_utils.region_2d_to_vector_3d(region, rv3d, mouse_xy)
    if not rv3d.is_perspective:
        # Start at the far side of the orthographic view volume, even in camera view.
        center = view3d_utils.region_2d_to_location_3d(region, rv3d, mouse_xy, rv3d.view_location)
        origin = center - direction * context.space_data.clip_end
    return origin, direction.normalized()


def raycast_scene(context: bpy.types.Context, mouse_xy: tuple[float, float]):
    """Cast a ray against visible meshes in the scene."""
    origin, direction = view_ray(context, mouse_xy)
    depsgraph = context.evaluated_depsgraph_get()
    hit, loc, norm, face_idx, obj, matrix = context.scene.ray_cast(depsgraph, origin, direction)
    return hit, loc, norm, face_idx, obj, origin, direction


def axis_vector(axis_name: str) -> Vector:
    if axis_name == 'X':
        return Vector((1.0, 0.0, 0.0))
    if axis_name == 'Y':
        return Vector((0.0, 1.0, 0.0))
    return Vector((0.0, 0.0, 1.0))


def axis_color(axis_name: Optional[str]) -> tuple[float, float, float, float]:
    if axis_name in {'MAGENTA', 'PERPENDICULAR', 'PERP_FACE'}:
        return COL_MAGENTA
    if axis_name == 'X':
        return COL_AXIS_X
    if axis_name == 'Y':
        return COL_AXIS_Y
    if axis_name == 'Z':
        return COL_AXIS_Z
    return (0.10, 0.10, 0.12, 1.0)


def _is_axis_aligned(vec: Vector, tol: float = 0.995) -> bool:
    if vec.length < 1e-6:
        return True
    v = vec.normalized()
    return max(abs(v.x), abs(v.y), abs(v.z)) >= tol


def axis_lock_from_event(
    event: bpy.types.Event,
    current_lock: Optional[str],
    *,
    has_tilted_face: bool = False,
) -> tuple[bool, Optional[str]]:
    """SketchUp 2027 arrow-key locks: Right=Red(X), Left=Green(Y), Up=Blue(Z),
    Down=Parallel/Perpendicular (cycles Perpendicular To Face -> Parallel -> Perpendicular -> None)."""
    if event.value != 'PRESS':
        return False, current_lock
    if event.type == 'DOWN_ARROW':
        settings = getattr(bpy.context.scene, 'skp', None)
        if settings and settings.active_tool != 'LINE':
            return False, current_lock
        if has_tilted_face and current_lock is None:
            return True, 'PERP_FACE'
        if current_lock in {None, 'PERP_FACE'}:
            return True, 'MAGENTA'
        if current_lock == 'MAGENTA':
            return True, 'PERPENDICULAR'
        return True, None
    mapping = {
        'RIGHT_ARROW': 'X',
        'LEFT_ARROW': 'Y',
        'UP_ARROW': 'Z',
    }
    if event.type in mapping:
        target = mapping[event.type]
        return True, (None if current_lock == target else target)
    return False, current_lock


def _project_ray_onto_axis(origin: Vector, direction: Vector, anchor: Vector, axis_dir: Vector) -> Vector:
    res = intersect_line_line(anchor, anchor + axis_dir, origin, origin + direction)
    if res is not None:
        return res[0]
    return anchor.copy()


def _intersection(a, b, c, d):
    pair = intersect_line_line(a, b, c, d)
    if not pair or (pair[0] - pair[1]).length > 1e-5:
        return None
    point = (pair[0] + pair[1]) * 0.5
    if (point - a).dot(point - b) > 1e-8 or (point - c).dot(point - d) > 1e-8:
        return None
    return point


def _arc_center(hit):
    """Fit a circular run of at least three consecutive equal-angle chords."""
    obj = hit.obj
    if obj is None or obj.type != 'MESH':
        return None
    if obj.mode == 'EDIT':
        bm = bmesh.from_edit_mesh(obj.data)
        bm.verts.ensure_lookup_table()
        bm.edges.ensure_lookup_table()
        bm.verts.index_update()
        bridge_layer = bm.edges.layers.int.get("skp_bridge_edge")
        verts = bm.verts
        def neighbors(i):
            return [
                e.other_vert(verts[i]).index
                for e in verts[i].link_edges
                if not e.hide and (bridge_layer is None or e[bridge_layer] == 0)
            ]
        def endpoints(i):
            return tuple(v.index for v in bm.edges[i].verts)
        edges = bm.edges
    else:
        mesh = obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
        verts, edges = mesh.vertices, mesh.edges
        if len(edges) > 20000:
            return None
        from .cad_geometry import get_bridge_edge_mask
        bridge_mask = get_bridge_edge_mask(mesh)
        links = {}
        for edge in edges:
            if not edge.hide and not bridge_mask[edge.index]:
                i, j = edge.vertices
                links.setdefault(i, []).append(j)
                links.setdefault(j, []).append(i)
        def neighbors(i):
            return links.get(i, [])
        def endpoints(i):
            return edges[i].vertices

    if 0 <= hit.edge_index < len(edges):
        i, j = endpoints(hit.edge_index)
    elif 0 <= hit.vert_index < len(verts) and len(neighbors(hit.vert_index)) == 2:
        i = hit.vert_index
        j = neighbors(i)[0]
    else:
        return None
    chain = [i, j]
    for _ in range(2):
        while len(chain) < 5:
            adjacent = neighbors(chain[-1])
            candidates = [k for k in adjacent if k not in chain]
            if len(adjacent) != 2 or len(candidates) != 1:
                break
            chain.append(candidates[0])
        chain.reverse()
    if len(chain) < 4:
        return None
    pts = [obj.matrix_world @ verts[k].co for k in chain]
    a, b, c = pts[:3]
    u, v = b - a, c - a
    n = u.cross(v)
    if n.length_squared < 1e-12 * u.length_squared * v.length_squared:
        return None
    center = a + (v.cross(n)*u.length_squared + n.cross(u)*v.length_squared) / (2*n.length_squared)
    radius = (a - center).length
    tolerance = max(1e-5, radius * 0.001)
    if u.length >= 1.41 * radius:  # reject square corners
        return None
    n.normalize()
    for prev, pt in zip(pts, pts[1:]):
        if (abs((pt - center).length - radius) > tolerance
                or abs((pt-prev).length - u.length) > tolerance
                or abs((pt - a).dot(n)) > tolerance):
            return None
    return center


class InferenceMemory:
    """References belong to one tool invocation, never to a different file or window."""

    def __init__(self):
        self.pending = None
        self.references = []  # list of Vector (or (Vector, Optional[Vector]) stored in ref_normals)
        self.ref_normals: dict[int, Vector] = {}
        self.edge = None
        self.center = None

    def acquire(self, now):
        if self.pending is None:
            return
        since, hit = self.pending
        if now - since < 0.40:
            return
        if hit.kind in {'ENDPOINT', 'MIDPOINT'}:
            self.references = [p for p in self.references if (p - hit.point).length > 1e-5][-1:]
            pt_copy = hit.point.copy()
            self.references.append(pt_copy)
            if hit.normal is not None and hit.normal.length > 1e-6:
                self.ref_normals[id(pt_copy)] = hit.normal.normalized()
        center = _arc_center(hit)
        if center is not None:
            self.center = center
        self.pending = None

    def observe(self, hit, now):
        self.acquire(now)
        if hit and hit.edge_direction is not None:
            self.edge = (hit.edge_direction.copy(), hit.normal.copy())
        if not hit or hit.kind not in {'EDGE', 'ENDPOINT', 'MIDPOINT'}:
            self.pending = None
            return
        if self.pending:
            last = self.pending[1]
            if (last.obj, last.kind, last.edge_index, last.vert_index) == (
                    hit.obj, hit.kind, hit.edge_index, hit.vert_index):
                return
        self.pending = (now, hit)

    def direction(self, lock, view, face_normal: Optional[Vector] = None):
        if lock == 'PERP_FACE' and face_normal is not None and face_normal.length > 1e-6:
            return face_normal.normalized()
        if not self.edge:
            return None
        edge, normal = self.edge
        if lock == 'MAGENTA':
            return edge.normalized()
        ref_n = face_normal if (face_normal is not None and face_normal.length > 1e-6) else normal
        perpendicular = ref_n.cross(edge)
        if perpendicular.length < 1e-5:
            perpendicular = (view.view_rotation @ Vector((0, 0, 1))).cross(edge)
        return perpendicular.normalized() if perpendicular.length > 1e-5 else edge.orthogonal().normalized()

    def _ref_candidate_dirs(self, ref: Vector, start_face_normal: Optional[Vector] = None):
        dirs = [
            ('X', Vector((1.0, 0.0, 0.0)), COL_AXIS_X),
            ('Y', Vector((0.0, 1.0, 0.0)), COL_AXIS_Y),
            ('Z', Vector((0.0, 0.0, 1.0)), COL_AXIS_Z),
        ]
        n_ref = start_face_normal or self.ref_normals.get(id(ref))
        if n_ref is not None and not _is_axis_aligned(n_ref):
            dirs.append(('PERP_FACE', n_ref.normalized(), COL_MAGENTA))
        return dirs

    def aligned(
        self,
        context,
        mouse_xy,
        origin,
        direction,
        *,
        anchor: Optional[Vector] = None,
        start_face_normal: Optional[Vector] = None,
    ):
        ui_scale = float(getattr(getattr(context.preferences, "system", None), "ui_scale", 1.0))
        tol_px = max(8.0, min(14.0, 8.5 * ui_scale))

        def distance(point):
            xy = view3d_utils.location_3d_to_region_2d(context.region, context.region_data, point)
            return (xy - Vector(mouse_xy)).length if xy is not None else math.inf

        best = None
        for ref in reversed(self.references):
            cand_dirs = self._ref_candidate_dirs(ref, start_face_normal=start_face_normal)
            for axis_key, vector, col in cand_dirs:
                if abs(vector.dot(direction)) > 0.9999:
                    continue
                point = _project_ray_onto_axis(origin, direction, ref, vector)
                if (point - origin).dot(direction) <= 0.0:
                    continue
                error = distance(point)
                if error > tol_px or (point - ref).length < 1e-5:
                    continue
                label = 'From Point'
                # Check intersection with another hover reference ray (2-point perpendicular alignment)
                for other in self.references:
                    if other == ref:
                        continue
                    for s_key, s_vec, _ in self._ref_candidate_dirs(other, start_face_normal=start_face_normal):
                        if s_key == axis_key:
                            continue
                        pair = intersect_line_line(ref, ref + vector, other, other + s_vec)
                        if pair and (pair[0] - pair[1]).length < 1e-4 and distance(pair[0]) <= tol_px:
                            point, error, label = pair[0], -1.0, 'Intersect Line'
                            break
                # Also check if anchor + face_normal builds perpendicular plane (u, n_F) through ref!
                if anchor is not None and start_face_normal is not None and start_face_normal.length > 1e-6:
                    u_vec = ref - anchor
                    if u_vec.length > 1e-4 and abs(u_vec.normalized().dot(start_face_normal.normalized())) < 0.05:
                        if axis_key in {'Z', 'PERP_FACE'} and abs(vector.dot(start_face_normal.normalized())) > 0.99:
                            label = 'From Point (Perpendicular)'
                if best is None or error < best[0]:
                    best = error, InferenceHit(
                        point,
                        start_face_normal.normalized() if (start_face_normal and start_face_normal.length > 1e-6) else Vector((0, 0, 1)),
                        'FROM_POINT',
                        label,
                        col,
                        ref_line=(ref, point, col),
                    )
        return best[1] if best else None


def _screen_distance_to_ray_2d(
    region,
    rv3d,
    anchor: Vector,
    axis_dir: Vector,
    mouse_xy: tuple[float, float],
) -> float:
    """Measure exact 2D screen-space perpendicular pixel distance from ``mouse_xy`` to ``anchor + t*axis_dir``."""
    p0 = view3d_utils.location_3d_to_region_2d(region, rv3d, anchor)
    if p0 is None:
        return math.inf
    cursor = Vector(mouse_xy)
    d_vec = cursor - p0
    if d_vec.length < 6.0:
        return math.inf
    step = max(0.25, (rv3d.view_distance if rv3d is not None else 5.0) * 0.05)
    p1 = view3d_utils.location_3d_to_region_2d(region, rv3d, anchor + axis_dir * step)
    if p1 is None:
        p1 = view3d_utils.location_3d_to_region_2d(region, rv3d, anchor - axis_dir * step)
    if p1 is None:
        return math.inf
    seg = p1 - p0
    seg_len = seg.length
    if seg_len < 1e-4:
        return math.inf
    u2 = seg / seg_len
    return abs(d_vec.x * u2.y - d_vec.y * u2.x)


def _find_corridor_inference(
    context: bpy.types.Context,
    mouse_xy: tuple[float, float],
    origin: Vector,
    direction: Vector,
    anchor: Vector,
    *,
    start_face_normal: Optional[Vector] = None,
    memory: Optional[InferenceMemory] = None,
    inference_mode: str = 'ALL',
) -> Optional[InferenceHit]:
    """SketchUp 2027 Screen-Space Linear Corridor evaluated BEFORE the fallback plane.

    Allows On Blue Axis (Z), Perpendicular To Face (magenta), and Parallel/Perpendicular to Edge
    to immediately pop off the previous drawing plane whenever the cursor enters their ~8.5px screen corridor.
    """
    if inference_mode == 'OFF':
        return None
    region, rv3d = context.region, context.region_data
    if region is None or rv3d is None:
        return None
    ui_scale = float(getattr(getattr(context.preferences, "system", None), "ui_scale", 1.0))
    corridor_px = max(7.5, min(14.0, 8.5 * ui_scale))

    candidates: list[tuple[float, str, Vector, str, tuple]] = []
    if inference_mode == 'ALL':
        candidates.extend((
            (0.0, 'X', Vector((1.0, 0.0, 0.0)), "On Red Axis", COL_AXIS_X),
            (0.0, 'Y', Vector((0.0, 1.0, 0.0)), "On Green Axis", COL_AXIS_Y),
            (0.0, 'Z', Vector((0.0, 0.0, 1.0)), "On Blue Axis", COL_AXIS_Z),
        ))

    if start_face_normal is not None and start_face_normal.length > 1e-6:
        nf = start_face_normal.normalized()
        if not _is_axis_aligned(nf) or inference_mode == 'PAR_PERP':
            candidates.append((0.6, 'PERP_FACE', nf, "Perpendicular To Face", COL_MAGENTA))

    if memory is not None and memory.edge is not None:
        e_dir, e_norm = memory.edge
        if e_dir.length > 1e-6:
            ed = e_dir.normalized()
            if not _is_axis_aligned(ed) or inference_mode == 'PAR_PERP':
                candidates.append((0.8, 'MAGENTA', ed, "Parallel to Edge", COL_MAGENTA))
            ref_n = start_face_normal.normalized() if (start_face_normal and start_face_normal.length > 1e-6) else e_norm
            if ref_n.length > 1e-6:
                perp = ref_n.cross(ed)
                if perp.length > 1e-4:
                    perp.normalize()
                    if not _is_axis_aligned(perp) or inference_mode == 'PAR_PERP':
                        candidates.append((0.9, 'PERPENDICULAR', perp, "Perpendicular to Edge", COL_MAGENTA))

    best = None
    for bias, ax_name, ax_vec, label, col in candidates:
        if abs(ax_vec.dot(direction)) > 0.985:
            continue
        px_err = _screen_distance_to_ray_2d(region, rv3d, anchor, ax_vec, mouse_xy)
        if px_err > corridor_px:
            continue
        pt = _project_ray_onto_axis(origin, direction, anchor, ax_vec)
        if (pt - origin).dot(direction) <= 0.0 or (pt - anchor).length < 1e-4:
            continue
        score = px_err + bias
        if best is None or score < best[0]:
            best = (score, ax_name, ax_vec, pt, label, col)

    if best is None:
        return None

    _, ax_name, ax_vec, pt, label, col = best
    ref_line = None

    # Active-Line x Hover-Reference From Point 3D intersection (e.g. align top of vertical wall to corner V!)
    if memory is not None and memory.references:
        cursor = Vector(mouse_xy)
        best_ref_err = corridor_px + 2.5
        for ref in reversed(memory.references):
            for _, r_vec, r_col in memory._ref_candidate_dirs(ref, start_face_normal=start_face_normal):
                if abs(r_vec.dot(ax_vec)) > 0.985:
                    continue
                pair = intersect_line_line(anchor, anchor + ax_vec, ref, ref + r_vec)
                if not pair or (pair[0] - pair[1]).length > 1e-3:
                    continue
                inter = (pair[0] + pair[1]) * 0.5
                if (inter - anchor).length < 1e-4 or (inter - ref).length < 1e-4:
                    continue
                xy_int = view3d_utils.location_3d_to_region_2d(region, rv3d, inter)
                if xy_int is None:
                    continue
                err_int = (xy_int - cursor).length
                if err_int < best_ref_err:
                    best_ref_err = err_int
                    pt = inter
                    ref_line = (ref, inter, r_col)
                    label = f"{label} — From Point"

    return InferenceHit(
        point=pt,
        normal=start_face_normal.normalized() if (start_face_normal and start_face_normal.length > 1e-6) else Vector((0.0, 0.0, 1.0)),
        kind=f"AXIS_{ax_name}",
        label=label,
        color=col,
        axis_inferred=ax_name,
        ref_line=ref_line,
    )


def _find_screen_snap(
    context: bpy.types.Context,
    mouse_xy: tuple[float, float],
    pixel_radius: Optional[float] = None,
    center=None,
) -> Optional[InferenceHit]:
    """Prefer discrete snaps, then the nearest visible point on a segment."""
    region, view = context.region, context.region_data
    if pixel_radius is None:
        ui_scale = float(getattr(getattr(context.preferences, "system", None), "ui_scale", 1.0))
        pixel_radius = max(13.0, min(22.0, 11.0 * ui_scale))
    cursor = Vector(mouse_xy)
    graph = context.evaluated_depsgraph_get()
    projection = view.perspective_matrix
    scale = Vector((region.width / 2, region.height / 2))
    hits = []
    nearby = []

    def project(point):
        clip = projection @ point.to_4d()
        if clip.w <= 0:
            return None
        return (clip.xy / clip.w + Vector((1, 1))) * scale, clip.w

    def offer(point, kind, label, color, obj=None, screen=None, **indices):
        screen = screen or project(point)
        if screen is None:
            return
        dist = (screen[0] - cursor).length
        if dist <= pixel_radius:
            priority = {"ENDPOINT": 0, "ORIGIN": 0, "INTERSECTION": 0,
                        "EDGE": 2, "GUIDE": 2}.get(kind, 1)
            hits.append((priority, dist, screen[0], point, kind, label, color, obj, indices))

    offer(Vector((0, 0, 0)), "ORIGIN", "Origin", COL_ORIGIN)
    if center is not None:
        offer(center, "CENTER", "Center", COL_ENDPOINT)

    def segment(obj, a, b, pa, pb, index):
        if pa is None or pb is None:
            return
        delta = pb[0] - pa[0]
        if delta.length_squared < 1e-10:
            return
        t = min(1, max(0, (cursor - pa[0]).dot(delta) / delta.length_squared))
        xy = pa[0] + t * delta
        if (xy - cursor).length > pixel_radius:
            return
        edge_direction = (b - a).normalized()
        nearby.append(((xy - cursor).length, a, b, obj))
        if obj is not None:
            offer((a + b) * 0.5, "MIDPOINT", "Midpoint", COL_MIDPOINT, obj,
                  edge_index=index, edge_t=0.5, edge_direction=edge_direction)
        # Undo perspective division before interpolating in world space.
        u = t * pa[1] / ((1 - t) * pb[1] + t * pa[1])
        if obj is None:
            offer(a.lerp(b, u), "GUIDE", "On Line", COL_GUIDE, screen=(xy, 1),
                  edge_direction=edge_direction)
        else:
            offer(a.lerp(b, u), "EDGE", "On Edge", COL_ON_EDGE, obj, (xy, 1),
                  edge_index=index, edge_t=u, edge_direction=edge_direction)

    if getattr(getattr(context.scene, "skp", None), "show_guides", True):
        for a, b in OVERLAY_STATE.guides:
            for point in (a, b):
                offer(point, "GUIDE_POINT", "Guide Point", COL_GUIDE)
            segment(None, a, b, project(a), project(b), -1)

    from .cad_geometry import get_bridge_edge_mask
    dense = {}
    for obj in context.visible_objects:
        if obj.type != 'MESH':
            continue
        if obj.mode == 'EDIT':
            bm = bmesh.from_edit_mesh(obj.data)
            bm.verts.index_update()
            bm.edges.index_update()
            bridge_layer = bm.edges.layers.int.get("skp_bridge_edge")
            points = [obj.matrix_world @ v.co for v in bm.verts]
            screens = [project(point) for point in points]
            for v in bm.verts:
                if not v.hide:
                    offer(points[v.index], "ENDPOINT", "Endpoint", COL_ENDPOINT, obj,
                          screens[v.index], vert_index=v.index)
            for edge in bm.edges:
                if not edge.hide and (bridge_layer is None or edge[bridge_layer] == 0):
                    i, j = (v.index for v in edge.verts)
                    segment(obj, points[i], points[j], screens[i], screens[j], edge.index)
            continue
        evaluated = obj.evaluated_get(graph)
        mesh, world = evaluated.data, evaluated.matrix_world
        corners = [project(world @ Vector(c)) for c in evaluated.bound_box]
        if not any(corners):
            continue
        if all(corners) and any(
            all(sign * (c[0][axis] - cursor[axis]) > pixel_radius for c in corners)
            for axis in (0, 1) for sign in (-1, 1)
        ):
            continue
        if max(len(mesh.vertices), len(mesh.edges)) > 4000:
            dense[obj] = (mesh, world)
            continue
        bridge_mask = get_bridge_edge_mask(mesh)
        points = [(world @ v.co) for v in mesh.vertices]
        screens = [project(p) for p in points]
        for i, v in enumerate(mesh.vertices):
            if not v.hide:
                offer(points[i], "ENDPOINT", "Endpoint", COL_ENDPOINT, obj, screens[i], vert_index=i)
        for edge in mesh.edges:
            if edge.hide or bridge_mask[edge.index]:
                continue
            i, j = edge.vertices
            segment(obj, points[i], points[j], screens[i], screens[j], edge.index)

    # Use Blender's spatial index for dense meshes. Sample both sides of
    # silhouettes without walking every polygon on each mouse move.
    seen = set()
    if dense:
        from .cad_geometry import is_bridge_edge_mesh
        for dx, dy in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)):
            xy = cursor + pixel_radius * Vector((dx, dy))
            origin, direction = view_ray(context, xy)
            ok, _, _, index, obj, world = context.scene.ray_cast(graph, origin, direction)
            if not ok or obj not in dense or (obj, index) in seen:
                continue
            seen.add((obj, index))
            mesh = dense[obj][0]
            if not 0 <= index < len(mesh.polygons):
                continue
            for loop in mesh.polygons[index].loop_indices:
                edge = mesh.edges[mesh.loops[loop].edge_index]
                if edge.hide or is_bridge_edge_mesh(mesh, edge.index):
                    continue
                a, b = (world @ mesh.vertices[i].co for i in edge.vertices)
                offer(a, "ENDPOINT", "Endpoint", COL_ENDPOINT, obj, vert_index=edge.vertices[0])
                offer(b, "ENDPOINT", "Endpoint", COL_ENDPOINT, obj, vert_index=edge.vertices[1])
                segment(obj, a, b, project(a), project(b), edge.index)

    # Bound pair testing in crowded projections. A screen crossing alone is
    # insufficient: the two finite segments must meet in three dimensions.
    nearest = sorted(nearby, key=lambda item: item[0])[:24]
    for i, (_, a, b, obj) in enumerate(nearest):
        for _, c, d, other in nearest[:i]:
            point = _intersection(a, b, c, d)
            if point is not None:
                offer(point, "INTERSECTION", "Intersection", COL_ON_EDGE, obj or other)

    for _, _, xy, point, kind, label, color, obj, indices in sorted(hits, key=lambda h: (*h[:2], h[7] is None)):
        origin, direction = view_ray(context, xy)
        depth = (point - origin).dot(direction)
        if depth <= 0:
            continue
        hit, location, normal, face, target, _ = context.scene.ray_cast(graph, origin, direction)
        if hit:
            ray_diff = (point - location).dot(direction)
            plane_dist = abs((point - location).dot(normal)) if normal.length > 1e-6 else abs(ray_diff)
            # 1. A face can NEVER occlude its own incident vertices or edges!
            incident = False
            if target == obj and target is not None and target.type == 'MESH' and face >= 0:
                if target.mode == 'EDIT':
                    bm_t = bmesh.from_edit_mesh(target.data)
                    bm_t.faces.ensure_lookup_table()
                    bm_t.edges.ensure_lookup_table()
                    if face < len(bm_t.faces):
                        fv_idx = {v.index for v in bm_t.faces[face].verts}
                        vi = indices.get('vert_index', -1)
                        ei = indices.get('edge_index', -1)
                        if vi >= 0 and vi in fv_idx:
                            incident = True
                        elif 0 <= ei < len(bm_t.edges):
                            e_t = bm_t.edges[ei]
                            if e_t.verts[0].index in fv_idx and e_t.verts[1].index in fv_idx:
                                incident = True
                else:
                    ev_mesh = target.evaluated_get(graph).data
                    if face < len(ev_mesh.polygons):
                        p_verts = ev_mesh.polygons[face].vertices
                        vi = indices.get('vert_index', -1)
                        ei = indices.get('edge_index', -1)
                        if vi >= 0 and vi in p_verts:
                            incident = True
                        elif 0 <= ei < len(ev_mesh.edges):
                            ev0, ev1 = ev_mesh.edges[ei].vertices
                            if ev0 in p_verts and ev1 in p_verts:
                                incident = True
            # 2. A coplanar host face can NEVER occlude split or floating (L2c) internal lines lying on it!
            coplanar_hit = (plane_dist <= max(2e-3, depth * 2e-4))
            if not incident and not coplanar_hit and ray_diff > max(2e-3, depth * 5e-4):
                continue
            if target == obj and (incident or coplanar_hit):
                indices['face_index'] = face
            elif not (target == obj and (point - location).length <= max(1e-3, depth * 2e-4)):
                normal = Vector((0, 0, 1))
        else:
            normal = Vector((0, 0, 1))
        return InferenceHit(point, normal, kind, label, color, obj, **indices)
    return None


def infer_point(
    context: bpy.types.Context,
    mouse_xy: tuple[float, float],
    anchor: Optional[Vector] = None,
    axis_lock: Optional[str] = None,
    plane_origin: Optional[Vector] = None,
    plane_normal: Optional[Vector] = None,
    locked_direction: Optional[Vector] = None,
    memory: Optional[InferenceMemory] = None,
    start_face_normal: Optional[Vector] = None,
    inference_mode: str = 'ALL',
) -> InferenceHit:
    """Compute a SketchUp 2027-inferred 3D point under the cursor with Screen-Space Corridor
    plane switching (On Blue Axis / Perpendicular To Face) and Hover Reference Stack."""
    origin, direction = view_ray(context, mouse_xy)

    now = time.monotonic()
    if memory:
        memory.acquire(now)
    snap = _find_screen_snap(context, mouse_xy, center=memory.center if memory else None)
    if memory and axis_lock not in {'MAGENTA', 'PERPENDICULAR', 'PERP_FACE'}:
        memory.observe(snap, now)
    magenta = axis_lock in {'MAGENTA', 'PERPENDICULAR', 'PERP_FACE'} and (
        (axis_lock == 'PERP_FACE' and start_face_normal is not None and start_face_normal.length > 1e-6)
        or (memory is not None and memory.edge is not None)
    )
    if magenta:
        locked_direction = (
            start_face_normal.normalized()
            if axis_lock == 'PERP_FACE' and start_face_normal is not None and start_face_normal.length > 1e-6
            else memory.direction(axis_lock, context.region_data, face_normal=start_face_normal)
        )
    if anchor is not None and locked_direction is not None:
        if snap:
            point = anchor + locked_direction * (snap.point - anchor).dot(locked_direction)
            if not magenta and (point - snap.point).length < 1e-5:
                return snap
        else:
            point = _project_ray_onto_axis(origin, direction, anchor, locked_direction)
        label = "Constrained on Line"
        if magenta:
            label = {
                'PERP_FACE': "Perpendicular To Face",
                'MAGENTA': "Parallel to Edge",
                'PERPENDICULAR': "Perpendicular to Edge",
            }.get(axis_lock, "Direction locked")
        return InferenceHit(point, Vector((0, 0, 1)), "LOCKED", label, COL_MAGENTA, axis_inferred=axis_lock)

    # 1. Explicit axis lock via arrow keys
    if anchor is not None and axis_lock in {'X', 'Y', 'Z'}:
        adir = axis_vector(axis_lock)
        if snap is not None:
            proj_t = (snap.point - anchor).dot(adir)
            pt = anchor + adir * proj_t
        else:
            pt = _project_ray_onto_axis(origin, direction, anchor, adir)
        axis_names = {'X': "On Red Axis", 'Y': "On Green Axis", 'Z': "On Blue Axis"}
        return InferenceHit(
            point=pt,
            normal=Vector((0.0, 0.0, 1.0)),
            kind=f"AXIS_{axis_lock}",
            label=axis_names[axis_lock],
            color=axis_color(axis_lock),
            axis_inferred=axis_lock,
        )

    # 2. Vertex Endpoint / Edge Midpoint / Intersection snap (highest priority)
    if snap is not None:
        if anchor is not None:
            snap.axis_inferred = _detect_axis_alignment(anchor, snap.point, start_face_normal=start_face_normal)
        return snap

    # 3. Screen-Space Linear Corridor BEFORE fallback plane (SketchUp 2027 plane switching!)
    #    Enables On Blue Axis (Z) and Perpendicular To Face (magenta) to pop cleanly off the previous plane!
    if anchor is not None:
        corridor_hit = _find_corridor_inference(
            context,
            mouse_xy,
            origin,
            direction,
            anchor,
            start_face_normal=start_face_normal,
            memory=memory,
            inference_mode=inference_mode,
        )
        if corridor_hit is not None:
            return corridor_hit

    # 4. Raycast against scene faces
    hit, loc, norm, face_idx, obj, _, _ = raycast_scene(context, mouse_xy)
    if hit and obj is not None and obj.type == 'MESH':
        result = InferenceHit(
            point=loc.copy(),
            normal=norm.normalized() if norm.length > 1e-6 else Vector((0.0, 0.0, 1.0)),
            kind="ON_FACE",
            label="On Face",
            color=COL_ON_FACE,
            obj=obj,
            face_index=face_idx,
        )
        if anchor is not None and inference_mode != 'OFF':
            result.axis_inferred = _detect_axis_alignment(anchor, result.point, start_face_normal=start_face_normal)
        return result

    # 5. Hover Reference Stack (From Point / Intersect Line in free 3D space or perpendicular plane)
    if memory is not None and inference_mode != 'OFF':
        aligned = memory.aligned(
            context,
            mouse_xy,
            origin,
            direction,
            anchor=anchor,
            start_face_normal=start_face_normal,
        )
        if aligned is not None:
            return aligned

    # 6. Smart camera-aware fallback plane (uses starting face plane, switches to vertical when edge-on)
    p_orig = plane_origin if plane_origin is not None else (anchor if anchor is not None else Vector((0.0, 0.0, 0.0)))
    p_norm = (
        plane_normal.normalized()
        if (plane_normal is not None and plane_normal.length > 1e-6)
        else (
            start_face_normal.normalized()
            if (start_face_normal is not None and start_face_normal.length > 1e-6)
            else Vector((0.0, 0.0, 1.0))
        )
    )
    if abs(direction.dot(p_norm)) < 0.14:
        # Grazing view on horizontal/reference plane -> automatically switch to camera-facing vertical cardinal plane
        p_norm = Vector((0.0, 1.0, 0.0)) if abs(direction.y) >= abs(direction.x) else Vector((1.0, 0.0, 0.0))

    pt = intersect_line_plane(origin, origin + direction, p_orig, p_norm)
    if pt is None or (pt - origin).dot(direction) < 0.0:
        rv3d = context.region_data
        view_norm = rv3d.view_rotation @ Vector((0.0, 0.0, 1.0))
        pt = intersect_line_plane(origin, origin + direction, p_orig, view_norm) or p_orig.copy()
    return InferenceHit(
        point=pt,
        normal=p_norm.normalized(),
        kind="GROUND",
        label="",
        color=COL_GROUND,
    )


def _detect_axis_alignment(
    p1: Vector,
    p2: Vector,
    tol_deg: float = 1.5,
    start_face_normal: Optional[Vector] = None,
) -> Optional[str]:
    delta = p2 - p1
    if delta.length < 1e-5:
        return None
    dn = delta.normalized()
    thresh = math.cos(math.radians(tol_deg))
    for name, vec in (('X', Vector((1, 0, 0))), ('Y', Vector((0, 1, 0))), ('Z', Vector((0, 0, 1)))):
        if abs(dn.dot(vec)) >= thresh:
            return name
    if start_face_normal is not None and start_face_normal.length > 1e-6:
        nf = start_face_normal.normalized()
        if abs(dn.dot(nf)) >= thresh:
            return 'PERP_FACE'
    return None


def update_cursor_overlay(mouse_xy: tuple[float, float], hit: InferenceHit):
    """Push current inference dot & label into the shared GPU overlay."""
    markers = getattr(OVERLAY_STATE, "markers", None)
    if markers is None:
        OVERLAY_STATE.points.append((hit.point, hit.color, 9.0))
    else:
        markers.append((hit.point, hit.marker_shape, hit.color, 9.0))
    if hit.ref_line:
        a, b, color = hit.ref_line
        OVERLAY_STATE.lines.append((a, b, color, 1.5, True))
    OVERLAY_STATE.cursor_pos = mouse_xy
    OVERLAY_STATE.cursor_label = hit.label
    OVERLAY_STATE.cursor_color = hit.color
