"""CTX-06. Replay the SketchUp CTX01 fixture. One Blender unit per Ruby inch."""
import math
import sys
from pathlib import Path

import bpy
import bmesh
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from blenderskp.tools import cad_geometry as cad

ctx = bpy.context
ctx.preferences.use_preferences_save = False
bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.delete()


def attach(name, mesh, tag, parent=None):
    obj = bpy.data.objects.new(name, mesh)
    ctx.collection.objects.link(obj)
    obj[tag] = True
    obj.parent = parent
    return obj


parent = attach('CTX01_outer', bpy.data.meshes.new('container'), 'skp_is_group')
parent.location.x = 100
mesh = bpy.data.meshes.new('CTX01_component')
mesh.from_pydata([(0, 0, 0), (10, 0, 0), (10, 10, 0), (0, 10, 0)], [], [(0, 1, 2, 3)])
child = attach('CTX01_nested', mesh, 'skp_is_component', parent)
child.location = (20, 30, 0)
child.rotation_euler.z = math.radians(30)
child.scale = (2, 1.5, 1)
other = attach('CTX01_similar', mesh, 'skp_is_component', parent)
other.location = (65, 30, 0)
ctx.view_layer.update()
assert cad.container_path(child) == (parent, child)
points = [child.matrix_world @ Vector((x, 5, 0)) for x in (0, 10)]
for p, expected in zip(points, [(116.25, 36.49519053, 0), (133.57050808, 46.49519053, 0)]):
    assert (p - Vector(expected)).length < 2e-5, p
print('WORLD', [tuple(p) for p in points])
outside, _ = cad.add_line_segment(ctx, *points, preferred_obj=child)
assert outside.parent is None and outside.data != mesh and len(outside.data.edges) == 1
assert (len(mesh.polygons), len(mesh.edges)) == (1, 4)
print('PASS closed 1F/4E + outside 1E')
bpy.ops.object.select_all(action='DESELECT')
child.select_set(True)
ctx.view_layer.objects.active = child
bpy.ops.object.mode_set(mode='EDIT')
target, _ = cad.add_line_segment(ctx, *points, preferred_obj=outside)
assert target == child
bm = bmesh.from_edit_mesh(mesh)
assert (len(bm.faces), len(bm.edges)) == (2, 7)
assert all(abs(f.calc_area() - 50) < 1e-4 for f in bm.faces)
bpy.ops.object.mode_set(mode='OBJECT')
assert other.data == child.data
assert (len(other.data.polygons), len(other.data.edges)) == (2, 7)
assert len(parent.data.edges) == 0 and len(outside.data.edges) == 1
print('PASS edit 2F/7E + linked 2F/7E + parent intact')
