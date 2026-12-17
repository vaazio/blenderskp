"""Blender --factory-startup --python-exit-code 1 [-b | --enable-event-simulate] --python ..."""
import sys
import traceback
from pathlib import Path
from types import SimpleNamespace

import bmesh
import bpy
from bpy_extras.view3d_utils import location_3d_to_region_2d
from mathutils import Quaternion, Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import blenderskp as addon
from blenderskp.tools import cad_geometry as cad, inference as inf
from blenderskp.tools import tool_pushpull as push, tool_scale as scale
from blenderskp.vcb import OVERLAY_STATE as overlay, parse_scale_vcb

ctx = bpy.context
ctx.preferences.use_preferences_save = False


def test_geometry():
    a, b = Vector((-1,0,0)), Vector((1,0,0))
    c, d = Vector((0,-1,0)), Vector((0,1,0))
    z = Vector((0,0,1))
    assert inf._intersection(a, b, c, d).length < 1e-6
    assert inf._intersection(a, b, c+z, d+z) is None
    assert inf._intersection(a, b, c+b*2, d+b*2) is None
    arrow = SimpleNamespace(type='DOWN_ARROW', value='PRESS')
    memory = inf.InferenceMemory()
    memory.observe(inf.InferenceHit(b, z, kind='MIDPOINT', edge_direction=b), 0)
    memory.acquire(0.39)
    assert not memory.references
    memory.acquire(0.41)
    assert memory.references == [b]
    _, lock = inf.axis_lock_from_event(arrow, None)
    assert lock == 'MAGENTA' and memory.direction(lock, None) == b
    _, lock = inf.axis_lock_from_event(arrow, lock)
    assert memory.direction(lock, None) == d
    for kind, shape in [('ENDPOINT','CIRCLE'), ('EDGE','SQUARE'), ('ON_FACE','DIAMOND'),
                        ('INTERSECTION','CROSS_X'), ('GUIDE','CROSS_X')]:
        hit = inf.InferenceHit(a, z, kind, ref_line=(a,b,inf.COL_AXIS_X))
        overlay.clear_preview()
        inf.update_cursor_overlay((1,1), hit)
        assert overlay.markers[-1][1] == shape and overlay.lines[-1][-1]
    overlay.clear_preview()
    assert not overlay.markers
    assert parse_scale_vcb('250cm') == [('LENGTH',2.5)]
    assert parse_scale_vcb('3m') == [('LENGTH',3)]
    assert parse_scale_vcb('-1') == [('FACTOR',-1)]
    assert parse_scale_vcb('2;1;0,5') == [('FACTOR',2), ('FACTOR',1), ('FACTOR',0.5)]
    assert parse_scale_vcb(';2') == [None, ('FACTOR',2)]
    print('PASS markers, references, intersection, magenta and VCB', flush=True)


def test_scale():
    bpy.ops.mesh.primitive_cube_add(size=2, location=(5,1,2), rotation=(0.1,0.4,0.6))
    cube = ctx.object
    ctx.view_layer.update()
    box = scale.compute_scale_box(ctx, [cube])
    assert len(box.grips()) == 26 and (box.half_extents - Vector((1,1,1))).length < 1e-5
    assert abs(box.axes[0].dot(Vector((1,0,0)))) < 0.99
    corner = next(g for g in box.grips() if g.signs == (1,1,1))
    side = next(g for g in box.grips() if g.signs == (1,0,0))
    for shift in (True, False):
        state = SimpleNamespace(shift_held=shift)
        assert scale.SKP_OT_tool_scale._effective_uniform(state, corner) != shift
        assert scale.SKP_OT_tool_scale._effective_uniform(state, side) == shift
    for text, expected in [('250cm', (1.25,1,1)), ('3m', (1.5,1,1)), ('2;1;0,5', (2,1,0.5))]:
        factors = scale.compute_scale_factors_from_vcb(box, side, parse_scale_vcb(text), False)
        assert (factors-Vector(expected)).length < 1e-5
    factors = scale.compute_scale_factors_from_vcb(box, side, parse_scale_vcb('-1'), False)
    for ctrl in (False, True):
        pivot = box.point_world(side.anchor_signs(ctrl))
        matrix = scale.compute_scale_matrix(box, pivot, factors)
        assert (matrix @ side.world_pos - (2*pivot-side.world_pos)).length < 1e-5
        expected_pivot = box.origin_world if ctrl else 2*box.origin_world-side.world_pos
        assert (pivot - expected_pivot).length < 1e-5
        assert (matrix @ pivot - pivot).length < 1e-5

    bpy.ops.mesh.primitive_plane_add(size=2, rotation=(0.4,0.3,0.2))
    plane = ctx.object
    ctx.view_layer.update()
    assert len(scale.compute_scale_box(ctx,[plane]).grips()) == 8
    data = bpy.data.meshes.new('Segment')
    data.from_pydata([(-1,0,0),(1,0,0)],[(0,1)],[])
    line = bpy.data.objects.new('Segment',data)
    ctx.collection.objects.link(line)
    assert len(scale.compute_scale_box(ctx,[line]).grips()) == 2

    bpy.ops.object.select_all(action='DESELECT')
    cube.select_set(True)
    ctx.view_layer.objects.active = cube
    bpy.ops.object.mode_set(mode='EDIT')
    bm = bmesh.from_edit_mesh(cube.data)
    original = {v.index:v.co.copy() for v in bm.verts}
    box = scale.compute_scale_box(ctx,[cube],edit_mode=True)
    scale.apply_scale_to_targets(ctx,[cube],{},original,box,box.origin_world,factors,edit_mode=True)
    scale.finalize_edit_mirror_normals(ctx,original,factors)
    bm.normal_update()
    assert abs(bm.calc_volume(signed=True)-8) < 1e-4
    bpy.ops.object.mode_set(mode='OBJECT')
    print('PASS rotated OBB, 26/8/2 grips, Shift/Ctrl, VCB and mirrored normals', flush=True)


