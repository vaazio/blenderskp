"""Run in background Blender with --factory-startup --python-exit-code 1."""
import sys
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from blenderskp import mode_manager, properties, keymap_manager
from blenderskp.tools import cad_geometry

properties.register()
keymap_manager.register()
ctx = bpy.context
view = next(a.spaces.active for a in ctx.screen.areas if a.type == 'VIEW_3D')
view.overlay.show_axis_z = True
view.overlay.show_floor = False
view.shading.type = 'WIREFRAME'
bpy.ops.object.light_add(type='SUN', rotation=(0.1, 0.2, 0.3))
sun = ctx.object
theme = ctx.preferences.themes[0].user_interface
errors = []


def state():
    return dict(sun=tuple(sun.rotation_euler), axis_z=view.overlay.show_axis_z,
                floor=view.overlay.show_floor, shading=view.shading.type,
                theme=tuple(theme.axis_x), light=tuple(ctx.scene.display.light_direction))


for cycle in (1, 2):
    if cycle == 2:
        theme.axis_x = (0.2, 0.3, 0.4)
    before = state()
    mode_manager.activate_sketchup_mode(ctx)
    mode_manager.deactivate_sketchup_mode(ctx)
    for key, value in state().items():
        if value != before[key]:
            errors.append((cycle, key, before[key], value))

# A 1 m extrusion must move perpendicular to the face even with unapplied scale.
bpy.ops.mesh.primitive_plane_add()
obj = ctx.object
for vertex in obj.data.vertices:
    vertex.co.z = vertex.co.x
obj.data.update()
obj.scale.x = 2
ctx.view_layer.update()
matrix = obj.matrix_world.copy()
normal = (matrix.to_3x3().inverted().transposed() @ obj.data.polygons[0].normal).normalized()
origin = matrix @ obj.data.vertices[0].co
cad_geometry.pushpull_face(obj, 0, 1.0)
height = max(normal.dot(matrix @ v.co - origin) for v in obj.data.vertices)
if abs(height - 1.0) > 1e-5:
    errors.append(('pushpull', 1.0, height))

# Two disconnected triangles share a position, but must retain separate vertices.
mesh = bpy.data.meshes.new('Disconnected')
mesh.from_pydata([(0,0,0), (1,0,0), (0,1,0),
                  (5,0,0), (6,0,0), (5,1,0),
                  (5,0,0), (4,0,0), (5,-1,0)], [], [(0,1,2), (3,4,5), (6,7,8)])
mesh.update()
obj = bpy.data.objects.new('Disconnected', mesh)
ctx.collection.objects.link(obj)
cad_geometry.pushpull_face(obj, 0, 1.0)
remote = sum(v.co.x > 3 for v in mesh.vertices)
if remote != 6:
    errors.append(('unrelated vertices', 6, remote))
keymap_manager.unregister()
properties.unregister()
for error in errors:
    print('FAIL', error)
if errors:
    raise AssertionError(f'{len(errors)} differences')
print('PASS')
