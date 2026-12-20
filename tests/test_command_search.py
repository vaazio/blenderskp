"""CTX-05/06: nested selection, context visibility and one-level exit in a real viewport."""
import sys
import traceback
from pathlib import Path
import bpy
from bpy_extras.view3d_utils import location_3d_to_region_2d
from mathutils import Vector, Quaternion

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import blenderskp as addon
from blenderskp.ui import toolbar

ctx = bpy.context
ctx.preferences.use_preferences_save = False
assert '--enable-event-simulate' in sys.argv


def viewport():
    w=ctx.window
    area=max((a for a in w.screen.areas if a.type=='VIEW_3D'),key=lambda a:a.width*a.height)
    return ctx.temp_override(window=w,area=area,region=next(r for r in area.regions if r.type=='WINDOW'))


def click(xy):
    for value in ('PRESS','RELEASE'):
        ctx.window.event_simulate(type='LEFTMOUSE',value=value,x=xy[0],y=xy[1])
    yield 0.10


def esc(xy):
    for value in ('PRESS','RELEASE'):
        ctx.window.event_simulate(type='ESC',value=value,x=xy[0],y=xy[1])
    yield 0.18


def visible(o):
    with viewport():
        return o.visible_get(viewport=ctx.space_data)


def snapshot(label):
    with viewport():
        print('STATE', label, ctx.mode, 'objects', sorted(o.name for o in ctx.selected_objects),
              'faces', ctx.edit_object.data.total_face_sel if ctx.edit_object else None, flush=True)


def run():
    print('BLENDER',bpy.app.version_string,flush=True)
    addon.register()
    with viewport():
        bpy.ops.skp.setup_sketchup_workspace()
    yield 0.9
    with viewport():
        outer=bpy.data.objects['Cube']
        outer.name='Outer'
        outer['skp_is_group']=True
        outer.location=(-2.5,0,0)
        inner=bpy.data.objects.new('Inner',outer.data.copy())
        inner['skp_is_component']=True
        inner.parent=outer
        inner.location=(2.5,0,0)
        ctx.collection.objects.link(inner)
        other=bpy.data.objects.new('Other',inner.data)
        other['skp_is_component']=True
        other.location=(2.5,0,0)
        ctx.collection.objects.link(other)
        hidden=bpy.data.objects.new('Unrelated',outer.data.copy())
        ctx.collection.objects.link(hidden)
        ctx.view_layer.update()
        hidden.hide_set(True)
        bpy.ops.object.select_all(action='DESELECT')
        bpy.ops.skp.tool_select()
        v=ctx.region_data
        v.view_location=(0,0,0)
        v.view_rotation=Quaternion()
        v.view_perspective='ORTHO'
        v.view_distance=10
        v.update()
    yield 0.5
    with viewport():
        p=location_3d_to_region_2d(ctx.region,ctx.region_data,Vector((0,0,1)))
        xy=(round(ctx.region.x+p.x), round(ctx.region.y+p.y))
        blank=(xy[0],xy[1]-round(ctx.region.height*.28))

    from blenderskp.ui import command_search as search
    before = [(o.name,len(o.data.vertices),len(o.data.edges)) for o in (outer,inner,other)]
    def key(t, **kw):
        ctx.window.event_simulate(type=t,value='PRESS',x=xy[0],y=xy[1],**kw)
        ctx.window.event_simulate(type=t,value='RELEASE',x=xy[0],y=xy[1])
    with viewport():
        outer.select_set(True)
        ctx.view_layer.objects.active=outer
    key('C',ctrl=True)
    yield .3
    from blenderskp.ui import geometry_clipboard
    assert geometry_clipboard.entries()
    assert outer.select_get()
    with viewport():
        bpy.ops.object.select_all(action='DESELECT')
    key('S',shift=True)
    yield .4
    assert ctx.window.as_pointer() in search._active
    for c in 'close group':
        key(c.upper() if c != ' ' else 'SPACE',unicode=c)
        yield .05
    op=search._active[ctx.window.as_pointer()]
    assert search.results(op.query)==['skp.exit_edit_context']
    key('RET')
    yield .2
    assert search._active and ctx.mode=='OBJECT'
    with viewport():
        scale,x,top,width,row=op.geometry()
        point=(int(ctx.region.x+x+10),int(ctx.region.y+top-row*1.5))
    yield from click(point)
    assert search._active and ctx.mode=='OBJECT'
    key('ESC')
    yield .2
    for c in 'line':
        key(c.upper(),unicode=c)
        yield .1
    op=search._active[ctx.window.as_pointer()]
    assert op.query=='line',op.query
    assert search.results(op.query)==['line']
    with viewport():
        bpy.ops.wm.redraw_timer(type='DRAW_WIN_SWAP',iterations=1)
        bpy.ops.screen.screenshot(filepath='/tmp/blskp-search.png')
    key('ESC')
    yield .2
    assert op.query=='' and search._active
    key('ESC')
    yield .2
    assert not search._active
    assert before==[(o.name,len(o.data.vertices),len(o.data.edges)) for o in (outer,inner,other)]
    with viewport():
        toolbar.run(ctx,'skp.search_commands')
    yield .3
    for c in 'line':
        key(c.upper(),unicode=c)
        yield .1
    key('RET')
    yield .4
    assert ctx.scene.skp.active_tool=='LINE' and not search._active
    with viewport():
        bpy.ops.skp.tool_select()
        toolbar.run(ctx,'skp.search_commands')
    yield .3
    for c in 'zzzz':
        key('Z',unicode=c)
        yield .1
    assert not search.results('zzzz')
    key('RET')
    yield .2
    assert search._active
    key('ESC')
    yield .2
    key('ESC')
    yield .2
    assert not search._active
    addon.unregister()
    print('PASS search shortcut, filter, two Esc, execute, no results',flush=True)


steps=run()
def tick():
    try:
        return next(steps)
    except StopIteration:
        pass
    except Exception:
        traceback.print_exc()
    bpy.ops.wm.quit_blender()


bpy.app.timers.register(tick,first_interval=0.8)
