"""Follow Me: sweep a planar profile along an ordered world-space path."""

from __future__ import annotations

import math
from contextlib import contextmanager

import bmesh
import bpy
from bpy_extras import view3d_utils
from mathutils import Quaternion, Vector
from mathutils.geometry import intersect_point_line

from ..keymap_manager import viewport_modal, modal_shortcut
from ..mode_manager import is_sketchup_context
from ..vcb import OVERLAY_STATE
from .inference import _find_screen_snap
from .tool_pushpull import _pick_face, _face_world_verts, _is_closed_group_or_component

_EPS = 1e-6
_UP = Vector((0, 0, 1))


@contextmanager
def _mesh(obj):
    editing = obj.mode == 'EDIT'
    bm = bmesh.from_edit_mesh(obj.data) if editing else bmesh.new()
    try:
        if not editing:
            bm.from_mesh(obj.data)
        bm.faces.ensure_lookup_table()
        yield bm
    finally:
        if not editing:
            bm.free()


def _order_path(edges, world, profile=None):
    """Reject disjoint selections and branches instead of guessing a route."""
    adjacent = {}
    for edge in edges:
        a, b = edge.verts
        adjacent.setdefault(a, []).append(b)
        adjacent.setdefault(b, []).append(a)
    if not adjacent or any(len(v) > 2 for v in adjacent.values()):
        return [], False
    ends = [v for v, neighbors in adjacent.items() if len(neighbors) == 1]
    if len(ends) not in (0, 2):
        return [], False
    candidates = ends or list(adjacent)
    if profile:
        center = world @ profile.calc_center_median()
        normal = world.to_3x3().inverted_safe().transposed() @ profile.normal
        start = min(candidates, key=lambda v: (world @ v.co - center).length_squared)
    else:
        start = min(candidates, key=lambda v: v.index)
    ordered = [start]
    previous = None
    while len(ordered) <= len(edges):
        neighbors = [v for v in adjacent[ordered[-1]] if v != previous]
        if not neighbors:
            break
        nxt = neighbors[0]
        if len(neighbors) == 2 and profile:
            # At a corner prefer the outgoing edge most normal to the profile.
            nxt = max(neighbors, key=lambda v: abs(normal.dot(
                (world.to_3x3() @ (v.co-start.co)).normalized())))
        if nxt == start:
            break
        previous = ordered[-1]
        ordered.append(nxt)
    if len(ordered) != len(adjacent):
        return [], False
    return [world @ v.co for v in ordered], not ends


def extract_path_from_selection(obj, exclude_face_index=-1):
    """Return (world points without duplicate seam, closed) or ([], False)."""
    if not obj or obj.type != 'MESH':
        return [], False
    with _mesh(obj) as bm:
        profile = bm.faces[exclude_face_index] if 0 <= exclude_face_index < len(bm.faces) else None
        faces = [f for f in bm.faces if f != profile and f.select and not f.hide]
        if len(faces) == 1:
            edges = list(faces[0].edges)
        else:
            excluded = set(profile.edges) if profile else set()
            edges = [e for e in bm.edges if e.select and not e.hide and e not in excluded]
        return _order_path(edges, obj.matrix_world, profile)


def _roll(a, b, axis):
    return math.atan2(axis.dot(a.cross(b)), a.dot(b))


def _frames(directions, lengths, closed, upright):
    """Minimal rotations between tangents, with optional gravity reference."""
    frames = [Quaternion()]
    for previous, current in zip(directions, directions[1:]):
        if previous.dot(current) < -0.999999:
            raise ValueError("Path reverses at a corner")
        rotation = previous.rotation_difference(current) @ frames[-1]
        if upright:
            # Match projected vertical on slopes. At a vertical segment keep
            # the transported frame until a horizontal heading exists again.
            guide = _UP - current * _UP.dot(current)
            if guide.length > _EPS:
                initial = _UP - directions[0] * _UP.dot(directions[0])
                if initial.length <= _EPS:
                    initial = Vector((1, 0, 0))
                twist = _roll(rotation @ initial.normalized(), guide.normalized(), current)
                rotation = Quaternion(current, twist) @ rotation
        frames.append(rotation)
    if closed and not upright:
        first, last = directions[0], directions[-1]
        if first.dot(last) < -0.999999:
            raise ValueError("Path reverses at the seam")
        # Spread residual roll around a non-planar loop rather than leaving
        # a single twisted seam. Planar rings have zero residual roll.
        ref = first.orthogonal().normalized()
        after = last.rotation_difference(first) @ frames[-1] @ ref
        correction = _roll(after, ref, first)
        total = sum(lengths)
        distance = 0.0
        for i, tangent in enumerate(directions):
            frames[i] = Quaternion(tangent, correction * distance / total) @ frames[i]
            distance += lengths[i]
    return frames


