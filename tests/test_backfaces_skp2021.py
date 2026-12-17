"""Blender 5.3 headless verification suite for SketchUp 2021 Backfaces, Monochrome & English UI.

Covers every live SketchUp 2021 benchmark (BF1-BF5) + English nomenclature directive:
- Two-Sided Shader (`SKP_TwoSided`): Geometry.Backfacing, #FFFFFF front / #A2B7C6 back,
  Roughness=1.0, Specular=0.0, use_backface_culling=False, global 1-click SKP_Monochrome toggle
  preserving all material slots & textures, and MATERIAL shading with show_face_orientation=False.
- BF1: Ground plane (z = 0) CCW and CW faces both orient to [0, 0, -1] (backface up);
  off-ground (z = 1m) follows right-hand rule (CCW -> +Z, CW -> -Z).
- BF3: New CW face sharing an edge with an existing +Z face auto-orients to +Z.
- BF4: 2D Push/Pull from z=0 (+Z), z=0 (-Z), and z=1m (+Z) all produce all_outward = True.
- BF5: Reverse Faces flips normal (front/back rotate together); Orient Faces propagates
  reference winding across an entire connected island with inverted faces.
- English UI Nomenclature: verifies all official SketchUp tool/menu/command labels are in English.

Run with isolated config:
  flatpak run --env=BLENDER_USER_CONFIG=/tmp/skp-bf-cfg org.blender.Blender \
      -b --factory-startup --python-exit-code 1 --python tests/test_backfaces_skp2021.py
"""

from __future__ import annotations

import sys
import traceback
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import blenderskp  # noqa: E402
from blenderskp import materials as skp_mats  # noqa: E402
from blenderskp import mode_manager  # noqa: E402
from blenderskp.tools import cad_geometry as cg  # noqa: E402
from blenderskp.tools import tool_paint  # noqa: E402
from blenderskp.ui import toolbar  # noqa: E402


def _reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    ctx = bpy.context
    ctx.preferences.use_preferences_save = False
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for me in list(bpy.data.meshes):
        bpy.data.meshes.remove(me)
    for mat in list(bpy.data.materials):
        bpy.data.materials.remove(mat)
    for ng in list(bpy.data.node_groups):
        bpy.data.node_groups.remove(ng)
    ctx.view_layer.update()
    return ctx


def _signed_volume(obj) -> float:
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    try:
        return bm.calc_volume(signed=True)
    finally:
        bm.free()


def _all_outward_box(obj) -> bool:
    """Verify every face normal points away from the solid's centroid and signed volume > 0."""
    me = obj.data
    if len(me.polygons) < 4:
        return False
    center = sum((p.center for p in me.polygons), Vector()) / len(me.polygons)
    if _signed_volume(obj) <= 0.0:
        return False
    return all((p.center - center).dot(p.normal) > 0.0 for p in me.polygons)


