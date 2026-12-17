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
    yield from click(xy)
    print('ROOT HIT',ctx.active_object.name,flush=True)
    assert ctx.active_object==outer and ctx.mode=='OBJECT'
    yield from click(xy)
    assert ctx.edit_object==outer
    snapshot('enter-group')
    assert outer.data.total_face_sel == 0
    print('PASS outer entered',flush=True)
    yield 0.55
    yield from click(xy)
    assert ctx.edit_object==outer
    yield from click(xy)
    assert ctx.edit_object==inner
    snapshot('enter-component')
    assert inner.data.total_face_sel == 0
    print('PASS nested entered',flush=True)
    yield 0.5
    with viewport():
        toolbar.run(ctx,'hide_similar_components')
    yield 0.35
    assert not visible(other) and visible(outer) and visible(inner)
    with viewport():
        toolbar.run(ctx,'hide_rest_of_model')
    yield 0.35
    assert not visible(outer) and not visible(other) and visible(inner)
    assert not visible(hidden)
    with viewport():
        bpy.ops.wm.redraw_timer(type='DRAW_WIN_SWAP',iterations=1)
        if '--screenshot' in sys.argv:
            bpy.ops.screen.screenshot(filepath=sys.argv[sys.argv.index('--screenshot')+1])
    with viewport():
        bpy.ops.skp.tool_line('INVOKE_REGION_WIN')
    yield 0.25
    yield from click(xy)
    for _ in range(2):
        yield from esc(xy)
        assert ctx.scene.skp.active_tool == 'LINE' and ctx.edit_object == inner
    for value in ('PRESS','RELEASE'):
        ctx.window.event_simulate(type='SPACE',value=value,x=xy[0],y=xy[1])
    yield 0.3
    assert ctx.scene.skp.active_tool == 'SELECT' and ctx.edit_object == inner
    print('PASS Line Esc twice, Space returns to Select', flush=True)
    yield from click(xy)
    assert inner.data.total_face_sel == 1
    yield from esc(xy)
    snapshot('esc')
    assert outer.data.total_face_sel == 0
    print('ESC',ctx.edit_object, visible(outer),visible(inner),visible(other),flush=True)
    assert ctx.active_object == outer and not inner.select_get()
    assert ctx.edit_object==outer and visible(outer) and visible(inner) and not visible(other)
    with viewport():
        toolbar.run(ctx,'skp.exit_edit_context')
    yield 0.35
    assert ctx.mode=='OBJECT' and visible(other) and not visible(hidden)
    assert not ctx.selected_objects
    snapshot('menu')
    print('PASS ESC and menu restore visibility and selection',flush=True)
    with viewport():
        toolbar.run(ctx,'hide_rest_of_model')
        toolbar.run(ctx,'hide_similar_components')
    yield 0.5
    yield from click(xy)
    yield from click(xy)
    assert ctx.edit_object==outer
    yield 0.55
    yield from click(xy)
    yield from click(xy)
    assert ctx.edit_object==inner
    yield from click(blank)
    snapshot('outside-parent')
    assert ctx.edit_object==outer
    yield from click(blank)
    assert ctx.mode=='OBJECT'
    assert not ctx.selected_objects
    snapshot('outside-root')
    print('PASS outside clicks return one level at a time',flush=True)
    # Select an inner container once, then leave without entering it.
    yield 0.5
    yield from click(xy)
    yield from click(xy)
    yield 0.5
    yield from click(xy)
    yield from esc(xy)
    assert ctx.mode=='OBJECT' and not ctx.selected_objects
    yield 0.5
    yield from click(xy)
    yield from click(xy)
    assert ctx.edit_object==outer
    with viewport():
        toolbar.run(ctx,'hide_rest_of_model')
    yield 0.3
    assert not visible(other)
    with viewport():
        bpy.ops.skp.switch_to_blender_workspace()
    yield 0.6
    assert visible(other) and not visible(hidden)
    assert not addon.tools.edit_context._local_views
    print('PASS native workspace exit during isolation',flush=True)
    addon.unregister()
    print('PASS CTX',flush=True)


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
