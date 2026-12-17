"""SketchUp Move (M), Rotate (Q), and Scale (S) tools with base-point workflow,
Ctrl-Copy, SketchUp arrays (3x / /4), RGB axis locks, and VCB typing.
"""

from __future__ import annotations

import math
from typing import Optional

import bmesh
import bpy
from bpy.types import Operator
from mathutils import Matrix, Vector
from mathutils.geometry import intersect_line_plane

from ..keymap_manager import viewport_modal, finish_shortcut, modal_shortcut
from ..mode_manager import is_sketchup_context
from ..vcb import (
    OVERLAY_STATE,
    format_length,
    handle_vcb_key_event,
    parse_array_count,
    parse_float,
    parse_length,
)
from .cad_geometry import bake_loose_transform_to_mesh
from .inference import (
    axis_color,
    axis_lock_from_event,
    axis_vector,
    infer_point,
    raycast_scene,
    update_cursor_overlay,
    view_ray,
)


def _duplicate_objects(context: bpy.types.Context, objs: list[bpy.types.Object]) -> list[bpy.types.Object]:
    """Duplicate objects (linked if Component, deep mesh copy if Group/Mesh)."""
    copies = []
    for o in objs:
        copy = o.copy()
        if o.data and not o.get("skp_is_component"):
            copy.data = o.data.copy()
        for coll in o.users_collection:
            coll.objects.link(copy)
        copies.append(copy)
    return copies


# ---------------------------------------------------------------------------
# Move Tool (M) — Base Point -> Destination, Ctrl = Copy, 3x or /4 = Array!
# ---------------------------------------------------------------------------

