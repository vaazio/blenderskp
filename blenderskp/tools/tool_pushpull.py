"""SketchUp 2027 Push/Pull tool (P) — Authentic #0001FF 8x8 stipple hover, curved-surface guard,
real-time live 3D solid extrusion during drag, Ctrl new face, Alt Stretch Mode, Offset Limit
through-cuts, pre-selected face support, double-click repeat & retroactive VCB distance entry.
"""

from __future__ import annotations

import math
import time
from typing import Optional

import bmesh
import bpy
from bpy.types import Operator
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import intersect_line_line

from ..keymap_manager import viewport_modal, finish_shortcut, modal_shortcut
from ..mode_manager import is_sketchup_context
from ..vcb import OVERLAY_STATE, format_length, handle_vcb_key_event, parse_length
from .cad_geometry import (
    compute_pushpull_limit,
    get_virtual_face_indices,
    get_virtual_face_world_loops,
    is_face_curved_or_smoothed,
    is_loose_mesh,
    pushpull_face,
)
from .inference import _find_screen_snap, raycast_scene, view_ray


def _pick_face(context: bpy.types.Context, mouse_xy: tuple[float, float]):
    """Raycast visible meshes using live BMesh in Edit Mode and evaluated mesh in Object Mode.

    Guarantees that the returned ``face_index`` always matches the exact index
    space used for both preview drawing and ``cad_geometry.pushpull_face``.
    """
    origin, direction = view_ray(context, mouse_xy)
    best_dist = float("inf")
    best = (False, Vector((0.0, 0.0, 0.0)), Vector((0.0, 0.0, 1.0)), -1, None)

    hit, loc, norm, fidx, obj, _, _ = raycast_scene(context, mouse_xy)
    if hit and obj is not None and obj.type == 'MESH' and fidx >= 0 and obj.mode != 'EDIT':
        d = (loc - origin).dot(direction)
        if d > 0.0:
            best_dist = d
            best = (True, loc.copy(), norm.normalized() if norm.length > 1e-6 else Vector((0, 0, 1)), fidx, obj)

    edit_obj = context.edit_object if context.mode == 'EDIT_MESH' else None
    if edit_obj is not None and edit_obj.type == 'MESH':
        mw = edit_obj.matrix_world
        mat3 = mw.to_3x3()
        if abs(mat3.determinant()) > 1e-10:
            inv = mw.inverted()
            inv_mat3 = mat3.inverted()
            local_orig = inv @ origin
            local_dir = (inv_mat3 @ direction).normalized()
            bm = bmesh.from_edit_mesh(edit_obj.data)
            bm.faces.ensure_lookup_table()
            bvh = BVHTree.FromBMesh(bm)
            loc_l, norm_l, idx_l, _ = bvh.ray_cast(local_orig, local_dir)
            if loc_l is not None and idx_l is not None and 0 <= idx_l < len(bm.faces):
                world_loc = mw @ loc_l
                d = (world_loc - origin).dot(direction)
                if d > 0.0 and d <= best_dist + 1e-4:
                    world_norm = (inv_mat3.transposed() @ norm_l).normalized()
                    best = (True, world_loc, world_norm, idx_l, edit_obj)

    return best


def _face_world_verts(context: bpy.types.Context, obj: bpy.types.Object, face_index: int) -> list[Vector]:
    """Read face vertices from the exact same source as ``_pick_face`` (Edit BMesh or evaluated mesh)."""
    if obj is None or obj.type != 'MESH' or face_index < 0:
        return []
    mw = obj.matrix_world
    if obj.mode == 'EDIT':
        bm = bmesh.from_edit_mesh(obj.data)
        bm.faces.ensure_lookup_table()
        if face_index >= len(bm.faces):
            return []
        return [mw @ v.co for v in bm.faces[face_index].verts]

    depsgraph = context.evaluated_depsgraph_get()
    eval_obj = obj.evaluated_get(depsgraph)
    mesh = eval_obj.data
    if face_index >= len(mesh.polygons):
        return []
    poly = mesh.polygons[face_index]
    eval_mw = eval_obj.matrix_world
    return [eval_mw @ mesh.vertices[vi].co for vi in poly.vertices]