def _rings(profile, path, closed, upright):
    vectors = [b-a for a, b in zip(path, path[1:] + (path[:1] if closed else []))]
    lengths = [d.length for d in vectors]
    tangents = [d.normalized() for d in vectors]
    frames = _frames(tangents, lengths, closed, upright)
    axis = tangents[0]
    offsets = []
    for point in profile:
        relative = point - path[0]
        projected = relative - axis * relative.dot(axis)
        if not offsets or (projected-offsets[-1]).length > _EPS:
            offsets.append(projected)
    if (offsets[0]-offsets[-1]).length <= _EPS:
        offsets.pop()
    if len(offsets) < 3:
        raise ValueError("Profile projects to a line")
    if abs(sum(axis.dot(a.cross(b)) for a,b in zip(offsets, offsets[1:]+offsets[:1]))) < 1e-12:
        raise ValueError("Degenerate profile")

    # If the rail runs down the middle of a profile side, split that side
    # so both strips can share the original rail edges.
    if not any(p.length <= _EPS for p in offsets):
        for i, (a, b) in enumerate(zip(offsets, offsets[1:]+offsets[:1])):
            foot, t = intersect_point_line(Vector(), a, b)
            if 0 < t < 1 and foot.length < _EPS:
                offsets.insert(i+1, Vector())
                break

    rings = []
    for i, point in enumerate(path):
        j = min(i, len(tangents)-1)
        tangent = tangents[j]
        normal = tangent
        if closed or 0 < i < len(path)-1:
            normal = (tangents[i-1] + tangent).normalized()
        denom = normal.dot(tangent)
        if denom < _EPS:
            raise ValueError("Degenerate miter")
        ring = []
        for offset in offsets:
            delta = frames[j] @ offset
            # Intersect each parallel generator with the corner bisector.
            ring.append(point + delta - tangent * (normal.dot(delta)/denom))
        rings.append(ring)
    return rings, tangents


def _build_shell(shell, rings, tangents, closed, smooth_angle):
    """Build and validate separately so failed sweeps never partially edit a mesh."""
    rows = []
    for i, ring in enumerate(rings):
        row = []
        for k, p in enumerate(ring):
            # A pole stays fixed across successive rings. Reuse that vertex
            # only, without welding nearby features or the source mesh.
            if i and (p-rings[i-1][k]).length < _EPS:
                vertex = rows[-1][k]
            elif closed and i == len(rings)-1 and (p-rings[0][k]).length < _EPS:
                vertex = rows[0][k]
            else:
                vertex = shell.verts.new(p)
            row.append(vertex)
        rows.append(row)
    seams = []
    if not closed:
        shell.faces.new(rows[0])
        shell.faces.new(rows[-1])
    for i, tangent in enumerate(tangents):
        a, b = rows[i], rows[(i+1) % len(rows)]
        for k in range(len(a)):
            if a[k] != b[k] and (b[k].co-a[k].co).dot(tangent) < -_EPS:
                raise ValueError("Profile overlaps a short path segment")
            corners = list(dict.fromkeys((a[k-1], a[k], b[k], b[k-1])))
            if len(corners) >= 3:
                shell.faces.new(corners)
            if i or closed:
                seams.append((a[k-1], a[k]))
    bmesh.ops.recalc_face_normals(shell, faces=list(shell.faces))
    shell.normal_update()
    if not closed:
        # Join coplanar strips across miters, retaining sharp corners and rails.
        flat = []
        for pair in seams:
            edge = shell.edges.get(pair)
            if edge and edge.is_manifold and edge.calc_face_angle() < 1e-5:
                flat.append(edge)
        if flat:
            bmesh.ops.dissolve_edges(shell, edges=flat, use_verts=False, use_face_split=False)
            shell.normal_update()
    if (not shell.faces or any(not e.is_manifold or not e.is_contiguous for e in shell.edges)
            or any(not v.is_manifold for v in shell.verts)
            or any(f.calc_area() < 1e-12 for f in shell.faces)):
        raise ValueError("Open or collapsed sweep")
    for edge in shell.edges:
        angle = edge.calc_face_angle()
        edge.smooth = 1e-5 < angle <= smooth_angle + 1e-6
        if edge.smooth:
            for face in edge.link_faces:
                face.smooth = True


