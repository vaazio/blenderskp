"""Blender 5.3 headless & GUI verification suite for SketchUp 2027 UI Refresh,
64x64 Hybrid Icons + Overrides, Per-Tool Mini-Icon Cursors, #0001FF 8x8 Stipple Selection,
Overlay Isolation, and Exact Window (L->R) vs Crossing (R->L) Selection.

Run headless:
  flatpak run --env=BLENDER_USER_CONFIG=/tmp/skp27-h org.blender.Blender \
      -b --factory-startup --python-exit-code 1 --python tests/test_skp2027_ui_select_cursors.py

Run GUI (with screenshot):
  flatpak run --env=BLENDER_USER_CONFIG=/tmp/skp27-g org.blender.Blender \
      --factory-startup --enable-event-simulate --python-exit-code 1 \
      --python tests/test_skp2027_ui_select_cursors.py -- --screenshot /tmp/skp27.png
"""

from __future__ import annotations

import math
import sys
import traceback
from pathlib import Path

import bmesh
import bpy
from bpy_extras.view3d_utils import location_3d_to_region_2d
from mathutils import Euler, Vector

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import blenderskp  # noqa: E402
from blenderskp import cursors, icons, mode_manager, theme_manager, vcb  # noqa: E402
from blenderskp.tools import cad_geometry as cg  # noqa: E402
from blenderskp.tools import tool_select as sel  # noqa: E402


def _screenshot_path() -> str | None:
    if "--screenshot" in sys.argv:
        idx = sys.argv.index("--screenshot")
        if idx + 1 < len(sys.argv):
            return sys.argv[idx + 1]
    return None


def _reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    ctx = bpy.context
    ctx.preferences.use_preferences_save = False
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for m in list(bpy.data.meshes):
        bpy.data.meshes.remove(m)
    ctx.view_layer.update()
    return ctx


def run_headless():
    blenderskp.register()
    ctx = _reset_scene()

    # 1. 64x64 SketchUp 2027 vector icons render cleanly for all tools + new eyedropper/pan_closed
    icon_dir = icons.ensure_icon_files()
    for key in ('select', 'line', 'rectangle', 'circle', 'arc', 'pushpull', 'offset',
                'move', 'rotate', 'scale', 'tape', 'paint', 'followme', 'eraser',
                'orbit', 'pan', 'pan_closed', 'zoom', 'zoom_extents', 'eyedropper'):
        png = icon_dir / f"skp_{key}.png"
        assert png.is_file(), f"Missing generated PNG for {key}: {png}"
        img = bpy.data.images.load(str(png), check_existing=True)
        assert img.size[0] == 64 and img.size[1] == 64, (key, tuple(img.size))
    print("PASS [1/4] 64x64 SketchUp 2027 icons rendered for all 20 keys")

    # 2. Per-tool mini-icon cursor badge resolver (all tools + modifiers + MMB override)
    st = cursors.PointerState(in_canvas=True)
    assert cursors.resolve_cursor_badge('SELECT', st) == ('select', "")
    st.ctrl = True
    assert cursors.resolve_cursor_badge('SELECT', st) == ('select', "+")
    st.shift = True
    assert cursors.resolve_cursor_badge('SELECT', st) == ('select', "-")
    st.ctrl = False
    assert cursors.resolve_cursor_badge('SELECT', st) == ('select', "\u00b1")

    st = cursors.PointerState(in_canvas=True, alt=True)
    assert cursors.resolve_cursor_badge('PAINT', st) == ('eyedropper', "")
    st = cursors.PointerState(in_canvas=True, ctrl=True)
    assert cursors.resolve_cursor_badge('PAINT', st) == ('paint', "+")
    st = cursors.PointerState(in_canvas=True, ctrl=True, shift=True)
    assert cursors.resolve_cursor_badge('PAINT', st) == ('paint', "All")
    st = cursors.PointerState(in_canvas=True, shift=True)
    assert cursors.resolve_cursor_badge('PAINT', st) == ('paint', "Ctx")

    st = cursors.PointerState(in_canvas=True, orbit_dragging=True)
    assert cursors.resolve_cursor_badge('LINE', st) == ('orbit', "")
    st = cursors.PointerState(in_canvas=True, pan_dragging=True)
    assert cursors.resolve_cursor_badge('LINE', st) == ('pan_closed', "")
    print("PASS [2/4] Per-tool cursor mini-icon & modifier badge resolution")

    # 3. Overlay isolation (show_outline_selected & show_faces suppressed in SketchUp, restored on exit)
    area = next(a for a in ctx.screen.areas if a.type == 'VIEW_3D')
    v3d = area.spaces.active
    v3d.overlay.show_outline_selected = True
    v3d.overlay.show_faces = True

    mode_manager.activate_sketchup_mode(ctx)
    assert v3d.overlay.show_outline_selected is False, "Orange outline not suppressed!"
    assert v3d.overlay.show_faces is False, "Edit orange face tint not suppressed!"

    mode_manager.deactivate_sketchup_mode(ctx)
    assert v3d.overlay.show_outline_selected is True, "Orange outline not restored!"
    assert v3d.overlay.show_faces is True, "Edit orange face tint not restored!"
    print("PASS [3/4] Overlay isolation & lossless restore (show_outline_selected, show_faces)")

    # 4. Pure 2D point-in-polygon & face-hit-box math + flat-shading holed face guard
    sq = [(0.0, 0.0), (100.0, 0.0), (100.0, 100.0), (0.0, 100.0)]
    assert sel._pt_in_poly_2d(50.0, 50.0, sq) is True
    assert sel._pt_in_poly_2d(150.0, 50.0, sq) is False
    # Box strictly inside face (0 verts, 0 edges): Window=False, Crossing=True
    assert sel._face_2d_hit_box(sq, 40.0, 40.0, 60.0, 60.0, is_crossing=False) is False
    assert sel._face_2d_hit_box(sq, 40.0, 40.0, 60.0, 60.0, is_crossing=True) is True
    # Flat-shading guard on holed wall rebuilt via _rebuild_holed_virtual_face
    bm = bmesh.new()
    ov = [bm.verts.new(p) for p in [(0, 0, 0), (4, 0, 0), (4, 4, 0), (0, 4, 0)]]
    hv = [bm.verts.new(p) for p in [(1, 1, 0), (3, 1, 0), (3, 3, 0), (1, 3, 0)]]
    faces = cg._rebuild_holed_virtual_face(bm, ov, [hv], Vector((0, 0, 1)), 0)
    assert len(faces) >= 2 and all(not f.smooth for f in faces), "Holed flat face must stay smooth=False!"
    bm.free()
    print("PASS [4/4] 2D polygon Crossing math & holed flat-shading guard")

    blenderskp.unregister()
    print("ALL HEADLESS SKETCHUP 2027 TESTS PASSED!")


