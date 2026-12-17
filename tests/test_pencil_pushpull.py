"""Run with Blender --factory-startup --python-exit-code 1 [--enable-event-simulate] --python ..."""
import sys
import traceback
from pathlib import Path

import bmesh
import bpy
from bpy_extras.view3d_utils import location_3d_to_region_2d
from mathutils import Quaternion, Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import blenderskp as addon
from blenderskp.tools import cad_geometry as cad, inference

ctx = bpy.context


def plane():
    bpy.ops.mesh.primitive_plane_add(size=4)
    return ctx.object


def point(xy):
    return Vector((*xy, 0))


def line(obj, a, b):
    return cad.add_line_segment(ctx, point(a), point(b), obj)


def check_partition(obj, count):
    obj.data.update()
    faces = obj.data.polygons
    assert len(faces) == count, (count, len(faces))
    assert abs(sum(f.area for f in faces) - 16) < 1e-4, [f.area for f in faces]
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    try:
        assert all(len(e.link_faces) in (1, 2) for e in bm.edges)
        assert all(v.link_edges for v in bm.verts)
        assert all(f.normal.z > 0.99 for f in bm.faces)
    finally:
        bm.free()


def check_step(obj):
    obj.data.update()
    flat = [f for f in obj.data.polygons if abs(f.normal.z) > 0.99]
    assert any(abs(f.center.z) < 1e-4 and f.center.x < 0 and abs(f.area-8) < 1e-4 for f in flat)
    assert any(abs(f.center.z-2.5) < 1e-4 and f.center.x > 0 and abs(f.area-8) < 1e-4 for f in flat)
    assert len([f for f in obj.data.polygons if abs(f.normal.z) < 1e-4]) == 4


def geometry():
    for path in [
        [(-2,-2), (2,2)],
        [(-2,-2), (2,0)],
        [(-2,0), (0,0), (0,2)],
        [(0,-2), (0,2)],
    ]:
        obj = plane()
        for a, b in zip(path, path[1:]):
            line(obj, a, b)
        check_partition(obj, 2)
        print('PASS cut', path)
    right = next(f for f in obj.data.polygons if f.center.x > 0)
    assert cad.pushpull_face(obj, right.index, 2.5)
    check_step(obj)
    obj = plane()
    line(obj, (-2,-2), (2,2))
    line(obj, (-2,2), (2,-2))
    check_partition(obj, 4)
    assert len(obj.data.vertices) == 5
    obj = plane()
    ring = [(-1,-1), (1,-1), (1,1), (-1,1), (-1,-1)]
    for a, b in zip(ring, ring[1:]):
        line(obj, a, b)
    check_partition(obj, len(obj.data.polygons))
    assert any(abs(f.area - 4) < 1e-4 and f.center.length < 1e-4 for f in obj.data.polygons)
    print('PASS Push/Pull, X and inner loop')

    # A cut through a solid must leave an open passage with a continuous rim.
    bpy.ops.mesh.primitive_cube_add(size=4)
    obj = ctx.object
    for a, b in zip(ring, ring[1:]):
        cad.add_line_segment(ctx, Vector((*a, 2)), Vector((*b, 2)), obj)
    obj.data.update()
    cap = next(f for f in obj.data.polygons if abs(f.area - 4) < 1e-4 and (f.center - Vector((0,0,2))).length < 1e-5)
    assert cad.pushpull_face(obj, cap.index, -4)
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    try:
        assert all(e.is_manifold for e in bm.edges), 'Open rim'
        assert all(e.is_contiguous for e in bm.edges), 'Inconsistent normals'
        assert abs(bm.calc_volume() - 48) < 1e-4, bm.calc_volume()
    finally:
        bm.free()
    print('PASS through cut')

    obj = plane()
    line(obj, (0,-2), (0,2))
    obj.data.update()
    right = next(f for f in obj.data.polygons if f.center.x > 0)
    assert cad.pushpull_face(obj, right.index, 2.5, create_new_face=True)
    check_step(obj)
    assert any(f.center.x > 0 and abs(f.center.z) < 1e-5 for f in obj.data.polygons), 'Missing Ctrl base'
    print('PASS Ctrl base')


