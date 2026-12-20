"""Session geometry clipboard and Cut/Copy operators. Snapshots are pure Python."""
from dataclasses import dataclass
import bpy
import bmesh
from mathutils import Matrix

from ..mode_manager import is_sketchup_context
from ..tools.cad_geometry import (
    BRIDGE_EDGE_LAYER_NAME,
    _delete_bmesh_selection,
    get_bridge_edge_mask,
    is_loose_mesh,
    split_disconnected_loose_islands,
)
from .command_state import selection_kinds


@dataclass(frozen=True)
class MeshSnapshot:
    vertices: tuple[tuple[float, float, float], ...]
    edges: tuple[tuple[int, int], ...]
    faces: tuple[tuple[int, ...], ...]
    face_materials: tuple[int, ...]
    materials: tuple[str | None, ...]
    bridge_edges: tuple[bool, ...]
    shared_key: int = 0


@dataclass(frozen=True)
class Entry:
    name: str
    mesh: MeshSnapshot
    matrix: Matrix
    parent: int
    group: bool
    component: bool
    basis: Matrix
    parent_inverse: Matrix


_entries: list[Entry] = []


@bpy.app.handlers.persistent
def clear(*_):
    _entries.clear()


def entries():
    return tuple(_entries)


def snapshot_from_mesh(mesh: bpy.types.Mesh, shared_key: int = 0) -> MeshSnapshot:
    bridge_mask = get_bridge_edge_mask(mesh)
    return MeshSnapshot(
        vertices=tuple((float(v.co.x), float(v.co.y), float(v.co.z)) for v in mesh.vertices),
        edges=tuple((int(e.vertices[0]), int(e.vertices[1])) for e in mesh.edges),
        faces=tuple(tuple(int(vi) for vi in p.vertices) for p in mesh.polygons),
        face_materials=tuple(int(p.material_index) for p in mesh.polygons),
        materials=tuple(mat.name if mat else None for mat in mesh.materials),
        bridge_edges=tuple(bool(b) for b in bridge_mask),
        shared_key=shared_key,
    )


def selected_snapshot(obj: bpy.types.Object, edit: bool) -> MeshSnapshot | None:
    bm = bmesh.from_edit_mesh(obj.data).copy() if edit else bmesh.new()
    if not edit:
        me = obj.data
        p_sel = [p.select for p in me.polygons]
        e_sel = [e.select for e in me.edges]
        bm.from_mesh(me)
        bm.faces.ensure_lookup_table()
        bm.edges.ensure_lookup_table()
        for i, f in enumerate(bm.faces):
            if i < len(p_sel):
                f.select = p_sel[i]
        for i, e in enumerate(bm.edges):
            if i < len(e_sel):
                e.select = e_sel[i]
    try:
        bridge_layer = bm.edges.layers.int.get(BRIDGE_EDGE_LAYER_NAME)
        faces = {f for f in bm.faces if f.select and not f.hide}
        edges = {e for e in bm.edges if e.select and not e.hide}
        edges.update(e for f in faces for e in f.edges)
        verts = {v for v in bm.verts if v.select and not v.hide}
        verts.update(v for e in edges for v in e.verts)
        if not verts:
            return None
        vert_list = [v for v in bm.verts if v in verts]
        vert_idx = {v: i for i, v in enumerate(vert_list)}
        edge_list = [e for e in bm.edges if e in edges]
        face_list = [f for f in bm.faces if f in faces]
        return MeshSnapshot(
            vertices=tuple((float(v.co.x), float(v.co.y), float(v.co.z)) for v in vert_list),
            edges=tuple((vert_idx[e.verts[0]], vert_idx[e.verts[1]]) for e in edge_list),
            faces=tuple(tuple(vert_idx[v] for v in f.verts) for f in face_list),
            face_materials=tuple(int(f.material_index) for f in face_list),
            materials=tuple(mat.name if mat else None for mat in obj.data.materials),
            bridge_edges=tuple(
                bool(e[bridge_layer]) if bridge_layer is not None else False for e in edge_list
            ),
            shared_key=0,
        )
    finally:
        bm.free()


def copy_selection(ctx) -> bool:
    pending: list[Entry] = []
    shared: dict[int, MeshSnapshot] = {}
    indices: dict[bpy.types.Object, int] = {}

    def append(obj, parent=-1, whole=True):
        if obj in indices or obj.type != 'MESH' or obj.data is None:
            return
        if whole:
            key = obj.data.as_pointer()
            snap = shared.get(key)
            if snap is None:
                snap = snapshot_from_mesh(obj.data, shared_key=key)
                shared[key] = snap
        else:
            snap = selected_snapshot(obj, ctx.mode == 'EDIT_MESH')
            if snap is None:
                return
        index = len(pending)
        indices[obj] = index
        pending.append(
            Entry(
                name=obj.name,
                mesh=snap,
                matrix=obj.matrix_world.copy(),
                parent=parent,
                group=bool(obj.get('skp_is_group')) if whole else False,
                component=bool(obj.get('skp_is_component')) if whole else False,
                basis=obj.matrix_basis.copy(),
                parent_inverse=obj.matrix_parent_inverse.copy(),
            )
        )
        if whole and (obj.get('skp_is_group') or obj.get('skp_is_component')):
            for child in obj.children:
                append(child, index)

    if ctx.mode == 'EDIT_MESH':
        if ctx.edit_object is not None:
            append(ctx.edit_object, whole=False)
    else:
        selected = {o for o in ctx.selected_objects if o.type == 'MESH'}

        def depth(obj):
            count = 0
            while obj.parent:
                count += 1
                obj = obj.parent
            return count

        for obj in sorted(selected, key=depth):
            if obj in indices:
                continue
            whole = bool(obj.get('skp_is_group') or obj.get('skp_is_component'))
            if not whole and obj.data is not None:
                whole = not any(
                    e.select
                    for seq in (obj.data.vertices, obj.data.edges, obj.data.polygons)
                    for e in seq
                )
            append(obj, whole=whole)

    if not pending:
        return False
    clear()
    _entries.extend(pending)
    return True


