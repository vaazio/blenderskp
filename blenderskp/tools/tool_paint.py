"""SketchUp 2021 Paint Bucket tool (B) — Inheritance, Front/Back, Smooth Surfaces,
World-Scale & Projected UVs, Alt Eyedropper, Ctrl Flood, Shift Context Replace & Ctrl+Shift Island Replace.
"""

from __future__ import annotations

from collections import deque
from typing import Optional

import bmesh
import bpy
from bpy.types import Operator
from mathutils import Vector

from ..keymap_manager import finish_shortcut, modal_shortcut, viewport_modal
from ..materials import (
    UV_PIN_LAYER_NAME,
    apply_world_scale_uvs_bm,
    get_default_material,
    get_effective_face_material,
    get_or_create_dual_sided_material,
    get_side_material,
    get_slot_index_for_face_material,
    is_default_material,
    is_textured_material,
    refresh_object_world_uvs,
    setup_container_material_slot,
)
from ..mode_manager import is_sketchup_context
from ..vcb import OVERLAY_STATE
from .cad_geometry import (
    get_bridge_edge_layer,
    get_virtual_face,
    get_virtual_face_world_loops,
    is_loose_mesh,
)
from .inference import view_ray
from .tool_pushpull import _face_world_verts, _is_closed_group_or_component, _pick_face


def _effective_bm_face_mat(obj: bpy.types.Object, f: bmesh.types.BMFace, side: str = 'FRONT') -> bpy.types.Material:
    midx = f.material_index
    raw = None
    if 0 <= midx < len(obj.material_slots):
        raw = obj.material_slots[midx].material
    elif 0 <= midx < len(obj.data.materials):
        raw = obj.data.materials[midx]
    if raw is None:
        return get_default_material()
    return get_side_material(raw, side) or get_default_material()


def _mat_identity_key(mat: Optional[bpy.types.Material]) -> str:
    if is_default_material(mat):
        return "__DEFAULT__"
    return mat.name


def _assign_faces_bm(
    obj: bpy.types.Object,
    bm: bmesh.types.BMesh,
    faces: list[bmesh.types.BMFace],
    new_mat: Optional[bpy.types.Material],
    side: str = 'FRONT',
    projection_axis: Optional[Vector] = None,
    origin_world: Optional[Vector] = None,
) -> int:
    """Assign ``new_mat`` to ``faces`` on ``side`` ('FRONT' or 'BACK') with real-meter/projected UVs."""
    if not faces:
        return 0
    eff_new = None if is_default_material(new_mat) else new_mat
    painted: list[bmesh.types.BMFace] = []
    for f in faces:
        if not f.is_valid:
            continue
        cur_slot_mat = (
            obj.material_slots[f.material_index].material
            if 0 <= f.material_index < len(obj.material_slots)
            else None
        )
        cur_front = get_side_material(cur_slot_mat, 'FRONT')
        cur_back = get_side_material(cur_slot_mat, 'BACK')
        if is_default_material(cur_front):
            cur_front = None
        if is_default_material(cur_back) or not (cur_slot_mat and cur_slot_mat.get("skp_is_dual_sided")):
            cur_back = None

        if side == 'BACK':
            target_mat = get_or_create_dual_sided_material(cur_front, eff_new)
        elif cur_back is not None:
            target_mat = get_or_create_dual_sided_material(eff_new, cur_back)
        else:
            target_mat = get_default_material() if eff_new is None else eff_new

        slot_idx = get_slot_index_for_face_material(obj, target_mat)
        f.material_index = slot_idx
        painted.append(f)

    if painted and (is_textured_material(eff_new) or projection_axis is not None):
        apply_world_scale_uvs_bm(
            bm,
            obj,
            faces=painted,
            mat_override=eff_new,
            projection_axis=projection_axis,
            origin_world=origin_world,
            force_pinned=(True if projection_axis is not None else False),
            respect_pins=False,
        )
    return len(painted)


def _open_paint_bm(obj: bpy.types.Object) -> tuple[bmesh.types.BMesh, bool]:
    is_edit = (obj.mode == 'EDIT')
    bm = bmesh.from_edit_mesh(obj.data) if is_edit else bmesh.new()
    if not is_edit:
        bm.from_mesh(obj.data)
    bm.faces.ensure_lookup_table()
    bm.edges.ensure_lookup_table()
    return bm, is_edit


