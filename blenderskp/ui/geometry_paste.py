"""Place a clipboard snapshot using a viewport-only wire preview."""
import bmesh
import bpy
import gpu
from gpu_extras.batch import batch_for_shader
from mathutils import Matrix, Vector

from ..keymap_manager import modal_shortcut
from ..mode_manager import is_sketchup_context
from ..tools.cad_geometry import BRIDGE_EDGE_LAYER_NAME, container_path, get_bridge_edge_layer
from ..tools.inference import infer_point
from . import geometry_clipboard

_active = {}


def matches_transform(left, right):
    return all(abs(a - b) <= 1e-5 * max(1, abs(b))
               for left_row, right_row in zip(left, right) for a, b in zip(left_row, right_row))


def destination_supported(ctx, items=None):
    if ctx.mode == 'EDIT_MESH':
        edit_obj = ctx.edit_object
        if not (edit_obj is not None and edit_obj.type == 'MESH'
                and edit_obj.data is not None and edit_obj.data.is_editable
                and bool(container_path(edit_obj))):
            return False
        if items is None:
            items = geometry_clipboard.entries()
        if any(item.group or item.component for item in items):
            return False
        return True
    return (ctx.mode == 'OBJECT' and ctx.edit_object is None
            and ctx.collection and ctx.collection.is_editable
            and not ctx.view_layer.active_layer_collection.hide_viewport
            and ctx.view_layer.active_layer_collection.visible_get()
            and ctx.space_data and not ctx.space_data.local_view)


def materialize_mesh(snap, name='BlenderSKP'):
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    try:
        bm_verts = [bm.verts.new(co) for co in snap.vertices]
        bm_edges = [bm.edges.new((bm_verts[v0], bm_verts[v1])) for v0, v1 in snap.edges]
        for f_verts, mat_idx in zip(snap.faces, snap.face_materials):
            face = bm.faces.new([bm_verts[vi] for vi in f_verts])
            if 0 <= mat_idx < len(snap.materials):
                face.material_index = mat_idx
        if any(snap.bridge_edges):
            bridge_layer = bm.edges.layers.int.new(BRIDGE_EDGE_LAYER_NAME)
            for edge, is_bridge in zip(bm_edges, snap.bridge_edges):
                if is_bridge:
                    edge[bridge_layer] = 1
        bm.to_mesh(mesh)
    finally:
        bm.free()
    for mat_name in snap.materials:
        mat = bpy.data.materials.get(mat_name) if mat_name else None
        mesh.materials.append(mat)
    mesh.update()
    return mesh


def _ensure_material_map(target_mesh, mat_names):
    mapping = {}
    if not mat_names:
        return mapping
    existing = list(target_mesh.materials)
    for idx, mat_name in enumerate(mat_names):
        if not mat_name:
            continue
        mat = bpy.data.materials.get(mat_name)
        if mat is None:
            continue
        if mat in existing:
            mapping[idx] = existing.index(mat)
        else:
            target_mesh.materials.append(mat)
            existing.append(mat)
            mapping[idx] = len(existing) - 1
    return mapping


def place_in_edit(ctx, items, delta):
    """Insert loose clipboard geometry into the active open container in local space."""
    edit_obj = ctx.edit_object
    if edit_obj is None or edit_obj.type != 'MESH' or edit_obj.data is None:
        raise ValueError('No active edit mesh for Paste')
    if abs(edit_obj.matrix_world.determinant()) <= 1e-12:
        raise ValueError('The active container transform is singular')
    inv_world = edit_obj.matrix_world.inverted()
    translation = Matrix.Translation(delta)
    bm = bmesh.from_edit_mesh(edit_obj.data)
    for seq in (bm.faces, bm.edges, bm.verts):
        for elem in seq:
            elem.select_set(False)

    needs_bridge = any(any(item.mesh.bridge_edges) for item in items)
    bridge_layer = get_bridge_edge_layer(bm, create=needs_bridge)

    created_verts = []
    created_edges = []
    created_faces = []
    for item in items:
        snap = item.mesh
        mat_map = _ensure_material_map(edit_obj.data, snap.materials)
        xform = inv_world @ translation @ item.matrix
        bm_verts = [bm.verts.new(xform @ Vector(co)) for co in snap.vertices]
        created_verts.extend(bm_verts)
        bm_edges = [bm.edges.new((bm_verts[v0], bm_verts[v1])) for v0, v1 in snap.edges]
        created_edges.extend(bm_edges)
        if bridge_layer is not None:
            for edge, is_bridge in zip(bm_edges, snap.bridge_edges):
                if is_bridge:
                    edge[bridge_layer] = 1
        for f_verts, mat_idx in zip(snap.faces, snap.face_materials):
            face = bm.faces.new([bm_verts[vi] for vi in f_verts])
            if mat_idx in mat_map:
                face.material_index = mat_map[mat_idx]
            created_faces.append(face)

    for elem in (*created_verts, *created_edges, *created_faces):
        elem.select_set(True)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(edit_obj.data, loop_triangles=True, destructive=True)
    return [edit_obj]


