"""Exercise real viewport events for Paste, Cut and Hide->Undo without installing."""
import sys
import traceback
from pathlib import Path

import bpy
from mathutils import Quaternion

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import blenderskp as addon
from blenderskp.ui import command_search, command_state, geometry_clipboard, geometry_paste, toolbar

ctx = bpy.context
ctx.preferences.use_preferences_save = False
assert '--enable-event-simulate' in sys.argv


def viewport():
    window = ctx.window
    area = max((a for a in window.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    region = next(r for r in area.regions if r.type == 'WINDOW')
    return ctx.temp_override(window=window, area=area, region=region)


def event(key, xy, **mods):
    for value in ('PRESS', 'RELEASE'):
        ctx.window.event_simulate(type=key, value=value, x=xy[0], y=xy[1], **(mods if value == 'PRESS' else {}))


def state():
    return set(bpy.data.objects.keys()), set(bpy.data.meshes.keys()), tuple(o.name for o in ctx.selected_objects)


def menu_xy(key, menu=''):
    scale = ctx.preferences.system.ui_scale
    control = next(c for c in toolbar.layout(ctx.region.width / scale, ctx.region.height / scale, menu)
                   if c[0] == key)
    _, x, y, w, h = control
    return round(ctx.region.x + scale * (x + w / 2)), round(ctx.region.y + scale * (y + h / 2))


def run():
    print('BLENDER', bpy.app.version_string, flush=True)
    addon.register()
    with viewport():
        bpy.ops.skp.setup_sketchup_workspace()
    yield 0.9

    with viewport():
        root = ctx.object
        root_name = root.name
        root['skp_is_component'] = True
        v = ctx.region_data
        v.view_location = (0, 0, 0)
        v.view_rotation = Quaternion()
        v.view_perspective = 'ORTHO'
        v.view_distance = 14
        v.update()
        xy = (ctx.region.x + round(ctx.region.width * 0.38), ctx.region.y + ctx.region.height // 3)
        assert not bpy.ops.skp.paste.poll()
        assert not command_state.enabled(ctx, 'skp.paste')
        assert command_search.results('paste') == ['skp.paste']
        assert command_state.details('skp.paste')[1] == 'Ctrl+V'
        assert 'skp.cut' in command_search.results('cut')
        assert command_state.details('skp.cut')[1] == 'Ctrl+X'
        assert command_state.enabled(ctx, 'skp.cut')
        assert bpy.ops.skp.copy() == {'FINISHED'}
        assert bpy.ops.skp.paste.poll()
        assert command_state.enabled(ctx, 'skp.paste')
        bpy.ops.object.mode_set(mode='EDIT')
        assert not bpy.ops.skp.paste.poll()
        bpy.ops.object.mode_set(mode='OBJECT')
        before = state()
        edit_xy, paste_xy = menu_xy('Edit'), menu_xy('/skp.paste', 'Edit')
        cut_xy = menu_xy('/skp.cut', 'Edit')
        hide_xy = menu_xy('/skp.hide', 'Edit')
        select_xy = menu_xy('select')

    # 1. Paste via Edit > Paste, cancel with Esc -> returns to SELECT
    event('LEFTMOUSE', edit_xy)
    yield .2
    event('LEFTMOUSE', paste_xy)
    yield .25
    with viewport():
        assert geometry_paste._active and ctx.scene.skp.active_tool == 'PASTE'
        assert state() == before
    event('ESC', xy)
    yield .25
    with viewport():
        assert not geometry_paste._active and ctx.scene.skp.active_tool == 'SELECT'
        assert state() == before

    # 2. Paste via Search, cancel via Select button -> returns to SELECT
    event('S', xy, shift=True)
    yield .2
    for char in 'paste':
        event(char.upper(), xy, unicode=char)
        yield .06
    event('RET', xy)
    yield .25
    assert not command_search._active and geometry_paste._active
    event('LEFTMOUSE', select_xy)
    yield .25
    with viewport():
        assert not geometry_paste._active and ctx.scene.skp.active_tool == 'SELECT'
        assert state() == before
        bpy.ops.ed.undo_push(message='Before Paste test')

    # 3. Paste via Ctrl+V, confirm with LEFTMOUSE -> activates MOVE, Undo/Redo preserve clipboard
    event('V', xy, ctrl=True)
    yield .25
    with viewport():
        assert geometry_paste._active and state() == before
    event('LEFTMOUSE', xy)
    yield .3
    with viewport():
        roots = ctx.selected_objects
        assert len(bpy.data.objects) == len(before[0]) + 1
        assert len(roots) == 1 and roots[0].get('skp_is_component') and roots[0] != root
        assert roots[0].location != root.location
        assert not geometry_paste._active and ctx.scene.skp.active_tool == 'MOVE'
        assert bpy.ops.skp.paste.poll()
        assert bpy.ops.ed.undo() == {'FINISHED'}
    yield .3
    with viewport():
        assert set(bpy.data.objects.keys()) == before[0]
        assert not ctx.selected_objects
        assert geometry_clipboard.entries() and command_state.enabled(ctx, 'skp.paste')
        assert bpy.ops.ed.redo() == {'FINISHED'}
    yield .3
    with viewport():
        assert len(bpy.data.objects) == len(before[0]) + 1
        assert geometry_clipboard.entries() and command_state.enabled(ctx, 'skp.paste')
        assert bpy.ops.ed.undo() == {'FINISHED'}
    yield .25

    # 4. Hide -> Undo restores visibility WITHOUT restoring selection
    with viewport():
        root_obj = bpy.data.objects[root_name]
        root_obj.select_set(True)
        ctx.view_layer.objects.active = root_obj
        bpy.ops.ed.undo_push(message='Before Hide test')
    event('LEFTMOUSE', edit_xy)
    yield .2
    event('LEFTMOUSE', hide_xy)
    yield .25
    with viewport():
        root_obj = bpy.data.objects[root_name]
        assert root_obj.hide_get() and not ctx.selected_objects
        assert bpy.ops.ed.undo() == {'FINISHED'}
    yield .25
    with viewport():
        root_obj = bpy.data.objects[root_name]
        assert not root_obj.hide_get() and not ctx.selected_objects

    # 5. Cut via Ctrl+X -> removes object, clears selection, keeps SELECT; Undo restores without selection + preserves clipboard
    with viewport():
        root_obj = bpy.data.objects[root_name]
        root_obj.select_set(True)
        ctx.view_layer.objects.active = root_obj
        bpy.ops.ed.undo_push(message='Before Cut test')
    event('X', xy, ctrl=True)
    yield .25
    with viewport():
        assert root_name not in bpy.data.objects
        assert not ctx.selected_objects and ctx.scene.skp.active_tool == 'SELECT'
        assert geometry_clipboard.entries()
        assert bpy.ops.ed.undo() == {'FINISHED'}
    yield .25
    with viewport():
        assert root_name in bpy.data.objects
        assert not ctx.selected_objects
        assert geometry_clipboard.entries() and command_state.enabled(ctx, 'skp.paste')

    # 6. Cut via Edit > Cut and Search, then Paste after Undo of Cut
    with viewport():
        bpy.data.objects[root_name].select_set(True)
        ctx.view_layer.objects.active = bpy.data.objects[root_name]
    event('LEFTMOUSE', edit_xy)
    yield .2
    event('LEFTMOUSE', cut_xy)
    yield .25
    with viewport():
        assert root_name not in bpy.data.objects
        assert bpy.ops.ed.undo() == {'FINISHED'}
    yield .25
    event('V', xy, ctrl=True)
    yield .25
    with viewport():
        assert geometry_paste._active
    event('LEFTMOUSE', xy)
    yield .25
    with viewport():
        assert len(bpy.data.objects) == len(before[0]) + 1
        assert ctx.scene.skp.active_tool == 'MOVE'
    event('ESC', xy)
    yield .15

    addon.unregister()
    print('PASS Paste menu, search, Ctrl+V, Escape, placement and Undo', flush=True)


steps = run()


def tick():
    try:
        return next(steps)
    except StopIteration:
        pass
    except Exception:
        traceback.print_exc()
    bpy.ops.wm.quit_blender()


bpy.app.timers.register(tick, first_interval=0.8)