def run_gui():
    ctx = bpy.context
    ctx.preferences.use_preferences_save = False
    win = ctx.window
    win.workspace.name = 'SketchUp'
    blenderskp.register()
    mode_manager.activate_sketchup_mode(ctx)

    def _live_vp():
        a = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
        r = next(r for r in a.regions if r.type == 'WINDOW')
        return a, r

    def vp():
        a, r = _live_vp()
        return ctx.temp_override(window=win, area=a, region=r)

    yield
    with vp():
        area, region = _live_vp()
        v3d = area.spaces.active
        assert v3d.overlay.show_outline_selected is False
        assert v3d.overlay.show_faces is False
        # Verify GPU stipple shader compiles cleanly in live OpenGL/Vulkan context
        sh = vcb._skp_stipple_shader()
        assert sh is not None

        # Clear default scene
        bpy.ops.object.select_all(action='SELECT')
        bpy.ops.object.delete()

        # Setup orthographic top-down camera looking straight down -Z for pixel-exact selection geometry tests
        rv3d = ctx.region_data
        rv3d.view_rotation = Euler((0.0, 0.0, 0.0), 'XYZ').to_quaternion()
        rv3d.view_location = Vector((0.0, 0.0, 0.0))
        rv3d.view_distance = 12.0
        rv3d.view_perspective = 'ORTHO'
        rv3d.update()

        # Create 2x2m LOOSE square face centered at (0, 0, 0): verts (-1,-1,0), (1,-1,0), (1,1,0), (-1,1,0)
        me = bpy.data.meshes.new("LooseSquare")
        me.from_pydata([(-1, -1, 0), (1, -1, 0), (1, 1, 0), (-1, 1, 0)], [], [(0, 1, 2, 3)])
        me.update()
        sq_obj = bpy.data.objects.new("LooseSquare", me)
        sq_obj["skp_is_loose"] = True
        ctx.collection.objects.link(sq_obj)
        ctx.view_layer.update()
    yield

    # === TEST A: All 5 SketchUp 2027 PickHelper#window_pick loose-geometry cases (Object Mode LOOSE) ===
    with vp():
        area, region = _live_vp()
        rv3d = ctx.region_data
        p0 = location_3d_to_region_2d(region, rv3d, Vector((-1, -1, 0)))
        p1 = location_3d_to_region_2d(region, rv3d, Vector((1, -1, 0)))
        p2 = location_3d_to_region_2d(region, rv3d, Vector((1, 1, 0)))
        p3 = location_3d_to_region_2d(region, rv3d, Vector((-1, 1, 0)))
        pc = location_3d_to_region_2d(region, rv3d, Vector((0, 0, 0)))
        assert all(p is not None for p in (p0, p1, p2, p3, pc))

        def counts():
            return (
                sum(1 for p in sq_obj.data.polygons if p.select),
                sum(1 for e in sq_obj.data.edges if e.select),
            )

        # Case 1: Window (L -> R) enclosing ONLY bottom edge p0..p1 (and partial face) -> 0 faces, 1 edge!
        sel.apply_box_selection(ctx, p0.x - 10, p0.y - 10, p1.x + 10, pc.y)
        assert counts() == (0, 1), f"Window 1-edge failed: got {counts()}, expected (0, 1)"

        # Case 2: Window (L -> R) enclosing full square -> 1 face, 4 edges!
        sel.apply_box_selection(ctx, p0.x - 15, p0.y - 15, p2.x + 15, p2.y + 15)
        assert counts() == (1, 4), f"Window full face failed: got {counts()}, expected (1, 4)"

        # Case 3: Crossing (R -> L) STRICTLY INSIDE face interior (0 verts, 0 edges touched) -> 1 face, 0 edges!
        sel.apply_box_selection(ctx, pc.x + 15, pc.y + 15, pc.x - 15, pc.y - 15)
        assert counts() == (1, 0), f"Crossing interior failed: got {counts()}, expected (1, 0)"

        # Case 4: Crossing (R -> L) crossing middle of bottom edge ONLY (0 verts inside) -> 1 face, 1 edge!
        sel.apply_box_selection(ctx, pc.x + 10, p0.y + 15, pc.x - 10, p0.y - 15)
        assert counts() == (1, 1), f"Crossing 1-edge failed: got {counts()}, expected (1, 1)"

        # Case 5: Crossing (R -> L) enclosing ONLY 1 corner vertex p0 -> 1 face, 2 incident edges!
        sel.apply_box_selection(ctx, p0.x + 15, p0.y + 15, p0.x - 15, p0.y - 15)
        assert counts() == (1, 2), f"Crossing 1-corner failed: got {counts()}, expected (1, 2)"

    print("PASS GUI [A] All 5 SketchUp 2027 Window vs Crossing loose-geometry cases (Object Mode)", flush=True)

    # === TEST B: Same 5 cases in Edit Mode ===
    with vp():
        bpy.ops.object.select_all(action='DESELECT')
        sq_obj.select_set(True)
        ctx.view_layer.objects.active = sq_obj
        bpy.ops.object.mode_set(mode='EDIT')

        def e_counts():
            bm = bmesh.from_edit_mesh(sq_obj.data)
            return (sum(1 for f in bm.faces if f.select), sum(1 for e in bm.edges if e.select))

        sel.apply_box_selection(ctx, p0.x - 10, p0.y - 10, p1.x + 10, pc.y)
        assert e_counts() == (0, 1), f"Edit Window 1-edge failed: {e_counts()}"
        sel.apply_box_selection(ctx, pc.x + 15, pc.y + 15, pc.x - 15, pc.y - 15)
        assert e_counts() == (1, 0), f"Edit Crossing interior failed: {e_counts()}"
        sel.apply_box_selection(ctx, pc.x + 10, p0.y + 15, pc.x - 10, p0.y - 15)
        assert e_counts() == (1, 1), f"Edit Crossing 1-edge failed: {e_counts()}"
        sel.apply_box_selection(ctx, p0.x + 15, p0.y + 15, p0.x - 15, p0.y - 15)
        assert e_counts() == (1, 2), f"Edit Crossing 1-corner failed: {e_counts()}"
        bpy.ops.object.mode_set(mode='OBJECT')
    print("PASS GUI [B] All SketchUp 2027 Window vs Crossing cases in Edit Mode", flush=True)

    # === TEST C: Closed L-shaped Group empty AABB corner rejection vs real geometry Crossing ===
    with vp():
        bpy.data.objects.remove(sq_obj, do_unlink=True)
        # L-shape in XY: vertical leg x=[0..1], y=[0..3]; horizontal leg x=[1..3], y=[0..1]
        # Empty AABB corner is x=[1.5..2.8], y=[1.5..2.8]!
        l_me = bpy.data.meshes.new("LGroup")
        l_me.from_pydata(
            [(0, 0, 0), (3, 0, 0), (3, 1, 0), (1, 1, 0), (1, 3, 0), (0, 3, 0)],
            [],
            [(0, 1, 2, 3), (0, 3, 4, 5)],
        )
        l_me.update()
        l_obj = bpy.data.objects.new("LGroup", l_me)
        l_obj["skp_is_group"] = True
        ctx.collection.objects.link(l_obj)
        rv3d.view_location = Vector((1.5, 1.5, 0.0))
        rv3d.update()
        ctx.view_layer.update()

        area, region = _live_vp()
        e_min = location_3d_to_region_2d(region, rv3d, Vector((1.5, 1.5, 0)))
        e_max = location_3d_to_region_2d(region, rv3d, Vector((2.8, 2.8, 0)))
        f_min = location_3d_to_region_2d(region, rv3d, Vector((0.25, 1.5, 0)))
        f_max = location_3d_to_region_2d(region, rv3d, Vector((0.75, 2.5, 0)))
        a_min = location_3d_to_region_2d(region, rv3d, Vector((-0.5, -0.5, 0)))
        a_max = location_3d_to_region_2d(region, rv3d, Vector((3.5, 3.5, 0)))

        # Crossing empty corner of L's AABB -> MUST NOT select LGroup!
        sel.apply_box_selection(ctx, e_max.x, e_max.y, e_min.x, e_min.y)
        assert l_obj.select_get() is False, "L-shape empty AABB corner falsely selected Group!"

        # Crossing strictly inside the vertical leg face (0 verts/edges touched) -> MUST select LGroup!
        sel.apply_box_selection(ctx, f_max.x, f_max.y, f_min.x, f_min.y)
        assert l_obj.select_get() is True, "Crossing interior of Group face failed to select Group!"

        # Window partial over vertical leg -> MUST NOT select LGroup!
        sel.apply_box_selection(ctx, a_min.x, a_min.y, f_max.x, a_max.y)
        assert l_obj.select_get() is False, "Partial Window falsely selected Group!"

        # Window full over entire LGroup -> MUST select LGroup!
        sel.apply_box_selection(ctx, a_min.x, a_min.y, a_max.x, a_max.y)
        assert l_obj.select_get() is True, "Full Window failed to select Group!"
    print("PASS GUI [C] Closed L-shaped Group exact Crossing (empty corner rejected!) & Window", flush=True)

    # === TEST D: Unified LEFTMOUSE PRESS Drag starting ON TOP of geometry (event_simulate!) ===
    if '--enable-event-simulate' in sys.argv:
        with vp():
            bpy.data.objects.remove(l_obj, do_unlink=True)
            me2 = bpy.data.meshes.new("DragTest")
            me2.from_pydata([(-2, -2, 0), (2, -2, 0), (2, 2, 0), (-2, 2, 0)], [], [(0, 1, 2, 3)])
            me2.update()
            drag_obj = bpy.data.objects.new("DragTest", me2)
            drag_obj["skp_is_loose"] = True
            ctx.collection.objects.link(drag_obj)
            rv3d.view_location = Vector((0, 0, 0))
            rv3d.update()
            ctx.view_layer.update()
            bpy.ops.skp.tool_select()
            area, region = _live_vp()
            c_in1 = location_3d_to_region_2d(region, rv3d, Vector((0.4, 0.4, 0)))
            c_in2 = location_3d_to_region_2d(region, rv3d, Vector((-0.4, -0.4, 0)))
            sx, sy = region.x + round(c_in1.x), region.y + round(c_in1.y)
            ex, ey = region.x + round(c_in2.x), region.y + round(c_in2.y)
        yield
        # Start drag ON TOP of face interior from right to left (Crossing)
        win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=sx, y=sy)
        win.event_simulate(type='LEFTMOUSE', value='PRESS', x=sx, y=sy)
        win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=ex, y=ey)
        win.event_simulate(type='LEFTMOUSE', value='RELEASE', x=ex, y=ey)
        yield
        with vp():
            p_sel = sum(1 for p in drag_obj.data.polygons if p.select)
            e_sel = sum(1 for e in drag_obj.data.edges if e.select)
            assert (p_sel, e_sel) == (1, 0), f"Drag starting on face failed: got {(p_sel, e_sel)}"
        print("PASS GUI [D] Unified LEFTMOUSE PRESS drag starting ON TOP of face -> Crossing (1F, 0E)!", flush=True)

    # === TEST E: Showcase visual screenshot of SketchUp 2027 UI + Stipple + Group/Locked BBoxes + Cursor ===
    shot = _screenshot_path()
    if shot:
        with vp():
            for o in list(bpy.data.objects):
                bpy.data.objects.remove(o, do_unlink=True)
            # 1. Loose architectural box with 1 face selected (#0001FF 8x8 stipple) + 1 isolated blue edge
            bpy.ops.mesh.primitive_cube_add(size=2.0, location=(-2.4, 0.0, 1.0))
            loose_box = ctx.active_object
            loose_box.name = "Loose_Wall"
            loose_box["skp_is_loose"] = True
            for p in loose_box.data.polygons:
                p.select = False
            for e in loose_box.data.edges:
                e.select = False
            # Select top face (normal +Z) and one front vertical edge
            for p in loose_box.data.polygons:
                if p.normal.z > 0.9:
                    p.select = True
                if p.normal.y < -0.9:
                    p.select = True
            # Select 2 edges on the left side as blue edge highlight demo
            for e in loose_box.data.edges:
                v0 = loose_box.data.vertices[e.vertices[0]].co
                v1 = loose_box.data.vertices[e.vertices[1]].co
                if v0.x < -0.9 and v1.x < -0.9 and abs(v0.y - v1.y) < 0.01:
                    e.select = True
            loose_box.select_set(True)

            # 2. Closed Group selected (#0001FF blue 3D bounding box)
            bpy.ops.mesh.primitive_cube_add(size=1.8, location=(0.6, 0.2, 0.9))
            grp_box = ctx.active_object
            grp_box.name = "Group_Cabinet"
            grp_box["skp_is_group"] = True
            grp_box.select_set(True)

            # 3. Closed Locked Group selected (#FF0000 red 3D bounding box)
            bpy.ops.mesh.primitive_cube_add(size=1.6, location=(3.2, -0.3, 0.8))
            lock_box = ctx.active_object
            lock_box.name = "Group_Locked"
            lock_box["skp_is_group"] = True
            lock_box.lock_location = (True, True, True)
            lock_box.lock_rotation = (True, True, True)
            lock_box.lock_scale = (True, True, True)
            lock_box.select_set(True)

            # Select all 3 objects AFTER creating them (primitive_cube_add deselects previous!)
            loose_box.select_set(True)
            grp_box.select_set(True)
            lock_box.select_set(True)
            ctx.view_layer.objects.active = grp_box
            bpy.ops.skp.tool_select()

            rv3d = ctx.region_data
            rv3d.view_perspective = 'PERSP'
            rv3d.view_location = Vector((0.4, 0.0, 1.0))
            rv3d.view_rotation = Euler((math.radians(64.0), 0.0, math.radians(-28.0)), 'XYZ').to_quaternion()
            rv3d.view_distance = 11.5
            rv3d.update()

            area, region = _live_vp()
            area.tag_redraw()
        yield
        with vp():
            area, region = _live_vp()
            # Showcase Push/Pull or Select+Shift mini-icon badge right above the middle Group
            pst = cursors.pointer_state(ctx)
            pst.in_canvas = True
            pst.x = float(region.width // 2 - 40)
            pst.y = float(region.height // 2 + 120)
            pst.ctrl = False
            pst.shift = True
            pst.alt = False
            pst.pan_dragging = False
            pst.orbit_dragging = False
            area.tag_redraw()
        yield
        bpy.ops.screen.screenshot(filepath=shot)
        print(f"SAVED SCREENSHOT: {shot}", flush=True)

    blenderskp.unregister()
    print("ALL GUI SKETCHUP 2027 TESTS PASSED!", flush=True)


if __name__ == '__main__':
    if bpy.app.background:
        run_headless()
    else:
        steps = run_gui()
        def tick():
            try:
                next(steps)
                return 0.25
            except StopIteration:
                bpy.ops.wm.quit_blender()
            except Exception:
                traceback.print_exc()
                sys.exit(1)
        bpy.app.timers.register(tick, first_interval=0.8)