def place(ctx, items, delta):
    """Link fresh meshes and objects, or insert loose geometry in Edit Mode."""
    if ctx.mode == 'EDIT_MESH' and ctx.edit_object is not None:
        return place_in_edit(ctx, items, delta)

    collection = ctx.collection
    selected = tuple(ctx.selected_objects)
    active = ctx.view_layer.objects.active
    objects = []
    meshes = {}
    roots = []
    translation = Matrix.Translation(delta)
    try:
        for item in items:
            if item.mesh not in meshes:
                meshes[item.mesh] = materialize_mesh(item.mesh, item.name)
            obj = bpy.data.objects.new(item.name, meshes[item.mesh])
            objects.append(obj)
            collection.objects.link(obj)
            if item.group:
                obj['skp_is_group'] = True
            if item.component:
                obj['skp_is_component'] = True
            if item.parent < 0:
                roots.append(obj)
                obj.matrix_world = translation @ item.matrix
            else:
                parent = items[item.parent]
                obj.parent = objects[item.parent]
                relative = item.parent_inverse @ item.basis
                if matches_transform(parent.matrix @ relative, item.matrix):
                    obj.matrix_parent_inverse = item.parent_inverse
                    obj.matrix_basis = item.basis
                else:
                    obj.matrix_parent_inverse = parent.matrix.inverted() @ item.matrix

        ctx.view_layer.update()
        if any(not matches_transform(obj.matrix_world, translation @ item.matrix)
               for obj, item in zip(objects, items)):
            raise ValueError('The copied world transforms cannot be preserved')
        for obj in selected:
            obj.select_set(False)
        for obj in roots:
            obj.select_set(True)
        ctx.view_layer.objects.active = roots[0]
    except Exception:
        for obj in reversed(objects):
            bpy.data.objects.remove(obj, do_unlink=True)
        for mesh in meshes.values():
            if mesh.users == 0:
                bpy.data.meshes.remove(mesh)
        for obj in selected:
            obj.select_set(True)
        ctx.view_layer.objects.active = active
        raise
    return objects


def preview_geometry(items):
    points = []
    lines = []
    isolated = []
    for item in items:
        vertices = [item.matrix @ Vector(co) for co in item.mesh.vertices]
        points.extend(vertices)
        used = set()
        for (v0, v1), bridge in zip(item.mesh.edges, item.mesh.bridge_edges):
            used.add(v0)
            used.add(v1)
            if not bridge:
                lines.append(vertices[v0])
                lines.append(vertices[v1])
        isolated.extend(co for index, co in enumerate(vertices) if index not in used)
    if not points:
        return None, [], []
    anchor = Vector((min(p.x for p in points),
                     min(p.y for p in points),
                     min(p.z for p in points)))
    return anchor, lines, isolated


