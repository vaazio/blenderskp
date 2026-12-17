"""CTX-03/04. Exercise the actual drawing engine in a disposable factory scene."""
import math
from pathlib import Path
import sys
import bpy
import bmesh
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from blenderskp.tools import cad_geometry as cad
from blenderskp.tools.tool_pushpull import _is_closed_group_or_component

ctx = bpy.context
ctx.preferences.use_preferences_save = False
ctx.view_layer.objects.active = None
bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.delete()


def quad(name, tag=None, parent=None):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([(0,0,0),(2,0,0),(2,2,0),(0,2,0)], [], [(0,1,2,3)])
    obj = bpy.data.objects.new(name, mesh)
    ctx.collection.objects.link(obj)
    obj.parent = parent
    if tag:
        obj[tag] = True
    return obj


def segment(obj):
    ctx.view_layer.update()
    return [obj.matrix_world @ Vector((x,1,0)) for x in (0,2)]


def draw_outside(obj):
    points = segment(obj)
    line, _ = cad.add_line_segment(ctx,*points,preferred_obj=obj)
    ctx.view_layer.update()
    assert line != obj and cad.is_loose_mesh(line), obj.name
    assert len(line.data.edges)==1 and len(line.data.polygons)==0
    assert len(obj.data.polygons)==1 and len(obj.data.edges)==4
    assert _is_closed_group_or_component(obj)
    print('PASS closed',obj.name,'1F/4E, outside 0F/1E')


group = quad('Parent','skp_is_group')
group.location = (10,20,3)
group.rotation_euler.z = math.pi/2
group.scale = (2,3,1)
component = quad('Nested','skp_is_component',group)
component.location = (4,1,2)
component.rotation_euler.z = -math.pi/2
component.scale = (0.5,2,1)
assert cad.container_path(component) == (group,component)
points = segment(component)
for got,want in zip(points,((7,32,5),(10,32,5))):
    assert (got-Vector(want)).length < 1e-5,got
print('PASS nested endpoints', [tuple(p) for p in points])
draw_outside(group)
draw_outside(component)
bpy.ops.object.select_all(action='DESELECT')
component.select_set(True)
ctx.view_layer.objects.active = component
bpy.ops.object.mode_set(mode='EDIT')
target,_ = cad.add_line_segment(ctx,*points,preferred_obj=group)
assert target == component
bm = bmesh.from_edit_mesh(component.data)
assert (len(bm.faces),len(bm.edges)) == (2,7)
assert len(group.data.polygons)==1
for p in points:
    assert any((component.matrix_world@v.co-p).length<1e-5 for v in bm.verts)
bpy.ops.object.mode_set(mode='OBJECT')
print('PASS nested edit 2F/7E and parent intact')
# The owner, not just a mesh flag, establishes a closed boundary.
inner = quad('ChildMesh',parent=group)
inner.location = (10,10,0)
draw_outside(inner)
ordinary = quad('UnmarkedParent')
assert cad.is_loose_mesh(quad('UnmarkedChild',parent=ordinary))
print('PASS unmarked hierarchy stays editable')
