"""SketchUp Eraser tool (E) — Click or drag over edges/guides to erase (Ctrl softens edges)."""

from __future__ import annotations

import math
from typing import Optional

import bmesh
import bpy
from bpy.types import Operator
from bpy_extras import view3d_utils
from mathutils import Vector

from ..keymap_manager import viewport_modal, finish_shortcut, modal_shortcut
from ..mode_manager import is_sketchup_context
from ..vcb import OVERLAY_STATE
from .cad_geometry import (
    _rebuild_holed_virtual_face,
    auto_heal_bridge_edges,
    auto_heal_collinear_verts,
    get_bridge_edge_layer,
    get_bridge_edge_mask,
    get_virtual_face,
    get_virtual_face_loops_bm,
    is_bridge_edge_bm,
    is_loose_mesh,
    split_disconnected_loose_islands,
)


def _point_to_seg_2d(px: float, py: float, ax: float, ay: float, bx: float, by: float) -> float:
    dx, dy = bx - ax, by - ay
    l2 = dx * dx + dy * dy
    if l2 < 1e-6:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / l2))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def _find_edge_under_cursor(context: bpy.types.Context, mouse_xy: tuple[float, float], threshold: float = 10.0):
    """Find the closest visible mesh edge or construction guide under the cursor."""
    region = context.region
    rv3d = context.region_data
    mx, my = mouse_xy

    # 1. Check construction guides first
    for idx, (g1, g2) in enumerate(OVERLAY_STATE.guides):
        p1 = view3d_utils.location_3d_to_region_2d(region, rv3d, g1)
        p2 = view3d_utils.location_3d_to_region_2d(region, rv3d, g2)
        if p1 and p2 and _point_to_seg_2d(mx, my, p1.x, p1.y, p2.x, p2.y) <= threshold:
            return ("GUIDE", idx, g1, g2)

    # 2. Check visible editable mesh edges (Edit context only in Edit Mode; LOOSE objects only in Object Mode)
    best = None
    best_d = threshold
    if context.mode == 'EDIT_MESH' and context.edit_object and context.edit_object.type == 'MESH':
        candidates = [context.edit_object]
    else:
        candidates = [o for o in context.visible_objects if is_loose_mesh(o)]

    for obj in candidates:
        if obj.type != 'MESH' or not obj.data:
            continue
        mw = obj.matrix_world
        if obj.mode == 'EDIT':
            bm = bmesh.from_edit_mesh(obj.data)
            if len(bm.edges) > 4000:
                continue
            bm.edges.ensure_lookup_table()
            bridge_layer = get_bridge_edge_layer(bm, create=False)
            for ei, e in enumerate(bm.edges):
                if e.hide or is_bridge_edge_bm(e, bridge_layer):
                    continue
                vw0 = mw @ e.verts[0].co
                vw1 = mw @ e.verts[1].co
                p0 = view3d_utils.location_3d_to_region_2d(region, rv3d, vw0)
                p1 = view3d_utils.location_3d_to_region_2d(region, rv3d, vw1)
                if p0 is None or p1 is None:
                    continue
                d = _point_to_seg_2d(mx, my, p0.x, p0.y, p1.x, p1.y)
                if d < best_d:
                    best_d = d
                    best = ("EDGE", obj, ei, vw0, vw1)
        else:
            me = obj.data
            if len(me.edges) > 4000:
                continue
            bridge_mask = get_bridge_edge_mask(me)
            verts_w = [mw @ v.co for v in me.vertices]
            verts_2d = [view3d_utils.location_3d_to_region_2d(region, rv3d, vw) for vw in verts_w]
            for ei, e in enumerate(me.edges):
                if e.hide or bridge_mask[ei]:
                    continue
                i0, i1 = e.vertices[0], e.vertices[1]
                p0, p1 = verts_2d[i0], verts_2d[i1]
                if p0 is None or p1 is None:
                    continue
                d = _point_to_seg_2d(mx, my, p0.x, p0.y, p1.x, p1.y)
                if d < best_d:
                    best_d = d
                    best = ("EDGE", obj, ei, verts_w[i0], verts_w[i1])
    return best


