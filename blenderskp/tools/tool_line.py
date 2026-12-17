"""SketchUp Line tool (L) — Continuous CAD line drawing with RGB inference & VCB length."""

from __future__ import annotations

from typing import Optional

import bpy
from bpy.types import Operator
from mathutils import Vector

from ..keymap_manager import viewport_modal, finish_shortcut, modal_shortcut
from ..mode_manager import is_sketchup_context
from ..vcb import OVERLAY_STATE, format_length, handle_vcb_key_event, parse_coords, parse_length
from .cad_geometry import add_line_segment
from .inference import (
    COL_MAGENTA, InferenceMemory, axis_color, axis_lock_from_event, infer_point, update_cursor_overlay,
)


class SKP_OT_tool_line(Operator):
    """Line Tool (L) — Draw edges with RGB axis snapping, arrow-key locks, VCB length & auto face closing"""

    bl_idname = "skp.tool_line"
    bl_label = "Line (L)"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return is_sketchup_context(context) and context.area and context.area.type == 'VIEW_3D'

    def invoke(self, context, event):
        if context.region.type != 'WINDOW':
            region = next((r for r in context.area.regions if r.type == 'WINDOW'), None)
            if region is None:
                return {'CANCELLED'}
            with context.temp_override(region=region):
                return bpy.ops.skp.tool_line('INVOKE_REGION_WIN')
        if context.area.type != 'VIEW_3D':
            self.report({'WARNING'}, "Run Line tool inside 3D Viewport")
            return {'CANCELLED'}

        self.memory = InferenceMemory()
        self.start_hit = None
        self.start_face_normal: Optional[Vector] = None
        self.inference_mode: str = 'ALL'
        self.locked_direction = None
        self.start_point: Optional[Vector] = None
        self.current_point: Optional[Vector] = None
        self.target_obj: Optional[bpy.types.Object] = None
        self.axis_lock: Optional[str] = None
        self.last_dir: Vector = Vector((1.0, 0.0, 0.0))

        skp = context.scene.skp
        skp.active_tool = "LINE"
        skp.vcb_label = "Length"
        skp.vcb_value = ""
        skp.vcb_buffer = ""
        skp.vcb_hint = "Click start point. Arrows lock axes/perpendicular. Alt cycles inferences. Shift locks direction."

        context.window.cursor_modal_set('CROSSHAIR')
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def _finish(self, context):
        OVERLAY_STATE.clear_preview()
        context.window.cursor_modal_restore()
        context.scene.skp.vcb_buffer = ""
        if context.area:
            context.area.tag_redraw()

    def _refresh_preview(self, context, mouse_xy):
        OVERLAY_STATE.clear_preview()
        hit = infer_point(
            context,
            mouse_xy,
            anchor=self.start_point,
            axis_lock=self.axis_lock,
            plane_origin=self.start_point,
            plane_normal=self.start_face_normal,
            locked_direction=self.locked_direction,
            memory=self.memory,
            start_face_normal=self.start_face_normal,
            inference_mode=self.inference_mode,
        )
        self.current_point = hit.point.copy()
        update_cursor_overlay(mouse_xy, hit)

        skp = context.scene.skp
        if self.start_point is not None:
            delta = self.current_point - self.start_point
            dist = delta.length
            if dist > 1e-5:
                self.last_dir = delta / dist
            col = axis_color(self.axis_lock or hit.axis_inferred)
            if self.locked_direction is not None:
                col = COL_MAGENTA
            width = 4.0 if self.locked_direction is not None or self.axis_lock else 2.0
            OVERLAY_STATE.lines.append((self.start_point, self.current_point, col, width, False))
            OVERLAY_STATE.points.append((self.start_point, (0.10, 0.72, 0.25, 1.0), 8.0))
            skp.vcb_value = format_length(dist, context.scene)
        else:
            skp.vcb_value = ""

        if context.area:
            context.area.tag_redraw()
        return hit

    def _commit_segment(self, context, p2: Vector, hit=None):
        if self.start_point is None or (p2 - self.start_point).length < 1e-5:
            return
        seg_dir = (p2 - self.start_point).normalized()
        bpy.ops.ed.undo_push(message="SketchUp Line")
        obj, face_closed = add_line_segment(context, self.start_point, p2, self.target_obj,
                                            hit1=self.start_hit, hit2=hit)
        self.locked_direction = None
        # Vertex and edge indices may have changed after this commit.
        self.start_hit = None
        self.memory.pending = None
        # Seed local edge direction from the committed segment so chained perpendicular drawing works!
        ref_n = self.start_face_normal if (self.start_face_normal and self.start_face_normal.length > 1e-6) else Vector((0.0, 0.0, 1.0))
        self.memory.edge = (seg_dir, ref_n.copy())
        self.target_obj = obj
        if face_closed:
            context.scene.skp.vcb_hint = "Face completed. Click to start another line."
            self.target_obj = None
            self.start_point = None
            self.start_face_normal = None
        else:
            context.scene.skp.vcb_hint = "Click next point or press Esc to end the chain."
            self.start_point = p2.copy()
            if hit is not None and hit.normal is not None and hit.normal.length > 1e-6:
                self.start_face_normal = hit.normal.normalized()
        self.axis_lock = None
        return face_closed

    def _commit_and_preview(self, context, mouse_xy, point, hit=None):
        start = self.start_point
        closed = self._commit_segment(context, point, hit)
        self._refresh_preview(context, mouse_xy)
        if closed:
            OVERLAY_STATE.lines.append((start, point, (0.1, 0.45, 1, 1), 3, False))
            OVERLAY_STATE.cursor_label = "Face completed"

    @viewport_modal
    def modal(self, context, event):
        mouse_xy = (event.mouse_region_x, event.mouse_region_y)

        if not is_sketchup_context(context) or context.scene.skp.active_tool != "LINE":
            self._finish(context)
            return {'FINISHED', 'PASS_THROUGH'}
        # A modal tool receives events over the tray and header as well.
        # Let those clicks reach the UI instead of drawing outside the canvas.
        if event.type in {'MOUSEMOVE', 'LEFTMOUSE', 'RIGHTMOUSE'}:
            region = context.region
            outside = (not region or region.type != 'WINDOW'
                       or not (0 <= mouse_xy[0] < region.width and 0 <= mouse_xy[1] < region.height))
            if outside or any(
                r.type in {'UI', 'TOOLS', 'TOOL_HEADER', 'HEADER'} and r.width > 1 and r.height > 1
                and r.x <= event.mouse_x < r.x + r.width and r.y <= event.mouse_y < r.y + r.height
                for r in context.area.regions
            ):
                return {'PASS_THROUGH'}

        if event.type in {'LEFT_SHIFT', 'RIGHT_SHIFT'}:
            self.locked_direction = None
            if event.value == 'PRESS' and self.start_point is not None:
                delta = self.current_point - self.start_point
                if delta.length > 1e-5:
                    self.locked_direction = delta.normalized()
            self._refresh_preview(context, mouse_xy)
            return {'RUNNING_MODAL'}

        # Pass through middle-mouse camera navigation (Orbit / Pan / Zoom)
        if event.type in {'MIDDLEMOUSE', 'WHEELUPMOUSE', 'WHEELDOWNMOUSE', 'WHEELINMOUSE', 'WHEELOUTMOUSE'}:
            return {'PASS_THROUGH'}

        # SketchUp 2027 Alt toggle: cycle All Inferences -> All Off -> Parallel/Perpendicular Only
        if event.type in {'LEFT_ALT', 'RIGHT_ALT'} and event.value == 'PRESS':
            cycle = {'ALL': 'OFF', 'OFF': 'PAR_PERP', 'PAR_PERP': 'ALL'}
            labels = {
                'ALL': "Inferences: All On",
                'OFF': "Inferences: Off",
                'PAR_PERP': "Inferences: Parallel / Perpendicular Only",
            }
            self.inference_mode = cycle.get(self.inference_mode, 'ALL')
            context.scene.skp.vcb_hint = labels[self.inference_mode]
            self._refresh_preview(context, mouse_xy)
            return {'RUNNING_MODAL'}

        # Arrow key axis lock (Right=X, Left=Y, Up=Z, Down=Perpendicular To Face / Parallel / Perpendicular)
        has_tilted = bool(
            self.start_face_normal is not None
            and self.start_face_normal.length > 1e-6
            and max(abs(self.start_face_normal.x), abs(self.start_face_normal.y), abs(self.start_face_normal.z)) < 0.995
        )
        if event.type == 'DOWN_ARROW' and event.value == 'PRESS' and not self.memory.edge and not has_tilted:
            self._refresh_preview(context, mouse_xy)
            if not self.memory.edge and not has_tilted:
                context.scene.skp.vcb_hint = "Hover an edge or tilted face before locking parallel/perpendicular."
                return {'RUNNING_MODAL'}
        handled, self.axis_lock = axis_lock_from_event(event, self.axis_lock, has_tilted_face=has_tilted)
        if handled:
            self.locked_direction = None
            self._refresh_preview(context, mouse_xy)
            return {'RUNNING_MODAL'}

        # VCB numeric typing
        vcb_res = handle_vcb_key_event(event, context.scene)
        if vcb_res == 'CONSUMED':
            if context.area:
                context.area.tag_redraw()
            return {'RUNNING_MODAL'}
        if vcb_res == 'COMMIT':
            buf = context.scene.skp.vcb_buffer
            context.scene.skp.vcb_buffer = ""
            coords = parse_coords(buf, context.scene)
            if coords is not None:
                mode, vec = coords
                if self.start_point is None:
                    if mode == 'ABS':
                        self.start_point = vec.copy()
                        self.start_hit = None
                        self.target_obj = None
                        self._refresh_preview(context, mouse_xy)
                else:
                    p2 = vec if mode == 'ABS' else (self.start_point + vec)
                    self._commit_and_preview(context, mouse_xy, p2)
                return {'RUNNING_MODAL'}
            length = parse_length(buf, context.scene)
            if length is not None and self.start_point is not None and abs(length) > 1e-5:
                p2 = self.start_point + self.last_dir * length
                self._commit_and_preview(context, mouse_xy, p2)
            return {'RUNNING_MODAL'}

        if event.type == 'MOUSEMOVE':
            self._refresh_preview(context, mouse_xy)
            return {'RUNNING_MODAL'}

        if event.type == 'LEFTMOUSE' and event.value == 'PRESS':
            hit = self._refresh_preview(context, mouse_xy)
            if self.start_point is None:
                self.start_point = hit.point.copy()
                self.start_hit = hit
                self.start_face_normal = hit.normal.normalized() if (hit.normal is not None and hit.normal.length > 1e-6) else Vector((0.0, 0.0, 1.0))
                self.target_obj = hit.obj
                context.scene.skp.vcb_hint = "Click end point or type a length. Hold Shift to lock direction."
                self._refresh_preview(context, mouse_xy)
            else:
                self._commit_and_preview(context, mouse_xy, hit.point, hit)
            return {'RUNNING_MODAL'}

        if event.type in {'RIGHTMOUSE', 'ESC'} and event.value == 'PRESS':
            if self.start_point is not None:
                self.start_hit = self.target_obj = self.locked_direction = None
                self.start_face_normal = None
                context.scene.skp.vcb_hint = "Click start point."
                self.start_point = None
                self.axis_lock = None
                context.scene.skp.vcb_buffer = ""
                self._refresh_preview(context, mouse_xy)
                return {'RUNNING_MODAL'}
            # In an open container Esc cancels the chain, Space switches to Select.
            if event.type == 'ESC' and context.edit_object is not None:
                from .cad_geometry import container_path
                if container_path(context.edit_object):
                    return {'RUNNING_MODAL'}
            self._finish(context)
            bpy.ops.skp.tool_select()
            return {'FINISHED'}

        # Exit cleanly when switching directly to another SketchUp tool hotkey
        target = modal_shortcut(event, self.bl_idname)
        if target in {'skp.zoom_extents', 'skp.back_edges'}:
            return {'PASS_THROUGH'}
        if target:
            return finish_shortcut(self, context, target)

        return {'RUNNING_MODAL'}


def register():
    bpy.utils.register_class(SKP_OT_tool_line)


def unregister():
    bpy.utils.unregister_class(SKP_OT_tool_line)