def _close_paint_bm(obj: bpy.types.Object, bm: bmesh.types.BMesh, is_edit: bool):
    if is_edit:
        bmesh.update_edit_mesh(obj.data, loop_triangles=False, destructive=False)
    else:
        bm.to_mesh(obj.data)
        bm.free()
        obj.data.update()
    obj.update_tag()


def _collect_smooth_surface(seed: bmesh.types.BMFace, bridge_layer=None) -> list[bmesh.types.BMFace]:
    """Expand ``seed`` to its full Virtual Face (across ``skp_bridge_edge``) and flood smooth surfaces."""
    vfaces = get_virtual_face(seed, bridge_layer=bridge_layer)
    visited = set(vfaces)
    if not any(f.smooth for f in vfaces):
        return vfaces
    q = deque(f for f in vfaces if f.smooth)
    while q:
        curr = q.popleft()
        for e in curr.edges:
            if not e.smooth:
                continue
            for nf in e.link_faces:
                if nf.is_valid and not nf.hide and nf.smooth and nf not in visited:
                    for vnf in get_virtual_face(nf, bridge_layer=bridge_layer):
                        if vnf not in visited:
                            visited.add(vnf)
                            if vnf.smooth:
                                q.append(vnf)
    return list(visited)


def _collect_adjacent_same_mat(
    obj: bpy.types.Object,
    seed: bmesh.types.BMFace,
    side: str,
) -> list[bmesh.types.BMFace]:
    """SketchUp Ctrl+Click: BFS across adjacent faces sharing an edge with the same effective material."""
    seed_key = _mat_identity_key(_effective_bm_face_mat(obj, seed, side))
    visited = {seed}
    q = deque([seed])
    while q:
        curr = q.popleft()
        for e in curr.edges:
            for nf in e.link_faces:
                if nf.is_valid and not nf.hide and nf not in visited:
                    if _mat_identity_key(_effective_bm_face_mat(obj, nf, side)) == seed_key:
                        visited.add(nf)
                        q.append(nf)
    return list(visited)


def _collect_island_same_mat(
    obj: bpy.types.Object,
    seed: bmesh.types.BMFace,
    side: str,
) -> list[bmesh.types.BMFace]:
    """SketchUp Ctrl+Shift+Click: replace matching material across ALL faces in ``all_connected`` island."""
    seed_key = _mat_identity_key(_effective_bm_face_mat(obj, seed, side))
    seen_verts = set(seed.verts)
    q = deque(seed.verts)
    island_faces: set[bmesh.types.BMFace] = {seed}
    while q:
        v = q.popleft()
        for nf in v.link_faces:
            if nf.is_valid and not nf.hide:
                island_faces.add(nf)
        for e in v.link_edges:
            ov = e.other_vert(v)
            if ov not in seen_verts:
                seen_verts.add(ov)
                q.append(ov)
    return [f for f in island_faces if _mat_identity_key(_effective_bm_face_mat(obj, f, side)) == seed_key]


