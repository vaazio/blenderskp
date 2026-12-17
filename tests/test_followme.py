"""Run with Blender --factory-startup --python-exit-code 1 and -b or --enable-event-simulate."""
import math
import sys
import traceback
from pathlib import Path

import bpy
import bmesh
from mathutils import Vector, Quaternion

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import blenderskp
from blenderskp.tools import tool_followme as fm

ctx = bpy.context
ctx.preferences.use_preferences_save = False
L = [(0,0,0), (2,0,0), (2,2,0)]
RECT = L + [(0,2,0)]
PROFILE = [(0,-.1,0), (0,.1,0), (0,.1,.1), (0,-.1,.1)]
RING = [(math.cos(i*math.tau/24), math.sin(i*math.tau/24), 0) for i in range(24)]


def make(profile, rail=(), closed=False, selected_face=False):
    mesh = bpy.data.meshes.new('Sweep')
    n = len(profile)
    edges = [(i, i+1) for i in range(n,n+len(rail)-1)]
    if closed:
        edges.append((n+len(rail)-1,n))
    faces = [list(range(n))]
    if selected_face:
        faces.append(list(range(n,n+len(rail))))
    mesh.from_pydata(list(profile)+list(rail), edges, faces)
    mesh.update()
    obj = bpy.data.objects.new('Sweep',mesh)
    ctx.collection.objects.link(obj)
    for p in mesh.polygons:
        p.select = p.index != 0
    for e in mesh.edges:
        e.select = min(e.vertices) >= n
    ctx.view_layer.update()
    return obj


def check(obj, expected=None, wires=0):
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    try:
        assert sum(e.is_wire for e in bm.edges) == wires
        assert all(e.is_wire or (e.is_manifold and e.is_contiguous) for e in bm.edges)
        assert all(v.is_manifold for v in bm.verts if v.link_faces)
        assert all(f.calc_area() > 1e-10 for f in bm.faces)
        assert bm.calc_volume(signed=True) > 0
        points = [obj.matrix_world @ v.co for v in bm.verts if v.link_faces]
        size = Vector(max(v[i] for v in points)-min(v[i] for v in points) for i in range(3))
        if expected:
            assert (size-Vector(expected)).length < 1e-4, size
        counts = len(bm.faces),len(bm.edges),len(bm.verts)
        smooth = sum(e.smooth for e in bm.edges if not e.is_wire)
        print(obj.name, counts, 'smooth', smooth, 'size', tuple(round(x,5) for x in size))
        return counts, smooth
    finally:
        bm.free()