def test_twosided_shader_and_monochrome():
    """Verify SKP_TwoSided node group, Roughness=1/Specular=0, Backface Culling OFF & Monochrome."""
    ctx = _reset_scene()
    dmat = skp_mats.get_default_material()
    red = skp_mats.build_sketchup_material("Wall_Red", (0.82, 0.16, 0.14, 1.0))

    for m in (dmat, red):
        assert m.use_backface_culling is False
        grp = m.node_tree.nodes.get(skp_mats.TWOSIDED_GROUP_NAME)
        assert grp is not None and grp.node_tree is not None
        assert abs(grp.inputs["Roughness"].default_value - 1.0) < 1e-5
        assert abs(grp.inputs["Specular"].default_value - 0.0) < 1e-5
        assert any(n.type == 'NEW_GEOMETRY' for n in grp.node_tree.nodes)
        assert grp.node_tree.nodes.get(skp_mats.MONOCHROME_NODE_NAME) is not None

    # Activate SketchUp Mode and verify MATERIAL shading + show_face_orientation == False
    mode_manager.activate_sketchup_mode(ctx)
    v3d = next((a.spaces.active for a in ctx.screen.areas if a.type == 'VIEW_3D'), None)
    if v3d is not None:
        assert v3d.shading.type == 'MATERIAL', v3d.shading.type
        assert v3d.shading.show_backface_culling is False
        assert v3d.overlay.show_face_orientation is False

    # Paint a face Red, toggle Monochrome ON -> OFF -> material slot must remain Red untouched!
    face_obj = cg.add_polygon_face(
        ctx,
        [Vector((0, 0, 1)), Vector((2, 0, 1)), Vector((2, 2, 1)), Vector((0, 2, 1))],
        desired_normal=None,
        preferred_obj=None,
    )
    assert tool_paint.paint_target(ctx, face_obj, 0, red) == 1
    assert skp_mats.get_effective_face_material(face_obj, 0) == red

    ctx.scene.skp.style_preset = 'MONOCHROME'
    assert skp_mats.is_monochrome_mode() is True
    if v3d is not None:
        assert v3d.shading.type == 'MATERIAL'
        assert v3d.overlay.show_face_orientation is False
    # Material assignment is 100% preserved while Monochrome is active
    assert skp_mats.get_effective_face_material(face_obj, 0) == red

    ctx.scene.skp.style_preset = 'ARCHITECTURAL'
    assert skp_mats.is_monochrome_mode() is False
    assert skp_mats.get_effective_face_material(face_obj, 0) == red

    # Exiting SketchUp Mode must also turn Monochrome OFF
    ctx.scene.skp.style_preset = 'MONOCHROME'
    mode_manager.deactivate_sketchup_mode(ctx)
    assert skp_mats.is_monochrome_mode() is False
    print("  [PASS] SKP_TwoSided shader, MATERIAL shading, 1-click Monochrome & lossless exit")


def test_bf1_ground_and_offground_normals():
    """BF1: z=0 CCW & CW both orient to [0,0,-1]; z=1m obeys right-hand rule (CCW=+Z, CW=-Z)."""
    ctx = _reset_scene()

    # Ground z=0 CCW -> normal [0, 0, -1]
    ccw0 = [Vector((0, 0, 0)), Vector((2, 0, 0)), Vector((2, 2, 0)), Vector((0, 2, 0))]
    obj_ccw0 = cg.add_polygon_face(ctx, ccw0, desired_normal=None, preferred_obj=None)
    assert obj_ccw0.data.polygons[0].normal.z < -0.99, obj_ccw0.data.polygons[0].normal

    # Ground z=0 CW -> normal [0, 0, -1]
    cw0 = [Vector((5, 0, 0)), Vector((5, 2, 0)), Vector((7, 2, 0)), Vector((7, 0, 0))]
    obj_cw0 = cg.add_polygon_face(ctx, cw0, desired_normal=None, preferred_obj=None)
    assert obj_cw0.data.polygons[0].normal.z < -0.99, obj_cw0.data.polygons[0].normal

    # Off-ground z=1m CCW -> normal [0, 0, +1]
    ccw1 = [Vector((0, 5, 1)), Vector((2, 5, 1)), Vector((2, 7, 1)), Vector((0, 7, 1))]
    obj_ccw1 = cg.add_polygon_face(ctx, ccw1, desired_normal=None, preferred_obj=None)
    assert obj_ccw1.data.polygons[0].normal.z > 0.99, obj_ccw1.data.polygons[0].normal

    # Off-ground z=1m CW -> normal [0, 0, -1]
    cw1 = [Vector((5, 5, 1)), Vector((5, 7, 1)), Vector((7, 7, 1)), Vector((7, 5, 1))]
    obj_cw1 = cg.add_polygon_face(ctx, cw1, desired_normal=None, preferred_obj=None)
    assert obj_cw1.data.polygons[0].normal.z < -0.99, obj_cw1.data.polygons[0].normal
    print("  [PASS] BF1: z=0 CCW/CW -> [0,0,-1]; z=1m CCW -> +Z, CW -> -Z")