def _cut_edit_mesh(ctx):
    edit_obj = ctx.edit_object
    if not edit_obj or edit_obj.type != 'MESH':
        return
    bm = bmesh.from_edit_mesh(edit_obj.data)
    sel_mode = tuple(ctx.tool_settings.mesh_select_mode)
    if not _delete_bmesh_selection(bm, face_mode_edit=(sel_mode == (False, False, True))):
        for v in [v for v in bm.verts if v.is_valid and v.select and not v.hide]:
            bm.verts.remove(v)
        for seq in (bm.faces, bm.edges, bm.verts):
            for elem in seq:
                if elem.is_valid:
                    elem.select_set(False)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(edit_obj.data, loop_triangles=True, destructive=True)


def _cut_object_mode(ctx):
    whole_delete: list[bpy.types.Object] = []
    seen: set[bpy.types.Object] = set()
    for obj in list(ctx.selected_objects):
        if obj.type != 'MESH' or obj in seen:
            continue
        if obj.data and is_loose_mesh(obj):
            me = obj.data
            n_p = len(me.polygons)
            b_mask = get_bridge_edge_mask(me)
            real_n_e = int(sum(1 for i in range(len(me.edges)) if not b_mask[i]))
            sel_p_cnt = sum(1 for p in me.polygons if p.select)
            sel_e_cnt = sum(1 for i, e in enumerate(me.edges) if e.select and not b_mask[i])
            has_partial = (
                (sel_p_cnt > 0 or sel_e_cnt > 0)
                and not (sel_p_cnt == n_p and (real_n_e == 0 or sel_e_cnt >= real_n_e))
            )
            if has_partial:
                p_sel = [p.select for p in me.polygons]
                e_sel = [e.select for e in me.edges]
                bm = bmesh.new()
                bm.from_mesh(me)
                bm.faces.ensure_lookup_table()
                bm.edges.ensure_lookup_table()
                for i, f in enumerate(bm.faces):
                    if i < len(p_sel):
                        f.select = p_sel[i]
                for i, e in enumerate(bm.edges):
                    if i < len(e_sel):
                        e.select = e_sel[i]
                _delete_bmesh_selection(bm)
                if len(bm.verts) == 0:
                    bm.free()
                else:
                    bm.to_mesh(me)
                    bm.free()
                    me.update()
                    obj.select_set(False)
                    split_disconnected_loose_islands(ctx, obj)
                    continue
        for target in (obj, *obj.children_recursive):
            if target not in seen:
                seen.add(target)
                whole_delete.append(target)

    for obj in list(ctx.selected_objects):
        obj.select_set(False)
    for obj in reversed(whole_delete):
        bpy.data.objects.remove(obj, do_unlink=True)
    ctx.view_layer.objects.active = None


class SKP_OT_copy(bpy.types.Operator):
    bl_idname = 'skp.copy'
    bl_label = 'Copy'
    bl_description = 'Copy the selected geometry to the BlenderSKP session clipboard'

    @classmethod
    def poll(cls, ctx):
        return is_sketchup_context(ctx) and bool(selection_kinds(ctx))

    def execute(self, ctx):
        if not copy_selection(ctx):
            return {'CANCELLED'}
        self.report({'INFO'}, 'Selection copied to the BlenderSKP clipboard')
        return {'FINISHED'}


class SKP_OT_cut(bpy.types.Operator):
    bl_idname = 'skp.cut'
    bl_label = 'Cut'
    bl_description = 'Copy and remove the selected geometry to the BlenderSKP session clipboard'
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, ctx):
        return is_sketchup_context(ctx) and bool(selection_kinds(ctx))

    def execute(self, ctx):
        if not copy_selection(ctx):
            return {'CANCELLED'}
        if ctx.mode == 'EDIT_MESH':
            _cut_edit_mesh(ctx)
        else:
            _cut_object_mode(ctx)
        if ctx.scene.skp.active_tool != 'SELECT':
            if bpy.ops.skp.tool_select.poll():
                bpy.ops.skp.tool_select()
            else:
                ctx.scene.skp.active_tool = 'SELECT'
        ctx.scene.skp.undo_deselect = True
        if ctx.window_manager:
            for win in ctx.window_manager.windows:
                for area in win.screen.areas:
                    if area.type == 'VIEW_3D':
                        area.tag_redraw()
        return {'FINISHED'}


def register():
    bpy.utils.register_class(SKP_OT_copy)
    bpy.utils.register_class(SKP_OT_cut)
    bpy.app.handlers.load_pre.append(clear)
    bpy.app.handlers.exit_pre.append(clear)


def unregister():
    clear()
    bpy.app.handlers.load_pre.remove(clear)
    bpy.app.handlers.exit_pre.remove(clear)
    bpy.utils.unregister_class(SKP_OT_cut)
    bpy.utils.unregister_class(SKP_OT_copy)
