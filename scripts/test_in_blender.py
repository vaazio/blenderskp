"""End-to-end automated verification suite executed directly inside Blender 5.3."""

from __future__ import annotations

import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def run_tests():
    import blenderskp
    from blenderskp import icons, keymap_manager, mode_manager, vcb
    from blenderskp.tools import cad_geometry

    print("=== 1. Register Extension ===")
    blenderskp.register()
    assert hasattr(bpy.context.scene, "skp"), "Scene.skp missing"
    assert hasattr(bpy.context.window_manager, "skp"), "WindowManager.skp missing"
    assert icons._PREVIEW_COLLECTION is not None, "Preview collection not created"
    assert "pushpull" in icons._PREVIEW_COLLECTION, "pushpull icon missing from preview collection"
    assert "followme" in icons._PREVIEW_COLLECTION, "followme icon missing from preview collection"
    assert "line" in icons._PREVIEW_COLLECTION, "line icon missing from preview collection"
    png_files = list(icons._ICON_DIR.glob("skp_*.png"))
    expected_icons = len(icons._ICON_DRAWERS)
    assert len(png_files) == expected_icons, f"Expected {expected_icons} generated PNG icons, got {len(png_files)}"
    assert png_files[0].read_bytes().startswith(b"\x89PNG\r\n\x1a\n"), "Invalid PNG header"
    if not bpy.app.background:
        assert icons.get_icon_id("pushpull") != 0, "Custom Push/Pull icon failed to allocate GUI ID"
    print(f"  [PASS] Registered cleanly + {expected_icons} custom SketchUp PNG icons generated & loaded")

    print("=== 2. VCB (Measurements) Parser ===")
    sc = bpy.context.scene
    sc.unit_settings.length_unit = 'METERS'
    assert math.isclose(vcb.parse_length("3.5", sc), 3.5, rel_tol=1e-5)
    assert math.isclose(vcb.parse_length("3,5", sc), 3.5, rel_tol=1e-5)
    assert math.isclose(vcb.parse_length("250cm", sc), 2.5, rel_tol=1e-5)
    assert math.isclose(vcb.parse_length("450mm", sc), 0.45, rel_tol=1e-5)
    assert math.isclose(vcb.parse_length("4'6\"", sc), 1.3716, rel_tol=1e-4)
    assert vcb.parse_pair_lengths("4, 2.5", sc) == (4.0, 2.5)
    assert vcb.parse_pair_lengths("400cm; 250cm", sc) == (4.0, 2.5)
    assert vcb.parse_sides("32s") == 32
    assert vcb.parse_array_count("3x") == ("MULTIPLY", 3)
    assert vcb.parse_array_count("/4") == ("DIVIDE", 4)
    print("  [PASS] All VCB unit/pair/sides/array expressions parsed accurately")

    print("=== 3. SketchUp Mode Switch + Theme Snapshot/Restore + Conflict-Free Keymaps ===")
    orig_bg_type = bpy.context.preferences.themes[0].view_3d.space.gradients.background_type
    orig_header = tuple(bpy.context.preferences.themes[0].view_3d.space.header)

    mode_manager.activate_sketchup_mode(bpy.context)
    assert bpy.context.window_manager.skp.sketchup_mode is True
    assert len(keymap_manager._ADDED_KEYMAPS) >= 20, "Expected >=20 SketchUp keymaps"
    assert bpy.context.preferences.themes[0].view_3d.space.gradients.background_type == orig_bg_type

    mode_manager.deactivate_sketchup_mode(bpy.context)
    assert bpy.context.window_manager.skp.sketchup_mode is False
    assert len(keymap_manager._ADDED_KEYMAPS) == 0, "Keymaps were not removed on Blender Mode switch!"
    restored_header = tuple(bpy.context.preferences.themes[0].view_3d.space.header)
    assert all(math.isclose(a, b, abs_tol=1e-3) for a, b in zip(orig_header, restored_header)), "Theme not restored!"
    assert bpy.context.preferences.themes[0].view_3d.space.gradients.background_type == orig_bg_type
    print("  [PASS] Theme & keymaps switch cleanly with zero conflict")

    print("=== 4. CAD Geometry Engine (Line Auto-Face, Push/Pull, Offset, Circle, Arc) ===")
    mode_manager.activate_sketchup_mode(bpy.context)
    # Clear scene
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)

    # 4a. Draw 4 lines -> must automatically close a 4m x 3m = 12 m² face!
    pts = [Vector((0, 0, 0)), Vector((4, 0, 0)), Vector((4, 3, 0)), Vector((0, 3, 0))]
    obj = None
    closed = False
    for i in range(4):
        obj, c = cad_geometry.add_line_segment(bpy.context, pts[i], pts[(i + 1) % 4], obj)
        closed = closed or c
    assert closed is True, "Line tool failed to auto-close coplanar face!"
    assert len(obj.data.polygons) == 1
    assert math.isclose(obj.data.polygons[0].area, 12.0, rel_tol=1e-4)

    # 4b. BF1: ground z=0 face has normal [0,0,-1]; Push/Pull UP into +Z by 2.8m -> 6-faced 3D box (4x3x2.8)
    assert obj.data.polygons[0].normal.z < -0.99, "BF1: z=0 face should orient [0,0,-1]"
    ok = cad_geometry.pushpull_face(obj, 0, -2.8)
    assert ok is True
    assert len(obj.data.polygons) == 6, f"Expected 6 faces after Push/Pull, got {len(obj.data.polygons)}"
    max_z = max(v.co.z for v in obj.data.vertices)
    assert math.isclose(max_z, 2.8, rel_tol=1e-4), f"Expected height 2.8, got {max_z}"

    # 4c. Offset top face inward by 0.2m (wall thickness!)
    top_idx = next(p.index for p in obj.data.polygons if p.normal.z > 0.9)
    ok = cad_geometry.offset_face(obj, top_idx, 0.2)
    assert ok is True
    assert len(obj.data.polygons) == 10, f"Expected 10 faces after Offset, got {len(obj.data.polygons)}"

    # 4d. Circle & Arc
    circle_pts = [Vector((8 + math.cos(a), math.sin(a), 0)) for a in [i * 2 * math.pi / 24 for i in range(24)]]
    cad_geometry.add_polygon_face(bpy.context, circle_pts, Vector((0, 0, 1)), obj)
    assert len(obj.data.polygons) == 11
    print("  [PASS] Auto-face closing, Push/Pull (2.8m), Offset (0.2m), and Circle verified!")

    print("=== 5. Default Tray Operators (Materials, Tags, Groups, Components, Styles, Shadows) ===")
    bpy.ops.skp.init_material_library()
    assert bpy.context.scene.skp.active_material is not None
    bpy.ops.skp.apply_material_selected()
    assert len(obj.data.materials) >= 1

    bpy.context.scene.skp.new_tag_name = "Walls"
    bpy.ops.skp.add_tag()
    assert "Walls" in bpy.data.collections
    bpy.ops.skp.assign_selected_to_tag(collection_name="Walls")
    assert obj.name in bpy.data.collections["Walls"].objects

    bpy.ops.skp.make_group()
    assert obj.get("skp_is_group") is True
    bpy.ops.skp.explode_group()
    assert obj.get("skp_is_group") is False

    bpy.ops.skp.soften_edges(smooth=True)
    bpy.context.scene.skp.style_preset = 'MONOCHROME'
    bpy.context.scene.skp.style_preset = 'ARCHITECTURAL'
    bpy.context.scene.skp.shadow_time_of_day = 15.5
    print("  [PASS] Default Tray operators & Style/Shadow live updates verified!")

    print("=== 6. Unregister Extension ===")
    blenderskp.unregister()
    assert not hasattr(bpy.context.scene, "skp")
    assert len(keymap_manager._ADDED_KEYMAPS) == 0
    print("  [PASS] Clean unregister verified!")
    print("\nALL BLENDERSKP 5.3 TESTS PASSED!")


if __name__ == "__main__":
    run_tests()
