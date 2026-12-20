"""Session geometry clipboard. Snapshots never link into the user's scene."""
from dataclasses import dataclass
import bpy
import bmesh
from ..mode_manager import is_sketchup_context
from .command_state import selection_kinds

@dataclass
class Entry:
    name: str
    mesh: object
    matrix: object
    parent: int
    group: bool
    component: bool
    basis: object
    parent_inverse: object

_entries = []


@bpy.app.handlers.persistent
def clear(*_):
    meshes={e.mesh for e in _entries}
    _entries.clear()
    for mesh in meshes:
        if mesh.users == 0:
            bpy.data.meshes.remove(mesh)


def entries():
    return tuple(_entries)


def selected_mesh(obj, edit):
    bm=bmesh.from_edit_mesh(obj.data).copy() if edit else bmesh.new()
    if not edit:
        bm.from_mesh(obj.data)
    try:
        faces={f for f in bm.faces if f.select and not f.hide}
        edges={e for e in bm.edges if e.select and not e.hide}
        edges.update(e for f in faces for e in f.edges)
        verts={v for v in bm.verts if v.select and not v.hide}
        verts.update(v for e in edges for v in e.verts)
        if not verts:
            return None
        bmesh.ops.delete(bm,geom=[f for f in bm.faces if f not in faces],context='FACES_ONLY')
        # The EDGES delete operation also drops vertices that become isolated.
        for edge in [e for e in bm.edges if e not in edges]:
            bm.edges.remove(edge)
        bmesh.ops.delete(bm,geom=[v for v in bm.verts if v not in verts],context='VERTS')
        mesh=bpy.data.meshes.new('BlenderSKP clipboard')
        bm.to_mesh(mesh)
        for mat in obj.data.materials:
            mesh.materials.append(mat)
        return mesh
    finally:
        bm.free()


def copy_selection(ctx):
    pending=[]
    made=[]
    shared={}
    indices={}
    def append(obj, parent=-1, whole=True):
        if obj in indices or obj.type!='MESH':
            return
        if whole:
            key=obj.data.as_pointer()
            mesh=shared.get(key)
            if mesh is None:
                mesh=obj.data.copy()
                mesh.use_fake_user=False
                made.append(mesh)
                shared[key]=mesh
        else:
            mesh=selected_mesh(obj,ctx.mode=='EDIT_MESH')
            if mesh is None:
                return
            made.append(mesh)
        index=len(pending)
        indices[obj]=index
        pending.append(Entry(obj.name,mesh,obj.matrix_world.copy(),parent,
                             bool(obj.get('skp_is_group')) if whole else False,
                             bool(obj.get('skp_is_component')) if whole else False,
                             obj.matrix_basis.copy(), obj.matrix_parent_inverse.copy()))
        if whole and (obj.get('skp_is_group') or obj.get('skp_is_component')):
            for child in obj.children:
                append(child,index)
    try:
        if ctx.mode=='EDIT_MESH':
            append(ctx.edit_object,whole=False)
        else:
            selected=set(o for o in ctx.selected_objects if o.type=='MESH')
            def depth(obj):
                count=0
                while obj.parent:
                    count+=1
                    obj=obj.parent
                return count
            for obj in sorted(selected,key=depth):
                if obj in indices:
                    continue
                whole=bool(obj.get('skp_is_group') or obj.get('skp_is_component'))
                if not whole:
                    whole=not any(e.select for seq in (obj.data.vertices,obj.data.edges,obj.data.polygons) for e in seq)
                append(obj,whole=whole)
        if not pending:
            return False
    except Exception:
        for mesh in made:
            if mesh.users==0:
                bpy.data.meshes.remove(mesh)
        raise
    clear()
    _entries.extend(pending)
    return True


class SKP_OT_copy(bpy.types.Operator):
    bl_idname='skp.copy'
    bl_label='Copy'
    bl_description='Copy the selected geometry to the BlenderSKP session clipboard'

    @classmethod
    def poll(cls,ctx):
        return is_sketchup_context(ctx) and bool(selection_kinds(ctx))

    def execute(self,ctx):
        if not copy_selection(ctx):
            return {'CANCELLED'}
        self.report({'INFO'}, 'Selection copied to the BlenderSKP clipboard')
        return {'FINISHED'}


def register():
    bpy.utils.register_class(SKP_OT_copy)
    bpy.app.handlers.load_pre.append(clear)
    bpy.app.handlers.exit_pre.append(clear)
    # Undo may replace Main and invalidate the unlinked mesh IDs.
    bpy.app.handlers.undo_pre.append(clear)
    bpy.app.handlers.redo_pre.append(clear)


def unregister():
    clear()
    bpy.app.handlers.load_pre.remove(clear)
    bpy.app.handlers.exit_pre.remove(clear)
    bpy.app.handlers.undo_pre.remove(clear)
    bpy.app.handlers.redo_pre.remove(clear)
    bpy.utils.unregister_class(SKP_OT_copy)
