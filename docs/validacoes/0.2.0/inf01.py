"""INF-01. Independent diagnostic with the original test_shortcuts.py input sequence."""
import json
import sys
import traceback
from pathlib import Path
import bpy
import bmesh

mode, scene = sys.argv[sys.argv.index('--') + 1:]
assert mode in ('OBJECT', 'EDIT') and scene in ('factory', 'cube')
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
import blenderskp as addon

ctx = bpy.context
ctx.preferences.use_preferences_save = False


def capture(trial, gesture):
    obj = ctx.active_object
    mesh = obj.data
    edit = obj.mode == 'EDIT'
    bm = bmesh.from_edit_mesh(mesh) if edit else None
    def ids(items):
        return sorted(x.index for x in items if x.select)
    visible = sorted((o.name, o.type) for o in ctx.visible_objects)
    state = dict(trial=trial, scene=scene, mode=ctx.mode, tool=ctx.scene.skp.active_tool,
                 gesture=gesture, visible=visible, selected=sorted((o.name, o.type) for o in ctx.selected_objects),
                 eligible=sorted(o.name for o in ctx.visible_objects
                                 if o.type == 'MESH' and not o.hide_select and not o.hide_viewport),
                 faces=ids(bm.faces if edit else mesh.polygons),
                 edges=ids(bm.edges if edit else mesh.edges),
                 vertices=ids(bm.verts if edit else mesh.vertices),
                 bridge_layer='skp_bridge_edge' in mesh.attributes)
    print('INF01', json.dumps(state), flush=True)


TOOLS = dict(zip('LRCA PF MQS TBE OHZ'.replace(' ', ''),
                 'LINE RECTANGLE CIRCLE ARC PUSHPULL OFFSET MOVE ROTATE SCALE TAPE PAINT ERASER ORBIT PAN ZOOM'.split()))


def gui():
    window = ctx.window
    window.workspace.name = 'SketchUp'
    if scene == 'cube':
        for obj in list(ctx.scene.objects):
            if obj.type != 'MESH':
                bpy.data.objects.remove(obj, do_unlink=True)
    addon.register()
    # Fullscreen activation swaps the area and region on the next timer tick.
    yield
    yield
    area = next(a for a in window.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')

    def viewport():
        return ctx.temp_override(window=window, area=area, region=region)

    def key(code, **kw):
        for value in ('PRESS', 'RELEASE'):
            window.event_simulate(type=code, value=value, x=region.x + region.width//2,
                                  y=region.y + region.height//2, **kw)
    yield
    key('ESC')
    yield
    failures = []
    for trial in range(1, 4):
        with viewport():
            bpy.ops.object.mode_set(mode=mode)
            bpy.ops.skp.tool_select()
        yield
        skp = ctx.scene.skp
        for code, expected in TOOLS.items():
            key(code)
            yield
            if skp.active_tool != expected:
                failures.append((mode, code, skp.active_tool))
            if code == 'H':
                view = area.spaces.active.region_3d
                before_pan = view.view_location.copy()
                for kind, value, dx in [('LEFTMOUSE','PRESS',0), ('MOUSEMOVE','NOTHING',75),
                                        ('LEFTMOUSE','RELEASE',75)]:
                    window.event_simulate(type=kind, value=value, x=region.x+region.width//2+dx,
                                          y=region.y+region.height//2)
                    yield
                assert (before_pan-view.view_location).length > 0
            key('ESC')
            yield
            key('SPACE')
            yield
            if skp.active_tool != 'SELECT' or ctx.active_object.mode != mode:
                failures.append((mode, code, 'SPACE', skp.active_tool, ctx.mode))
        for code, expected in list(TOOLS.items())[:12]:
            key(code)
            yield
            assert skp.active_tool == expected, (mode,code,skp.active_tool)
        key('L')
        yield
        before = skp.show_back_edges
        xray = skp.show_xray
        key('K')
        yield
        assert skp.show_xray == xray
        assert skp.show_back_edges != before and skp.active_tool == 'LINE'
        key('K')
        key('Z',shift=True)
        yield
        assert skp.show_back_edges == before and skp.active_tool == 'LINE'
        key('SPACE')
        yield
        assert skp.active_tool == 'SELECT'
        assert not failures, failures
        with viewport():
            capture(trial, 'start')
        for code, shift, gesture in [('T', False, 'clear'), ('I', True, 'invert'),
                                      ('T', False, 'clear2'), ('A', False, 'all')]:
            key(code, ctrl=True, shift=shift)
            yield
            with viewport():
                capture(trial, gesture)
    with viewport():
        bpy.ops.object.mode_set(mode='OBJECT')
    addon.unregister()
    print('INF01_DONE', mode, scene, flush=True)


def tick():
    try:
        next(steps)
        return 0.085
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        traceback.print_exc()
        bpy.ops.wm.quit_blender()


steps = gui()
bpy.app.timers.register(tick, first_interval=0.8)