def _erase_or_soften_edge(
    obj: bpy.types.Object,
    edge_idx: int,
    soften: bool,
    context: Optional[bpy.types.Context] = None,
):
    is_edit = (obj.mode == 'EDIT')
    # Never modify edges inside a closed Group/Component from Object Mode
    if not is_edit and not is_loose_mesh(obj):
        return
    bm = bmesh.from_edit_mesh(obj.data) if is_edit else bmesh.new()
    if not is_edit:
        bm.from_mesh(obj.data)
    bm.edges.ensure_lookup_table()
    bridge_layer = get_bridge_edge_layer(bm, create=False)
    if 0 <= edge_idx < len(bm.edges):
        e = bm.edges[edge_idx]
        if is_bridge_edge_bm(e, bridge_layer):
            if not is_edit:
                bm.free()
            return
        if soften:
            e.smooth = True
            for f in e.link_faces:
                f.smooth = True
        else:
            verts = list(e.verts)
            # If edge divides 2 coplanar faces, dissolve to heal face; otherwise remove edge + full Virtual Face(s)
            dissolved_coplanar = False
            if len(e.link_faces) == 2:
                f1, f2 = e.link_faces[0], e.link_faces[1]
                f1.normal_update()
                f2.normal_update()
                if f1.normal.dot(f2.normal) > 0.9999:
                    vf1 = get_virtual_face(f1, bridge_layer=bridge_layer)
                    vf2 = get_virtual_face(f2, bridge_layer=bridge_layer)
                    if len(vf1) > 1 or len(vf2) > 1:
                        # SketchUp H1/H2 Auto-Heal: erasing an edge between a holed frame and its inner face
                        # merges them into ONE clean face (preserving any other holes and leaving the
                        # remaining unclosed inner edges as 0-face profile edges, with ZERO bridge leaks!)
                        combined = list(dict.fromkeys(vf1 + vf2))
                        orig_n = f1.normal.copy()
                        orig_mat = f1.material_index
                        cset = set(combined)
                        outer_loops, rem_holes = get_virtual_face_loops_bm(combined)
                        old_bridges = [
                            ie for cf in combined for ie in cf.edges
                            if ie.is_valid and is_bridge_edge_bm(ie, bridge_layer)
                            and sum(1 for lf in ie.link_faces if lf in cset) >= 2
                        ]
                        for cf in combined:
                            if cf.is_valid:
                                bm.faces.remove(cf)
                        if e.is_valid:
                            bm.edges.remove(e)
                        for ob in old_bridges:
                            if ob.is_valid and len(ob.link_faces) == 0:
                                bm.edges.remove(ob)
                        for oloop in outer_loops:
                            _rebuild_holed_virtual_face(bm, oloop, rem_holes, orig_n, orig_mat)
                        dissolved_coplanar = True
                    else:
                        try:
                            bmesh.ops.dissolve_edges(bm, edges=[e], use_verts=False, use_face_split=False)
                            dissolved_coplanar = True
                        except Exception:
                            dissolved_coplanar = False
            if not dissolved_coplanar and e.is_valid:
                # Deleting a border edge of a holed Virtual Face deletes the entire Virtual Face cleanly!
                linked_vfaces: set[bmesh.types.BMFace] = set()
                for lf in list(e.link_faces):
                    if lf.is_valid:
                        linked_vfaces.update(get_virtual_face(lf, bridge_layer=bridge_layer))
                for vf in list(linked_vfaces):
                    if vf.is_valid:
                        bm.faces.remove(vf)
                if e.is_valid:
                    bm.edges.remove(e)
            # Auto-Heal orphaned/redundant skp_bridge_edge seams & collinear valency-2 vertices!
            auto_heal_bridge_edges(bm)
            for v in list(verts):
                if v.is_valid and not v.link_edges:
                    bm.verts.remove(v)
            # SketchUp L3b Auto-Heal: merge collinear valency-2 vertices left after removing a T-branch
            auto_heal_collinear_verts(bm, [v for v in verts if v.is_valid])
    if is_edit:
        bmesh.update_edit_mesh(obj.data, destructive=True)
    else:
        bm.to_mesh(obj.data)
        bm.free()
        obj.data.update()
        # Pegadinha 2: if erasing a bridge disconnected 2+ islands in a LOOSE object, separate them!
        if not soften and context is not None and is_loose_mesh(obj):
            split_disconnected_loose_islands(context, obj)


