"""Verify Paste materialization and rollback in a factory Blender scene."""
import sys
from dataclasses import replace
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import blenderskp as addon
from blenderskp.ui import geometry_clipboard as clip, geometry_paste as paste

addon.register()
ctx = bpy.context
ctx.workspace.name = 'SketchUp'
ctx.window_manager.skp.sketchup_mode = True
root = ctx.object
root['skp_is_group'] = True
root.location = (5, 2, 1)
root.rotation_euler = (0.2, -0.4, 0.3)
root.scale = (3, 1, 0.5)
child = bpy.data.objects.new('Nested', root.data.copy())
ctx.collection.objects.link(child)
child.parent = root
child['skp_is_component'] = True
child.location = (4, 0, 0)
child.rotation_euler = (0.1, 0.4, -0.5)
linked = bpy.data.objects.new('Linked', child.data)
ctx.collection.objects.link(linked)
linked.parent = child
linked['skp_is_component'] = True
linked.matrix_parent_inverse = Matrix.Translation((1, 2, 3))
linked.scale = (-2, 1, 0.5)
ctx.view_layer.update()

assert bpy.ops.skp.copy() == {'FINISHED'}
items = clip.entries()
assert len(items) == 3
anchor, lines, points = paste.preview_geometry(items)
world = [e.matrix @ v.co for e in items for v in e.mesh.vertices]
assert abs(anchor.z - min(v.z for v in world)) < 1e-6
assert lines and not points
component = replace(items[1], parent=-1)
assert paste.preview_geometry((component,))[0] == component.matrix.translation

delta = Vector((2, -3, 4))
first = paste.place(ctx, items, delta)
assert first[0].get('skp_is_group') and first[1].get('skp_is_component')
assert first[1].parent == first[0] and first[2].parent == first[1]
assert first[1].data == first[2].data and first[1].data != child.data
assert all(obj.data != e.mesh for obj, e in zip(first, items))
for obj, item in zip(first, items):
    assert paste.matches_transform(obj.matrix_world, Matrix.Translation(delta) @ item.matrix)
assert tuple(ctx.selected_objects) == (first[0],)
assert ctx.view_layer.objects.active == first[0]
second = paste.place(ctx, items, -delta)
assert second[1].data != first[1].data and second[1].data == second[2].data
assert tuple(ctx.selected_objects) == (second[0],)
assert clip.entries() == items
before = set(ctx.scene.objects), set(bpy.data.meshes), tuple(ctx.selected_objects)
shear = items[0].matrix.copy()
shear[0][1] += 5
try:
    paste.place(ctx, (replace(items[0], matrix=shear), *items[1:]), delta)
except ValueError:
    pass
else:
    raise AssertionError('Unsupported root transform was not rejected')
assert before == (set(ctx.scene.objects), set(bpy.data.meshes), tuple(ctx.selected_objects))
assert ctx.view_layer.objects.active == second[0]

# Capture one vertex in Edit Mode and later place it at the root.
bpy.ops.object.mode_set(mode='EDIT')
bpy.ops.mesh.select_all(action='DESELECT')
import bmesh
bm = bmesh.from_edit_mesh(second[0].data)
bm.verts.ensure_lookup_table()
bm.verts[0].select_set(True)
bmesh.update_edit_mesh(second[0].data)
assert bpy.ops.skp.copy() == {'FINISHED'}
assert not paste.destination_supported(ctx)
bpy.ops.object.mode_set(mode='OBJECT')
part = clip.entries()
assert len(part[0].mesh.vertices) == 1 and not part[0].group
anchor, lines, points = paste.preview_geometry(part)
assert not lines and points == [anchor]
point = paste.place(ctx, part, Vector((0, 0, 1)))[0]
assert len(point.data.vertices) == 1 and not point.parent
addon.unregister()
print('PASS Paste materialization, transforms, shared instances, repetition, rollback and isolated vertex')