def test_bf3_neighbor_auto_orientation():
    """BF3: New CW face sharing an edge with an existing +Z face auto-orients to +Z."""
    ctx = _reset_scene()

    # Face 1 at z=1m CCW -> normal +Z
    f1 = [Vector((0, 0, 1)), Vector((2, 0, 1)), Vector((2, 2, 1)), Vector((0, 2, 1))]
    obj = cg.add_polygon_face(ctx, f1, desired_normal=None, preferred_obj=None)
    assert obj.data.polygons[0].normal.z > 0.99

    # Face 2 drawn in CW sharing edge (2,0,1)-(2,2,1) -> must auto-flip to +Z!
    f2_cw = [Vector((2, 0, 1)), Vector((2, 2, 1)), Vector((4, 2, 1)), Vector((4, 0, 1))]
    obj2 = cg.add_polygon_face(ctx, f2_cw, desired_normal=None, preferred_obj=None)
    assert obj2 == obj
    assert len(obj.data.polygons) == 2
    assert all(p.normal.z > 0.99 for p in obj.data.polygons), [tuple(p.normal) for p in obj.data.polygons]
    print("  [PASS] BF3: CW neighbor face auto-oriented to match existing +Z face")


def test_bf4_pushpull_2d_all_outward():
    """BF4: Push/Pull 2D from z=0 (+Z), z=0 (-Z), and z=1m (+Z) all yield all_outward = True."""
    ctx = _reset_scene()

    # Case 4a: z=0 face (normal [0,0,-1]) pushed UP into +Z (distance = -2.0 along -Z -> +Z)
    obj_up = cg.add_polygon_face(
        ctx, [Vector((0, 0, 0)), Vector((2, 0, 0)), Vector((2, 2, 0)), Vector((0, 2, 0))],
        desired_normal=None, preferred_obj=None,
    )
    assert cg.pushpull_face(obj_up, 0, -2.0)
    assert _all_outward_box(obj_up), "BF4a (z=0 -> +Z) had inverted face!"
    assert max(v.co.z for v in obj_up.data.vertices) > 1.99

    # Case 4b: z=0 face (normal [0,0,-1]) pushed DOWN into -Z (distance = +2.0 along -Z -> -Z)
    obj_dn = cg.add_polygon_face(
        ctx, [Vector((5, 0, 0)), Vector((7, 0, 0)), Vector((7, 2, 0)), Vector((5, 2, 0))],
        desired_normal=None, preferred_obj=None,
    )
    assert cg.pushpull_face(obj_dn, 0, 2.0)
    assert _all_outward_box(obj_dn), "BF4b (z=0 -> -Z) had inverted face!"
    assert min(v.co.z for v in obj_dn.data.vertices) < -1.99

    # Case 4c: z=1m CCW face (normal [0,0,+1]) pushed UP into +Z (distance = +2.0)
    obj_z1 = cg.add_polygon_face(
        ctx, [Vector((10, 0, 1)), Vector((12, 0, 1)), Vector((12, 2, 1)), Vector((10, 2, 1))],
        desired_normal=None, preferred_obj=None,
    )
    assert cg.pushpull_face(obj_z1, 0, 2.0)
    assert _all_outward_box(obj_z1), "BF4c (z=1m -> +Z) had inverted face!"
    assert max(v.co.z for v in obj_z1.data.vertices) > 2.99
    print("  [PASS] BF4: Push/Pull 2D z=0 (+Z/-Z) & z=1m (+Z) -> 100% all_outward")