def gui():
    ctx.preferences.use_preferences_save = False
    window = ctx.window
    window.workspace.name = 'SketchUp'
    addon.register()
    # Fullscreen activation swaps the area and region on the next timer tick.
    yield
    yield
    area = next(a for a in window.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')

    def viewport():
        return ctx.temp_override(window=window, area=area, region=region)

    with viewport():
        bpy.ops.object.select_all(action='SELECT')
        bpy.ops.object.delete()
        obj = plane()
        view = ctx.region_data
        view.view_rotation = Quaternion()
        view.view_distance = 8
        view.view_location = Vector()
        view.view_perspective = 'ORTHO'
        view.update()
    yield

    def xy(coords):
        return location_3d_to_region_2d(region, view, point(coords))

    def send(key, coords, value='PRESS', text=''):
        cursor = xy(coords)
        window.event_simulate(type=key, value=value, x=region.x+round(cursor.x),
                              y=region.y+round(cursor.y), **({"unicode": text} if text else {}))

    def click(coords):
        send('MOUSEMOVE', coords, 'NOTHING')
        send('LEFTMOUSE', coords)
        send('LEFTMOUSE', coords, 'RELEASE')

    a, b, right = (0,-2), (0,2), (1,0)
    with viewport():
        for mode in ('OBJECT', 'EDIT'):
            bpy.ops.object.mode_set(mode=mode)
            for coords, kind in [(a, 'MIDPOINT'), ((-2, -2), 'ENDPOINT'), ((0.8, 2), 'EDGE')]:
                hit = inference.infer_point(ctx, xy(coords))
                assert hit.kind == kind, (mode, hit)
                if kind == 'ENDPOINT':
                    assert hit.vert_index >= 0
                else:
                    assert hit.edge_index >= 0 and 0 < hit.edge_t < 1
            locked = inference.infer_point(ctx, xy((1,1)), point(a), locked_direction=Vector((0,1,0)))
            assert abs(locked.point.x) < 1e-5
        bpy.ops.object.mode_set(mode='OBJECT')
    print('PASS orthographic snaps and Shift direction', flush=True)
    send('ESC',a)
    yield
    send('MOUSEMOVE', a, 'NOTHING')
    yield
    with viewport():
        assert bpy.ops.skp.tool_line.poll()
        assert bpy.ops.skp.tool_select.poll()
        bpy.ops.object.mode_set(mode='EDIT')
    empty = (-2.5, -2.5)
    click(empty)
    yield
    click(empty)
    yield
    assert obj.mode == 'OBJECT', 'Double click outside must exit Edit Mode'
    send('MOUSEMOVE', a, 'NOTHING')
    yield
    send('L', a)
    yield
    assert ctx.scene.skp.active_tool == 'LINE', ctx.scene.skp.active_tool
    click(a)
    yield
    send('MOUSEMOVE', (0,1), 'NOTHING')
    yield
    send('LEFT_SHIFT', (0,1))
    yield
    send('MOUSEMOVE', (1,1), 'NOTHING')
    yield
    assert abs(addon.vcb.OVERLAY_STATE.lines[-1][1].x) < 1e-4
    send('LEFT_SHIFT', (1,1), 'RELEASE')
    yield
    click(b)
    yield
    check_partition(obj, 2)
    send('P', right)
    yield
    assert ctx.scene.skp.active_tool == 'PUSHPULL', ctx.scene.skp.active_tool
    click(right)
    yield
    for key, char in [('TWO','2'), ('COMMA',','), ('FIVE','5')]:
        send(key, right, text=char)
    send('RET', right)
    yield
    check_step(obj)
    send('ESC', right)
    yield
    addon.unregister()
    print('PASS GUI L → P 2,5 m', flush=True)


def tick():
    try:
        next(steps)
        return 0.35
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        traceback.print_exc()
        sys.exit(1)


if bpy.app.background:
    geometry()
else:
    steps = gui()
    bpy.app.timers.register(tick, first_interval=1)