def paint_target(
    context: bpy.types.Context,
    obj: bpy.types.Object,
    face_idx: int,
    mat: Optional[bpy.types.Material],
    *,
    ctrl: bool = False,
    shift: bool = False,
    side: str = 'FRONT',
    projection_axis: Optional[Vector] = None,
    origin_world: Optional[Vector] = None,
) -> int:
    """Apply SketchUp 2021 Paint Bucket rules to ``(obj, face_idx)`` and return painted count."""
    if obj is None or obj.type != 'MESH' or obj.data is None:
        return 0
    target_mat = get_default_material() if is_default_material(mat) else mat

    # 1. Closed Group or Component in Object Mode -> paint container slot 0 (link = 'OBJECT')!
    #    Internal DATA face overrides (slots 1..N) remain completely untouched!
    if _is_closed_group_or_component(obj):
        if shift and not ctrl:
            # Shift+Click on closed Group/Component: replace matching container material across active context
            old_mat = (
                obj.material_slots[0].material
                if len(obj.material_slots) > 0
                else get_default_material()
            )
            old_key = _mat_identity_key(old_mat)
            count = 0
            for cand in list(context.visible_objects):
                if _is_closed_group_or_component(cand):
                    c_mat = (
                        cand.material_slots[0].material
                        if len(cand.material_slots) > 0
                        else get_default_material()
                    )
                    if _mat_identity_key(c_mat) == old_key:
                        setup_container_material_slot(cand, target_mat)
                        if is_textured_material(target_mat):
                            refresh_object_world_uvs(cand, respect_pins=True)
                        count += 1
            return count

        # Pre-selection: if multiple Groups/Components are selected and clicked one is selected, paint all
        targets = [obj]
        if obj.select_get():
            sel_containers = [o for o in context.selected_objects if _is_closed_group_or_component(o)]
            if len(sel_containers) > 1:
                targets = sel_containers
        for t in targets:
            setup_container_material_slot(t, target_mat)
            if is_textured_material(target_mat):
                refresh_object_world_uvs(t, respect_pins=True)
        return len(targets)

    # 2. Shift+Click (no Ctrl): Replace material across ALL faces in active context!
    if shift and not ctrl:
        old_mat = get_effective_face_material(obj, face_idx, side)
        old_key = _mat_identity_key(old_mat)
        if context.mode == 'EDIT_MESH' and context.edit_object:
            scope_objs = [context.edit_object]
        else:
            scope_objs = [o for o in context.visible_objects if is_loose_mesh(o)]
            if obj not in scope_objs:
                scope_objs.append(obj)
        total = 0
        for s_obj in scope_objs:
            bm, is_edit = _open_paint_bm(s_obj)
            matching = [
                f for f in bm.faces
                if f.is_valid and not f.hide and _mat_identity_key(_effective_bm_face_mat(s_obj, f, side)) == old_key
            ]
            if matching:
                total += _assign_faces_bm(
                    s_obj, bm, matching, target_mat, side=side,
                    projection_axis=projection_axis, origin_world=origin_world,
                )
                _close_paint_bm(s_obj, bm, is_edit)
            elif not is_edit:
                bm.free()
        return total

    # 3. Single-object face painting (Simple click / Smooth surface / Pre-selection / Ctrl / Ctrl+Shift)
    bm, is_edit = _open_paint_bm(obj)
    if not (0 <= face_idx < len(bm.faces)):
        if not is_edit:
            bm.free()
        return 0

    seed = bm.faces[face_idx]
    bridge_layer = get_bridge_edge_layer(bm, create=False)
    if ctrl and shift:
        faces = _collect_island_same_mat(obj, seed, side)
    elif ctrl:
        faces = _collect_adjacent_same_mat(obj, seed, side)
    elif is_edit and seed.select:
        sel_faces = [f for f in bm.faces if f.is_valid and f.select and not f.hide]
        faces = sel_faces if len(sel_faces) > 1 else _collect_smooth_surface(seed, bridge_layer=bridge_layer)
    else:
        faces = _collect_smooth_surface(seed, bridge_layer=bridge_layer)

    count = _assign_faces_bm(
        obj, bm, faces, target_mat, side=side,
        projection_axis=projection_axis, origin_world=origin_world,
    )
    _close_paint_bm(obj, bm, is_edit)
    return count


