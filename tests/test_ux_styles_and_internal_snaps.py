"""Regression tests for Ground/Sky colors, Default Tray/Styles & Menubar clicks, and Internal Line Snaps.

Runs cleanly in both headless (unit tests) and GUI (18-viewpoint 3D snap matrix) modes.
"""

import math
import os
import sys
from types import SimpleNamespace

import bpy
from mathutils import Euler, Vector

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO not in sys.path:
    sys.path.insert(0, REPO)

import blenderskp
from blenderskp.tools import cad_geometry as cad
from blenderskp.tools import inference, tool_navigation
from blenderskp.ui import toolbar, tray_overlay


def _reset_scene():
    if bpy.app.background:
        bpy.ops.wm.read_factory_settings(use_empty=True)
    else:
        for o in list(bpy.data.objects):
            bpy.data.objects.remove(o, do_unlink=True)
    bpy.context.preferences.use_preferences_save = False


def test_ground_sky_srgb_defaults():
    print("--- Test 1: Bright SketchUp 2021 sRGB Ground & Sky Defaults ---")
    _reset_scene()
    skp = bpy.context.scene.skp
    prop_g = skp.bl_rna.properties["ground_color"]
    prop_s = skp.bl_rna.properties["sky_color"]
    assert prop_g.subtype == 'COLOR_GAMMA', f"ground_color must be COLOR_GAMMA, got {prop_g.subtype}"
    assert prop_s.subtype == 'COLOR_GAMMA', f"sky_color must be COLOR_GAMMA, got {prop_s.subtype}"
    # Bright light architectural ground (> 0.80 brightness, not dark 0.52 grey!)
    assert min(skp.ground_color) > 0.80, f"ground_color too dark: {tuple(skp.ground_color)}"
    assert skp.sky_color[2] > 0.90, f"sky_color not bright sky blue: {tuple(skp.sky_color)}"
    print("  [PASS] Bright COLOR_GAMMA ground & sky defaults verified!")


def test_orbit_pole_recovery_zero_trap():
    print("--- Test 2: Orbit Z-Up Pole Clamp & Full Recovery (Zero Trap) ---")
    class _FakeRV3D:
        def __init__(self, tilt_deg=60.0, yaw_deg=38.0):
            self.view_rotation = Euler((math.radians(tilt_deg), 0.0, math.radians(yaw_deg)), 'XYZ').to_quaternion()
            self.view_location = Vector((1.0, 2.0, 0.5))

    def _tilt(rv):
        cz = rv.view_rotation @ Vector((0.0, 0.0, 1.0))
        return math.degrees(math.acos(max(-1.0, min(1.0, cz.z))))

    def _roll_err(rv):
        return abs((rv.view_rotation @ Vector((1.0, 0.0, 0.0))).z)

    rv = _FakeRV3D(60.0, 38.0)
    pivot = Vector((0.0, 0.0, 0.0))

    # Drag aggressively downward (dy > 0) past 180 deg -> must clamp near bottom pole without flipping
    for _ in range(40):
        tool_navigation._apply_orbit_step(rv, 5.0, 20.0, pivot, free_roll=False)
    assert 178.0 < _tilt(rv) < 180.0, f"Expected bottom pole clamp, got {_tilt(rv)}"
    assert _roll_err(rv) < 1e-5, f"Unexpected roll drift at bottom pole: {_roll_err(rv)}"

    # Drag back up (dy < 0) -> must smoothly escape bottom pole all the way to top pole!
    for _ in range(45):
        tool_navigation._apply_orbit_step(rv, -5.0, -20.0, pivot, free_roll=False)
    assert 0.0 < _tilt(rv) < 2.0, f"Camera remained trapped instead of returning to top: {_tilt(rv)}"
    assert _roll_err(rv) < 1e-5, f"Unexpected roll drift at top pole: {_roll_err(rv)}"

    # Exact symmetric round-trip from 60 deg
    rv2 = _FakeRV3D(60.0, 38.0)
    for _ in range(10):
        tool_navigation._apply_orbit_step(rv2, 0.0, 12.0, pivot, free_roll=False)
    for _ in range(10):
        tool_navigation._apply_orbit_step(rv2, 0.0, -12.0, pivot, free_roll=False)
    assert abs(_tilt(rv2) - 60.0) < 1e-3, f"Round-trip tilt drift: {_tilt(rv2)}"
    print("  [PASS] Orbit Z-up pole clamping & recovery verified!")