class SKP_OT_tool_move(Operator):
    """Move Tool (M) — Click base point, click destination (Ctrl toggles Copy; type distance or '3x'/'/4' + Enter)"""

    bl_idname = "skp.tool_move"
    bl_label = "Move (M)"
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
                return bpy.ops.skp.tool_move('INVOKE_REGION_WIN')

        self.edit_mode: bool = (context.mode == 'EDIT_MESH' and context.edit_object is not None)
        self.base_pt: Optional[Vector] = None
        self.axis_lock: Optional[str] = None
        self.copy_mode: bool = False
        self.targets: list[bpy.types.Object] = [context.edit_object] if self.edit_mode else list(context.selected_objects)
        self.orig_locs: dict[str, Vector] = {}
        self.orig_edit_verts: dict[int, Vector] = {}
        self.active_copies: list[bpy.types.Object] = []
        self.last_delta: Vector = Vector((0.0, 0.0, 0.0))
        self.just_copied_sources: list[bpy.types.Object] = []
        self.just_copied_copies: list[bpy.types.Object] = []
        self.just_copied_delta: Vector = Vector((0.0, 0.0, 0.0))

        skp = context.scene.skp
        skp.active_tool = "MOVE"
        skp.vcb_label = "Length"
        skp.vcb_value = ""
        skp.vcb_buffer = ""
        skp.vcb_hint = "Click base point -> destination. Ctrl = Copy (then type '3x' or '/4' for array). Arrows lock axis."

        context.window.cursor_modal_set('HAND')
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def _finish(self, context):
        OVERLAY_STATE.clear_preview()
        context.window.cursor_modal_restore()
        context.scene.skp.vcb_buffer = ""
        if context.area:
            context.area.tag_redraw()

    def _apply_delta(self, delta: Vector):
        self.last_delta = delta.copy()
        if self.edit_mode and self.targets:
            edit_obj = self.targets[0]
            inv3 = edit_obj.matrix_world.to_3x3().inverted()
            local_delta = inv3 @ delta
            bm = bmesh.from_edit_mesh(edit_obj.data)
            bm.verts.ensure_lookup_table()
            for idx, orig_co in self.orig_edit_verts.items():
                if 0 <= idx < len(bm.verts) and bm.verts[idx].is_valid:
                    bm.verts[idx].co = orig_co + local_delta
            bmesh.update_edit_mesh(edit_obj.data, loop_triangles=True, destructive=False)
            edit_obj.update_tag()
            return
        objs = self.active_copies if self.copy_mode else self.targets
        for o in objs:
            base = self.orig_locs.get(o.name)
            if base is not None:
                o.location = base + delta

    def _revert_move(self):
        if self.edit_mode and self.targets:
            self._apply_delta(Vector((0.0, 0.0, 0.0)))
            return
        if self.copy_mode and self.active_copies:
            for c in self.active_copies:
                bpy.data.objects.remove(c, do_unlink=True)
            self.active_copies.clear()
        else:
            for o in self.targets:
                if o.name in self.orig_locs:
                    o.location = self.orig_locs[o.name].copy()

    def _toggle_copy(self, context):
        # Object-copy transforms have no object location snapshot in Edit Mode.
        if self.edit_mode:
            return
        if self.base_pt is None or not self.targets:
            self.copy_mode = not self.copy_mode
            return
        if not self.copy_mode:
            # Revert originals to start and spawn copies at current delta
            for o in self.targets:
                o.location = self.orig_locs[o.name].copy()
            self.active_copies = _duplicate_objects(context, self.targets)
            for src, c in zip(self.targets, self.active_copies):
                self.orig_locs[c.name] = self.orig_locs[src.name].copy()
                c.location = self.orig_locs[c.name] + self.last_delta
            self.copy_mode = True
        else:
            for c in self.active_copies:
                bpy.data.objects.remove(c, do_unlink=True)
            self.active_copies.clear()
            self.copy_mode = False
            self._apply_delta(self.last_delta)

    def _update_preview(self, context, mouse_xy):
        OVERLAY_STATE.clear_preview()
        hit = infer_point(context, mouse_xy, anchor=self.base_pt, axis_lock=self.axis_lock)
        update_cursor_overlay(mouse_xy, hit)
        if self.copy_mode:
            OVERLAY_STATE.cursor_label = (OVERLAY_STATE.cursor_label + " [+Copy]").strip()

        if self.base_pt is not None:
            delta = hit.point - self.base_pt
            self._apply_delta(delta)
            col = axis_color(self.axis_lock or hit.axis_inferred)
            OVERLAY_STATE.lines.append((self.base_pt, hit.point, col, 2.2, True))
            context.scene.skp.vcb_value = format_length(delta.length, context.scene)
        if context.area:
            context.area.tag_redraw()
        return hit

    def _commit(self, context):
        if self.copy_mode and self.active_copies:
            self.just_copied_sources = list(self.targets)
            self.just_copied_copies = list(self.active_copies)
            self.just_copied_delta = self.last_delta.copy()
            bpy.ops.object.select_all(action='DESELECT')
            for c in self.active_copies:
                c.select_set(True)
            context.view_layer.objects.active = self.active_copies[0]
            self.targets = list(self.active_copies)
            self.active_copies = []
        if not self.edit_mode:
            for o in self.targets:
                bake_loose_transform_to_mesh(o)
        self.base_pt = None
        self.axis_lock = None
        self.copy_mode = False
        self.orig_locs.clear()
        OVERLAY_STATE.clear_preview()
        if context.area:
            context.area.tag_redraw()

    def _apply_array(self, context, kind: str, count: int):
        """SketchUp post-copy array: '3x' repeats beyond, '/4' subdivides between."""
        if not self.just_copied_sources or self.just_copied_delta.length < 1e-5 or count < 2:
            return
        bpy.ops.ed.undo_push(message=f"SketchUp Move Array ({kind} {count})")
        # Remove the single first copy and rebuild exact array
        for c in self.just_copied_copies:
            if c.name in bpy.data.objects:
                bpy.data.objects.remove(c, do_unlink=True)
        self.just_copied_copies.clear()

        if kind == "MULTIPLY":
            for i in range(1, count + 1):
                copies = _duplicate_objects(context, self.just_copied_sources)
                for src, c in zip(self.just_copied_sources, copies):
                    c.location = src.location + self.just_copied_delta * i
                self.just_copied_copies.extend(copies)
        else:
            for i in range(1, count + 1):
                copies = _duplicate_objects(context, self.just_copied_sources)
                for src, c in zip(self.just_copied_sources, copies):
                    c.location = src.location + self.just_copied_delta * (i / count)
                self.just_copied_copies.extend(copies)
        self.report({'INFO'}, f"Created {count} arrayed copies")

    def cancel_preview(self, context):
        if self.base_pt is not None:
            self._revert_move()

    @viewport_modal
    def modal(self, context, event):
        mouse_xy = (event.mouse_region_x, event.mouse_region_y)
        if event.type in {'MIDDLEMOUSE', 'WHEELUPMOUSE', 'WHEELDOWNMOUSE', 'WHEELINMOUSE', 'WHEELOUTMOUSE'}:
            return {'PASS_THROUGH'}

        if event.type in {'LEFT_CTRL', 'RIGHT_CTRL'} and event.value == 'PRESS':
            self._toggle_copy(context)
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
            buf = context.scene.skp.vcb_buffer
            context.scene.skp.vcb_buffer = ""
            arr = parse_array_count(buf)
            if arr is not None and self.base_pt is None:
                self._apply_array(context, arr[0], arr[1])
                return {'RUNNING_MODAL'}
            dist = parse_length(buf, context.scene)
            if dist is not None and self.base_pt is not None:
                direction = (
                    axis_vector(self.axis_lock)
                    if self.axis_lock
                    else (self.last_delta.normalized() if self.last_delta.length > 1e-5 else Vector((1, 0, 0)))
                )
                self._apply_delta(direction * dist)
                context.scene.skp.vcb_value = format_length(dist, context.scene)
                self._commit(context)
            return {'RUNNING_MODAL'}

        if event.type == 'MOUSEMOVE':
            self._update_preview(context, mouse_xy)
            return {'RUNNING_MODAL'}

        if event.type == 'LEFTMOUSE' and event.value == 'PRESS':
            hit = self._update_preview(context, mouse_xy)
            if self.base_pt is None:
                # If nothing selected, auto-pick hovered object like SketchUp!
                if not self.targets:
                    rhit, _, _, _, robj, _, _ = raycast_scene(context, mouse_xy)
                    if rhit and robj is not None:
                        robj.select_set(True)
                        context.view_layer.objects.active = robj
                        self.targets = [robj]
                if not self.targets:
                    return {'RUNNING_MODAL'}
                bpy.ops.ed.undo_push(message="SketchUp Move")
                self.base_pt = hit.point.copy()
                if self.edit_mode and self.targets:
                    bm = bmesh.from_edit_mesh(self.targets[0].data)
                    bm.verts.index_update()
                    sel = [v for v in bm.verts if v.select and not v.hide]
                    if not sel:
                        sel = [v for v in bm.verts if not v.hide]
                    self.orig_edit_verts = {v.index: v.co.copy() for v in sel}
                else:
                    self.orig_locs = {o.name: o.location.copy() for o in self.targets}
                    if self.copy_mode:
                        self.active_copies = _duplicate_objects(context, self.targets)
                        for src, c in zip(self.targets, self.active_copies):
                            self.orig_locs[c.name] = src.location.copy()
            else:
                self._commit(context)
            return {'RUNNING_MODAL'}

        if event.type in {'RIGHTMOUSE', 'ESC'} and event.value == 'PRESS':
            if self.base_pt is not None:
                self._revert_move()
                self.base_pt = None
                self.copy_mode = False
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
            if self.base_pt is not None:
                self._revert_move()
            return finish_shortcut(self, context, target)

        return {'RUNNING_MODAL'}