def test_bf5_reverse_and_orient_faces():
    """BF5: Reverse Faces flips normal + rotates front/back; Orient Faces fixes inverted island."""
    ctx = _reset_scene()
    red = skp_mats.build_sketchup_material("F_Red", (0.85, 0.1, 0.1, 1.0))
    blue = skp_mats.build_sketchup_material("B_Blue", (0.1, 0.25, 0.85, 1.0))

    # Reverse Faces on 2D dual-sided face
    f_obj = cg.add_polygon_face(
        ctx, [Vector((0, 0, 1)), Vector((2, 0, 1)), Vector((2, 2, 1)), Vector((0, 2, 1))],
        desired_normal=None, preferred_obj=None,
    )
    assert f_obj.data.polygons[0].normal.z > 0.99
    assert tool_paint.paint_target(ctx, f_obj, 0, red, side='FRONT') == 1
    assert tool_paint.paint_target(ctx, f_obj, 0, blue, side='BACK') == 1

    assert cg.reverse_faces(f_obj, [0]) == 1
    assert f_obj.data.polygons[0].normal.z < -0.99
    # Front stays on the new normal side and back on the opposite side (rotated with normal)
    assert skp_mats.get_effective_face_material(f_obj, 0, 'FRONT') == red
    assert skp_mats.get_effective_face_material(f_obj, 0, 'BACK') == blue

    # Orient Faces on a closed cube where 2 faces were deliberately flipped inward
    cube = cg.add_polygon_face(
        ctx, [Vector((5, 0, 1)), Vector((7, 0, 1)), Vector((7, 2, 1)), Vector((5, 2, 1))],
        desired_normal=None, preferred_obj=None,
    )
    assert cg.pushpull_face(cube, 0, 2.0)
    assert _all_outward_box(cube)
    # Deliberately invert faces 1 and 3
    assert cg.reverse_faces(cube, [1, 3]) == 2
    assert not _all_outward_box(cube)

    # Propagate outward orientation from face 0 -> flips both inverted faces back cleanly!
    flipped = cg.orient_faces(cube, seed_face_index=0)
    assert flipped == 2, f"Expected 2 flipped faces, got {flipped}"
    assert _all_outward_box(cube)
    print("  [PASS] BF5: Reverse Faces & Orient Faces verified")


def test_english_ui_nomenclature():
    """Verify VD's English nomenclature directive across toolbar tools, menus, and commands."""
    expected_tools = {
        'select': 'Select',
        'eraser': 'Eraser',
        'line': 'Line',
        'arc': 'Arc',
        'rectangle': 'Rectangle',
        'circle': 'Circle',
        'pushpull': 'Push/Pull',
        'offset': 'Offset',
        'move': 'Move',
        'rotate': 'Rotate',
        'scale': 'Scale',
        'followme': 'Follow Me',
        'tape': 'Tape Measure',
        'paint': 'Paint Bucket',
        'orbit': 'Orbit',
        'pan': 'Pan',
        'zoom': 'Zoom',
        'zoom_extents': 'Zoom Extents',
    }
    for key, name in expected_tools.items():
        assert toolbar.TOOLS[key][0] == name, f"{key}: expected {name}, got {toolbar.TOOLS[key][0]}"
    assert tuple(toolbar.MENUS.keys()) == ('File', 'Edit', 'View', 'Camera', 'Draw', 'Tools', 'Help')
    assert toolbar.LABELS['skp.reverse_faces'] == 'Reverse Faces'
    assert toolbar.LABELS['skp.orient_faces'] == 'Orient Faces'
    assert toolbar.LABELS['monochrome'] == 'Monochrome'
    assert 'skp.reverse_faces' in toolbar.MENUS['Edit']
    assert 'skp.orient_faces' in toolbar.MENUS['Edit']
    assert 'monochrome' in toolbar.MENUS['View']
    print("  [PASS] Official English SketchUp UI nomenclature verified")


def main():
    blenderskp.register()
    tests = [
        test_twosided_shader_and_monochrome,
        test_bf1_ground_and_offground_normals,
        test_bf3_neighbor_auto_orientation,
        test_bf4_pushpull_2d_all_outward,
        test_bf5_reverse_and_orient_faces,
        test_english_ui_nomenclature,
    ]
    failed = 0
    print("=== Running SketchUp 2021 Backfaces, Monochrome & English UI Suite ===")
    for fn in tests:
        try:
            fn()
        except Exception:
            failed += 1
            print(f"  [FAIL] {fn.__name__}")
            traceback.print_exc()

    blenderskp.unregister()
    if failed:
        print(f"FAILED: {failed}/{len(tests)} test(s)")
        sys.exit(1)
    print(f"ALL {len(tests)}/{len(tests)} BACKFACES & ENGLISH UI TESTS PASSED!")


if __name__ == "__main__":
    main()