def test_tray_and_menubar_click_state_machine():
    print("--- Test 3: Default Tray Styles & Click-Release / Double-Click Immunity ---")
    _reset_scene()
    ctx = bpy.context
    skp = ctx.scene.skp

    # Synthetic context/region/window stub for pure state-machine verification
    class _DummyArea:
        def __init__(self):
            self.redraws = 0
        def tag_redraw(self):
            self.redraws += 1

    class _DummyWin:
        def as_pointer(self):
            return 999999

    dummy_ctx = SimpleNamespace(
        window=_DummyWin(),
        region=SimpleNamespace(width=1280, height=720, type='WINDOW'),
        area=_DummyArea(),
        scene=ctx.scene,
        preferences=ctx.preferences,
    )
    tray_overlay.reset_trays()
    st = tray_overlay._state(dummy_ctx)
    # Seed hits manually to test exact press -> release -> double_click semantics
    # Panel action ('panel', 'styles') at (1050..1250, 300..320)
    # Style preset ('style_preset', 'MONOCHROME') at (1050..1250, 340..360)
    # Toggle ('toggle', 'Styles') at (1050..1250, 380..400)
    st.hits = [
        (1050, 300, 1250, 320, ('panel', 'styles')),
        (1050, 340, 1250, 360, ('style_preset', 'MONOCHROME')),
        (1050, 380, 1250, 400, ('toggle', 'Styles')),
    ]

    def _ev(etype, val, x, y):
        return SimpleNamespace(type=etype, value=val, mouse_region_x=x, mouse_region_y=y, ctrl=False, alt=False, shift=False)

    # 1. PRESS on style_preset does NOT mutate yet; RELEASE on same item mutates!
    assert skp.style_preset == 'ARCHITECTURAL'
    assert tray_overlay.handle_tray(dummy_ctx, _ev('LEFTMOUSE', 'PRESS', 1100, 350), 1.0, 27, 661)
    assert skp.style_preset == 'ARCHITECTURAL', "Action must NOT fire prematurely on PRESS!"
    assert st.pressed_action == ('style_preset', 'MONOCHROME')
    assert tray_overlay.handle_tray(dummy_ctx, _ev('LEFTMOUSE', 'RELEASE', 1100, 350), 1.0, 27, 661)
    assert skp.style_preset == 'MONOCHROME', "Action must execute cleanly on RELEASE!"

    # 2. Slide off before RELEASE cancels click cleanly (no ghost action!)
    assert tray_overlay.handle_tray(dummy_ctx, _ev('LEFTMOUSE', 'PRESS', 1100, 390), 1.0, 27, 661)
    assert 'Styles' not in st.expanded
    assert tray_overlay.handle_tray(dummy_ctx, _ev('LEFTMOUSE', 'RELEASE', 1100, 350), 1.0, 27, 661)
    assert 'Styles' not in st.expanded, "Releasing on a different item must cancel the press!"

    # 3. DOUBLE_CLICK inside tray NEVER double-toggles a section!
    assert tray_overlay.handle_tray(dummy_ctx, _ev('LEFTMOUSE', 'PRESS', 1100, 390), 1.0, 27, 661)
    assert tray_overlay.handle_tray(dummy_ctx, _ev('LEFTMOUSE', 'RELEASE', 1100, 390), 1.0, 27, 661)
    assert 'Styles' in st.expanded
    assert tray_overlay.handle_tray(dummy_ctx, _ev('LEFTMOUSE', 'DOUBLE_CLICK', 1100, 390), 1.0, 27, 661)
    assert 'Styles' in st.expanded, "DOUBLE_CLICK must never double-toggle a tray section!"

    # 4. Panel popover trigger ('panel', 'styles') does NOT fire on PRESS (prevents opening under cursor while LMB down!)
    called_panels = []
    orig_action = tray_overlay._action
    try:
        def _spy(c, s, act):
            if act[0] == 'panel':
                called_panels.append(act)
            else:
                orig_action(c, s, act)
        tray_overlay._action = _spy
        tray_overlay.handle_tray(dummy_ctx, _ev('LEFTMOUSE', 'PRESS', 1100, 310), 1.0, 27, 661)
        assert called_panels == [], "wm.call_panel MUST NOT fire on PRESS!"
        tray_overlay.handle_tray(dummy_ctx, _ev('LEFTMOUSE', 'RELEASE', 1100, 310), 1.0, 27, 661)
        assert called_panels == [('panel', 'styles')], "wm.call_panel must fire cleanly on RELEASE!"
    finally:
        tray_overlay._action = orig_action
        tray_overlay.reset_trays()

    print("  [PASS] Tray press-release, cancel-on-slide, inline Styles & DOUBLE_CLICK immunity verified!")