def _rail_vertices(bm, world, path, closed):
    """Reuse only existing loose path edges, not coincident unrelated vertices."""
    result = {}
    path_edges = list(zip(path, path[1:] + (path[:1] if closed else [])))
    def key(point):
        return tuple(round(x, 6) for x in point)
    wanted = {frozenset((key(a), key(b))) for a,b in path_edges}
    for edge in bm.edges:
        if not edge.is_wire or edge.hide:
            continue
        a, b = edge.verts
        pa, pb = key(world @ a.co), key(world @ b.co)
        if frozenset((pa,pb)) in wanted:
            result[pa], result[pb] = a,b
    return result


def _install_shell(bm, profile, shell, world, path, closed):
    inv = world.inverted()
    rail = _rail_vertices(bm, world, path, closed)
    mapping = {}
    for vertex in shell.verts:
        existing = rail.get(tuple(round(x, 6) for x in vertex.co))
        mapping[vertex] = existing if existing is not None else bm.verts.new(inv @ vertex.co)
    for face in shell.faces:
        new = bm.faces.new([mapping[v] for v in face.verts])
        new.material_index = profile.material_index
        new.smooth = face.smooth
    for edge in shell.edges:
        bm.edges.get(tuple(mapping[v] for v in edge.verts)).smooth = edge.smooth

    # A standalone profile is consumed. Leave any adjoining geometry intact.
    if all(len(edge.link_faces) == 1 for edge in profile.edges):
        old_edges, old_verts = list(profile.edges), list(profile.verts)
        bm.faces.remove(profile)
        for edge in old_edges:
            if edge.is_valid and not edge.link_faces:
                bm.edges.remove(edge)
        for vertex in old_verts:
            if vertex.is_valid and not vertex.link_edges:
                bm.verts.remove(vertex)
    bm.normal_update()


def follow_me_face(obj, face_index, path_points, closed=False, keep_upright=False,
                   smooth_angle_deg=20.0):
    """Sweep a mesh face along world-space points, returning False on invalid input."""
    if not obj or obj.type != 'MESH' or not obj.data.is_editable or face_index < 0:
        return False
    world = obj.matrix_world.copy()
    if abs(world.to_3x3().determinant()) < 1e-12:
        return False
    path = []
    for p in path_points:
        point = Vector(p)
        if len(point) != 3 or not all(math.isfinite(v) for v in point):
            return False
        if not path or (point-path[-1]).length > _EPS:
            path.append(point)
    if len(path) >= 3 and (path[-1]-path[0]).length <= _EPS:
        path.pop()
        closed = True
    if len(path) < (3 if closed else 2):
        return False
    if len({tuple(point) for point in path}) != len(path):
        return False
    with _mesh(obj) as bm:
        if face_index >= len(bm.faces):
            return False
        profile = bm.faces[face_index]
        points = [world @ v.co for v in profile.verts]
        shell = bmesh.new()
        try:
            try:
                rings, tangents = _rings(points, path, closed, keep_upright)
                _build_shell(shell, rings, tangents, closed, math.radians(smooth_angle_deg))
            except ValueError:
                return False
            _install_shell(bm, profile, shell, world, path, closed)
        finally:
            shell.free()
        if obj.mode == 'EDIT':
            bmesh.update_edit_mesh(obj.data, loop_triangles=True, destructive=True)
        else:
            bm.to_mesh(obj.data)
            obj.data.update()
        obj.update_tag()
    return True


