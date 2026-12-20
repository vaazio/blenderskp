import sys
from pathlib import Path
import bpy,bmesh
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import blenderskp as addon
from blenderskp.ui import geometry_clipboard as clip
addon.register()
ctx=bpy.context
ctx.workspace.name='SketchUp'
ctx.window_manager.skp.sketchup_mode=True
obj=ctx.object
obj['skp_is_group']=True
obj.location=(5,2,1)
child=bpy.data.objects.new('Nested',obj.data.copy())
ctx.collection.objects.link(child)
child.parent=obj
child['skp_is_component']=True
linked=bpy.data.objects.new('Linked',child.data)
ctx.collection.objects.link(linked)
linked.parent=obj
linked['skp_is_component']=True
ctx.view_layer.update()
scene_count=len(ctx.scene.objects)
original_meshes=len(bpy.data.meshes)
original_selection=tuple(ctx.selected_objects)
assert bpy.ops.skp.copy()=={'FINISHED'}
items=clip.entries()
assert len(items)==3 and items[1].mesh==items[2].mesh
assert items[1].parent==0 and items[2].parent==0
assert items[0].matrix.translation.x==5
assert tuple(ctx.selected_objects)==original_selection and len(ctx.scene.objects)==scene_count
before=items[1].mesh.vertices[0].co.copy()
child.data.vertices[0].co.x+=20
assert items[1].mesh.vertices[0].co==before
clip.clear()
assert len(bpy.data.meshes)==original_meshes
bpy.ops.object.mode_set(mode='EDIT')
bpy.ops.mesh.select_all(action='DESELECT')
bm=bmesh.from_edit_mesh(obj.data)
bm.faces.ensure_lookup_table()
bm.faces[0].select_set(True)
bmesh.update_edit_mesh(obj.data)
assert bpy.ops.skp.copy()=={'FINISHED'}
part=clip.entries()[0]
assert (len(part.mesh.vertices),len(part.mesh.edges),len(part.mesh.polygons))==(4,4,1)
assert not part.group and not part.component
assert len(bm.faces)==6 and bm.faces[0].select
old=part.mesh
bpy.ops.mesh.select_all(action='DESELECT')
assert not bpy.ops.skp.copy.poll()
assert clip.entries()[0].mesh==old
bm.edges.ensure_lookup_table()
bm.edges[0].select_set(True)
bmesh.update_edit_mesh(obj.data)
assert bpy.ops.skp.copy()=={'FINISHED'}
edgecopy=clip.entries()[0].mesh
assert (len(edgecopy.vertices),len(edgecopy.edges),len(edgecopy.polygons))==(2,1,0)
bpy.ops.object.mode_set(mode='OBJECT')
addon.unregister()
assert len(bpy.data.meshes)==original_meshes
print('PASS Copy hierarchy, linked meshes, transform, independent snapshot, selected face, cleanup')