def sample_target(
    context: bpy.types.Context,
    obj: bpy.types.Object,
    face_idx: int,
    side: str = 'FRONT',
) -> tuple[Optional[bpy.types.Material], Optional[Vector], Optional[Vector]]:
    """SketchUp Alt+Click Sample Paint (Eyedropper).

    Updates ``context.scene.skp.active_material`` (``None`` for Default Material) and returns
    ``(sampled_material_or_None, projected_axis_or_None, origin_world_or_None)``.
    """
    if obj is None or obj.type != 'MESH' or obj.data is None:
        return None, None, None

    if _is_closed_group_or_component(obj):
        mat = obj.material_slots[0].material if len(obj.material_slots) > 0 else get_default_material()
        eff = None if is_default_material(mat) else mat
        context.scene.skp.active_material = eff
        return eff, None, None

    mat = get_effective_face_material(obj, face_idx, side)
    eff = None if is_default_material(mat) else mat
    context.scene.skp.active_material = eff

    # Check if the sampled face has a pinned/projected texture so we preserve projection across curved surfaces
    proj_axis = None
    origin_w = None
    bm, is_edit = _open_paint_bm(obj)
    try:
        if 0 <= face_idx < len(bm.faces):
            f = bm.faces[face_idx]
            pin_layer = bm.faces.layers.int.get(UV_PIN_LAYER_NAME)
            if pin_layer is not None and f[pin_layer] != 0:
                f.normal_update()
                mw = obj.matrix_world
                wn = (mw.to_3x3().inverted_safe().transposed() @ f.normal)
                if wn.length > 1e-6:
                    proj_axis = wn.normalized()
                    origin_w = mw @ f.calc_center_median()
    finally:
        if not is_edit:
            bm.free()

    return eff, proj_axis, origin_w


def set_selected_faces_projected(context: bpy.types.Context, projected: bool = True) -> int:
    """Toggle SketchUp 'Texture > Projected' flag on selected faces (or active mesh)."""
    obj = context.edit_object if context.mode == 'EDIT_MESH' else context.active_object
    if obj is None or obj.type != 'MESH':
        return 0
    bm, is_edit = _open_paint_bm(obj)
    pin_layer = bm.faces.layers.int.get(UV_PIN_LAYER_NAME) or bm.faces.layers.int.new(UV_PIN_LAYER_NAME)
    faces = [f for f in bm.faces if f.is_valid and (f.select if is_edit else True)]
    for f in faces:
        f[pin_layer] = 1 if projected else 0
    _close_paint_bm(obj, bm, is_edit)
    return len(faces)


class SKP_OT_toggle_projected_texture(Operator):
    """Mark selected faces as Projected Texture (Alt-sample to project smoothly onto curved surfaces)"""

    bl_idname = "skp.toggle_projected_texture"
    bl_label = "Projected Texture"
    bl_options = {'REGISTER', 'UNDO'}

    projected: bpy.props.BoolProperty(name="Projected", default=True)

    def execute(self, context):
        n = set_selected_faces_projected(context, self.projected)
        if n == 0:
            self.report({'WARNING'}, "Select a face or mesh first")
            return {'CANCELLED'}
        state = "enabled" if self.projected else "disabled"
        self.report({'INFO'}, f"Projected Texture {state} on {n} face(s)")
        return {'FINISHED'}


