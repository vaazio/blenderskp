"""SketchUp Rectangle (R), Circle (C), and 2-Point Arc (A) CAD tools."""

from __future__ import annotations

import math
from typing import Optional

import bpy
from bpy.types import Operator
from mathutils import Vector

from ..keymap_manager import viewport_modal, finish_shortcut, modal_shortcut
from ..mode_manager import is_sketchup_context
from ..vcb import (
    OVERLAY_STATE,
    format_length,
    handle_vcb_key_event,
    parse_length,
    parse_pair_lengths,
    parse_sides,
)
from .cad_geometry import add_polygon_face, add_polyline_edges, make_plane_basis
from .inference import axis_lock_from_event, axis_vector, infer_point, update_cursor_overlay


def _plane_normal_for_lock(axis_lock: Optional[str], default_normal: Vector) -> Vector:
    if axis_lock in {'X', 'Y', 'Z'}:
        return axis_vector(axis_lock)
    return default_normal.normalized() if default_normal.length > 1e-6 else Vector((0.0, 0.0, 1.0))


def _is_over_ui_region(context: bpy.types.Context, event: bpy.types.Event, mouse_xy: tuple[float, float]) -> bool:
    region = context.region
    outside = (
        not region
        or region.type != 'WINDOW'
        or not (0 <= mouse_xy[0] < region.width and 0 <= mouse_xy[1] < region.height)
    )
    return outside or any(
        r.type in {'UI', 'TOOLS', 'TOOL_HEADER', 'HEADER'}
        and r.width > 1
        and r.height > 1
        and r.x <= event.mouse_x < r.x + r.width
        and r.y <= event.mouse_y < r.y + r.height
        for r in context.area.regions
    )


# ---------------------------------------------------------------------------
# Rectangle Tool (R)
# ---------------------------------------------------------------------------

