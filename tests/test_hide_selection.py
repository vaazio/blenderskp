import sys
from pathlib import Path
import bpy
import bmesh
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import blenderskp as addon
from blenderskp.ui.hide_selection import SKP_OT_hide
from blenderskp.ui.command_state import context_rule
addon.register()
ctx=bpy.context
ctx.workspace.name='SketchUp'
ctx.window_manager.skp.sketchup_mode=True
obj=ctx.object
obj['skp_is_group']=True
child=bpy.data.objects.new('Child',obj.data.copy())
ctx.collection.objects.link(child)
child.parent=obj
before=(len(obj.data.vertices),len(obj.data.edges),len(obj.data.polygons))
assert SKP_OT_hide.poll(ctx)
assert bpy.ops.skp.hide()=={'FINISHED'}
assert obj.hide_get() and child.hide_get()
assert not ctx.selected_objects
assert before==(len(obj.data.vertices),len(obj.data.edges),len(obj.data.polygons))
obj.hide_set(False)
obj.select_set(True)
ctx.view_layer.objects.active=obj
bpy.ops.object.mode_set(mode='EDIT')
bpy.ops.mesh.select_all(action='DESELECT')
bm=bmesh.from_edit_mesh(obj.data)
bm.faces.ensure_lookup_table()
bm.faces[0].select_set(True)
bmesh.update_edit_mesh(obj.data)
assert SKP_OT_hide.poll(ctx)
bpy.ops.skp.hide()
assert bm.faces[0].hide and not any(f.select for f in bm.faces)
assert before==(len(bm.verts),len(bm.edges),len(bm.faces))
assert not SKP_OT_hide.poll(ctx)
bpy.ops.mesh.reveal(select=False)
assert not any(f.hide for f in bm.faces)
bpy.ops.object.mode_set(mode='OBJECT')
del obj['skp_is_group']
for seq in (obj.data.vertices,obj.data.edges,obj.data.polygons):
    for e in seq:
        e.select=False
obj.data.polygons[0].select=True
assert not SKP_OT_hide.poll(ctx)
assert not obj.hide_get()
addon.unregister()
print('PASS Hide group descendants, edit face, empty selection, reveal and topology')