def run():
    obj = make(PROFILE,L)
    path, closed = fm.extract_path_from_selection(obj,0)
    assert len(path) == 3 and not closed
    assert fm.follow_me_face(obj,0,path,closed), 'FM1'
    counts, smooth = check(obj,(2.1,2.1,.1))
    assert counts == (9,22,15) and smooth == 0
    for a,b in zip(L,L[1:]):
        assert any({tuple(obj.data.vertices[i].co) for i in e.vertices} == {a,b} for e in obj.data.edges)

    obj = make(PROFILE,RECT,True,True)
    path, closed = fm.extract_path_from_selection(obj,0)
    assert len(path) == 4 and closed
    assert fm.follow_me_face(obj,0,path,closed)
    assert len(obj.data.polygons) == 21
    obj = make(PROFILE)
    assert fm.follow_me_face(obj,0,path,closed), 'FM2'
    check(obj,(2.2,2.2,.1))

    obj = make([(1.5,0,0),(1.8,0,0),(1.8,0,.2),(1.5,0,.2)], RING, True)
    assert fm.follow_me_face(obj,0,RING,True), 'FM3'
    _, smooth = check(obj,(3.6,3.6,.2),24)
    assert smooth == 48, smooth

    arc = [(math.sin(i*math.pi/12),0,math.cos(i*math.pi/12)) for i in range(13)]
    obj = make(arc)
    assert fm.follow_me_face(obj,0,RING,True), 'FM3b'
    counts, smooth = check(obj,(2,2,2))
    assert counts == (288,552,266) and smooth == 552, (counts,smooth)

    width = math.cos(math.pi/6)
    obj = make([(0,0,0),(.5,width,0),(.5,width,.1),(0,0,.1)])
    assert fm.follow_me_face(obj,0,L[:2]), 'FM4'
    check(obj,(2,width,.1))

    obj = make([(0,-.5,0),(0,.5,0),(0,.5,.1),(0,-.5,.1)])
    assert not fm.follow_me_face(obj,0,[(0,0,0),(.3,0,0),(.3,.3,0)]), 'FM6'
    assert len(obj.data.polygons) == 1 and len(obj.data.vertices) == 4
    assert not fm.follow_me_face(obj,0,L[:2]+[L[0]])

    ramp = [(0,0,0),(2,0,0),(4,0,1),(4,2,2),(4,4,2)]
    tops = []
    for upright in (False,True):
        obj = make(PROFILE)
        assert fm.follow_me_face(obj,0,ramp,keep_upright=upright), 'FM7'
        check(obj)
        tops.append(max(v.co.z for v in obj.data.vertices if v.co.y > 3.99))
    assert abs(tops[1]-2.1) < 1e-5 and abs(tops[0]-tops[1]) > .001, tops

    obj = make(PROFILE)
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    untouched = [(8,1,0),(9,1,0),(8,2,0)]
    bm.faces.new([bm.verts.new(p) for p in untouched])
    bm.to_mesh(obj.data)
    bm.free()
    assert fm.follow_me_face(obj,0,L)
    assert any({tuple(obj.data.vertices[i].co) for i in f.vertices} == set(untouched)
               for f in obj.data.polygons)

    # Using a face of a solid as a template must not open the original solid.
    obj = make(PROFILE)
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.faces.ensure_lookup_table()
    original = bm.faces[0]
    cap = bmesh.ops.extrude_discrete_faces(bm,faces=[original])['faces'][0]
    bmesh.ops.translate(bm,verts=list(cap.verts),vec=Vector((-.2,0,0)))
    bm.faces.new([v for v in bm.verts if abs(v.co.x) < 1e-6])
    bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces))
    bm.to_mesh(obj.data)
    bm.free()
    face = next(f for f in obj.data.polygons if abs(f.center.x) < 1e-6)
    assert fm.follow_me_face(obj,face.index,L)
    assert check(obj)[0][0] == 15
    print('PASS Follow Me')