class SKP_OT_tool_rectangle(Operator):
    """Rectangle Tool (R) — Click 2 corners or type 'width, length' (e.g. '4, 2.5') + Enter"""

    bl_idname = "skp.tool_rectangle"
    bl_label = "Rectangle (R)"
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
                return bpy.ops.skp.tool_rectangle('INVOKE_REGION_WIN')
        self.p1: Optional[Vector] = None
        self.plane_normal: Vector = Vector((0.0, 0.0, 1.0))
        self.u: Vector = Vector((1.0, 0.0, 0.0))
        self.v: Vector = Vector((0.0, 1.0, 0.0))
        self.corners: list[Vector] = []
        self.sign_u: float = 1.0
        self.sign_v: float = 1.0
        self.target_obj: Optional[bpy.types.Object] = None
        self.axis_lock: Optional[str] = None

        skp = context.scene.skp
        skp.active_tool = "RECTANGLE"
        skp.vcb_label = "Dimensions"
        skp.vcb_value = ""
        skp.vcb_buffer = ""
        skp.vcb_hint = "Click first corner, then opposite corner (or type 'width, length' + Enter). Arrows lock plane."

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
        p_norm = _plane_normal_for_lock(self.axis_lock, self.plane_normal)
        hit = infer_point(
            context,
            mouse_xy,
            plane_origin=self.p1,
            plane_normal=p_norm if self.p1 is not None else None,
        )
        update_cursor_overlay(mouse_xy, hit)

        skp = context.scene.skp
        if self.p1 is not None:
            # AutoDrawingPlane: if started on a corner/edge and dragging across a face containing p1,
            # automatically align the rectangle plane to that face (e.g. drawing on vertical walls!)
            if self.axis_lock is None and hit.kind == 'ON_FACE' and hit.normal.length > 1e-5:
                hn = hit.normal.normalized()
                if abs((hit.point - self.p1).dot(hn)) < 2e-3:
                    self.plane_normal = hn
                    p_norm = hn
            u, v, n = make_plane_basis(p_norm)
            self.u, self.v = u, v
            delta = hit.point - self.p1
            du = delta.dot(u)
            dv = delta.dot(v)
            self.sign_u = -1.0 if du < 0 else 1.0
            self.sign_v = -1.0 if dv < 0 else 1.0
            c0 = self.p1
            c1 = self.p1 + u * du
            c2 = self.p1 + u * du + v * dv
            c3 = self.p1 + v * dv
            self.corners = [c0, c1, c2, c3]

            OVERLAY_STATE.polys.append((self.corners, (0.16, 0.52, 0.90, 0.22)))
            for i in range(4):
                OVERLAY_STATE.lines.append((self.corners[i], self.corners[(i + 1) % 4], (0.08, 0.08, 0.10, 1.0), 2.0, False))
            # Square diagonal hint when |du| ≈ |dv|
            if abs(abs(du) - abs(dv)) < max(0.02, abs(du) * 0.03) and abs(du) > 1e-3:
                OVERLAY_STATE.lines.append((c0, c2, (0.10, 0.45, 0.90, 0.8), 1.4, True))
                OVERLAY_STATE.cursor_label = "Square"

            skp.vcb_value = f"{format_length(abs(du), context.scene)}, {format_length(abs(dv), context.scene)}"
        else:
            skp.vcb_value = ""

        if context.area:
            context.area.tag_redraw()
        return hit

    def _commit_rect(self, context, corners: list[Vector]):
        if len(corners) != 4:
            return
        bpy.ops.ed.undo_push(message="SketchUp Rectangle")
        # BF1: On ground plane z = 0 without an explicit plane lock, let cad_geometry orient [0,0,-1]
        on_ground = self.axis_lock is None and all(abs(c.z) <= 1e-4 for c in corners)
        n = None if on_ground else _plane_normal_for_lock(self.axis_lock, self.plane_normal)
        add_polygon_face(context, corners, desired_normal=n, preferred_obj=self.target_obj)
        self.p1 = None
        self.corners = []
        self.target_obj = None

    @viewport_modal
    def modal(self, context, event):
        mouse_xy = (event.mouse_region_x, event.mouse_region_y)
        if not is_sketchup_context(context) or context.scene.skp.active_tool != "RECTANGLE":
            self._finish(context)
            return {'FINISHED', 'PASS_THROUGH'}
        if event.type in {'MOUSEMOVE', 'LEFTMOUSE', 'RIGHTMOUSE'} and _is_over_ui_region(context, event, mouse_xy):
            return {'PASS_THROUGH'}
        if event.type in {'MIDDLEMOUSE', 'WHEELUPMOUSE', 'WHEELDOWNMOUSE', 'WHEELINMOUSE', 'WHEELOUTMOUSE'}:
            return {'PASS_THROUGH'}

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
            pair = parse_pair_lengths(context.scene.skp.vcb_buffer, context.scene)
            context.scene.skp.vcb_buffer = ""
            if pair is not None and self.p1 is not None:
                w, h = pair
                du = w * (self.sign_u if w > 0 else 1.0)
                dv = h * (self.sign_v if h > 0 else 1.0)
                c0 = self.p1
                c1 = self.p1 + self.u * du
                c2 = self.p1 + self.u * du + self.v * dv
                c3 = self.p1 + self.v * dv
                self._commit_rect(context, [c0, c1, c2, c3])
                self._update_preview(context, mouse_xy)
            return {'RUNNING_MODAL'}

        if event.type == 'MOUSEMOVE':
            self._update_preview(context, mouse_xy)
            return {'RUNNING_MODAL'}

        if event.type == 'LEFTMOUSE' and event.value == 'PRESS':
            hit = self._update_preview(context, mouse_xy)
            if self.p1 is None:
                self.p1 = hit.point.copy()
                self.plane_normal = hit.normal.copy()
                self.target_obj = hit.obj
                self._update_preview(context, mouse_xy)
            else:
                self._commit_rect(context, self.corners)
                self._update_preview(context, mouse_xy)
            return {'RUNNING_MODAL'}

        if event.type in {'RIGHTMOUSE', 'ESC'} and event.value == 'PRESS':
            if self.p1 is not None:
                self.p1 = None
                self.corners = []
                self.target_obj = None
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


# ---------------------------------------------------------------------------
# Circle Tool (C)
# ---------------------------------------------------------------------------