class SKP_OT_tool_paint(Operator):
    """Paint Bucket Tool (B) — Click face/group to paint. Alt=Sample, Ctrl=Adjacent Flood, Shift=Replace Context, Ctrl+Shift=Replace Island."""

    bl_idname = "skp.tool_paint"
    bl_label = "Paint Bucket (B)"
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
                return bpy.ops.skp.tool_paint('INVOKE_REGION_WIN')

        self.sampled_projection_axis: Optional[Vector] = None
        self.sampled_origin: Optional[Vector] = None
        self._last_cursor = 'PAINT_BRUSH'

        skp = context.scene.skp
        skp.active_tool = "PAINT"
        skp.vcb_label = "Material"
        skp.vcb_value = skp.active_material.name if skp.active_material else "Default"
        skp.vcb_buffer = ""
        skp.vcb_hint = (
            "Click: Paint | Alt: Sample Paint | Ctrl: Connected Same | Shift: Replace Context | Ctrl+Shift: Replace Object"
        )

        context.window.cursor_modal_set('PAINT_BRUSH')
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def _finish(self, context):
        OVERLAY_STATE.clear_preview()
        context.window.cursor_modal_restore()
        if context.area:
            context.area.tag_redraw()

    def _sync_cursor(self, context, alt_down: bool):
        want = 'EYEDROPPER' if alt_down else 'PAINT_BRUSH'
        if want != self._last_cursor:
            self._last_cursor = want
            context.window.cursor_modal_set(want)

    def _hover(self, context, mouse_xy, alt_down: bool, ctrl_down: bool, shift_down: bool):
        OVERLAY_STATE.clear_preview()
        self._sync_cursor(context, alt_down)
        hit, _loc, norm, fidx, obj = _pick_face(context, mouse_xy)
        side = 'FRONT'
        if hit and obj is not None and obj.type == 'MESH' and fidx >= 0:
            _orig, view_dir = view_ray(context, mouse_xy)
            if norm.dot(view_dir) > 0.0:
                side = 'BACK'
            face_polys, _ = get_virtual_face_world_loops(context, obj, fidx)
            if alt_down:
                col = (0.95, 0.65, 0.10, 0.30)
                sampled = get_effective_face_material(obj, fidx, side)
                mat_lbl = "Default" if is_default_material(sampled) else sampled.name
                label = f"Sample Paint (Alt): {mat_lbl}"
                cursor_col = (0.95, 0.55, 0.10, 1.0)
            else:
                col = (0.14, 0.62, 0.90, 0.25)
                cur_m = context.scene.skp.active_material
                mat_lbl = cur_m.name if cur_m else "Default"
                if _is_closed_group_or_component(obj):
                    label = f"Paint Group/Component: {mat_lbl}"
                elif ctrl_down and shift_down:
                    label = f"Replace Connected (Ctrl+Shift): {mat_lbl}"
                elif shift_down:
                    label = f"Replace in Context (Shift): {mat_lbl}"
                elif ctrl_down:
                    label = f"Flood Adjacent (Ctrl): {mat_lbl}"
                else:
                    side_txt = " (Back)" if side == 'BACK' else ""
                    label = f"Paint{side_txt}: {mat_lbl}"
                cursor_col = (0.10, 0.48, 0.88, 1.0)
            for poly in face_polys:
                OVERLAY_STATE.polys.append((poly, col))
            OVERLAY_STATE.cursor_pos = mouse_xy
            OVERLAY_STATE.cursor_label = label
            OVERLAY_STATE.cursor_color = cursor_col
        if context.area:
            context.area.tag_redraw()
        return hit, fidx, obj, side

    @viewport_modal
    def modal(self, context, event):
        mouse_xy = (event.mouse_region_x, event.mouse_region_y)
        if not is_sketchup_context(context) or context.scene.skp.active_tool != "PAINT":
            self._finish(context)
            return {'FINISHED', 'PASS_THROUGH'}
        if event.type in {'MIDDLEMOUSE', 'WHEELUPMOUSE', 'WHEELDOWNMOUSE', 'WHEELINMOUSE', 'WHEELOUTMOUSE'}:
            return {'PASS_THROUGH'}

        if event.type in {'MOUSEMOVE', 'LEFT_ALT', 'RIGHT_ALT', 'LEFT_CTRL', 'RIGHT_CTRL', 'LEFT_SHIFT', 'RIGHT_SHIFT'}:
            self._hover(context, mouse_xy, event.alt, event.ctrl, event.shift)
            return {'RUNNING_MODAL'}

        if event.type == 'LEFTMOUSE' and event.value == 'PRESS':
            hit, fidx, obj, side = self._hover(context, mouse_xy, event.alt, event.ctrl, event.shift)
            if hit and obj is not None and obj.type == 'MESH' and fidx >= 0:
                if event.alt:
                    sampled, proj_ax, orig_w = sample_target(context, obj, fidx, side=side)
                    self.sampled_projection_axis = proj_ax
                    self.sampled_origin = orig_w
                    lbl = sampled.name if sampled else "Default"
                    context.scene.skp.vcb_value = lbl
                    proj_note = " (Projected)" if proj_ax is not None else ""
                    self.report({'INFO'}, f"Sampled material: {lbl}{proj_note}")
                else:
                    bpy.ops.ed.undo_push(message="SketchUp Paint Bucket")
                    mat = context.scene.skp.active_material  # None -> paints Default Material cleanly!
                    paint_target(
                        context,
                        obj,
                        fidx,
                        mat,
                        ctrl=event.ctrl,
                        shift=event.shift,
                        side=side,
                        projection_axis=self.sampled_projection_axis,
                        origin_world=self.sampled_origin,
                    )
                    context.scene.skp.vcb_value = mat.name if mat else "Default"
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


CLASSES = (
    SKP_OT_toggle_projected_texture,
    SKP_OT_tool_paint,
)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
