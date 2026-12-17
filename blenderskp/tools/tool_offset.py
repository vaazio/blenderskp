"""SketchUp Offset tool (F) — Planar face inset/outset with VCB exact distance."""

from __future__ import annotations

import time
from typing import Optional

import bpy
from bpy.types import Operator
from mathutils import Vector
from mathutils.geometry import intersect_line_plane

from ..keymap_manager import viewport_modal, finish_shortcut, modal_shortcut
from ..mode_manager import is_sketchup_context
from ..vcb import OVERLAY_STATE, format_length, handle_vcb_key_event, parse_length
from .cad_geometry import get_virtual_face_world_loops, offset_face
from .inference import view_ray
from .tool_pushpull import _face_world_verts, _is_closed_group_or_component, _pick_face


class SKP_OT_tool_offset(Operator):
    """Offset Tool (F) — Hover a face, drag inward or outward to offset perimeter (or type distance + Enter)"""

    bl_idname = "skp.tool_offset"
    bl_label = "Offset (F)"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return is_sketchup_context(context) and context.area and context.area.type == 'VIEW_3D'

    def invoke(self, context, event):
        if context.area is None or context.area.type != 'VIEW_3D':
            return {'CANCELLED'}
        if context.region is None or context.region.type != 'WINDOW':
            region = next((r for r in context.area.regions if r.type == 'WINDOW'), None)
            if region is None:
                return {'CANCELLED'}
            with context.temp_override(region=region):
                return bpy.ops.skp.tool_offset('INVOKE_REGION_WIN')
        self.dragging: bool = False
        self.active_obj: Optional[bpy.types.Object] = None
        self.active_face_idx: int = -1
        self.face_verts: list[Vector] = []
        self.face_center: Vector = Vector((0.0, 0.0, 0.0))
        self.face_normal: Vector = Vector((0.0, 0.0, 1.0))
        self.start_r: float = 0.0
        self.current_dist: float = 0.0
        self._last_click_time: float = 0.0
        self._last_click_xy: tuple[int, int] = (0, 0)

        skp = context.scene.skp
        skp.active_tool = "OFFSET"
        skp.vcb_label = "Distance"
        skp.vcb_value = ""
        skp.vcb_buffer = ""
        skp.vcb_hint = "Click a face and drag inward/outward (or type distance + Enter). Double-click repeats last distance."

        context.window.cursor_modal_set('CROSSHAIR')
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def _finish(self, context):
        OVERLAY_STATE.clear_preview()
        context.window.cursor_modal_restore()
        context.scene.skp.vcb_buffer = ""
        if context.area:
            context.area.tag_redraw()

    def _cursor_radius_on_plane(self, context, mouse_xy) -> float:
        origin, direction = view_ray(context, mouse_xy)
        pt = intersect_line_plane(origin, origin + direction, self.face_center, self.face_normal)
        if pt is None:
            return self.start_r
        return (pt - self.face_center).length

    def _draw_hover(self, context, mouse_xy):
        OVERLAY_STATE.clear_preview()
        hit, loc, norm, fidx, obj = _pick_face(context, mouse_xy)
        if hit and obj is not None and obj.type == 'MESH' and fidx >= 0 and not _is_closed_group_or_component(obj):
            face_polys, boundary_loops = get_virtual_face_world_loops(context, obj, fidx)
            for poly in face_polys:
                OVERLAY_STATE.polys.append((poly, (0.90, 0.45, 0.12, 0.22)))
            for loop in boundary_loops:
                for i in range(len(loop)):
                    OVERLAY_STATE.lines.append((loop[i], loop[(i + 1) % len(loop)], (0.86, 0.18, 0.14, 0.95), 2.0, False))
            OVERLAY_STATE.cursor_pos = mouse_xy
            OVERLAY_STATE.cursor_label = "Offset Face"
            OVERLAY_STATE.cursor_color = (0.86, 0.18, 0.14, 1.0)
        if context.area:
            context.area.tag_redraw()
        return hit, loc, norm, fidx, obj

    def _draw_drag_preview(self, context, mouse_xy):
        OVERLAY_STATE.clear_preview()
        if self.face_verts:
            avg_r = sum((v - self.face_center).length for v in self.face_verts) / len(self.face_verts)
            scale = max(0.05, (avg_r - self.current_dist) / max(1e-4, avg_r))
            preview = [self.face_center + (v - self.face_center) * scale for v in self.face_verts]
            for i in range(len(preview)):
                OVERLAY_STATE.lines.append((preview[i], preview[(i + 1) % len(preview)], (0.88, 0.16, 0.16, 1.0), 2.2, False))
        context.scene.skp.vcb_value = format_length(abs(self.current_dist), context.scene)
        OVERLAY_STATE.cursor_pos = mouse_xy
        OVERLAY_STATE.cursor_label = f"Offset {format_length(self.current_dist, context.scene)}"
        OVERLAY_STATE.cursor_color = (0.88, 0.16, 0.16, 1.0)
        if context.area:
            context.area.tag_redraw()

    def _commit(self, context, dist: float):
        if self.active_obj is None or self.active_face_idx < 0 or abs(dist) < 1e-5:
            self.dragging = False
            return
        bpy.ops.ed.undo_push(message="SketchUp Offset")
        if offset_face(self.active_obj, self.active_face_idx, dist):
            context.scene.skp.last_offset_dist = dist
            context.scene.skp.vcb_value = format_length(abs(dist), context.scene)
        self.dragging = False
        self.active_obj = None
        self.active_face_idx = -1
        OVERLAY_STATE.clear_preview()
        if context.area:
            context.area.tag_redraw()

    @viewport_modal
    def modal(self, context, event):
        mouse_xy = (event.mouse_region_x, event.mouse_region_y)
        if event.type in {'MIDDLEMOUSE', 'WHEELUPMOUSE', 'WHEELDOWNMOUSE', 'WHEELINMOUSE', 'WHEELOUTMOUSE'}:
            return {'PASS_THROUGH'}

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
            return {'RUNNING_MODAL'}

        if event.type == 'MOUSEMOVE':
            if self.dragging:
                r = self._cursor_radius_on_plane(context, mouse_xy)
                # Positive = inward offset
                self.current_dist = self.start_r - r
                self._draw_drag_preview(context, mouse_xy)
            else:
                self._draw_hover(context, mouse_xy)
            return {'RUNNING_MODAL'}

        if event.type == 'LEFTMOUSE' and event.value == 'PRESS':
            now = time.monotonic()
            is_dbl = (
                (now - self._last_click_time) <= context.preferences.inputs.mouse_double_click_time / 1000.0
                and ((mouse_xy[0] - self._last_click_xy[0]) ** 2 + (mouse_xy[1] - self._last_click_xy[1]) ** 2) <= 36
            )
            self._last_click_time = now
            self._last_click_xy = mouse_xy

            if not self.dragging:
                hit, loc, norm, fidx, obj = self._draw_hover(context, mouse_xy)
                if hit and obj is not None and obj.type == 'MESH' and fidx >= 0 and not _is_closed_group_or_component(obj):
                    last_d = float(context.scene.skp.last_offset_dist)
                    if is_dbl and abs(last_d) > 1e-5:
                        self.active_obj = obj
                        self.active_face_idx = fidx
                        self._commit(context, last_d)
                        return {'RUNNING_MODAL'}
                    verts = _face_world_verts(context, obj, fidx)
                    if verts:
                        self.active_obj = obj
                        self.active_face_idx = fidx
                        self.face_verts = verts
                        self.face_center = sum(verts, Vector((0.0, 0.0, 0.0))) / len(verts)
                        self.face_normal = norm.normalized()
                        self.start_r = self._cursor_radius_on_plane(context, mouse_xy)
                        self.current_dist = 0.0
                        self.dragging = True
                        self._draw_drag_preview(context, mouse_xy)
            else:
                if is_dbl and abs(self.current_dist) < 1e-4 and abs(context.scene.skp.last_offset_dist) > 1e-5:
                    self._commit(context, float(context.scene.skp.last_offset_dist))
                else:
                    self._commit(context, self.current_dist)
            return {'RUNNING_MODAL'}

        if event.type in {'RIGHTMOUSE', 'ESC'} and event.value == 'PRESS':
            if self.dragging:
                self.dragging = False
                OVERLAY_STATE.clear_preview()
                if context.area:
                    context.area.tag_redraw()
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
    bpy.utils.register_class(SKP_OT_tool_offset)


def unregister():
    bpy.utils.unregister_class(SKP_OT_tool_offset)