class SKP_OT_tool_circle(Operator):
    """Circle Tool (C) — Click center & radius (type radius or '32s' for sides + Enter)"""

    bl_idname = "skp.tool_circle"
    bl_label = "Circle (C)"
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
                return bpy.ops.skp.tool_circle('INVOKE_REGION_WIN')
        self.center: Optional[Vector] = None
        self.plane_normal: Vector = Vector((0.0, 0.0, 1.0))
        self.radius: float = 0.0
        self.pts: list[Vector] = []
        self.target_obj: Optional[bpy.types.Object] = None
        self.axis_lock: Optional[str] = None

        skp = context.scene.skp
        skp.active_tool = "CIRCLE"
        skp.vcb_label = "Radius"
        skp.vcb_value = f"{skp.circle_sides}s"
        skp.vcb_buffer = ""
        skp.vcb_hint = "Click center, drag radius (or type radius / '32s' for sides + Enter). Arrows lock plane."

        context.window.cursor_modal_set('CROSSHAIR')
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def _finish(self, context):
        OVERLAY_STATE.clear_preview()
        context.window.cursor_modal_restore()
        context.scene.skp.vcb_buffer = ""
        if context.area:
            context.area.tag_redraw()

    def _circle_points(self, center: Vector, normal: Vector, radius: float, sides: int) -> list[Vector]:
        u, v, _ = make_plane_basis(normal)
        pts = []
        for i in range(sides):
            a = (2.0 * math.pi * i) / sides
            pts.append(center + (u * math.cos(a) + v * math.sin(a)) * radius)
        return pts

    def _update_preview(self, context, mouse_xy):
        OVERLAY_STATE.clear_preview()
        p_norm = _plane_normal_for_lock(self.axis_lock, self.plane_normal)
        hit = infer_point(
            context,
            mouse_xy,
            plane_origin=self.center,
            plane_normal=p_norm if self.center is not None else None,
        )
        update_cursor_overlay(mouse_xy, hit)
        skp = context.scene.skp

        if self.center is not None:
            self.radius = (hit.point - self.center).length
            if self.radius > 1e-4:
                self.pts = self._circle_points(self.center, p_norm, self.radius, skp.circle_sides)
                OVERLAY_STATE.polys.append((self.pts, (0.16, 0.52, 0.90, 0.20)))
                for i in range(len(self.pts)):
                    OVERLAY_STATE.lines.append((self.pts[i], self.pts[(i + 1) % len(self.pts)], (0.08, 0.08, 0.10, 1.0), 2.0, False))
                OVERLAY_STATE.lines.append((self.center, hit.point, (0.85, 0.16, 0.16, 0.8), 1.4, True))
            skp.vcb_value = format_length(self.radius, context.scene)
        else:
            skp.vcb_value = f"{skp.circle_sides}s"

        if context.area:
            context.area.tag_redraw()
        return hit

    def _commit_circle(self, context, radius: float):
        if self.center is None or radius < 1e-4:
            return
        bpy.ops.ed.undo_push(message="SketchUp Circle")
        n = _plane_normal_for_lock(self.axis_lock, self.plane_normal)
        pts = self._circle_points(self.center, n, radius, context.scene.skp.circle_sides)
        on_ground = self.axis_lock is None and all(abs(p.z) <= 1e-4 for p in pts)
        add_polygon_face(context, pts, desired_normal=(None if on_ground else n), preferred_obj=self.target_obj)
        self.center = None
        self.pts = []
        self.target_obj = None

    @viewport_modal
    def modal(self, context, event):
        mouse_xy = (event.mouse_region_x, event.mouse_region_y)
        if not is_sketchup_context(context) or context.scene.skp.active_tool != "CIRCLE":
            self._finish(context)
            return {'FINISHED', 'PASS_THROUGH'}
        if event.type in {'MOUSEMOVE', 'LEFTMOUSE', 'RIGHTMOUSE'} and _is_over_ui_region(context, event, mouse_xy):
            return {'PASS_THROUGH'}
        if event.type in {'MIDDLEMOUSE', 'WHEELUPMOUSE', 'WHEELDOWNMOUSE', 'WHEELINMOUSE', 'WHEELOUTMOUSE'}:
            return {'PASS_THROUGH'}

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
            buf = context.scene.skp.vcb_buffer
            context.scene.skp.vcb_buffer = ""
            sides = parse_sides(buf)
            if sides is not None:
                context.scene.skp.circle_sides = sides
                self._update_preview(context, mouse_xy)
                return {'RUNNING_MODAL'}
            r = parse_length(buf, context.scene)
            if r is not None and self.center is not None and r > 1e-4:
                self._commit_circle(context, r)
                self._update_preview(context, mouse_xy)
            return {'RUNNING_MODAL'}

        if event.type == 'MOUSEMOVE':
            self._update_preview(context, mouse_xy)
            return {'RUNNING_MODAL'}

        if event.type == 'LEFTMOUSE' and event.value == 'PRESS':
            hit = self._update_preview(context, mouse_xy)
            if self.center is None:
                self.center = hit.point.copy()
                self.plane_normal = hit.normal.copy()
                self.target_obj = hit.obj
                self._update_preview(context, mouse_xy)
            else:
                self._commit_circle(context, self.radius)
                self._update_preview(context, mouse_xy)
            return {'RUNNING_MODAL'}

        if event.type in {'RIGHTMOUSE', 'ESC'} and event.value == 'PRESS':
            if self.center is not None:
                self.center = None
                self.target_obj = None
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