def test_pencil_context():
    bpy.ops.mesh.primitive_plane_add(size=4)
    obj = ctx.object
    obj["skp_is_component"] = True
    a, b = Vector((0,-2,0)), Vector((0,2,0))
    target, _ = cad.add_line_segment(ctx, a, b, obj)
    assert target != obj and len(obj.data.polygons) == 1, "Pencil modified a closed component"
    obj["skp_is_component"] = False
    obj["skp_is_group"] = True
    bpy.ops.object.select_all(action='DESELECT')
    ctx.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    target, split = cad.add_line_segment(ctx, a, b, obj)
    assert target == obj and split and len(bmesh.from_edit_mesh(obj.data).faces) == 2
    bpy.ops.object.mode_set(mode='OBJECT')
    print('PASS Pencil group and component isolation', flush=True)


def viewport():
    area = next(a for a in ctx.window.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    return ctx.temp_override(window=ctx.window, area=area, region=region)


def snap_checks():
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete()
    view = ctx.region_data
    view.view_rotation = Quaternion()
    view.view_distance = 9
    view.view_location = Vector()
    view.view_perspective = 'ORTHO'
    view.update()
    def screen(point):
        return location_3d_to_region_2d(ctx.region, view, Vector(point))
    def snap(point, **kwargs):
        return inf.infer_point(ctx, screen(point), **kwargs)

    assert snap((0,0,0)).color == inf.COL_ORIGIN
    overlay.guides.extend([(Vector((1,-1,0)),Vector((1,2,0))),
                           (Vector((-1,1,0)),Vector((2,1,0)))])
    hit = snap((1,1,0))
    assert hit.kind == 'INTERSECTION' and hit.marker_shape == 'CROSS_X', hit
    assert snap((1,0.3,0)).kind == 'GUIDE'
    overlay.guides.clear()
    memory = inf.InferenceMemory()
    memory.references = [Vector((1,-1,0)), Vector((-1,1,0))]
    hit = snap((1.01,1.01,0), memory=memory)
    assert hit.ref_line and (hit.point-Vector((1,1,0))).length < 1e-4, hit
    bpy.ops.mesh.primitive_circle_add(vertices=24, radius=1, location=(-1,1,0))
    ctx.view_layer.update()
    memory = inf.InferenceMemory()
    rim = snap((-1,2,0), memory=memory)
    assert rim.kind == 'ENDPOINT', rim
    memory.acquire(memory.pending[0]+0.5)
    center = snap((-1,1,0), memory=memory)
    assert center.kind == 'CENTER', center
    bpy.ops.object.delete()
    bpy.ops.mesh.primitive_plane_add(size=3)
    ctx.view_layer.update()
    memory = inf.InferenceMemory()
    assert snap((0,1.5,0), memory=memory).kind == 'MIDPOINT'
    for lock, expected in [('MAGENTA',(1,0,0)),('PERPENDICULAR',(0,0.6,0))]:
        hit = snap((1,0.6,0), memory=memory, axis_lock=lock, anchor=Vector())
        assert (hit.point-Vector(expected)).length < 1e-4 and hit.color == inf.COL_MAGENTA, hit
    print('PASS viewport snaps, center and two-point alignment', flush=True)


def gui():
    with viewport():
        ov = ctx.space_data.overlay
        ov.show_fade_inactive = False
        ov.fade_inactive_alpha = 0.64
        initial = ov.fade_inactive_alpha
        ts = ctx.scene.tool_settings
        ts.use_mesh_automerge = ts.use_mesh_automerge_and_split = False
        ctx.workspace.name = 'SketchUp'
        addon.register()
    yield 0.6
    with viewport():
        assert ov.show_fade_inactive and abs(ov.fade_inactive_alpha-0.25) < 1e-5
        assert ts.use_mesh_automerge and ts.use_mesh_automerge_and_split
        snap_checks()
        obj = ctx.object
        obj['skp_is_component'] = True
        bpy.ops.object.select_all(action='DESELECT')
        bpy.ops.skp.tool_select()
        x, y = ctx.region.x+ctx.region.width//2+40, ctx.region.y+ctx.region.height//2+40
    def key(name):
        for value in ('PRESS','RELEASE'):
            ctx.window.event_simulate(type=name, value=value, x=x, y=y)
    key('ESC')
    ctx.window.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=y)
    yield 0.2
    key('LEFTMOUSE')
    yield 0.1
    assert obj.mode == 'OBJECT' and obj.select_get()
    assert push._is_closed_group_or_component(obj)
    with viewport():
        mouse = x-ctx.region.x, y-ctx.region.y
        assert not push.SKP_OT_tool_pushpull._draw_hover(SimpleNamespace(create_new_face=False), ctx, mouse)[0]
    key('LEFTMOUSE')
    yield 0.15
    assert obj.mode == 'EDIT' and not push._is_closed_group_or_component(obj)
    with viewport():
        assert bpy.ops.skp.exit_edit_context.poll()
        assert push.SKP_OT_tool_pushpull._draw_hover(SimpleNamespace(create_new_face=False), ctx, mouse)[0]
    key('ESC')
    yield 0.2
    assert obj.mode == 'OBJECT', 'Esc failed'
    key('S')
    yield 0.2
    assert ctx.scene.skp.active_tool == 'SCALE' and len(overlay.markers) == 8, ctx.scene.skp.active_tool
    with viewport():
        grip = location_3d_to_region_2d(ctx.region, ctx.region_data, Vector((1.5,1.5,0)))
        saved = x,y
        x,y = round(grip.x)+ctx.region.x, round(grip.y)+ctx.region.y
    ctx.window.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=y)
    yield 0.15
    assert 'Uniform' in overlay.cursor_label, overlay.cursor_label
    ctx.window.event_simulate(type='LEFT_SHIFT',value='PRESS',x=x,y=y)
    yield 0.15
    assert 'Uniform' not in overlay.cursor_label
    ctx.window.event_simulate(type='LEFT_CTRL',value='PRESS',x=x,y=y)
    yield 0.15
    assert 'Center' in overlay.cursor_label
    for modifier in ('LEFT_SHIFT', 'LEFT_CTRL'):
        ctx.window.event_simulate(type=modifier,value='RELEASE',x=x,y=y)
    ctx.window.event_simulate(type='MOUSEMOVE',value='NOTHING',x=x,y=y)
    yield 0.15
    key('LEFTMOUSE')
    yield 0.15
    for code, char in [('TWO','2'), ('FIVE','5'), ('ZERO','0'), ('C','c'), ('M','m')]:
        ctx.window.event_simulate(type=code,value='PRESS',unicode=char,x=x,y=y)
    key('RET')
    yield 0.2
    assert abs(obj.dimensions.x-2.5) < 1e-4, obj.dimensions
    assert abs(obj.dimensions.y-2.5) < 1e-4, obj.dimensions
    key('ESC')
    yield 0.2
    assert ctx.scene.skp.active_tool == 'SELECT'
    x,y = saved
    ctx.window.event_simulate(type='MOUSEMOVE',value='NOTHING',x=x,y=y)
    yield 0.15
    del obj['skp_is_component']
    key('LEFTMOUSE')
    yield 0.15
    assert obj.mode == 'EDIT' and obj.data.total_face_sel == 1
    key('ESC')
    yield 0.2
    with viewport():
        bpy.ops.object.select_all(action='SELECT')
        bpy.ops.object.delete()
        wire = bpy.data.meshes.new('Loose edges')
        wire.from_pydata([(-2,1,0), (0,1,0), (1,1,0), (0,-1,0), (1,-1,0)], [(0,1),(1,2),(3,4)], [])
        part = bpy.data.objects.new('Loose edges', wire)
        ctx.collection.objects.link(part)
        ctx.view_layer.update()
        pt = location_3d_to_region_2d(ctx.region,ctx.region_data,Vector((-1,1,0)))
        x,y = round(pt.x)+ctx.region.x, round(pt.y)+ctx.region.y
    ctx.window.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=y)
    yield 0.15
    for selected in (1,1,2):
        key('LEFTMOUSE')
        yield 0.1
        assert part.mode == 'EDIT' and wire.total_edge_sel == selected, (part.mode, wire.total_edge_sel)
    key('ESC')
    yield 0.15
    with viewport():
        addon.unregister()
        assert not ts.use_mesh_automerge and not ts.use_mesh_automerge_and_split
        assert not ov.show_fade_inactive and abs(ov.fade_inactive_alpha-initial) < 1e-6
    print('PASS closed component, loose face, Esc, fade and restore', flush=True)


def tick():
    try:
        return next(steps)
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        traceback.print_exc()
        sys.exit(1)


if bpy.app.background:
    test_geometry()
    test_scale()
    test_pencil_context()
else:
    steps = gui()
    bpy.app.timers.register(tick, first_interval=1)
