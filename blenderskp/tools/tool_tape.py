"""SketchUp Tape Measure tool (T) — Real-time distance measurement & Construction Guides."""

from __future__ import annotations

from typing import Optional

import bpy
from bpy.types import Operator
from mathutils import Vector

from ..keymap_manager import viewport_modal, finish_shortcut, modal_shortcut
from ..mode_manager import is_sketchup_context
from ..vcb import OVERLAY_STATE, format_length, handle_vcb_key_event, parse_length
from .inference import axis_color, axis_lock_from_event, infer_point, update_cursor_overlay


class SKP_OT_tool_tape(Operator):
    """Tape Measure Tool (T) — Measure 3D distances & create dashed Construction Guides (Ctrl toggles guides)"""

    bl_idname = "skp.tool_tape"
    bl_label = "Tape Measure (T)"

    @classmethod
    def poll(cls, context):
        return is_sketchup_context(context) and context.area and context.area.type == 'VIEW_3D'

    def invoke(self, context, event):
        if context.area.type != 'VIEW_3D':
            return {'CANCELLED'}
        self.p1: Optional[Vector] = None
        self.last_dir: Vector = Vector((1.0, 0.0, 0.0))
        self.axis_lock: Optional[str] = None
        self.create_guide: bool = True

        skp = context.scene.skp
        skp.active_tool = "TAPE"
        skp.vcb_label = "Length"
        skp.vcb_value = ""
        skp.vcb_buffer = ""
        skp.vcb_hint = "Click 2 points to measure & drop a Construction Guide (Ctrl toggles Guide mode, type length + Enter)."

        context.window.cursor_modal_set('CROSSHAIR')
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def _finish(self, context):
        OVERLAY_STATE.clear_preview()
        context.window.cursor_modal_restore()
        context.scene.skp.vcb_buffer = ""
        if context.area:
            context.area.tag_redraw()

    def _update_preview(self, context, mouse_xy):
        OVERLAY_STATE.clear_preview()
        hit = infer_point(context, mouse_xy, anchor=self.p1, axis_lock=self.axis_lock)
        update_cursor_overlay(mouse_xy, hit)

        skp = context.scene.skp
        if self.p1 is not None:
            delta = hit.point - self.p1
            dist = delta.length
            if dist > 1e-5:
                self.last_dir = delta / dist
            col = axis_color(self.axis_lock or hit.axis_inferred)
            OVERLAY_STATE.lines.append((self.p1, hit.point, col, 1.8, True))
            OVERLAY_STATE.points.append((self.p1, (0.95, 0.72, 0.05, 1.0), 8.0))
            skp.vcb_value = format_length(dist, context.scene)
            mode_tag = " [Guide]" if self.create_guide else " [Measure]"
            OVERLAY_STATE.cursor_label = f"{format_length(dist, context.scene)}{mode_tag}"
        if context.area:
            context.area.tag_redraw()
        return hit

    @viewport_modal
    def modal(self, context, event):
        mouse_xy = (event.mouse_region_x, event.mouse_region_y)
        if event.type in {'MIDDLEMOUSE', 'WHEELUPMOUSE', 'WHEELDOWNMOUSE', 'WHEELINMOUSE', 'WHEELOUTMOUSE'}:
            return {'PASS_THROUGH'}

        if event.type in {'LEFT_CTRL', 'RIGHT_CTRL'} and event.value == 'PRESS':
            self.create_guide = not self.create_guide
            self._update_preview(context, mouse_xy)
            return {'RUNNING_MODAL'}

        handled, self.axis_lock = axis_lock_from_event(event, self.axis_lock)
        if handled:
            self._update_preview(context, mouse_xy)
            return {'RUNNING_MODAL'}

        vcb_res = handle_vcb_key_event(event, context.scene)
        if vcb_res == 'CONSUMED':
            if context.area:
                context.area.tag_redraw()
            return {'RUNNING_MODAL'}
        if vcb_res == 'COMMIT':
            dist = parse_length(context.scene.skp.vcb_buffer, context.scene)
            context.scene.skp.vcb_buffer = ""
            if dist is not None and self.p1 is not None and abs(dist) > 1e-5:
                p2 = self.p1 + self.last_dir * dist
                if self.create_guide:
                    OVERLAY_STATE.guides.append((self.p1.copy(), p2.copy()))
                context.scene.skp.vcb_value = format_length(abs(dist), context.scene)
                self.p1 = None
                self.axis_lock = None
                self._update_preview(context, mouse_xy)
            return {'RUNNING_MODAL'}

        if event.type == 'MOUSEMOVE':
            self._update_preview(context, mouse_xy)
            return {'RUNNING_MODAL'}

        if event.type == 'LEFTMOUSE' and event.value == 'PRESS':
            hit = self._update_preview(context, mouse_xy)
            if self.p1 is None:
                self.p1 = hit.point.copy()
            else:
                if self.create_guide and (hit.point - self.p1).length > 1e-5:
                    OVERLAY_STATE.guides.append((self.p1.copy(), hit.point.copy()))
                self.p1 = None
                self.axis_lock = None
            self._update_preview(context, mouse_xy)
            return {'RUNNING_MODAL'}

        if event.type in {'RIGHTMOUSE', 'ESC'} and event.value == 'PRESS':
            if self.p1 is not None:
                self.p1 = None
                self.axis_lock = None
                self._update_preview(context, mouse_xy)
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
    bpy.utils.register_class(SKP_OT_tool_tape)


def unregister():
    bpy.utils.unregister_class(SKP_OT_tool_tape)