# ---------------------------------------------------------------------------
# 2-Point Arc Tool (A)
# ---------------------------------------------------------------------------

class SKP_OT_tool_arc(Operator):
    """2-Point Arc Tool (A) — Click start, click end, then drag bulge distance (type bulge + Enter)"""

    bl_idname = "skp.tool_arc"
    bl_label = "2-Point Arc (A)"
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
                return bpy.ops.skp.tool_arc('INVOKE_REGION_WIN')
        self.p1: Optional[Vector] = None
        self.p2: Optional[Vector] = None
        self.plane_normal: Vector = Vector((0.0, 0.0, 1.0))
        self.bulge_dir: Vector = Vector((0.0, 1.0, 0.0))
        self.bulge_len: float = 0.0
        self.arc_pts: list[Vector] = []
        self.target_obj: Optional[bpy.types.Object] = None

        skp = context.scene.skp
        skp.active_tool = "ARC"
        skp.vcb_label = "Bulge"
        skp.vcb_value = ""
        skp.vcb_buffer = ""
        skp.vcb_hint = "Click start point, end point, then drag bulge (or type bulge / '12s' + Enter)."

        context.window.cursor_modal_set('CROSSHAIR')
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def _finish(self, context):
        OVERLAY_STATE.clear_preview()
        context.window.cursor_modal_restore()
        context.scene.skp.vcb_buffer = ""
        if context.area:
            context.area.tag_redraw()

    def _compute_arc(self, p1: Vector, p2: Vector, bulge_vec: Vector, sides: int) -> list[Vector]:
        chord = p2 - p1
        half_c = chord.length * 0.5
        mid = (p1 + p2) * 0.5
        b = bulge_vec.length
        if half_c < 1e-5 or b < 1e-5:
            return [p1, p2]
        b_dir = bulge_vec / b
        c_dir = chord.normalized()
        # Circle passing through p1, p2, and mid + b_dir * b
        radius = (half_c * half_c + b * b) / (2.0 * b)
        center = mid + b_dir * (b - radius)
        # Angle sweep from p1 to p2 through peak
        v1 = (p1 - center).normalized()
        v_peak = (mid + b_dir * b - center).normalized()
        v2 = (p2 - center).normalized()
        n = v1.cross(v_peak)
        if n.length < 1e-6:
            return [p1, p2]
        n.normalize()
        e1 = v1
        e2 = n.cross(e1).normalized()
        # Total angle from v1 to v2 along positive e2 direction
        ang_peak = math.atan2(v_peak.dot(e2), v_peak.dot(e1))
        if ang_peak < 0:
            ang_peak += 2.0 * math.pi
        total_ang = 2.0 * ang_peak
        pts = []
        for i in range(sides + 1):
            a = (total_ang * i) / sides
            pts.append(center + (e1 * math.cos(a) + e2 * math.sin(a)) * radius)
        return pts

    def _update_preview(self, context, mouse_xy):
        OVERLAY_STATE.clear_preview()
        hit = infer_point(
            context,
            mouse_xy,
            anchor=self.p1 if self.p2 is None else None,
            plane_origin=self.p1,
            plane_normal=self.plane_normal if self.p1 is not None else None,
        )
        update_cursor_overlay(mouse_xy, hit)
        skp = context.scene.skp

        if self.p1 is not None and self.p2 is None:
            OVERLAY_STATE.lines.append((self.p1, hit.point, (0.10, 0.10, 0.12, 1.0), 1.8, True))
            skp.vcb_label = "Length"
            skp.vcb_value = format_length((hit.point - self.p1).length, context.scene)
        elif self.p1 is not None and self.p2 is not None:
            mid = (self.p1 + self.p2) * 0.5
            chord_dir = (self.p2 - self.p1).normalized()
            raw = hit.point - mid
            perp = raw - chord_dir * raw.dot(chord_dir)
            self.bulge_len = perp.length
            if self.bulge_len > 1e-5:
                self.bulge_dir = perp / self.bulge_len
            self.arc_pts = self._compute_arc(self.p1, self.p2, perp, skp.arc_sides)
            for i in range(len(self.arc_pts) - 1):
                OVERLAY_STATE.lines.append((self.arc_pts[i], self.arc_pts[i + 1], (0.08, 0.08, 0.10, 1.0), 2.2, False))
            OVERLAY_STATE.lines.append((mid, mid + perp, (0.10, 0.65, 0.85, 0.85), 1.4, True))
            skp.vcb_label = "Bulge"
            skp.vcb_value = format_length(self.bulge_len, context.scene)

        if context.area:
            context.area.tag_redraw()
        return hit

    def _commit_arc(self, context, pts: list[Vector]):
        if len(pts) >= 2:
            bpy.ops.ed.undo_push(message="SketchUp Arc")
            add_polyline_edges(context, pts, preferred_obj=self.target_obj)
        self.p1 = None
        self.p2 = None
        self.arc_pts = []
        self.target_obj = None

    @viewport_modal
    def modal(self, context, event):
        mouse_xy = (event.mouse_region_x, event.mouse_region_y)
        if not is_sketchup_context(context) or context.scene.skp.active_tool != "ARC":
            self._finish(context)
            return {'FINISHED', 'PASS_THROUGH'}
        if event.type in {'MOUSEMOVE', 'LEFTMOUSE', 'RIGHTMOUSE'} and _is_over_ui_region(context, event, mouse_xy):
            return {'PASS_THROUGH'}
        if event.type in {'MIDDLEMOUSE', 'WHEELUPMOUSE', 'WHEELDOWNMOUSE', 'WHEELINMOUSE', 'WHEELOUTMOUSE'}:
            return {'PASS_THROUGH'}

        vcb_res = handle_vcb_key_event(event, context.scene)
        if vcb_res == 'CONSUMED':
            if context.area:
                context.area.tag_redraw()
            return {'RUNNING_MODAL'}
        if vcb_res == 'COMMIT':
            buf = context.scene.skp.vcb_buffer
            context.scene.skp.vcb_buffer = ""
            sides = parse_sides(buf)
            if sides is not None:
                context.scene.skp.arc_sides = sides
                self._update_preview(context, mouse_xy)
                return {'RUNNING_MODAL'}
            val = parse_length(buf, context.scene)
            if val is not None and self.p1 is not None and self.p2 is not None and val > 1e-4:
                pts = self._compute_arc(self.p1, self.p2, self.bulge_dir * val, context.scene.skp.arc_sides)
                self._commit_arc(context, pts)
                self._update_preview(context, mouse_xy)
            return {'RUNNING_MODAL'}

        if event.type == 'MOUSEMOVE':
            self._update_preview(context, mouse_xy)
            return {'RUNNING_MODAL'}

        if event.type == 'LEFTMOUSE' and event.value == 'PRESS':
            hit = self._update_preview(context, mouse_xy)
            if self.p1 is None:
                self.p1 = hit.point.copy()
                self.plane_normal = hit.normal.copy()
                self.target_obj = hit.obj
            elif self.p2 is None:
                self.p2 = hit.point.copy()
            else:
                self._commit_arc(context, self.arc_pts)
            self._update_preview(context, mouse_xy)
            return {'RUNNING_MODAL'}

        if event.type in {'RIGHTMOUSE', 'ESC'} and event.value == 'PRESS':
            if self.p1 is not None:
                self.p1 = None
                self.p2 = None
                self.target_obj = None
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


CLASSES = (
    SKP_OT_tool_rectangle,
    SKP_OT_tool_circle,
    SKP_OT_tool_arc,
)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
