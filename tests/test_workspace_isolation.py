"""Run in a disposable graphical Blender with --factory-startup --python-exit-code 1."""
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import bpy
from bpy_extras.view3d_utils import location_3d_to_region_2d
from mathutils import Vector, Quaternion

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import blenderskp as addon
from blenderskp.tools import inference
from blenderskp.ui import default_tray

ctx = bpy.context
assert not bpy.app.background
ctx.preferences.use_preferences_save = False


def viewport(window):
    area = next(a for a in window.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    return ctx.temp_override(window=window, area=area, region=region)


def tray():
    layout = MagicMock()
    for panel in default_tray.CLASSES:
        if issubclass(panel, bpy.types.Panel):
            panel.draw(SimpleNamespace(layout=layout), ctx)
    assert layout.method_calls


def check_snap():
    view = ctx.region_data
    view.view_rotation = Quaternion()
    view.view_location = Vector()
    view.view_distance = 8
    view.view_perspective = 'PERSP'
    view.update()
    data = bpy.data.meshes.new('Segment')
    data.from_pydata([(-2,1,0), (2,1,2)], [(0,1)], [])
    obj = bpy.data.objects.new('Segment', data)
    ctx.collection.objects.link(obj)
    ctx.view_layer.update()
    point = Vector((-1,1,0.5))
    xy = location_3d_to_region_2d(ctx.region, view, point)
    hit = inference._find_screen_snap(ctx, xy)
    assert hit and hit.kind == 'EDGE' and (hit.point-point).length < 1e-4, hit
    bpy.ops.mesh.primitive_plane_add(size=8, location=(0,0,3))
    ctx.view_layer.update()
    assert inference._find_screen_snap(ctx, xy) is None
    # A long edge on a mesh above the brute-force threshold.
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=2, y_subdivisions=2100, size=4, location=(0,0,4))
    ctx.view_layer.update()
    assert len(ctx.object.data.vertices) > 4000
    point = Vector((0.6,0,4))
    xy = location_3d_to_region_2d(ctx.region, view, point)
    hit = inference._find_screen_snap(ctx, xy)
    assert hit and hit.kind == 'EDGE' and (hit.point-point).length < 0.005, hit


def clicks(window):
    with viewport(window):
        bpy.ops.mesh.primitive_cube_add(size=2, location=(0,0,5))
        obj = ctx.object
        obj["skp_is_group"] = True
        bpy.ops.object.select_all(action='DESELECT')
        bpy.ops.skp.tool_select()
        x = ctx.region.x + ctx.region.width // 2
        y = ctx.region.y + ctx.region.height // 2
    yield
    window.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=y)
    for count in range(1, 4):
        for value in ('PRESS', 'RELEASE'):
            window.event_simulate(type='LEFTMOUSE', value=value, x=x, y=y)
        yield 0.1
        with viewport(window):
            if count == 1:
                assert obj.select_get(), count
            if count > 1:
                assert obj.mode == 'EDIT', count
                assert obj.data.total_face_sel == (1 if count == 2 else 6), (count, obj.data.total_face_sel)
    with viewport(window):
        bpy.ops.object.mode_set(mode='OBJECT')
    print('PASS clicks', flush=True)


def run():
    addon.register()
    native = ctx.window
    bpy.ops.wm.window_new_main()
    yield
    skp = next(w for w in ctx.window_manager.windows if w != native)
    skp.workspace = bpy.data.workspaces['Modeling']
    yield
    assert skp.workspace != native.workspace
    skp.workspace.name = 'SketchUp'
    addon.mode_manager._on_workspace_changed()
    yield
    for window, expected in ((native, False), (skp, True)):
        with viewport(window):
            assert addon.mode_manager.is_sketchup_context(ctx) == expected
            assert bpy.ops.skp.select_click.poll() == expected
            assert bpy.ops.skp.tool_line.poll() == expected, window.workspace.name
    with viewport(skp):
        if ctx.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        bpy.ops.object.select_all(action='SELECT')
        bpy.ops.object.delete()
        tray()
        check_snap()
        ctx.scene.skp.active_material = bpy.data.materials.new('Test')
        tray()
        bpy.ops.object.mode_set(mode='EDIT')
        tray()
        bpy.ops.object.mode_set(mode='OBJECT')
    if '--enable-event-simulate' in sys.argv:
        yield from clicks(skp)
    print('PASS windows, tray and snap', flush=True)
    addon.unregister()
    assert not hasattr(ctx.window_manager, 'skp')
    assert addon._on_load_post not in bpy.app.handlers.load_post
    addon.register()
    assert bpy.app.handlers.load_post.count(addon._on_load_post) == 1
    assert ctx.window_manager.skp.sketchup_mode, 'enable missed second window'
    with tempfile.TemporaryDirectory() as tmp:
        filename = str(Path(tmp) / 'test.blend')
        bpy.ops.wm.save_as_mainfile(filepath=filename, copy=True)
        bpy.ops.wm.open_mainfile(filepath=filename)
        yield
        assert ctx.window_manager.skp.sketchup_mode, 'load_post missed second window'
        addon.unregister()
    print('PASS lifecycle', flush=True)


steps = run()


def tick():
    try:
        return next(steps) or 0.5
    except StopIteration:
        pass
    except Exception:
        import traceback
        traceback.print_exc()
        sys.stderr.flush()
        sys.exit(1)
    bpy.ops.wm.quit_blender()


bpy.app.timers.register(tick, first_interval=1, persistent=True)