class SKP_OT_tool_eraser(Operator):
    """Eraser Tool (E) — Click or hold-drag across edges/guides to erase. Hold Ctrl to Soften/Smooth edges."""

    bl_idname = "skp.tool_eraser"
    bl_label = "Eraser (E)"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return is_sketchup_context(context) and context.area and context.area.type == 'VIEW_3D'

    def invoke(self, context, event):
        if context.area.type != 'VIEW_3D':
            return {'CANCELLED'}
        self.erasing: bool = False
        skp = context.scene.skp
        skp.active_tool = "ERASER"
        skp.vcb_label = "Eraser"
        skp.vcb_value = "Ready"
        skp.vcb_buffer = ""
        skp.vcb_hint = "Click or drag across edges & guides to erase. Hold Ctrl to Soften/Smooth edges."

        context.window.cursor_modal_set('ERASER')
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def _finish(self, context):
        OVERLAY_STATE.clear_preview()
        context.window.cursor_modal_restore()
        if context.area:
            context.area.tag_redraw()

    def _process_cursor(self, context, mouse_xy, do_erase: bool, soften: bool):
        OVERLAY_STATE.clear_preview()
        found = _find_edge_under_cursor(context, mouse_xy)
        if found is not None:
            if found[0] == "GUIDE":
                _, gidx, p1, p2 = found
                OVERLAY_STATE.lines.append((p1, p2, (0.92, 0.18, 0.42, 1.0), 3.0, False))
                OVERLAY_STATE.cursor_pos = mouse_xy
                OVERLAY_STATE.cursor_label = "Erase Guide"
                OVERLAY_STATE.cursor_color = (0.92, 0.18, 0.42, 1.0)
                if do_erase and 0 <= gidx < len(OVERLAY_STATE.guides):
                    OVERLAY_STATE.guides.pop(gidx)
            else:
                _, obj, ei, p1, p2 = found
                col = (0.12, 0.65, 0.88, 1.0) if soften else (0.92, 0.18, 0.42, 1.0)
                OVERLAY_STATE.lines.append((p1, p2, col, 3.2, False))
                OVERLAY_STATE.cursor_pos = mouse_xy
                OVERLAY_STATE.cursor_label = "Soften Edge" if soften else "Erase Edge"
                OVERLAY_STATE.cursor_color = col
                if do_erase:
                    _erase_or_soften_edge(obj, ei, soften=soften, context=context)
        if context.area:
            context.area.tag_redraw()

    @viewport_modal
    def modal(self, context, event):
        mouse_xy = (event.mouse_region_x, event.mouse_region_y)
        if event.type in {'MIDDLEMOUSE', 'WHEELUPMOUSE', 'WHEELDOWNMOUSE', 'WHEELINMOUSE', 'WHEELOUTMOUSE'}:
            return {'PASS_THROUGH'}

        if event.type == 'LEFTMOUSE':
            if event.value == 'PRESS':
                bpy.ops.ed.undo_push(message="SketchUp Eraser")
                self.erasing = True
                self._process_cursor(context, mouse_xy, do_erase=True, soften=event.ctrl)
            elif event.value == 'RELEASE':
                self.erasing = False
            return {'RUNNING_MODAL'}

        if event.type == 'MOUSEMOVE':
            self._process_cursor(context, mouse_xy, do_erase=self.erasing, soften=event.ctrl)
            return {'RUNNING_MODAL'}

        if event.type in {'RIGHTMOUSE', 'ESC'} and event.value == 'PRESS':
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
    bpy.utils.register_class(SKP_OT_tool_eraser)


def unregister():
    bpy.utils.unregister_class(SKP_OT_tool_eraser)