def gui():
    from bpy_extras.view3d_utils import location_3d_to_region_2d
    window = ctx.window
    window.workspace.name = 'SketchUp'
    blenderskp.register()
    separate = fm not in blenderskp.tools._MODULES
    if separate:
        fm.register()
    # Fullscreen activation swaps the area and region on the next timer tick.
    yield
    yield
    area = next(a for a in window.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')

    def viewport():
        return ctx.temp_override(window=window, area=area, region=region)

    def send(key, point, value='PRESS', alt=False):
        p = location_3d_to_region_2d(region, view, Vector(point))
        window.event_simulate(type=key, value=value, x=region.x+round(p.x),
                              y=region.y+round(p.y), alt=alt)

    def click(point, alt=False):
        send('MOUSEMOVE', point, 'NOTHING', alt)
        send('LEFTMOUSE', point, 'PRESS', alt)
        send('LEFTMOUSE', point, 'RELEASE', alt)

    profile_center = (0,0,.05)
    with viewport():
        view = ctx.region_data
        view.view_rotation = Vector((-1,1,-1)).to_track_quat('-Z','Y')
        view.view_distance = 4
        view.view_location = Vector((1,1,0))
        view.view_perspective = 'ORTHO'
        view.update()
    yield
    send('ESC',profile_center)
    yield
    for mode in ('selected','manual','perimeter','face_click'):
        with viewport():
            bpy.ops.object.select_all(action='SELECT')
            bpy.ops.object.delete()
            perimeter = mode in {'perimeter', 'face_click'}
            obj = make(PROFILE,RECT if perimeter else L,perimeter,perimeter)
            obj.select_set(True)
            ctx.view_layer.objects.active = obj
            if mode == 'selected':
                bpy.ops.object.mode_set(mode='EDIT')
                bpy.ops.mesh.select_all(action='DESELECT')
                bm = bmesh.from_edit_mesh(obj.data)
                for e in bm.edges:
                    if e.is_wire:
                        e.select_set(True)
                bmesh.update_edit_mesh(obj.data)
        yield
        with viewport():
            if mode == 'perimeter':
                bpy.ops.ed.undo_push(message="Before Follow Me")
                header = next((r for r in area.regions if r.type == 'TOOL_HEADER'), region)
                with ctx.temp_override(window=window, area=area, region=header):
                    assert bpy.ops.skp.tool_followme('INVOKE_DEFAULT') == {'RUNNING_MODAL'}
            else:
                assert bpy.ops.skp.tool_followme('INVOKE_REGION_WIN') == {'RUNNING_MODAL'}
        yield
        send('U',profile_center)
        yield
        assert ctx.scene.skp.vcb_value == 'Z-Up', ctx.scene.skp.vcb_value
        if mode == 'manual':
            send('MOUSEMOVE',profile_center,'NOTHING')
            send('LEFTMOUSE',profile_center)
        else:
            click(profile_center)
        yield
        if mode == 'face_click':
            # Right-click must only clear the picked profile and stay in FOLLOWME (never drop to SELECT / Edit Mode)
            send('RIGHTMOUSE', profile_center, 'PRESS')
            send('RIGHTMOUSE', profile_center, 'RELEASE')
            yield
            assert ctx.scene.skp.active_tool == 'FOLLOWME', ctx.scene.skp.active_tool
            assert ctx.mode == 'OBJECT', ctx.mode
            # Re-pick profile face -> still in OBJECT mode!
            click(profile_center)
            yield
            assert ctx.mode == 'OBJECT', ctx.mode
            assert ctx.scene.skp.active_tool == 'FOLLOWME', ctx.scene.skp.active_tool
            # Click path face directly WITHOUT holding Alt!
            click((1, 1, 0), False)
            yield
        elif mode == 'manual':
            send('MOUSEMOVE',(1,0,0),'NOTHING')
            yield
            assert len(fm.OVERLAY_STATE.lines) == 1, fm.OVERLAY_STATE.lines
            send('LEFTMOUSE',(2,1,0),'RELEASE')
            click((2,1,0))
            yield
        elif mode == 'perimeter':
            click((1,1,0),True)
            yield
        assert ctx.scene.skp.active_tool == 'SELECT', (mode,ctx.scene.skp.vcb_hint)
        assert ctx.mode == 'OBJECT', (mode, ctx.mode)
        if mode == 'perimeter':
            obj_name = obj.name
            assert len(obj.data.polygons) == 21, len(obj.data.polygons)
            with viewport():
                bpy.ops.ed.undo()
            yield
            restored = bpy.data.objects.get(obj_name)
            assert restored is not None and len(restored.data.polygons) == 2, (
                f"Undo should restore 2 faces, got {len(restored.data.polygons) if restored else None}"
            )
            print('PASS GUI undo', flush=True)
        elif mode == 'face_click':
            assert len(obj.data.polygons) == 21, len(obj.data.polygons)
        else:
            assert check(obj)[0] == (9,22,15)
        print('PASS GUI',mode,flush=True)
    if separate:
        fm.unregister()
    blenderskp.unregister()


def tick():
    try:
        next(steps)
        return 0.35
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        traceback.print_exc()
        sys.exit(1)


if __name__ == '__main__':
    if bpy.app.background:
        run()
    else:
        steps = gui()
        bpy.app.timers.register(tick, first_interval=1)