def _is_closed_group_or_component(obj: Optional[bpy.types.Object]) -> bool:
    """In SketchUp, closed Groups/Components cannot be Push/Pulled until opened (Edit Mode)."""
    if obj is None or obj.type != 'MESH' or obj.mode == 'EDIT':
        return False
    return bool(obj.get("skp_is_group") or obj.get("skp_is_component"))


def _snapshot_mesh_bm(obj: bpy.types.Object) -> Optional[bmesh.types.BMesh]:
    """Capture an in-memory BMesh snapshot for real-time live 3D extrusion & byte-exact Cancel/Undo."""
    if obj is None or obj.type != 'MESH' or obj.data is None:
        return None
    if obj.mode == 'EDIT':
        return bmesh.from_edit_mesh(obj.data).copy()
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    return bm


def _restore_mesh_bm(obj: bpy.types.Object, snap_bm: Optional[bmesh.types.BMesh]) -> bool:
    """Restore ``obj.data`` cleanly from an in-memory BMesh snapshot (without freeing ``snap_bm``)."""
    if obj is None or obj.type != 'MESH' or obj.data is None or snap_bm is None:
        return False
    try:
        if obj.mode == 'EDIT':
            edit_bm = bmesh.from_edit_mesh(obj.data)
            edit_bm.clear()
            temp_me = bpy.data.meshes.new("_skp_pp_tmp")
            try:
                snap_bm.to_mesh(temp_me)
                edit_bm.from_mesh(temp_me)
            finally:
                bpy.data.meshes.remove(temp_me)
            bmesh.update_edit_mesh(obj.data, loop_triangles=True, destructive=True)
        else:
            snap_bm.to_mesh(obj.data)
            obj.data.update()
        obj.update_tag()
        return True
    except Exception:
        return False


def _find_preselected_face(context: bpy.types.Context) -> Optional[tuple[bpy.types.Object, int, Vector, Vector]]:
    """Return ``(obj, face_idx, center_world, normal_world)`` if a single face/Virtual Face is pre-selected."""
    if context.mode == 'EDIT_MESH' and context.edit_object and context.edit_object.type == 'MESH':
        obj = context.edit_object
        bm = bmesh.from_edit_mesh(obj.data)
        bm.faces.ensure_lookup_table()
        sel = [f for f in bm.faces if f.is_valid and f.select and not f.hide]
        if sel:
            f = sel[0]
            if is_face_curved_or_smoothed(obj, f.index):
                return None
            mw = obj.matrix_world
            n_w = (mw.to_3x3().inverted().transposed() @ f.normal).normalized()
            return obj, f.index, mw @ f.calc_center_median(), n_w
        return None

    for obj in context.selected_objects:
        if not is_loose_mesh(obj) or obj.data is None:
            continue
        me = obj.data
        for p in me.polygons:
            if p.select:
                if is_face_curved_or_smoothed(obj, p.index):
                    return None
                mw = obj.matrix_world
                n_w = (mw.to_3x3().inverted().transposed() @ p.normal).normalized()
                return obj, p.index, mw @ Vector(p.center), n_w
    return None


def _draw_hover_warning(context, verts, mouse_xy, label: str):
    if verts:
        OVERLAY_STATE.polys.append((verts, (0.90, 0.25, 0.15, 0.18)))
        for i in range(len(verts)):
            OVERLAY_STATE.lines.append(
                (verts[i], verts[(i + 1) % len(verts)], (0.85, 0.18, 0.12, 0.90), 1.8, True)
            )
    OVERLAY_STATE.cursor_pos = mouse_xy
    OVERLAY_STATE.cursor_label = label
    OVERLAY_STATE.cursor_color = (0.86, 0.18, 0.14, 1.0)
    if context.area:
        context.area.tag_redraw()


