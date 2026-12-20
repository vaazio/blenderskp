"""Hide selected containers or selected mesh elements without deleting geometry."""
import bpy
import bmesh
from ..mode_manager import is_sketchup_context
from .command_state import selection_kinds


def hide_mesh(mesh, edit=False):
    bm=bmesh.from_edit_mesh(mesh) if edit else bmesh.new()
    if not edit:
        bm.from_mesh(mesh)
    # Faces first so hiding a vertex does not accidentally change our target list.
    chosen=[e for seq in (bm.faces,bm.edges,bm.verts) for e in seq if e.select and not e.hide]
    for e in chosen:
        e.hide_set(True)
        e.select_set(False)
    bm.select_flush_mode()
    if edit:
        bmesh.update_edit_mesh(mesh,loop_triangles=False,destructive=False)
    else:
        bm.to_mesh(mesh)
        mesh.update()
        bm.free()
    return bool(chosen)


class SKP_OT_hide(bpy.types.Operator):
    bl_idname='skp.hide'
    bl_label='Hide'
    bl_description='Hide the selected entities without deleting them'
    bl_options={'REGISTER','UNDO'}

    @classmethod
    def poll(cls,ctx):
        if not is_sketchup_context(ctx) or not selection_kinds(ctx):
            return False
        if ctx.mode != 'EDIT_MESH':
            for obj in ctx.selected_objects:
                if obj.type == 'MESH' and not (obj.get('skp_is_group') or obj.get('skp_is_component')):
                    elements=[*obj.data.polygons,*obj.data.edges,*obj.data.vertices]
                    selected=[e for e in elements if e.select]
                    if selected and len(selected) != len(elements):
                        return False
        return True

    def execute(self,ctx):
        if ctx.mode=='EDIT_MESH':
            hide_mesh(ctx.edit_object.data,edit=True)
        else:
            for obj in list(ctx.selected_objects):
                if obj.type!='MESH':
                    continue
                if obj.get('skp_is_group') or obj.get('skp_is_component'):
                    for target in [obj,*obj.children_recursive]:
                        target.select_set(False)
                        target.hide_set(True)
                else:
                    obj.hide_set(True)
                obj.select_set(False)
            ctx.view_layer.objects.active=None
        ctx.scene.skp.undo_deselect=True
        if ctx.area:
            ctx.area.tag_redraw()
        return {'FINISHED'}


def register():
    bpy.utils.register_class(SKP_OT_hide)


def unregister():
    bpy.utils.unregister_class(SKP_OT_hide)