def _point_to_seg_2d(px: float, py: float, ax: float, ay: float, bx: float, by: float) -> float:
    dx, dy = bx - ax, by - ay
    l2 = dx * dx + dy * dy
    if l2 < 1e-6:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / l2))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def _cursor_edge(context, xy, radius: float = 12.0):
    hit = _find_screen_snap(context, xy)
    if hit and hit.obj and hit.edge_index >= 0:
        obj = hit.obj
        if obj.mode == 'EDIT':
            bm = bmesh.from_edit_mesh(obj.data)
            bm.edges.ensure_lookup_table()
            if hit.edge_index < len(bm.edges):
                return tuple(obj.matrix_world @ v.co for v in bm.edges[hit.edge_index].verts)
        else:
            evaluated = obj.evaluated_get(context.evaluated_depsgraph_get())
            mesh = evaluated.data
            if hit.edge_index < len(mesh.edges):
                return tuple(evaluated.matrix_world @ mesh.vertices[i].co
                             for i in mesh.edges[hit.edge_index].vertices)

    # Fallback when cursor snaps to an ENDPOINT/corner (where edge_index == -1):
    # pick the nearest visible edge segment in 2D screen space so tracing stays continuous.
    region = context.region
    rv3d = context.region_data
    if not region or not rv3d:
        return None
    mx, my = xy
    best_pair = None
    best_d = radius
    depsgraph = context.evaluated_depsgraph_get()
    for obj in context.visible_objects:
        if obj.type != 'MESH' or not obj.data:
            continue
        mw = obj.matrix_world
        if obj.mode == 'EDIT':
            bm = bmesh.from_edit_mesh(obj.data)
            if len(bm.edges) > 4000:
                continue
            for e in bm.edges:
                if e.hide:
                    continue
                vw0, vw1 = mw @ e.verts[0].co, mw @ e.verts[1].co
                p0 = view3d_utils.location_3d_to_region_2d(region, rv3d, vw0)
                p1 = view3d_utils.location_3d_to_region_2d(region, rv3d, vw1)
                if p0 is None or p1 is None:
                    continue
                d = _point_to_seg_2d(mx, my, p0.x, p0.y, p1.x, p1.y)
                if d < best_d:
                    best_d = d
                    best_pair = (vw0, vw1)
        else:
            evaluated = obj.evaluated_get(depsgraph)
            mesh = evaluated.data
            if len(mesh.edges) > 4000:
                continue
            emw = evaluated.matrix_world
            verts_w = [emw @ v.co for v in mesh.vertices]
            verts_2d = [view3d_utils.location_3d_to_region_2d(region, rv3d, vw) for vw in verts_w]
            for e in mesh.edges:
                if e.hide:
                    continue
                i0, i1 = e.vertices[0], e.vertices[1]
                p0, p1 = verts_2d[i0], verts_2d[i1]
                if p0 is None or p1 is None:
                    continue
                d = _point_to_seg_2d(mx, my, p0.x, p0.y, p1.x, p1.y)
                if d < best_d:
                    best_d = d
                    best_pair = (verts_w[i0], verts_w[i1])
    return best_pair


def _extend(path, pair, center):
    if not path:
        return sorted(pair, key=lambda p: (p-center).length_squared)
    for a,b in (pair, pair[::-1]):
        if (path[-1]-a).length < _EPS:
            if any((p-b).length < _EPS for p in path[1:]) or (
                    len(path) == 2 and (path[0]-b).length < _EPS):
                return path
            return path + [b]
        if len(path) == 2 and (path[0]-a).length < _EPS and (path[1]-b).length > _EPS:
            return path[::-1] + [b]
    return path


def _perimeter(verts, center, normal):
    start = min(range(len(verts)), key=lambda i: (verts[i]-center).length_squared)
    path = verts[start:] + verts[:start]
    def alignment(p):
        return abs(normal.dot((p-path[0]).normalized()))
    if alignment(path[-1]) > alignment(path[1]):
        path = path[:1] + path[:0:-1]
    return path


