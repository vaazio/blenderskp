"""GUI test. Open app_template/startup.blend with --enable-event-simulate."""
import sys
import traceback
from pathlib import Path

import bpy

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import blenderskp
from blenderskp.ui import toolbar

ctx = bpy.context
ctx.preferences.use_preferences_save = False
out = ROOT/'docs'/'validacoes'/'0.2.6'/'viewport'
out.mkdir(exist_ok=True)


def test():
    win = ctx.window
    blenderskp.register()
    area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
    with ctx.temp_override(area=area, region=next(r for r in area.regions if r.type == 'WINDOW')):
        bpy.ops.skp.setup_sketchup_workspace()
    yield .7
    expected = tuple(map(int, sys.argv[sys.argv.index('--size')+1].split('x')))
    assert (win.width, win.height) == expected, (win.width, win.height, expected)
    assert win.screen.show_fullscreen
    def click(x, y):
        kw = dict(x=round(x*s), y=round(y*s))
        win.event_simulate(type='MOUSEMOVE', value='NOTHING', **kw)
        for value in ('PRESS','RELEASE'):
            win.event_simulate(type='LEFTMOUSE', value=value, **kw)

    def button(key):
        _, x, y, u, v = next(c for c in toolbar.layout(w,h,toolbar.state(ctx).menu) if c[0]==key)
        click(x+u/2, y+v/2)

    for scale in (1, 1.25, 1.5, 2):
        ctx.preferences.view.ui_scale = scale
        yield .4
        s = ctx.preferences.system.ui_scale
        print('SCALE', scale, s, win.width, win.height, flush=True)
        w, h = win.width/s, win.height/s
        controls = toolbar.layout(w, h)
        exit_button = next(c for c in controls if c[0]=='exit')
        assert abs(exit_button[1]+exit_button[3]-w) <= 5
        for key, x, y, dx, dy in controls:
            if key in toolbar.TOOLS:
                assert dx == dy == 34 and h-y == 57
            if key in toolbar.MENUS or key.startswith('+') or key == 'more':
                for item, a, b, u, v in toolbar.layout(w, h, key):
                    if item.startswith('/'):
                        assert a >= 0 and a+u <= w+1 and b >= 27
                        assert a+u <= exit_button[1] or b+v <= h-59
        bpy.ops.screen.screenshot(filepath=str(out/f'{win.width}x{win.height}-{round(s*100)}.png'))
        if any(c[0]=='more' for c in controls):
            button('more')
            yield .2
            entries = toolbar.layout(w,h,toolbar.state(ctx).menu)
            chosen = next(c[0] for c in entries if c[0].startswith('/') and c[0][1:] in toolbar.TOOLS)
            button(chosen)
            yield .2
            if chosen != '/zoom_extents':
                assert ctx.scene.skp.active_tool == chosen[1:].upper()
            button('select')
            yield .2
            assert ctx.scene.skp.active_tool == 'SELECT', ctx.scene.skp.active_tool
        button('View')
        yield .2
        button('/tray')
        yield .2
        from blenderskp.ui import tray_overlay
        assert not tray_overlay._state(ctx).visible
        button('View')
        yield .2
        button('/tray')
        yield .2
        assert tray_overlay._state(ctx).visible
    ctx.preferences.view.ui_scale = 1
    yield .5

    def geometry():
        return [(o.name, len(o.data.vertices), len(o.data.edges)) for o in ctx.scene.objects if o.type=='MESH']

    for emergency in (False, True):
        s = ctx.preferences.system.ui_scale
        w, h = win.width/s, win.height/s
        before = geometry()
        button('line')
        yield .25
        print('TOOL', ctx.scene.skp.active_tool, flush=True)
        assert ctx.scene.skp.active_tool == 'LINE'
        click(w/3, h/2)
        yield .2
        click(w-50, 12)
        yield .2
        click(w-120, h-160)
        yield .2
        button('+rectangle')
        yield .2
        button('/circle')
        yield .2
        assert ctx.scene.skp.active_tool == 'CIRCLE'
        assert geometry() == before
        click(w/3, h/2)
        yield .2
        if emergency:
            bpy.ops.mesh.primitive_cube_add(size=.25)
            cube = ctx.object
            origin = cube.location.copy()
            before = geometry()
            button('move')
            yield .2
            click(w/3, h/2)
            yield .2
            win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=round(w/2), y=round(h/2))
            yield .25
            assert (cube.location-origin).length > .01
            win.event_simulate(type='B', ctrl=True, alt=True, value='PRESS', x=350, y=300)
        else:
            button('exit')
        yield .65
        assert win.workspace.name == 'Layout' and not win.screen.show_fullscreen
        assert len(win.screen.areas) == 4 and geometry() == before
        if emergency:
            assert (cube.location-origin).length < 1e-6
        assert not blenderskp.keymap_manager._ADDED_KEYMAPS
        if not emergency:
            bpy.ops.skp.toggle_sketchup_mode()
            yield .75
            assert win.screen.show_fullscreen
    blenderskp.unregister()
    print('PASS immersive', flush=True)


steps = test()


def tick():
    try:
        return next(steps)
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        traceback.print_exc()
        bpy.ops.wm.quit_blender()


bpy.app.timers.register(tick, first_interval=5)
