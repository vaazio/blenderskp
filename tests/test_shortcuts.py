"""Blender --factory-startup --enable-event-simulate --python tests/test_shortcuts.py."""
import sys
import traceback
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import blenderskp as addon

ctx = bpy.context
ctx.preferences.use_preferences_save = False
TOOLS = dict(zip('LRCA PF MQS TBE OHZ'.replace(' ', ''),
                 'LINE RECTANGLE CIRCLE ARC PUSHPULL OFFSET MOVE ROTATE SCALE TAPE PAINT ERASER ORBIT PAN ZOOM'.split()))


def gui():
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

    def key(code, **kw):
        for value in ('PRESS', 'RELEASE'):
            window.event_simulate(type=code, value=value, x=region.x + region.width//2,
                                  y=region.y + region.height//2, **kw)
    yield
    key('ESC')
    yield
    failures = []
    for mode in ('OBJECT','EDIT'):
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
        def count_selected():
            if mode == 'EDIT':
                return ctx.edit_object.data.total_vert_sel
            return len(ctx.selected_objects)
        key('T', ctrl=True)
        yield
        assert count_selected() == 0
        key('I', ctrl=True, shift=True)
        yield
        assert count_selected() == (8 if mode == 'EDIT' else 3)
        key('T', ctrl=True)
        yield
        key('A', ctrl=True)
        yield
        assert count_selected() == (8 if mode == 'EDIT' else 3)
        print('MATRIX',mode,failures,flush=True)
    with viewport():
        bpy.ops.object.mode_set(mode='OBJECT')
        bpy.ops.object.select_all(action='DESELECT')
        obj = ctx.active_object
        obj.select_set(True)
    yield
    key('L')
    yield
    key('G',ctrl=True)
    yield
    assert obj.get('skp_is_group') and ctx.scene.skp.active_tool == 'SELECT'
    key('G')
    yield
    key('ESC')
    yield
    assert not obj.get('skp_is_component')
    group_name = obj.name
    key('DEL')
    yield
    assert group_name not in bpy.data.objects
    key('BACK_SPACE', alt=True)
    yield
    assert group_name in bpy.data.objects, 'Alt+Backspace'
    key('Y', ctrl=True)
    yield
    assert group_name not in bpy.data.objects, 'Ctrl+Y'
    addon.unregister()
    assert not failures, failures
    print('PASS shortcuts',flush=True)


def tick():
    try:
        next(steps)
        return 0.09
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        traceback.print_exc()
        sys.exit(1)


steps = gui()
bpy.app.timers.register(tick,first_interval=1)