class SKP_OT_paste(bpy.types.Operator):
    bl_idname = 'skp.paste'
    bl_label = 'Paste'
    bl_description = 'Place geometry from the BlenderSKP session clipboard'
    bl_options = {'UNDO'}

    @classmethod
    def poll(cls, ctx):
        if not (is_sketchup_context(ctx) and ctx.window and ctx.area and ctx.area.type == 'VIEW_3D'
                and ctx.region and ctx.region.type == 'WINDOW' and ctx.region_data):
            return False
        items = geometry_clipboard.entries()
        if not any(len(item.mesh.vertices) for item in items):
            cls.poll_message_set('The BlenderSKP geometry clipboard is empty')
            return False
        if not destination_supported(ctx, items):
            if ctx.mode == 'EDIT_MESH':
                cls.poll_message_set('Pasting groups or components inside an open edit context is not supported')
            else:
                cls.poll_message_set('Paste requires an editable collection in Object Mode outside Local View')
            return False
        return True

    def execute(self, ctx):
        return {'CANCELLED'}

    def invoke(self, ctx, event):
        self.key = ctx.window.as_pointer()
        if self.key in _active:
            return {'CANCELLED'}
        self.window, self.area, self.region = ctx.window, ctx.area, ctx.region
        self.scene, self.collection = ctx.scene, ctx.collection
        self.edit_mode = (ctx.mode == 'EDIT_MESH')
        self.edit_object = ctx.edit_object
        self.items = geometry_clipboard.entries()
        self.anchor, self.lines, self.points = preview_geometry(self.items)
        self.batches = None
        self.delta = None
        self._update(ctx, event)
        self.handle = bpy.types.SpaceView3D.draw_handler_add(self.draw_preview, (), 'WINDOW', 'POST_VIEW')
        _active[self.key] = self
        ctx.scene.skp.active_tool = 'PASTE'
        ctx.scene.skp.vcb_hint = 'Click to place. Esc to cancel.'
        ctx.window_manager.modal_handler_add(self)
        ctx.area.tag_redraw()
        return {'RUNNING_MODAL'}

    def _update(self, ctx, event):
        xy = (event.mouse_x - self.region.x, event.mouse_y - self.region.y)
        if not (0 <= xy[0] < self.region.width and 0 <= xy[1] < self.region.height):
            self.delta = None
        else:
            self.delta = infer_point(ctx, xy).point - self.anchor
        self.area.tag_redraw()

    def draw_preview(self):
        ctx = bpy.context
        if (self.delta is None or ctx.window != self.window or ctx.region != self.region
                or ctx.scene != self.scene or not is_sketchup_context(ctx)):
            return
        shader = gpu.shader.from_builtin('UNIFORM_COLOR')
        if self.batches is None:
            self.batches = [batch_for_shader(shader, kind, {'pos': coords})
                            for kind, coords in (('LINES', self.lines), ('POINTS', self.points)) if coords]
            self.lines = self.points = None
        with gpu.matrix.push_pop():
            gpu.matrix.translate(self.delta)
            shader.bind()
            shader.uniform_float('color', (0.0, 0.38, 0.85, 1.0))
            gpu.state.point_size_set(5.0)
            try:
                for batch in self.batches:
                    batch.draw(shader)
            finally:
                gpu.state.point_size_set(1.0)

    def _finish(self, ctx, confirm=False):
        if not getattr(self, 'handle', None):
            return
        bpy.types.SpaceView3D.draw_handler_remove(self.handle, 'WINDOW')
        self.handle = self.batches = None
        _active.pop(self.key, None)
        try:
            self.area.tag_redraw()
            if confirm:
                self.scene.skp.undo_deselect = True
                if ctx.scene == self.scene and bpy.ops.skp.tool_move.poll():
                    bpy.ops.skp.tool_move('INVOKE_REGION_WIN')
                else:
                    self.scene.skp.active_tool = 'MOVE'
            elif self.scene.skp.active_tool == 'PASTE' and not any(op.scene == self.scene for op in _active.values()):
                if ctx.scene == self.scene and bpy.ops.skp.tool_select.poll():
                    bpy.ops.skp.tool_select()
                else:
                    self.scene.skp.active_tool = 'SELECT'
                    self.scene.skp.vcb_hint = ''
        except ReferenceError:
            pass

    def cancel(self, ctx):
        self._finish(ctx)

    def modal(self, ctx, event):
        if (not getattr(self, 'handle', None) or ctx.window != self.window or ctx.area != self.area
                or ctx.region != self.region or ctx.scene != self.scene or ctx.collection != self.collection
                or (ctx.mode == 'EDIT_MESH') != self.edit_mode or ctx.edit_object != self.edit_object
                or not is_sketchup_context(ctx) or not destination_supported(ctx, self.items)
                or geometry_clipboard.entries() != self.items):
            self._finish(ctx)
            return {'CANCELLED'}
        from .toolbar import route
        routed = route(ctx, event, self)
        if routed:
            # A chrome action that stops Paste did not place geometry.
            return {'CANCELLED'} if 'FINISHED' in routed else routed

        if event.type in {'ESC', 'RIGHTMOUSE'} and event.value == 'PRESS':
            self._finish(ctx)
            return {'CANCELLED'}
        if event.type == 'MOUSEMOVE':
            self._update(ctx, event)
        elif event.type == 'LEFTMOUSE' and event.value == 'PRESS':
            self._update(ctx, event)
            if self.delta is not None:
                try:
                    place(ctx, self.items, self.delta)
                except (RuntimeError, ValueError) as exc:
                    self.report({'ERROR'}, str(exc))
                    self._finish(ctx)
                    return {'CANCELLED'}
                self._finish(ctx, confirm=True)
                return {'FINISHED'}
        elif modal_shortcut(event, self.bl_idname):
            self._finish(ctx)
            return {'CANCELLED', 'PASS_THROUGH'}
        elif event.type in {'MIDDLEMOUSE', 'WHEELUPMOUSE', 'WHEELDOWNMOUSE'}:
            return {'PASS_THROUGH'}
        return {'RUNNING_MODAL'}


@bpy.app.handlers.persistent
def clear_pastes(*_):
    for op in tuple(_active.values()):
        op.cancel(bpy.context)


def register():
    bpy.utils.register_class(SKP_OT_paste)
    bpy.app.handlers.load_pre.append(clear_pastes)
    bpy.app.handlers.exit_pre.append(clear_pastes)
    bpy.app.handlers.undo_pre.append(clear_pastes)
    bpy.app.handlers.redo_pre.append(clear_pastes)


def unregister():
    clear_pastes()
    bpy.app.handlers.load_pre.remove(clear_pastes)
    bpy.app.handlers.exit_pre.remove(clear_pastes)
    bpy.app.handlers.undo_pre.remove(clear_pastes)
    bpy.app.handlers.redo_pre.remove(clear_pastes)
    bpy.utils.unregister_class(SKP_OT_paste)
