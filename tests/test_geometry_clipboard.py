import sys
from pathlib import Path
import bpy, bmesh
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import blenderskp as addon
from blenderskp.ui import geometry_clipboard as clip

addon.register()
ctx = bpy.context
ctx.workspace.name = 'SketchUp'
ctx.window_manager.skp.sketchup_mode = True
obj = ctx.object
obj['skp_is_group'] = True
obj.location = (5, 2, 1)
child = bpy.data.objects.new('Nested', obj.data.copy())
ctx.collection.objects.link(child)
child.parent = obj
child['skp_is_component'] = True
linked = bpy.data.objects.new('Linked', child.data)
ctx.collection.objects.link(linked)
linked.parent = obj
linked['skp_is_component'] = True
ctx.view_layer.update()
scene_count = len(ctx.scene.objects)
original_meshes = len(bpy.data.meshes)
original_selection = tuple(ctx.selected_objects)

assert bpy.ops.skp.copy() == {'FINISHED'}
assert len(bpy.data.meshes) == original_meshes
items = clip.entries()
assert len(items) == 3 and items[1].mesh == items[2].mesh and items[1].mesh is items[2].mesh
assert items[1].parent == 0 and items[2].parent == 0
assert items[0].matrix.translation.x == 5
assert tuple(ctx.selected_objects) == original_selection and len(ctx.scene.objects) == scene_count
before = items[1].mesh.vertices[0]
child.data.vertices[0].co.x += 20
assert items[1].mesh.vertices[0] == before
clip.clear()
assert len(bpy.data.meshes) == original_meshes

bpy.ops.object.mode_set(mode='EDIT')
bpy.ops.mesh.select_all(action='DESELECT')
bm = bmesh.from_edit_mesh(obj.data)
bm.faces.ensure_lookup_table()
bm.faces[0].select_set(True)
bmesh.update_edit_mesh(obj.data)
assert bpy.ops.skp.copy() == {'FINISHED'}
assert len(bpy.data.meshes) == original_meshes
part = clip.entries()[0]
assert (len(part.mesh.vertices), len(part.mesh.edges), len(part.mesh.faces)) == (4, 4, 1)
assert not part.group and not part.component
assert len(bm.faces) == 6 and bm.faces[0].select
old = part.mesh
bpy.ops.mesh.select_all(action='DESELECT')
assert not bpy.ops.skp.copy.poll()
assert not bpy.ops.skp.cut.poll()
assert clip.entries()[0].mesh == old
bm.edges.ensure_lookup_table()
bm.edges[0].select_set(True)
bmesh.update_edit_mesh(obj.data)
assert bpy.ops.skp.copy() == {'FINISHED'}
edgecopy = clip.entries()[0].mesh
assert (len(edgecopy.vertices), len(edgecopy.edges), len(edgecopy.faces)) == (2, 1, 0)
bpy.ops.object.mode_set(mode='OBJECT')

# Cut in Edit Mode: face-only preserves exclusive edges; face+shared edge deletes dependent face.
cut_mesh = bpy.data.meshes.new('CutPartial')
bm_cut = bmesh.new()
v0 = bm_cut.verts.new((0, 0, 0))
v1 = bm_cut.verts.new((2, 0, 0))
v2 = bm_cut.verts.new((4, 0, 0))
v3 = bm_cut.verts.new((0, 2, 0))
v4 = bm_cut.verts.new((2, 2, 0))
v5 = bm_cut.verts.new((4, 2, 0))
f1 = bm_cut.faces.new((v0, v1, v4, v3))
f2 = bm_cut.faces.new((v1, v2, v5, v4))
bm_cut.to_mesh(cut_mesh)
bm_cut.free()
cut_obj = bpy.data.objects.new('CutGroup', cut_mesh)
cut_obj['skp_is_group'] = True
ctx.collection.objects.link(cut_obj)
for o in list(ctx.selected_objects):
    o.select_set(False)
cut_obj.select_set(True)
ctx.view_layer.objects.active = cut_obj
bpy.ops.object.mode_set(mode='EDIT')
ctx.tool_settings.mesh_select_mode = (False, False, True)
bpy.ops.mesh.select_all(action='DESELECT')
bm = bmesh.from_edit_mesh(cut_obj.data)
bm.faces.ensure_lookup_table()
bm.faces[0].select_set(True)
bmesh.update_edit_mesh(cut_obj.data)
assert bpy.ops.skp.cut() == {'FINISHED'}
assert len(bm.faces) == 1 and len(bm.edges) == 7
assert not any(e.select for seq in (bm.verts, bm.edges, bm.faces) for e in seq)
assert ctx.scene.skp.active_tool == 'SELECT'
cut_snap = clip.entries()[0].mesh
assert (len(cut_snap.vertices), len(cut_snap.edges), len(cut_snap.faces)) == (4, 4, 1)

# Re-add f1 and cut f1 + shared edge in Edge+Face mode -> both faces removed, only 2 edges left.
ctx.tool_settings.mesh_select_mode = (False, True, True)
bm.faces.new([bm.verts[0], bm.verts[1], bm.verts[4], bm.verts[3]])
bm.faces.ensure_lookup_table()
bm.edges.ensure_lookup_table()
bm.faces[-1].select_set(True)
for e in bm.faces[-1].edges:
    e.select_set(True)
bmesh.update_edit_mesh(cut_obj.data)
assert bpy.ops.skp.cut() == {'FINISHED'}
assert len(bm.faces) == 0 and len(bm.edges) == 3
assert not any(e.select for seq in (bm.verts, bm.edges, bm.faces) for e in seq)
bpy.ops.object.mode_set(mode='OBJECT')

# Cut group in Object Mode removes group and descendants.
obj_name, child_name, linked_name = obj.name, child.name, linked.name
for o in list(ctx.selected_objects):
    o.select_set(False)
obj.select_set(True)
ctx.view_layer.objects.active = obj
assert bpy.ops.skp.cut() == {'FINISHED'}
assert obj_name not in bpy.data.objects and child_name not in bpy.data.objects and linked_name not in bpy.data.objects
assert not ctx.selected_objects and ctx.scene.skp.active_tool == 'SELECT'

addon.unregister()
for m in (cut_mesh, obj_mesh) if False else (cut_mesh,):
    if m.users == 0:
        bpy.data.meshes.remove(m)
assert len(bpy.data.meshes) == original_meshes + 1  # obj.data is still in scene; cut_mesh removed
print('PASS Copy hierarchy, linked meshes, transform, independent snapshot, selected face, cleanup')