def test_internal_line_snaps_gui():
    """Run 18-viewpoint 3D snap matrix on split internal lines, floating L2c lines, and wall occlusion."""
    if bpy.app.background:
        print("--- Test 4: Internal Line Snaps (skipped in headless; runs in GUI mode) ---")
        return

    print("--- Test 4 (GUI): 18-Viewpoint Internal Line Snaps (Endpoint / Midpoint / On Edge) ---")
    from bpy_extras import view3d_utils

    ctx = bpy.context
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)

    area = next(a for a in ctx.window.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    rv3d = area.spaces.active.region_3d
    rv3d.view_perspective = 'PERSP'

    with ctx.temp_override(area=area, region=region):
        # A. Rectangle 4x4 on z=0 (shifted off Origin!) + middle split line (4,2,0) -> (4,6,0)
        obj = cad.add_polygon_face(ctx, [Vector((2, 2, 0)), Vector((6, 2, 0)), Vector((6, 6, 0)), Vector((2, 6, 0))])
        obj, closed = cad.add_line_segment(ctx, Vector((4, 2, 0)), Vector((4, 6, 0)), preferred_obj=obj)
        assert closed is True and len(obj.data.polygons) == 2

        # B. Floating / partial L2c internal line (0 faces) inside a second 4x4 rectangle
        obj_fl = cad.add_polygon_face(ctx, [Vector((10, 2, 0)), Vector((14, 2, 0)), Vector((14, 6, 0)), Vector((10, 6, 0))])
        obj_fl, closed_fl = cad.add_line_segment(ctx, Vector((11, 3, 0)), Vector((13, 5, 0)), preferred_obj=obj_fl)
        assert closed_fl is False and len(obj_fl.data.polygons) == 1

        # C. Solid opaque 3D cube (x in [-6..-2], y in [2..6], z in [0..4]) to verify TRUE occlusion still works!
        obj_box = cad.add_polygon_face(ctx, [Vector((-6, 2, 0)), Vector((-2, 2, 0)), Vector((-2, 6, 0)), Vector((-6, 6, 0))])
        assert cad.pushpull_face(obj_box, 0, -4.0)

    # 18 viewpoints across shallow to steep grazing angles (15..82 deg) and near to far distances (4..20m)
    for tilt in (15, 35, 55, 65, 75, 82):
        for dist in (4.0, 10.0, 20.0):
            # A. Split internal line: Endpoint, Midpoint, On Edge must ALL hit 100% (18/18)!
            rv3d.view_location = Vector((4.0, 4.0, 0.0))
            rv3d.view_distance = dist
            rv3d.view_rotation = Euler((math.radians(tilt), 0.0, math.radians(38.0)), 'XYZ').to_quaternion()
            rv3d.update()
            ctx.view_layer.update()
            with ctx.temp_override(area=area, region=region):
                for want, pt in (
                    ('ENDPOINT', Vector((4.0, 2.0, 0.0))),
                    ('ENDPOINT', Vector((4.0, 6.0, 0.0))),
                    ('MIDPOINT', Vector((4.0, 4.0, 0.0))),
                    ('EDGE', Vector((4.0, 3.0, 0.0))),
                ):
                    xy = view3d_utils.location_3d_to_region_2d(region, rv3d, pt)
                    assert xy is not None
                    snap = inference._find_screen_snap(ctx, (xy.x, xy.y))
                    assert snap is not None and snap.kind == want, (
                        f"Split internal line failed at tilt={tilt}, dist={dist}: want={want}, got={snap}"
                    )

            # B. Floating L2c internal line: Endpoint, Midpoint, On Edge must ALL hit 100% (18/18)!
            rv3d.view_location = Vector((12.0, 4.0, 0.0))
            rv3d.update()
            ctx.view_layer.update()
            with ctx.temp_override(area=area, region=region):
                for want, pt in (
                    ('ENDPOINT', Vector((11.0, 3.0, 0.0))),
                    ('MIDPOINT', Vector((12.0, 4.0, 0.0))),
                    ('EDGE', Vector((11.5, 3.5, 0.0))),
                ):
                    xy = view3d_utils.location_3d_to_region_2d(region, rv3d, pt)
                    assert xy is not None
                    snap = inference._find_screen_snap(ctx, (xy.x, xy.y))
                    assert snap is not None and snap.kind == want, (
                        f"Floating internal line failed at tilt={tilt}, dist={dist}: want={want}, got={snap}"
                    )

    # C. True occlusion check: bottom-back vertex (-6, 6, 0) behind opaque 4x4x4 cube from front-south view (-Y)
    rv3d.view_location = Vector((-4.0, 4.0, 2.0))
    rv3d.view_distance = 12.0
    rv3d.view_rotation = Euler((math.radians(70.0), 0.0, math.radians(15.0)), 'XYZ').to_quaternion()
    rv3d.update()
    ctx.view_layer.update()
    with ctx.temp_override(area=area, region=region):
        hidden_pt = Vector((-4.0, 6.0, 0.5))  # inside/behind cube back face
        back_corner = Vector((-6.0, 6.0, 0.0))
        xy_back = view3d_utils.location_3d_to_region_2d(region, rv3d, back_corner)
        snap_back = inference._find_screen_snap(ctx, (xy_back.x, xy_back.y))
        assert snap_back is None or (snap_back.point - back_corner).length > 0.1, (
            f"Truly occluded back corner behind solid cube should NOT snap! Got {snap_back}"
        )

    print("  [PASS] 18/18 viewpoints for split & floating internal lines + true wall occlusion verified!")


def main():
    blenderskp.register()
    if bpy.app.background:
        try:
            test_ground_sky_srgb_defaults()
            test_orbit_pole_recovery_zero_trap()
            test_tray_and_menubar_click_state_machine()
            print("PASS: UX, STYLES, ORBIT & INTERNAL SNAPS (HEADLESS)")
        finally:
            blenderskp.unregister()
    else:
        def _run_gui():
            try:
                test_ground_sky_srgb_defaults()
                test_orbit_pole_recovery_zero_trap()
                test_tray_and_menubar_click_state_machine()
                test_internal_line_snaps_gui()
                print("PASS: UX, STYLES, ORBIT & INTERNAL SNAPS (GUI)")
            except Exception:
                import traceback
                traceback.print_exc()
                sys.exit(1)
            finally:
                blenderskp.unregister()
            bpy.ops.wm.quit_blender()
            return None
        bpy.app.timers.register(_run_gui, first_interval=0.5)


if __name__ == "__main__":
    main()
