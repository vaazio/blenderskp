"""INF-04/05. Run with --factory-startup --enable-event-simulate in a disposable GUI."""
import sys
import traceback
from pathlib import Path
import bpy
from mathutils import Vector
from bpy_extras.view3d_utils import location_3d_to_region_2d

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import blenderskp as addon

c = bpy.context
wm = c.window_manager
c.preferences.use_preferences_save = False
assert not bpy.app.background and '--enable-event-simulate' in sys.argv
issues = []


def check(name, value, expected):
    if value != expected:
        issues.append(name)
        print('FAIL', name, str(value)[:300], 'expected', str(expected)[:300], flush=True)


def viewport(w):
    area = max((a for a in w.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width*a.height)
    region = next(r for r in area.regions if r.type == 'WINDOW')
    return c.temp_override(window=w, area=area, region=region)


def prefs():
    keys = sorted((km.name, k.idname, k.type, k.value, k.shift, k.ctrl, k.alt, k.active)
                  for km in wm.keyconfigs.addon.keymaps for k in km.keymap_items)
    theme = c.preferences.themes[0].view_3d
    return (tuple(theme.vertex), tuple(theme.edge_select), tuple(theme.face_select),
            c.preferences.inputs.use_zoom_to_mouse, keys)


def scene_state():
    s = c.scene
    return (s.world.name if s.world else None, s.eevee.use_shadows, s.eevee.use_fast_gi,
            tuple(sorted((o.name,o.data.energy,o.hide_render,o.hide_viewport)
                         for o in s.objects if o.type=='LIGHT')),
            s.unit_settings.system, s.unit_settings.length_unit)


def view(w):
    with viewport(w):
        v = c.space_data
        return (w.workspace.name, w.screen.name, c.area.as_pointer(), w.screen.show_fullscreen,
                v.shading.type,v.shading.show_shadows,v.overlay.show_overlays,v.overlay.show_floor,
                v.show_region_toolbar,v.show_region_ui,tuple(v.region_3d.view_rotation),
                tuple(v.region_3d.view_location),v.region_3d.view_distance)


def mesh():
    me = bpy.data.objects['Cube'].data
    return ([tuple(v.co) for v in me.vertices], [tuple(p.vertices) for p in me.polygons])


def run():
    print('BLENDER',bpy.app.version_string,flush=True)
    w = c.window
    c.preferences.themes[0].view_3d.vertex = (0.15,0.27,0.41)
    km = wm.keyconfigs.addon.keymaps.new(name='3D View',space_type='VIEW_3D')
    km.keymap_items.new('view3d.view_all','F8','PRESS',ctrl=True)
    initial = prefs()
    native = view(w)
    for i in range(2):
        addon.register()
        check("native prefs",prefs(),initial)
        with viewport(w):
            assert not bpy.ops.skp.tool_line.poll()
            assert 'FINISHED' in bpy.ops.skp.setup_sketchup_workspace()
        yield 0.8
        with viewport(w):
            assert bpy.ops.skp.tool_line.poll()
            bindings = [k.idname for _, k in addon.keymap_manager._ADDED_KEYMAPS]
            assert bindings.count("skp.select_click")==bindings.count("skp.context_menu")==1
            bpy.ops.skp.switch_to_blender_workspace()
        yield 0.6
        check('exit prefs',prefs(),initial)
        check('exit area',view(w),native)
        addon.unregister()
        yield 0.3
        check('unregister prefs',prefs(),initial)
        assert not hasattr(wm,'skp')
        print('CYCLE', i+1, 'issues',issues,flush=True)
    assert not issues,issues
    print('PASS INF-04',flush=True)
    addon.register()
    user_sun = bpy.data.objects.new('UserSun',bpy.data.lights.new('UserSun','SUN'))
    c.scene.collection.objects.link(user_sun)
    baseline = scene_state()
    for windows in (1,2):
        if windows==2:
            with viewport(w):
                bpy.ops.wm.window_new_main()
            yield 0.6
            target = next(x for x in wm.windows if x!=w)
            target.workspace = bpy.data.workspaces['Modeling']
            yield 0.5
        else:
            target = w
        origin = view(target)
        with viewport(target):
            bpy.ops.skp.setup_sketchup_workspace()
        yield 0.8
        with viewport(target):
            if c.mode!='OBJECT':
                bpy.ops.object.mode_set(mode='OBJECT')
            c.scene.skp.shadows_enabled = False
            c.scene.skp.shadows_enabled = True
            print('SHADOWS',windows,scene_state(),flush=True)
            if windows==1:
                assert c.scene.world.get('skp_managed_world')
            else:
                check('shared scene',scene_state(),baseline)
        if windows==2:
            check('native view during',view(w),native)
            with viewport(w):
                assert not bpy.ops.skp.tool_line.poll()
        with viewport(target):
            # Center the factory cube in the test viewport.
            c.region_data.view_location=(0,0,0)
            c.region_data.view_rotation = Vector((-4,5,-9)).to_track_quat('-Z','Y')
            c.region_data.view_perspective = 'PERSP'
            c.region_data.view_distance=8
            c.region_data.update()
        yield 0.5
        with viewport(target):
            # Start on the top face, then move along its projected normal.
            project = lambda z: location_3d_to_region_2d(c.region,c.region_data,Vector((0,0,z)))
            pt = project(1)
            delta = project(1.65) - pt
            hit, _, normal, _, obj = addon.tools.tool_pushpull._pick_face(c,pt)
            assert hit and obj.name == 'Cube' and normal.z>0.99
            x,y=c.region.x+round(pt.x),c.region.y+round(pt.y)
            print('TARGET', windows, x, y, tuple(delta),flush=True)
            before = mesh()
            assert 'RUNNING_MODAL' in bpy.ops.skp.tool_pushpull('INVOKE_REGION_WIN')
        for typ,val,dx,dy in [('MOUSEMOVE','NOTHING',0,0),('LEFTMOUSE','PRESS',0,0),
                              ('LEFTMOUSE','RELEASE',0,0),('MOUSEMOVE','NOTHING',round(delta.x),round(delta.y))]:
            target.event_simulate(type=typ,value=val,x=x+dx,y=y+dy)
            yield 0.3
        assert mesh()!=before,'missing live preview'
        print('LIVE PREVIEW',windows,flush=True)
        with viewport(target):
            bpy.ops.skp.switch_to_blender_workspace()
        yield 0.6
        check('mesh on exit',mesh(),before)
        check('origin',view(target),origin)
        check('native view after',view(w),native)
        check('scene after exit',scene_state(),baseline)
        check('shortcuts',prefs(),initial)
        print('EXIT',windows,scene_state(),issues,flush=True)
    addon.unregister()
    assert not issues,issues
    print('PASS INF-05',flush=True)


steps = run()
def tick():
    try:
        return next(steps)
    except StopIteration:
        pass
    except Exception:
        traceback.print_exc()
        sys.exit(1)
    bpy.ops.wm.quit_blender()


bpy.app.timers.register(tick,first_interval=0.8)