class SKP_OT_tool_followme(bpy.types.Operator):
    bl_idname = 'skp.tool_followme'
    bl_label = 'Follow Me'
    bl_options = {'UNDO', 'BLOCKING'}

    @classmethod
    def poll(cls, context):
        return bool(context.area and context.area.type == 'VIEW_3D' and is_sketchup_context(context))

    def invoke(self, context, event):
        if not context.region or context.region.type != 'WINDOW':
            region = next((r for r in context.area.regions if r.type == 'WINDOW'), None)
            if not region:
                return {'CANCELLED'}
            with context.temp_override(region=region):
                return bpy.ops.skp.tool_followme('INVOKE_REGION_WIN')
        self.target = None
        self.path = []
        self.upright = False
        skp = context.scene.skp
        skp.active_tool = 'FOLLOWME'
        skp.vcb_label = 'Follow Me'
        skp.vcb_buffer = ''
        self._hint(skp)
        context.window.cursor_modal_set('CROSSHAIR')
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def _hint(self, skp):
        skp.vcb_value = 'Z-Up' if self.upright else 'RMF'
        skp.vcb_hint = ('Click a face to follow its perimeter or drag along edges | Esc re-picks profile | U toggles Z-Up'
                        if self.target else 'Click a profile face | U toggles Z-Up | Esc exits')

    def cancel(self, context):
        OVERLAY_STATE.clear_preview()
        context.window.cursor_modal_restore()
        skp = context.scene.skp
        if skp.active_tool == 'FOLLOWME':
            skp.active_tool = 'SELECT'
            skp.vcb_label = skp.vcb_hint = skp.vcb_value = ''
        if context.area:
            context.area.tag_redraw()

    def _apply(self, context, path, closed):
        if not follow_me_face(self.target, self.index, path, closed, self.upright):
            self.report({'WARNING'}, 'Check profile orientation and corner clearance')
            self.path = []
            return {'RUNNING_MODAL'}
        # If the user pre-selected a path on a loose mesh (which entered Edit Mode),
        # return cleanly to Object Mode; stay in Edit Mode only for open Groups/Components.
        edit_obj = context.edit_object if context.mode == 'EDIT_MESH' else None
        if edit_obj and not edit_obj.get('skp_is_group') and not edit_obj.get('skp_is_component'):
            try:
                bpy.ops.object.mode_set(mode='OBJECT')
            except Exception:
                pass
        self.cancel(context)
        return {'FINISHED'}

    def _clear_pick(self, context):
        self.target = None
        self.path = []
        OVERLAY_STATE.clear_preview()
        self._hint(context.scene.skp)
        if context.area:
            context.area.tag_redraw()

    @viewport_modal
    def modal(self, context, event):
        skp = context.scene.skp
        target = modal_shortcut(event, self.bl_idname)
        if target in {'skp.zoom_extents', 'skp.back_edges'}:
            return {'PASS_THROUGH'}
        if target or not self.poll(context) or skp.active_tool != 'FOLLOWME':
            self.cancel(context)
            return {'FINISHED', 'PASS_THROUGH'}
        if event.type == 'ESC' and event.value == 'PRESS':
            if self.target is not None:
                self._clear_pick(context)
                return {'RUNNING_MODAL'}
            self.cancel(context)
            return {'CANCELLED'}
        if event.type == 'U' and event.value == 'PRESS':
            self.upright = not self.upright
            self._hint(skp)
            context.area.tag_redraw()
            return {'RUNNING_MODAL'}
        if event.type not in {'MOUSEMOVE','LEFTMOUSE','RIGHTMOUSE','LEFT_ALT','RIGHT_ALT'}:
            return {'PASS_THROUGH'}
        x,y = event.mouse_region_x, event.mouse_region_y
        region = context.region
        if (not region or region.type != 'WINDOW' or not (0 <= x < region.width and 0 <= y < region.height)
                or any(r.type in {'UI','TOOLS','TOOL_HEADER','HEADER'} and r.width > 1 and r.height > 1
                       and r.x <= event.mouse_x < r.x+r.width and r.y <= event.mouse_y < r.y+r.height
                       for r in context.area.regions)):
            return {'PASS_THROUGH'}
        if event.type == 'RIGHTMOUSE':
            if event.value == 'PRESS':
                if self.target is not None:
                    self._clear_pick(context)
                    return {'RUNNING_MODAL'}
                self.cancel(context)
                return {'CANCELLED'}
            return {'RUNNING_MODAL'}
        click = event.type == 'LEFTMOUSE' and event.value == 'PRESS'
        OVERLAY_STATE.clear_preview()
        context.area.tag_redraw()
        if self.target is None:
            hit, _, normal, index, obj = _pick_face(context, (x, y))
            if not hit:
                return {'RUNNING_MODAL'}
            verts = _face_world_verts(context, obj, index)
            if not verts:
                return {'RUNNING_MODAL'}
            if _is_closed_group_or_component(obj) or (obj.mode != 'EDIT' and
                    any(m.show_viewport for m in obj.modifiers)):
                OVERLAY_STATE.polys.append((verts, (0.90, 0.25, 0.15, 0.20)))
                OVERLAY_STATE.cursor_pos = (x, y)
                OVERLAY_STATE.cursor_label = 'Group/Component — Double-click to edit'
                OVERLAY_STATE.cursor_color = (0.86, 0.18, 0.14, 1.0)
                if click:
                    self.report({'INFO'}, 'Double-click Group/Component to edit its profile face')
                return {'RUNNING_MODAL'}
            OVERLAY_STATE.polys.append((verts, (0.1, 0.4, 1, 0.35)))
            OVERLAY_STATE.cursor_pos = (x, y)
            OVERLAY_STATE.cursor_label = 'Follow Me: Click profile face'
            OVERLAY_STATE.cursor_color = (0.10, 0.42, 0.90, 1.0)
            if click:
                self.target, self.index = obj, index
                self.profile, self.normal = verts, normal
                self.center = sum(verts, Vector()) / len(verts)
                self._hint(skp)
                if context.edit_object:
                    path, closed = extract_path_from_selection(
                        context.edit_object, index if obj == context.edit_object else -1)
                    if path:
                        if obj != context.edit_object:
                            if closed:
                                path = _perimeter(path, self.center, normal)
                            elif (path[-1] - self.center).length < (path[0] - self.center).length:
                                path.reverse()
                        return self._apply(context, path, closed)
            return {'RUNNING_MODAL'}

        # Releasing the profile click must not start a path along its own edge.
        if event.type == 'LEFTMOUSE' and event.value == 'RELEASE' and not self.path:
            return {'RUNNING_MODAL'}

        # Step 2: Profile already picked — follow edges OR pick a face perimeter directly (or with Alt)
        path = self.path
        closed = False
        if event.alt:
            hit, _, _, index, obj = _pick_face(context, (x, y))
            if hit:
                verts = _face_world_verts(context, obj, index)
                if verts:
                    path = _perimeter(verts, self.center, self.normal)
                    closed = True
                    OVERLAY_STATE.cursor_pos = (x, y)
                    OVERLAY_STATE.cursor_label = 'Follow Me: Click to follow face perimeter'
                    OVERLAY_STATE.cursor_color = (0.10, 0.42, 0.90, 1.0)
        else:
            pair = _cursor_edge(context, (x, y))
            if pair and not (len(path) > 2 and (path[-1] - path[0]).length < _EPS):
                self.path = path = _extend(path, pair, self.center)
            if not path:
                hit, _, _, index, obj = _pick_face(context, (x, y))
                if hit and (obj != self.target or index != self.index):
                    verts = _face_world_verts(context, obj, index)
                    if verts:
                        path = _perimeter(verts, self.center, self.normal)
                        closed = True
                        OVERLAY_STATE.cursor_pos = (x, y)
                        OVERLAY_STATE.cursor_label = 'Follow Me: Click to follow face perimeter'
                        OVERLAY_STATE.cursor_color = (0.10, 0.42, 0.90, 1.0)
            else:
                OVERLAY_STATE.cursor_pos = (x, y)
                OVERLAY_STATE.cursor_label = 'Follow Me: Click to apply path'
                OVERLAY_STATE.cursor_color = (0.90, 0.12, 0.08, 1.0)

        OVERLAY_STATE.polys.append((self.profile, (0.1, 0.4, 1, 0.25)))
        color = (0.1, 0.35, 1, 1) if closed else (1, 0.08, 0.03, 1)
        for a, b in zip(path, path[1:] + (path[:1] if closed else [])):
            OVERLAY_STATE.lines.append((a, b, color, 3.5, False))
        if click and len(path) >= 2:
            return self._apply(context, path, closed)
        return {'RUNNING_MODAL'}


def register():
    bpy.utils.register_class(SKP_OT_tool_followme)


def unregister():
    bpy.utils.unregister_class(SKP_OT_tool_followme)