class SKP_OT_tool_pushpull(Operator):
    """Push/Pull Tool (P) — Live 3D extrusion, stipple hover, Ctrl new face, Alt stretch, double-click repeat."""

    bl_idname = "skp.tool_pushpull"
    bl_label = "Push/Pull (P)"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return is_sketchup_context(context) and context.area and context.area.type == 'VIEW_3D'

    def _free_bm(self, attr: str):
        bm = getattr(self, attr, None)
        if bm is not None:
            try:
                bm.free()
            except Exception:
                pass
            setattr(self, attr, None)

    def _free_post_commit(self):
        pc = getattr(self, "_post_commit", None)
        if pc is not None:
            bm = pc.get("bm")
            if bm is not None:
                try:
                    bm.free()
                except Exception:
                    pass
            self._post_commit = None

    def invoke(self, context, event):
        if context.area is None or context.area.type != 'VIEW_3D':
            return {'CANCELLED'}
        if context.region is None or context.region.type != 'WINDOW':
            region = next((r for r in context.area.regions if r.type == 'WINDOW'), None)
            if region is None:
                return {'CANCELLED'}
            with context.temp_override(region=region):
                return bpy.ops.skp.tool_pushpull('INVOKE_REGION_WIN')
        self.dragging: bool = False
        self.create_new_face: bool = False
        self.stretch_mode: bool = False
        self.active_obj: Optional[bpy.types.Object] = None
        self.active_face_idx: int = -1
        self.active_vface_indices: set[int] = set()
        self.face_verts: list[Vector] = []
        self.face_polys: list[list[Vector]] = []
        self.boundary_loops: list[list[Vector]] = []
        self.face_origin: Vector = Vector((0.0, 0.0, 0.0))
        self.face_normal: Vector = Vector((0.0, 0.0, 1.0))
        self.start_t: float = 0.0
        self.start_mouse_xy: tuple[float, float] = (0.0, 0.0)
        self.current_dist: float = 0.0
        self._last_preview_dist: float = 0.0
        self._orig_bm: Optional[bmesh.types.BMesh] = None
        self._post_commit: Optional[dict] = None
        self.offset_limit: Optional[float] = None
        self.hit_limit: bool = False
        self.ref_point: Optional[Vector] = None
        self.ref_label: str = ""
        self.ref_color: tuple[float, float, float, float] = (0.86, 0.18, 0.18, 1.0)
        self.last_click_time: float = 0.0
        self.last_click_key: tuple = ()

        skp = context.scene.skp
        skp.active_tool = "PUSHPULL"
        skp.vcb_label = "Distance"
        skp.vcb_value = ""
        skp.vcb_buffer = ""
        skp.vcb_hint = "Click face to push/pull | Type distance + Enter | Ctrl: new face | Alt: stretch | Double-click: repeat"

        context.window.cursor_modal_set('MOVE_Y')
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def _cancel_active_drag(self, context):
        if self.dragging and self.active_obj is not None and self._orig_bm is not None:
            _restore_mesh_bm(self.active_obj, self._orig_bm)
        self._free_bm("_orig_bm")
        self.dragging = False
        self.active_obj = None
        self.active_face_idx = -1
        self.ref_point = None
        self._last_preview_dist = 0.0
        OVERLAY_STATE.clear_preview()
        if context.area:
            context.area.tag_redraw()

    def _finish(self, context):
        self._cancel_active_drag(context)
        self._free_post_commit()
        context.window.cursor_modal_restore()
        context.scene.skp.vcb_buffer = ""
        if context.area:
            context.area.tag_redraw()

    def _ray_param_along_normal(self, context, mouse_xy) -> float:
        origin, direction = view_ray(context, mouse_xy)
        res = intersect_line_line(
            self.face_origin,
            self.face_origin + self.face_normal,
            origin,
            origin + direction,
        )
        if res is None:
            return self.start_t
        return (res[0] - self.face_origin).dot(self.face_normal)

    def _apply_offset_limit(self, dist: float) -> float:
        """Apply SketchUp's Offset Limit during interactive inward drag (disabled in Ctrl/+ or Alt Stretch)."""
        self.hit_limit = False
        if self.create_new_face or self.stretch_mode or self.offset_limit is None:
            return dist
        if dist <= self.offset_limit + 0.012:
            self.hit_limit = True
            return self.offset_limit
        return dist

    def _is_on_moving_cap(self, pt: Vector) -> bool:
        cap_origin = self.face_origin + self.face_normal * self._last_preview_dist
        return abs((pt - cap_origin).dot(self.face_normal)) < 2e-3

    def _compute_drag_distance(self, context, mouse_xy) -> float:
        """Compute extrusion distance with SketchUp external height/depth snap and Offset Limit."""
        self.ref_point = None
        self.ref_label = ""
        self.hit_limit = False

        # 1. Discrete snap (Endpoint / Midpoint / On Edge) on external geometry or stationary base
        snap = _find_screen_snap(context, mouse_xy, pixel_radius=11.0)
        if snap is not None and snap.obj is not None:
            on_own_base = any((snap.point - v).length < 1e-4 for v in self.face_verts)
            on_moving_cap = (snap.obj == self.active_obj and self._is_on_moving_cap(snap.point))
            if not on_own_base and not on_moving_cap:
                dist = (snap.point - self.face_origin).dot(self.face_normal)
                self.ref_point = snap.point.copy()
                self.ref_label = snap.label or snap.kind
                self.ref_color = snap.color
                return self._apply_offset_limit(dist)

        # 2. Face reference on any OTHER face (e.g. align flush with adjacent wall or opposite wall!)
        hit, loc, _, fidx, obj = _pick_face(context, mouse_xy)
        if hit and obj is not None:
            is_moving_self = (obj == self.active_obj and self._is_on_moving_cap(loc))
            if not is_moving_self and (obj != self.active_obj or fidx not in self.active_vface_indices):
                dist = (loc - self.face_origin).dot(self.face_normal)
                self.ref_point = loc.copy()
                self.ref_label = "On Face"
                self.ref_color = (0.0, 0.12, 1.0, 1.0)
                return self._apply_offset_limit(dist)

        # 3. Free ray projection along face normal
        raw = self._ray_param_along_normal(context, mouse_xy) - self.start_t
        return self._apply_offset_limit(raw)

    def _apply_live_3d_preview(self, context, dist: float):
        """Extrude the real 3D mesh live from the in-memory snapshot (authentic SketchUp 2027 drag!)."""
        if self.active_obj is None or self._orig_bm is None or self.active_face_idx < 0:
            return
        if abs(dist - self._last_preview_dist) < 1e-4:
            return
        _restore_mesh_bm(self.active_obj, self._orig_bm)
        if abs(dist) >= 1e-4:
            pushpull_face(
                self.active_obj,
                self.active_face_idx,
                dist,
                create_new_face=self.create_new_face,
                allow_cutout=True,
                stretch_mode=self.stretch_mode,
            )
        self._last_preview_dist = dist

    def _draw_hover(self, context, mouse_xy):
        OVERLAY_STATE.clear_preview()
        hit, loc, norm, fidx, obj = _pick_face(context, mouse_xy)
        if hit and obj is not None and obj.type == 'MESH' and fidx >= 0:
            face_polys, boundary_loops = get_virtual_face_world_loops(context, obj, fidx)
            if _is_closed_group_or_component(obj):
                _draw_hover_warning(
                    context,
                    boundary_loops[0] if boundary_loops else [],
                    mouse_xy,
                    "Group/Component — Double-click to edit",
                )
                return False, loc, norm, -1, obj
            if is_face_curved_or_smoothed(obj, fidx):
                _draw_hover_warning(
                    context,
                    boundary_loops[0] if boundary_loops else [],
                    mouse_xy,
                    "Cannot Push/Pull curved or smoothed surfaces",
                )
                return False, loc, norm, -1, obj
            # SketchUp 2027 exact hover: #0001FF 8x8 staggered stipple on target Virtual Face!
            if face_polys:
                for poly in face_polys:
                    OVERLAY_STATE.stipple_polys.append(poly)
            OVERLAY_STATE.cursor_pos = mouse_xy
            if self.create_new_face:
                lbl = "+ Push/Pull (New Face)"
            elif self.stretch_mode:
                lbl = "Push/Pull (Stretch Mode)"
            else:
                lbl = "Push/Pull"
            OVERLAY_STATE.cursor_label = lbl
            OVERLAY_STATE.cursor_color = (0.0, 0.004, 1.0, 1.0)
        if context.area:
            context.area.tag_redraw()
        return hit, loc, norm, fidx, obj

    def _draw_drag_preview(self, context, mouse_xy, *, force_mesh: bool = False):
        if force_mesh:
            self._last_preview_dist = float("nan")
        self._apply_live_3d_preview(context, self.current_dist)

        OVERLAY_STATE.clear_preview()
        offset = self.face_normal * self.current_dist

        # External reference snap dashed line (matching height/depth to another face or vertex)
        if self.ref_point is not None:
            proj_pt = self.face_origin + offset
            OVERLAY_STATE.add_marker(self.ref_point, 'CIRCLE', self.ref_color, 9.0)
            OVERLAY_STATE.lines.append((self.ref_point, proj_pt, self.ref_color, 1.6, True))

        dist_str = format_length(self.current_dist, context.scene)
        context.scene.skp.vcb_value = dist_str
        prefix = "+ " if self.create_new_face else ("Stretch " if self.stretch_mode else "")
        if self.hit_limit:
            lim_str = format_length(abs(self.offset_limit or self.current_dist), context.scene)
            ref_suffix = f" (Offset limited to {lim_str})"
            cursor_col = (0.0, 0.12, 1.0, 1.0)
        elif self.ref_label:
            ref_suffix = f" ({self.ref_label})"
            cursor_col = self.ref_color
        else:
            ref_suffix = ""
            cursor_col = (0.10, 0.36, 0.86, 1.0)
        OVERLAY_STATE.cursor_pos = mouse_xy
        OVERLAY_STATE.cursor_label = f"{prefix}Offset {dist_str}{ref_suffix}"
        OVERLAY_STATE.cursor_color = cursor_col
        if context.area:
            context.area.tag_redraw()

    def _begin_drag(self, context, obj: bpy.types.Object, fidx: int, loc: Vector, norm: Vector, mouse_xy):
        self._free_bm("_orig_bm")
        self._free_post_commit()
        self.active_obj = obj
        self.active_face_idx = fidx
        self.active_vface_indices = set(get_virtual_face_indices(obj, fidx)) or {fidx}
        self.face_polys, self.boundary_loops = get_virtual_face_world_loops(context, obj, fidx)
        self.face_verts = [v for loop in self.boundary_loops for v in loop] or _face_world_verts(context, obj, fidx)
        self.face_origin = loc.copy()
        self.face_normal = norm.normalized()
        self.offset_limit = compute_pushpull_limit(obj, fidx)
        self.hit_limit = False
        self._orig_bm = _snapshot_mesh_bm(obj)
        self.start_t = self._ray_param_along_normal(context, mouse_xy)
        self.start_mouse_xy = mouse_xy
        self.current_dist = 0.0
        self._last_preview_dist = 0.0
        self.dragging = True
        self._draw_drag_preview(context, mouse_xy)

    def _commit(self, context, dist: float):
        if self.active_obj is None or self.active_face_idx < 0 or abs(dist) < 1e-5:
            self._cancel_active_drag(context)
            return
        # Restore exact pre-drag mesh -> 1 clean Undo step -> apply final extrusion!
        snap_for_retro = None
        if self._orig_bm is not None:
            _restore_mesh_bm(self.active_obj, self._orig_bm)
            snap_for_retro = self._orig_bm
            self._orig_bm = None

        bpy.ops.ed.undo_push(message="SketchUp Push/Pull")
        ok = pushpull_face(
            self.active_obj,
            self.active_face_idx,
            dist,
            create_new_face=self.create_new_face,
            allow_cutout=True,
            stretch_mode=self.stretch_mode,
        )
        if ok:
            context.scene.skp.last_pushpull_dist = dist
            context.scene.skp.vcb_value = format_length(dist, context.scene)
            if snap_for_retro is not None:
                self._free_post_commit()
                self._post_commit = {
                    "obj": self.active_obj,
                    "face_idx": self.active_face_idx,
                    "bm": snap_for_retro,
                    "create_new_face": self.create_new_face,
                    "stretch_mode": self.stretch_mode,
                    "sign": -1.0 if dist < 0.0 else 1.0,
                }
                snap_for_retro = None

        if snap_for_retro is not None:
            snap_for_retro.free()

        self.dragging = False
        self.active_obj = None
        self.active_face_idx = -1
        self.ref_point = None
        self._last_preview_dist = 0.0
        OVERLAY_STATE.clear_preview()
        if context.area:
            context.area.tag_redraw()

    def _try_repeat_last(self, context, obj: bpy.types.Object, fidx: int) -> bool:
        last_dist = context.scene.skp.last_pushpull_dist
        if obj is None or fidx < 0 or abs(last_dist) <= 1e-5:
            return False
        if is_face_curved_or_smoothed(obj, fidx):
            return False
        self._free_bm("_orig_bm")
        self._orig_bm = _snapshot_mesh_bm(obj)
        self.active_obj = obj
        self.active_face_idx = fidx
        self._commit(context, last_dist)
        self.last_click_time = 0.0
        self.last_click_key = ()
        return True

    @viewport_modal
    def modal(self, context, event):
        mouse_xy = (event.mouse_region_x, event.mouse_region_y)

        if not is_sketchup_context(context) or context.scene.skp.active_tool != "PUSHPULL":
            self._finish(context)
            return {'FINISHED', 'PASS_THROUGH'}

        if event.type in {'MOUSEMOVE', 'LEFTMOUSE', 'RIGHTMOUSE'}:
            region = context.region
            outside = (
                not region
                or region.type != 'WINDOW'
                or not (0 <= mouse_xy[0] < region.width and 0 <= mouse_xy[1] < region.height)
            )
            if outside or any(
                r.type in {'UI', 'TOOLS', 'TOOL_HEADER', 'HEADER'}
                and r.width > 1
                and r.height > 1
                and r.x <= event.mouse_x < r.x + r.width
                and r.y <= event.mouse_y < r.y + r.height
                for r in context.area.regions
            ):
                return {'PASS_THROUGH'}

        if event.type in {'MIDDLEMOUSE', 'WHEELUPMOUSE', 'WHEELDOWNMOUSE', 'WHEELINMOUSE', 'WHEELOUTMOUSE'}:
            return {'PASS_THROUGH'}

        # SketchUp Ctrl toggle: create a new starting face (+)
        if event.type in {'LEFT_CTRL', 'RIGHT_CTRL'} and event.value == 'PRESS':
            self.create_new_face = not self.create_new_face
            if self.create_new_face:
                self.stretch_mode = False
            if self.dragging:
                self._draw_drag_preview(context, mouse_xy, force_mesh=True)
            else:
                self._draw_hover(context, mouse_xy)
            return {'RUNNING_MODAL'}

        # SketchUp 2027 Alt toggle: Stretch Mode (stretches connected sloped faces continuously)
        if event.type in {'LEFT_ALT', 'RIGHT_ALT'} and event.value == 'PRESS':
            self.stretch_mode = not self.stretch_mode
            if self.stretch_mode:
                self.create_new_face = False
            if self.dragging:
                self._draw_drag_preview(context, mouse_xy, force_mesh=True)
            else:
                self._draw_hover(context, mouse_xy)
            return {'RUNNING_MODAL'}

        vcb_res = handle_vcb_key_event(event, context.scene)
        if vcb_res == 'CONSUMED':
            if context.area:
                context.area.tag_redraw()
            return {'RUNNING_MODAL'}
        if vcb_res == 'COMMIT':
            dist = parse_length(context.scene.skp.vcb_buffer, context.scene)
            context.scene.skp.vcb_buffer = ""
            if dist is not None and self.dragging:
                if dist > 0 and self.current_dist < -1e-4:
                    dist = -dist
                self._commit(context, dist)
            elif dist is not None and not self.dragging and self._post_commit is not None:
                # SketchUp 2027 retroactive VCB adjustment right after finishing a Push/Pull!
                pc = self._post_commit
                obj = pc["obj"]
                if obj is not None and obj.name in bpy.data.objects and abs(dist) >= 1e-5:
                    if dist > 0 and pc["sign"] < 0:
                        dist = -dist
                    if _restore_mesh_bm(obj, pc["bm"]):
                        if pushpull_face(
                            obj,
                            pc["face_idx"],
                            dist,
                            create_new_face=pc["create_new_face"],
                            allow_cutout=True,
                            stretch_mode=pc["stretch_mode"],
                        ):
                            context.scene.skp.last_pushpull_dist = dist
                            context.scene.skp.vcb_value = format_length(dist, context.scene)
                            if context.area:
                                context.area.tag_redraw()
            return {'RUNNING_MODAL'}

        if event.type == 'MOUSEMOVE':
            if self.dragging:
                self.current_dist = self._compute_drag_distance(context, mouse_xy)
                self._draw_drag_preview(context, mouse_xy)
            else:
                self._draw_hover(context, mouse_xy)
            return {'RUNNING_MODAL'}

        # Native Blender DOUBLE_CLICK -> repeat last Push/Pull distance
        if event.type == 'LEFTMOUSE' and event.value == 'DOUBLE_CLICK':
            if self.dragging and self.active_obj is not None and abs(self.current_dist) < 1e-3:
                self._cancel_active_drag(context)
            hit, _, _, fidx, obj = self._draw_hover(context, mouse_xy)
            if hit and obj is not None and fidx >= 0:
                self._try_repeat_last(context, obj, fidx)
            return {'RUNNING_MODAL'}

        # Auto-detect Click-Drag-Release (if user dragged > 6px and released LMB, commit immediately!)
        if event.type == 'LEFTMOUSE' and event.value == 'RELEASE' and self.dragging:
            moved_px = math.hypot(mouse_xy[0] - self.start_mouse_xy[0], mouse_xy[1] - self.start_mouse_xy[1])
            if moved_px > 6.0 and abs(self.current_dist) >= 1e-4:
                self._commit(context, self.current_dist)
            return {'RUNNING_MODAL'}

        if event.type == 'LEFTMOUSE' and event.value == 'PRESS':
            now = time.monotonic()
            if self.dragging:
                click_key = (self.active_obj.name, self.active_face_idx) if self.active_obj else ()
                if (
                    click_key
                    and click_key == self.last_click_key
                    and (now - self.last_click_time) < 0.38
                    and abs(self.current_dist) < 1e-3
                    and abs(context.scene.skp.last_pushpull_dist) > 1e-5
                ):
                    obj_r, fidx_r = self.active_obj, self.active_face_idx
                    self._cancel_active_drag(context)
                    self._try_repeat_last(context, obj_r, fidx_r)
                    return {'RUNNING_MODAL'}
                self._commit(context, self.current_dist)
                return {'RUNNING_MODAL'}

            hit, loc, norm, fidx, obj = self._draw_hover(context, mouse_xy)
            if hit and obj is not None and obj.type == 'MESH' and fidx >= 0:
                self.last_click_time = now
                self.last_click_key = (obj.name, fidx)
                self._begin_drag(context, obj, fidx, loc, norm, mouse_xy)
            else:
                # Pre-selected face fallback (SketchUp 2027: click anywhere to pull pre-selected face!)
                presel = _find_preselected_face(context)
                if presel is not None:
                    p_obj, p_fidx, p_loc, p_norm = presel
                    self.last_click_time = now
                    self.last_click_key = (p_obj.name, p_fidx)
                    self._begin_drag(context, p_obj, p_fidx, p_loc, p_norm, mouse_xy)
            return {'RUNNING_MODAL'}

        if event.type in {'RIGHTMOUSE', 'ESC'} and event.value == 'PRESS':
            if self.dragging:
                self._cancel_active_drag(context)
                return {'RUNNING_MODAL'}
            self._finish(context)
            bpy.ops.skp.tool_select()
            return {'FINISHED'}

        target = modal_shortcut(event, self.bl_idname)
        if target in {'skp.zoom_extents', 'skp.back_edges'}:
            return {'PASS_THROUGH'}
        if target:
            return finish_shortcut(self, context, target)

        return {'RUNNING_MODAL'}


def register():
    bpy.utils.register_class(SKP_OT_tool_pushpull)


def unregister():
    bpy.utils.unregister_class(SKP_OT_tool_pushpull)
