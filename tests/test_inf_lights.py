# Additional safety checks for the isolation revision, outside the distributed package.
from pathlib import Path
import sys
import bpy
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import blenderskp as addon

assert bpy.app.background
addon.register()
ctx=bpy.context
s=ctx.scene
# A matching name is not ownership.
world=bpy.data.worlds.new('SKP_ShadowWorld')
s.world=world
sun=bpy.data.objects.new('SKP_Sun',bpy.data.lights.new('TestSun','SUN'))
s.collection.objects.link(sun)
sun.data.energy=17
for existing in (False,True):
    if existing:
        sun['skp_managed_sun']=True
    names=set(bpy.data.objects.keys())
    worlds=set(bpy.data.worlds.keys())
    lights=set(bpy.data.lights.keys())
    prior=(tuple(sun.rotation_euler),sun.data.energy,sun.data.angle,sun.data.use_shadow)
    addon.mode_manager.activate_sketchup_mode(ctx)
    for enabled in (True,False,True):
        s.skp.shadows_enabled=enabled
        if enabled:
            assert s.world!=world and s.world.get('skp_managed_world')
        else:
            assert s.world==world
            assert set(bpy.data.objects.keys())==names
            assert sun.data.energy==17
    addon.mode_manager.deactivate_sketchup_mode(ctx)
    assert s.world==world and not world.get('skp_managed_world')
    assert set(bpy.data.objects.keys())==names
    assert set(bpy.data.worlds.keys())==worlds
    assert set(bpy.data.lights.keys())==lights
    assert prior==(tuple(sun.rotation_euler),sun.data.energy,sun.data.angle,sun.data.use_shadow)
    print('PASS native world and sun, previously managed:',existing)
addon.unregister()