# ---------------------------------------------------------------------------
# Rotate Tool (Q) — Pivot -> Reference Arm -> Rotate Angle (or type degrees)
# ---------------------------------------------------------------------------

class SKP_OT_tool_rotate(Operator):
    """Rotate Tool (Q) — Click pivot, click reference arm, rotate (or type angle in degrees + Enter)"""

    bl_idname = "skp.tool_rotate"
    bl_label = "Rotate (Q)"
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
                return bpy.ops.skp.tool_rotate('INVOKE_REGION_WIN')

        self.edit_mode: bool = (context.mode == 'EDIT_MESH' and context.edit_object is not None)
        self.pivot: Optional[Vector] = None
        self.ref_dir: Optional[Vector] = None
        self.axis: Vector = Vector((0.0, 0.0, 1.0))
        self.axis_lock: Optional[str] = None
        self.targets: list[bpy.types.Object] = [context.edit_object] if self.edit_mode else list(context.selected_objects)
        self.orig_mats: dict[str, Matrix] = {}
        self.orig_edit_verts: dict[int, Vector] = {}
        self.angle_rad: float = 0.0

        skp = context.scene.skp
        skp.active_tool = "ROTATE"
        skp.vcb_label = "Angle"
        skp.vcb_value = "0.0°"
        skp.vcb_buffer = ""
        skp.vcb_hint = "Click pivot, click reference line, then rotate (or type degrees like 45 + Enter). Arrows lock axis."

        context.window.cursor_modal_set('CROSSHAIR')
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def _finish(self, context):
        OVERLAY_STATE.clear_preview()
        context.window.cursor_modal_restore()
        context.scene.skp.vcb_buffer = ""
        if context.area:
            context.area.tag_redraw()

    def _apply_rotation(self, angle_rad: float):
        self.angle_rad = angle_rad
        rot_m = Matrix.Translation(self.pivot) @ Matrix.Rotation(angle_rad, 4, self.axis) @ Matrix.Translation(-self.pivot)
        if self.edit_mode and self.targets:
            edit_obj = self.targets[0]
            mw = edit_obj.matrix_world
            local_rot = mw.inverted() @ rot_m @ mw
            bm = bmesh.from_edit_mesh(edit_obj.data)
            bm.verts.ensure_lookup_table()
            for idx, orig_co in self.orig_edit_verts.items():
                if 0 <= idx < len(bm.verts) and bm.verts[idx].is_valid:
                    bm.verts[idx].co = local_rot @ orig_co
            bmesh.update_edit_mesh(edit_obj.data, loop_triangles=True, destructive=False)
            edit_obj.update_tag()
            return
        for o in self.targets:
            if o.name in self.orig_mats:
                o.matrix_world = rot_m @ self.orig_mats[o.name]

    def _revert(self):
        if self.edit_mode and self.targets:
            self._apply_rotation(0.0)
            return
        for o in self.targets:
            if o.name in self.orig_mats:
                o.matrix_world = self.orig_mats[o.name].copy()

    def _update_preview(self, context, mouse_xy):
        OVERLAY_STATE.clear_preview()
        ax = axis_vector(self.axis_lock) if self.axis_lock else self.axis
        hit = infer_point(
            context,
            mouse_xy,
            plane_origin=self.pivot,
            plane_normal=ax if self.pivot is not None else None,
        )
        update_cursor_overlay(mouse_xy, hit)

        if self.pivot is not None and self.ref_dir is None:
            OVERLAY_STATE.lines.append((self.pivot, hit.point, (0.12, 0.66, 0.22, 1.0), 2.0, True))
        elif self.pivot is not None and self.ref_dir is not None:
            origin, direction = view_ray(context, mouse_xy)
            pt = intersect_line_plane(origin, origin + direction, self.pivot, ax)
            if pt is not None:
                cur_v = pt - self.pivot
                if cur_v.length > 1e-5:
                    cur_dir = cur_v.normalized()
                    cross = self.ref_dir.cross(cur_dir)
                    ang = math.atan2(cross.dot(ax), max(-1.0, min(1.0, self.ref_dir.dot(cur_dir))))
                    self._apply_rotation(ang)
                    OVERLAY_STATE.lines.append((self.pivot, self.pivot + self.ref_dir * 2.0, (0.15, 0.15, 0.18, 0.8), 1.5, True))
                    OVERLAY_STATE.lines.append((self.pivot, pt, (0.12, 0.66, 0.22, 1.0), 2.2, False))
                    context.scene.skp.vcb_value = f"{math.degrees(ang):.1f}°"
        if context.area:
            context.area.tag_redraw()
        return hit

    def cancel_preview(self, context):
        if self.pivot is not None:
            self._revert()

    @viewport_modal
    def modal(self, context, event):
        mouse_xy = (event.mouse_region_x, event.mouse_region_y)
        if event.type in {'MIDDLEMOUSE', 'WHEELUPMOUSE', 'WHEELDOWNMOUSE', 'WHEELINMOUSE', 'WHEELOUTMOUSE'}:
            return {'PASS_THROUGH'}

        handled, self.axis_lock = axis_lock_from_event(event, self.axis_lock)
        if handled:
            if self.axis_lock:
                self.axis = axis_vector(self.axis_lock)
            self._update_preview(context, mouse_xy)
            return {'RUNNING_MODAL'}

        vcb_res = handle_vcb_key_event(event, context.scene)
        if vcb_res == 'CONSUMED':
            if context.area:
                context.area.tag_redraw()
            return {'RUNNING_MODAL'}
        if vcb_res == 'COMMIT':
            deg = parse_float(context.scene.skp.vcb_buffer)
            context.scene.skp.vcb_buffer = ""
            if deg is not None and self.pivot is not None and self.ref_dir is not None:
                self._apply_rotation(math.radians(deg))
                context.scene.skp.vcb_value = f"{deg:.1f}°"
                if not self.edit_mode:
                    for o in self.targets:
                        bake_loose_transform_to_mesh(o)
                self.pivot = None
                self.ref_dir = None
                self.orig_mats.clear()
                OVERLAY_STATE.clear_preview()
            return {'RUNNING_MODAL'}

        if event.type == 'MOUSEMOVE':
            self._update_preview(context, mouse_xy)
            return {'RUNNING_MODAL'}

        if event.type == 'LEFTMOUSE' and event.value == 'PRESS':
            hit = self._update_preview(context, mouse_xy)
            if self.pivot is None:
                if not self.targets:
                    rhit, _, _, _, robj, _, _ = raycast_scene(context, mouse_xy)
                    if rhit and robj is not None:
                        robj.select_set(True)
                        context.view_layer.objects.active = robj
                        self.targets = [robj]
                if not self.targets:
                    return {'RUNNING_MODAL'}
                self.pivot = hit.point.copy()
                if not self.axis_lock:
                    self.axis = hit.normal.normalized() if hit.normal.length > 1e-5 else Vector((0, 0, 1))
                if self.edit_mode and self.targets:
                    bm = bmesh.from_edit_mesh(self.targets[0].data)
                    bm.verts.index_update()
                    sel = [v for v in bm.verts if v.select and not v.hide]
                    if not sel:
                        sel = [v for v in bm.verts if not v.hide]
                    self.orig_edit_verts = {v.index: v.co.copy() for v in sel}
                else:
                    self.orig_mats = {o.name: o.matrix_world.copy() for o in self.targets}
                bpy.ops.ed.undo_push(message="SketchUp Rotate")
            elif self.ref_dir is None:
                v = hit.point - self.pivot
                v = v - self.axis * v.dot(self.axis)
                if v.length > 1e-5:
                    self.ref_dir = v.normalized()
            else:
                if not self.edit_mode:
                    for o in self.targets:
                        bake_loose_transform_to_mesh(o)
                self.pivot = None
                self.ref_dir = None
                self.orig_mats.clear()
                OVERLAY_STATE.clear_preview()
            self._update_preview(context, mouse_xy)
            return {'RUNNING_MODAL'}

        if event.type in {'RIGHTMOUSE', 'ESC'} and event.value == 'PRESS':
            if self.pivot is not None:
                self._revert()
                self.pivot = None
                self.ref_dir = None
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
            if self.pivot is not None:
                self._revert()
            return finish_shortcut(self, context, target)

        return {'RUNNING_MODAL'}


CLASSES = (
    SKP_OT_tool_move,
    SKP_OT_tool_rotate,
)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
