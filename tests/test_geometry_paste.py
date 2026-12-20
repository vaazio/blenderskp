"""Verify Paste 3D anchor, materialization, edit-mode insertion and rollback."""
import sys
from dataclasses import replace
from pathlib import Path

import bmesh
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
world = [e.matrix @ Vector(v) for e in items for v in e.mesh.vertices]
expected_min = Vector((min(p.x for p in world), min(p.y for p in world), min(p.z for p in world)))
assert (anchor - expected_min).length < 1e-6
assert lines and not points

# Single component with offset origin still uses combined 3D min corner, not origin.
component = replace(items[1], parent=-1)
comp_world = [component.matrix @ Vector(v) for v in component.mesh.vertices]
comp_min = Vector((min(p.x for p in comp_world), min(p.y for p in comp_world), min(p.z for p in comp_world)))
comp_anchor = paste.preview_geometry((component,))[0]
assert (comp_anchor - comp_min).length < 1e-6
assert (comp_anchor - component.matrix.translation).length > 0.1

delta = Vector((2, -3, 4))
first = paste.place(ctx, items, delta)
assert first[0].get('skp_is_group') and first[1].get('skp_is_component')
assert first[1].parent == first[0] and first[2].parent == first[1]
assert first[1].data == first[2].data and first[1].data != child.data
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

# Distinct heights & Z>0 anchor test: min_z of combined set aligns to target Z.
g1_mesh = bpy.data.meshes.new('G1Z0')
bm1 = bmesh.new()
bmesh.ops.create_cube(bm1, size=2.0)
for v in bm1.verts:
    v.co += Vector((1.0, 1.0, 1.0))  # 0..2 in Z
bm1.to_mesh(g1_mesh)
bm1.free()
g1 = bpy.data.objects.new('G1_Z0', g1_mesh)
g1['skp_is_group'] = True
ctx.collection.objects.link(g1)

g2_mesh = g1_mesh.copy()
g2 = bpy.data.objects.new('G2_Z10', g2_mesh)
g2['skp_is_group'] = True
g2.location = (5.0, 0.0, 10.0)  # 10..12 in Z
ctx.collection.objects.link(g2)
ctx.view_layer.update()

for o in list(ctx.selected_objects):
    o.select_set(False)
g1.select_set(True)
g2.select_set(True)
ctx.view_layer.objects.active = g1
assert bpy.ops.skp.copy() == {'FINISHED'}
z_items = clip.entries()
z_anchor = paste.preview_geometry(z_items)[0]
assert (z_anchor - Vector((0.0, 0.0, 0.0))).length < 1e-6
placed_z = paste.place(ctx, z_items, Vector((10.0, 0.0, 50.0)) - z_anchor)
p1_zs = [placed_z[0].matrix_world @ v.co for v in placed_z[0].data.vertices]
p2_zs = [placed_z[1].matrix_world @ v.co for v in placed_z[1].data.vertices]
assert abs(min(p.z for p in p1_zs) - 50.0) < 1e-5
assert abs(min(p.z for p in p2_zs) - 60.0) < 1e-5

# Capture one face in Edit Mode, verify group paste is refused in Edit Mode,
# and loose geometry paste inside open Component preserves shared instances.
bpy.ops.object.mode_set(mode='OBJECT')
for o in list(ctx.selected_objects):
    o.select_set(False)
second[0].select_set(True)
ctx.view_layer.objects.active = second[0]
bpy.ops.object.mode_set(mode='EDIT')
assert not paste.destination_supported(ctx, items)  # group/component clipboard refused in Edit Mode
bpy.ops.mesh.select_all(action='DESELECT')
bm = bmesh.from_edit_mesh(second[0].data)
bm.faces.ensure_lookup_table()
bm.faces[0].select_set(True)
bmesh.update_edit_mesh(second[0].data)
assert bpy.ops.skp.copy() == {'FINISHED'}
part = clip.entries()
assert len(part[0].mesh.vertices) == 4 and not part[0].group
bpy.ops.object.mode_set(mode='OBJECT')

# Open one of the linked component instances (second[1]) and paste loose face inside it.
for o in list(ctx.selected_objects):
    o.select_set(False)
second[1].select_set(True)
ctx.view_layer.objects.active = second[1]
bpy.ops.object.mode_set(mode='EDIT')
assert paste.destination_supported(ctx, part)
bm_comp = bmesh.from_edit_mesh(second[1].data)
before_faces = len(bm_comp.faces)
paste.place(ctx, part, Vector((0, 0, 1)))
assert ctx.mode == 'EDIT_MESH' and ctx.edit_object == second[1]
assert len(bm_comp.faces) == before_faces + 1
sel_faces = [f for f in bm_comp.faces if f.select]
assert len(sel_faces) == 1
# Shared instance second[2] shares the same mesh datablock!
assert second[1].data == second[2].data

# Isolated vertex capture and root placement (from un-sheared root second[0]).
bpy.ops.object.mode_set(mode='OBJECT')
for o in list(ctx.selected_objects):
    o.select_set(False)
second[0].select_set(True)
ctx.view_layer.objects.active = second[0]
bpy.ops.object.mode_set(mode='EDIT')
bpy.ops.mesh.select_all(action='DESELECT')
bm_root = bmesh.from_edit_mesh(second[0].data)
bm_root.verts.ensure_lookup_table()
bm_root.verts[0].select_set(True)
bmesh.update_edit_mesh(second[0].data)
assert bpy.ops.skp.copy() == {'FINISHED'}
bpy.ops.object.mode_set(mode='OBJECT')
v_part = clip.entries()
assert len(v_part[0].mesh.vertices) == 1
v_anchor, v_lines, v_points = paste.preview_geometry(v_part)
assert not v_lines and v_points == [v_anchor]
point = paste.place(ctx, v_part, Vector((0, 0, 1)))[0]
assert len(point.data.vertices) == 1 and not point.parent

addon.unregister()
print('PASS Paste materialization, transforms, shared instances, repetition, rollback and isolated vertex')
