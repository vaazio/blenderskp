"""Run with Blender --factory-startup -b --python-exit-code 1 --python ..."""
import sys
from pathlib import Path

import bpy
import bmesh
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from blenderskp.tools import cad_geometry as cad, tool_select

ctx = bpy.context


def mesh(points=(), faces=()):
    data = bpy.data.meshes.new("Test")
    data.from_pydata(points, [], faces)
    data.update()
    obj = bpy.data.objects.new("Test", data)
    ctx.collection.objects.link(obj)
    return obj


def cycle(z):
    obj = mesh()
    points = [Vector(p) for p in [(0,0,0), (1,0,0), (1,1,z), (0,1,0)]]
    for a, b in zip(points, points[1:] + points[:1]):
        cad.add_line_segment(ctx, a, b, obj)
    assert len(obj.data.polygons) == int(z == 0), z


cycle(0)
cycle(0.5)
obj = mesh([(0,0,0), (1,0,0), (0,1,0), (1,1,0), (2,0,0), (3,0,0), (2,1,0)],
           [(0,1,2), (1,3,2), (4,5,6)])
bpy.ops.object.select_all(action='DESELECT')
ctx.view_layer.objects.active = obj
obj.select_set(True)
bpy.ops.object.mode_set(mode='EDIT')
for linked, expected in [(False, (1,3)), (True, (2,5))]:
    assert tool_select._select_face(obj, 0, linked)
    bm = bmesh.from_edit_mesh(obj.data)
    assert (sum(f.select for f in bm.faces), sum(e.select for e in bm.edges)) == expected
bpy.ops.object.mode_set(mode='OBJECT')

for distance in (0.25, -0.25):
    bpy.ops.mesh.primitive_plane_add()
    obj = ctx.object
    obj.scale = (2, 3, 1)
    obj.rotation_euler = (0.3, 0.7, 1)
    ctx.view_layer.update()
    assert cad.offset_face(obj, 0, distance)
    assert len(obj.data.polygons) == 5
    for i, extent in enumerate((2, 3)):
        actual = {round(abs(v.co[i]) * extent, 4) for v in obj.data.vertices}
        assert actual == {extent, extent-distance}, (distance, i, actual)

bpy.ops.mesh.primitive_plane_add()
obj = ctx.object
for v in obj.data.vertices:
    v.co.z = v.co.x
obj.data.update()
obj.rotation_euler = (0.4, 0.5, 0.6)
obj.scale = (3, 2, 1)
ctx.view_layer.update()
world = obj.matrix_world.copy()
normal = (world.to_3x3().inverted().transposed() @ obj.data.polygons[0].normal).normalized()
start = world @ obj.data.vertices[0].co
assert cad.pushpull_face(obj, 0, 2)
assert abs(max(normal.dot(world @ v.co - start) for v in obj.data.vertices) - 2) < 1e-5
print('PASS CAD')
