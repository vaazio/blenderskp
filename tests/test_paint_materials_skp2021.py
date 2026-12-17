"""Blender 5.3 headless verification suite for SketchUp 2021 Paint Bucket (B) & Materials System.

Validates all live SketchUp 2021 benchmarks:
1. Default two-sided material (#FFFFFF front / #A2B7C6 back) + independent Front/Back face painting
2. Group & Component instance inheritance via slot 0 link='OBJECT' vs explicit DATA face overrides
   ("car body" rule: inst1 Red, inst2 Blue, inner top face Green overrides both)
3. World-scale real-meter UVs (Beadboard 0.9144m x 0.9144m): 2x2m -> [0..2.187] tiles,
   after Push/Pull +2m -> 2x4m -> [0..4.374] tiles (ZERO stretching!) + Projected Texture sampling
4. All Paint Bucket (B) modifiers & surfaces:
   - Single click on soft+smooth surface floods curved surface only, stopping at sharp creases
   - Ctrl+Click: adjacent same-material flood fill (stops at barrier)
   - Ctrl+Shift+Click: replace same material across connected island (jumps barrier, spares other island)
   - Shift+Click: replace same material across active context (including disconnected loose islands)
   - Alt+Click Eyedropper: captures exact effective material (front, back, inherited, Default)
5. Native SketchUp .skm importer (zipfile + document.xml inches -> meters + packed texture + colorize/alpha)

Run with isolated config:
  flatpak run --env=BLENDER_USER_CONFIG=/tmp/skp-paint-cfg org.blender.Blender \
      -b --factory-startup --python-exit-code 1 --python tests/test_paint_materials_skp2021.py
"""

from __future__ import annotations

import math
import struct
import sys
import tempfile
import traceback
import zipfile
import zlib
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import blenderskp  # noqa: E402
from blenderskp import materials as skp_mats  # noqa: E402
from blenderskp.tools import cad_geometry as cg  # noqa: E402
from blenderskp.tools import tool_paint  # noqa: E402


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
    for img in list(bpy.data.images):
        bpy.data.images.remove(img)
    ctx.view_layer.update()
    return ctx


def _make_tiny_png_bytes(w: int = 8, h: int = 8, rgba=(210, 180, 140, 255)) -> bytes:
    row = b"\x00" + bytes(rgba) * w
    raw = row * h

    def chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)
    idat = zlib.compress(raw, level=6)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")


def _make_box(ctx, x0: float, y0: float, w: float = 2.0, d: float = 2.0, h: float = 2.0):
    corners = [
        Vector((x0, y0, 0.0)),
        Vector((x0 + w, y0, 0.0)),
        Vector((x0 + w, y0 + d, 0.0)),
        Vector((x0, y0 + d, 0.0)),
    ]
    obj = cg.add_polygon_face(ctx, corners, desired_normal=Vector((0, 0, 1)), preferred_obj=None)
    assert cg.pushpull_face(obj, 0, h)
    ctx.view_layer.update()
    return obj


def test_default_and_front_back_materials():
    """Test Default two-sided shader + independent front/back face painting & sampling."""
    ctx = _reset_scene()
    dmat = skp_mats.get_default_material()
    assert skp_mats.is_default_material(dmat)
    grp = dmat.node_tree.nodes.get(skp_mats.TWOSIDED_GROUP_NAME)
    assert grp is not None and grp.node_tree is not None, "SKP_Default must use SKP_TwoSided node group"
    assert any(n.type == 'NEW_GEOMETRY' for n in grp.node_tree.nodes), "SKP_TwoSided must have Backfacing Geometry node"

    red = skp_mats.build_sketchup_material("SKP_Red", (0.85, 0.15, 0.15, 1.0))
    blue = skp_mats.build_sketchup_material("SKP_Blue", (0.15, 0.30, 0.85, 1.0))

    wall = cg.add_polygon_face(
        ctx,
        [Vector((0, 0, 0)), Vector((2, 0, 0)), Vector((2, 0, 2)), Vector((0, 0, 2))],
        desired_normal=Vector((0, -1, 0)),
        preferred_obj=None,
    )
    assert skp_mats.is_default_material(skp_mats.get_effective_face_material(wall, 0, 'FRONT'))
    assert skp_mats.is_default_material(skp_mats.get_effective_face_material(wall, 0, 'BACK'))

    # Paint FRONT Red, then BACK Blue independently
    assert tool_paint.paint_target(ctx, wall, 0, red, side='FRONT') == 1
    assert tool_paint.paint_target(ctx, wall, 0, blue, side='BACK') == 1
    assert skp_mats.get_effective_face_material(wall, 0, 'FRONT') == red
    assert skp_mats.get_effective_face_material(wall, 0, 'BACK') == blue

    # Verify dual-sided shader has Backfacing Mix Shader
    dual_mat = wall.material_slots[wall.data.polygons[0].material_index].material
    assert dual_mat.get("skp_is_dual_sided") is True
    assert any(n.type == 'MIX_SHADER' for n in dual_mat.node_tree.nodes)
    assert any(n.type == 'NEW_GEOMETRY' for n in dual_mat.node_tree.nodes)

    # Eyedropper samples exact side!
    m_f, _, _ = tool_paint.sample_target(ctx, wall, 0, side='FRONT')
    assert m_f == red and ctx.scene.skp.active_material == red
    m_b, _, _ = tool_paint.sample_target(ctx, wall, 0, side='BACK')
    assert m_b == blue and ctx.scene.skp.active_material == blue
    print("  [PASS] Default two-sided shader + independent Front/Back painting & Eyedropper")


def test_component_and_group_inheritance():
    """SketchUp 'Car Body' inheritance: inst1=Red, inst2=Blue, internal top face=Green overrides both."""
    ctx = _reset_scene()
    red = skp_mats.build_sketchup_material("Car_Red", (0.85, 0.12, 0.12, 1.0))
    blue = skp_mats.build_sketchup_material("Car_Blue", (0.12, 0.28, 0.85, 1.0))
    green = skp_mats.build_sketchup_material("Roof_Green", (0.15, 0.72, 0.22, 1.0))

    inst1 = _make_box(ctx, 0.0, 0.0, 2.0, 2.0, 2.0)
    bpy.ops.object.select_all(action='DESELECT')
    inst1.select_set(True)
    ctx.view_layer.objects.active = inst1
    assert bpy.ops.skp.make_component(component_name="Car") == {'FINISHED'}
    assert inst1.material_slots[0].link == 'OBJECT'

    # Create linked Component instance inst2 sharing mesh data
    inst2 = bpy.data.objects.new("Car.001", inst1.data)
    inst2["skp_is_component"] = True
    inst2["skp_is_group"] = False
    inst2["skp_is_loose"] = False
    inst2.location = Vector((5.0, 0.0, 0.0))
    ctx.scene.collection.objects.link(inst2)
    skp_mats.setup_container_material_slot(inst2)
    ctx.view_layer.update()
    assert inst1.data == inst2.data

    # Paint closed inst1 Red & closed inst2 Blue
    assert tool_paint.paint_target(ctx, inst1, 0, red) == 1
    assert tool_paint.paint_target(ctx, inst2, 0, blue) == 1
    assert inst1.material_slots[0].link == 'OBJECT' and inst1.material_slots[0].material == red
    assert inst2.material_slots[0].link == 'OBJECT' and inst2.material_slots[0].material == blue
    # Internal face material indices remain 0 (nil / inherited)!
    assert all(p.material_index == 0 for p in inst1.data.polygons)

    # Every face on inst1 reads Red; every face on inst2 reads Blue
    for i in range(6):
        assert skp_mats.get_effective_face_material(inst1, i) == red
        assert skp_mats.get_effective_face_material(inst2, i) == blue

    # Open inst1 in Edit Mode and paint the TOP face Green (internal DATA override!)
    top_idx = next(p.index for p in inst1.data.polygons if p.normal.z > 0.9)
    side_idx = next(p.index for p in inst1.data.polygons if abs(p.normal.z) < 0.1)
    bpy.ops.object.select_all(action='DESELECT')
    inst1.select_set(True)
    ctx.view_layer.objects.active = inst1
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='DESELECT')
    assert tool_paint.paint_target(ctx, inst1, top_idx, green) == 1
    bpy.ops.object.mode_set(mode='OBJECT')

    # Top face is now Green on BOTH inst1 and inst2, while sides remain Red on inst1 and Blue on inst2!
    assert skp_mats.get_effective_face_material(inst1, top_idx) == green
    assert skp_mats.get_effective_face_material(inst2, top_idx) == green
    assert skp_mats.get_effective_face_material(inst1, side_idx) == red
    assert skp_mats.get_effective_face_material(inst2, side_idx) == blue

    # Paint inst1 back to Default (None) -> sides revert to Default, top stays Green!
    assert tool_paint.paint_target(ctx, inst1, 0, None) == 1
    assert skp_mats.is_default_material(skp_mats.get_effective_face_material(inst1, side_idx))
    assert skp_mats.get_effective_face_material(inst1, top_idx) == green
    assert skp_mats.get_effective_face_material(inst2, side_idx) == blue
    print("  [PASS] Component/Group slot 0 OBJECT inheritance vs internal DATA face overrides")


def test_world_scale_uvs_and_projected_texture():
    """Live SketchUp Beadboard.skm proof: 0.9144m tile stays 2.187 -> 4.374 tiles after Push/Pull +2m."""
    ctx = _reset_scene()
    png_path = Path(tempfile.gettempdir()) / "skp_test_beadboard.png"
    png_path.write_bytes(_make_tiny_png_bytes(16, 16))
    img = bpy.data.images.load(str(png_path), check_existing=False)
    bead = skp_mats.build_sketchup_material(
        "Beadboard",
        (0.9, 0.88, 0.85, 1.0),
        image=img,
        width_m=0.9144,
        height_m=0.9144,
        material_type=1,
    )

    # Create 2.0m x 2.0m x 0.2m wall standing upright (X: 0..2, Y: 0..0.2, Z: 0..2)
    wall = _make_box(ctx, 0.0, 0.0, 2.0, 0.2, 2.0)
    front_idx = next(p.index for p in wall.data.polygons if p.normal.y < -0.9)
    assert tool_paint.paint_target(ctx, wall, front_idx, bead) == 1

    def _uv_span(obj, poly_idx):
        uv_layer = obj.data.uv_layers.get(skp_mats.UV_LAYER_NAME)
        assert uv_layer is not None
        poly = obj.data.polygons[poly_idx]
        us = [uv_layer.data[li].uv.x for li in poly.loop_indices]
        vs = [uv_layer.data[li].uv.y for li in poly.loop_indices]
        return (max(us) - min(us)), (max(vs) - min(vs))

    du0, dv0 = _uv_span(wall, front_idx)
    expected_2m = 2.0 / 0.9144  # 2.1872266
    assert abs(du0 - expected_2m) < 1e-3 and abs(dv0 - expected_2m) < 1e-3, (du0, dv0, expected_2m)

    # Push/Pull top face +2.0m -> wall is now 2.0m wide x 4.0m tall!
    top_idx = next(p.index for p in wall.data.polygons if p.normal.z > 0.9)
    assert cg.pushpull_face(wall, top_idx, 2.0)
    ctx.view_layer.update()

    front_idx2 = next(p.index for p in wall.data.polygons if p.normal.y < -0.9)
    du1, dv1 = _uv_span(wall, front_idx2)
    expected_4m = 4.0 / 0.9144  # 4.3744532
    assert abs(du1 - expected_2m) < 1e-3 and abs(dv1 - expected_4m) < 1e-3, (du1, dv1, expected_4m)

    # Projected Texture: mark wall front face as Projected, sample with Alt, paint onto tilted face
    bpy.ops.object.select_all(action='DESELECT')
    wall.select_set(True)
    ctx.view_layer.objects.active = wall
    assert tool_paint.set_selected_faces_projected(ctx, True) > 0
    sampled_m, proj_ax, orig_w = tool_paint.sample_target(ctx, wall, front_idx2, side='FRONT')
    assert sampled_m == bead and proj_ax is not None and abs(proj_ax.y + 1.0) < 1e-4

    # Tilted 45-degree face painted with projected texture should match horizontal projection (cos 45)
    tilted = cg.add_polygon_face(
        ctx,
        [Vector((4, 0, 0)), Vector((5, 1, 0)), Vector((5, 1, 2)), Vector((4, 0, 2))],
        desired_normal=Vector((1, -1, 0)).normalized(),
        preferred_obj=None,
    )
    assert tool_paint.paint_target(
        ctx, tilted, 0, sampled_m, projection_axis=proj_ax, origin_world=orig_w
    ) == 1
    du_p, dv_p = _uv_span(tilted, 0)
    # Orthogonal projection along -Y projects X span (5-4=1.0m) -> 1.0 / 0.9144 tiles!
    assert abs(du_p - (1.0 / 0.9144)) < 1e-3 and abs(dv_p - expected_2m) < 1e-3, (du_p, dv_p)
    print(f"  [PASS] World-Scale UV ({du0:.3f}x{dv0:.3f} -> {du1:.3f}x{dv1:.3f} tiles) + Projected Texture")


def test_modifiers_smooth_ctrl_shift_and_ctrl_shift():
    """Test Smooth-surface flood, Ctrl adjacent flood, Ctrl+Shift island replace, Shift context replace."""
    ctx = _reset_scene()
    red = skp_mats.build_sketchup_material("M_Red", (0.85, 0.1, 0.1, 1.0))
    blue = skp_mats.build_sketchup_material("M_Blue", (0.1, 0.25, 0.85, 1.0))
    gold = skp_mats.build_sketchup_material("M_Gold", (0.9, 0.72, 0.15, 1.0))
    teal = skp_mats.build_sketchup_material("M_Teal", (0.1, 0.7, 0.65, 1.0))

    # 1. Smooth surface: 4-quad curved strip where middle edges are smooth, end caps are sharp
    me = bpy.data.meshes.new("CurvedTest")
    bm = bmesh.new()
    verts_bot = [bm.verts.new(Vector((i, 0, 0))) for i in range(5)]
    verts_top = [bm.verts.new(Vector((i, 0, 1))) for i in range(5)]
    quads = []
    for i in range(4):
        f = bm.faces.new((verts_bot[i], verts_bot[i + 1], verts_top[i + 1], verts_top[i]))
        f.smooth = True
        quads.append(f)
    # Make edges between quad 0-1 and 1-2 smooth, keep edge between quad 2-3 SHARP!
    for e in bm.edges:
        if len(e.link_faces) == 2:
            fset = set(e.link_faces)
            e.smooth = (quads[3] not in fset)
    bm.to_mesh(me)
    bm.free()
    curved = bpy.data.objects.new("CurvedTest", me)
    curved["skp_is_loose"] = True
    ctx.scene.collection.objects.link(curved)
    skp_mats.ensure_default_slot(curved)
    ctx.view_layer.update()

    # Single click on quad 0 -> floods quads 0, 1, 2 (smooth) and STOPS at sharp crease before quad 3!
    assert tool_paint.paint_target(ctx, curved, 0, red) == 3
    assert [skp_mats.get_effective_face_material(curved, i) == red for i in range(4)] == [True, True, True, False]

    # 2. Ctrl / Ctrl+Shift / Shift using 2 disconnected loose strips:
    # Strip A (connected): [0:Default, 1:Default, 2:Red (barrier), 3:Default]
    # Strip B (separate loose object): [0:Default, 1:Red]
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)

    def _make_strip(x0, y0, n_quads):
        m = bpy.data.meshes.new(f"Strip_{x0}")
        b = bmesh.new()
        vb = [b.verts.new(Vector((x0 + i, y0, 0))) for i in range(n_quads + 1)]
        vt = [b.verts.new(Vector((x0 + i, y0 + 1, 0))) for i in range(n_quads + 1)]
        for i in range(n_quads):
            b.faces.new((vb[i], vb[i + 1], vt[i + 1], vt[i]))
        b.to_mesh(m)
        b.free()
        o = bpy.data.objects.new(m.name, m)
        o["skp_is_loose"] = True
        ctx.scene.collection.objects.link(o)
        skp_mats.ensure_default_slot(o)
        return o

    strip_a = _make_strip(0, 0, 4)
    strip_b = _make_strip(10, 0, 2)
    ctx.view_layer.update()

    # Paint barrier face 2 on Strip A Red, and face 1 on Strip B Red
    assert tool_paint.paint_target(ctx, strip_a, 2, red) == 1
    assert tool_paint.paint_target(ctx, strip_b, 1, red) == 1

    # Ctrl+Click on Strip A face 0 (Default) with Blue -> floods ONLY adjacent faces 0 & 1 (stops at Red barrier 2!)
    assert tool_paint.paint_target(ctx, strip_a, 0, blue, ctrl=True, shift=False) == 2
    assert [skp_mats.get_effective_face_material(strip_a, i).name for i in range(4)] == [
        "M_Blue", "M_Blue", "M_Red", "SKP_Default"
    ]
    assert skp_mats.is_default_material(skp_mats.get_effective_face_material(strip_b, 0))

    # Paint Strip A face 0 back to Default so faces 0 and 3 are Default separated by Blue(1)+Red(2)
    assert tool_paint.paint_target(ctx, strip_a, 0, None) == 1

    # Ctrl+Shift+Click on Strip A face 0 (Default) with Gold -> replaces ALL Default faces on Strip A (0 AND 3!),
    # jumping across Blue/Red barrier, while leaving Strip B face 0 untouched!
    assert tool_paint.paint_target(ctx, strip_a, 0, gold, ctrl=True, shift=True) == 2
    assert [skp_mats.get_effective_face_material(strip_a, i).name for i in range(4)] == [
        "M_Gold", "M_Blue", "M_Red", "M_Gold"
    ]
    assert skp_mats.is_default_material(skp_mats.get_effective_face_material(strip_b, 0))

    # Shift+Click on Strip A face 2 (Red) with Teal -> replaces Red across ENTIRE active context (Strip A[2] AND Strip B[1])!
    assert tool_paint.paint_target(ctx, strip_a, 2, teal, ctrl=False, shift=True) == 2
    assert skp_mats.get_effective_face_material(strip_a, 2) == teal
    assert skp_mats.get_effective_face_material(strip_b, 1) == teal
    print("  [PASS] Smooth-surface flood, Ctrl adjacent, Ctrl+Shift island, Shift context replace")


def test_skm_native_importer():
    """Test native SketchUp .skm ZIP importer (document.xml inches -> meters, packed texture, colorize, alpha)."""
    ctx = _reset_scene()
    skm_path = Path(tempfile.gettempdir()) / "Beadboard_Test.skm"
    doc_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="no" ?>'
        '<materialDocument xmlns="http://sketchup.google.com/schemas/sketchup/1.0/material" '
        'xmlns:mat="http://sketchup.google.com/schemas/sketchup/1.0/material">'
        '<mat:material name="Beadboard_SKM" type="2" colorRed="180" colorGreen="140" colorBlue="100" '
        'alpha="0.85" hasAlpha="1" colorizeType="1">'
        '<mat:texture textureFilename="Beadboard.png" xScale="36.0" yScale="36.0"/>'
        '</mat:material>'
        '</materialDocument>'
    )
    with zipfile.ZipFile(skm_path, 'w') as zf:
        zf.writestr("document.xml", doc_xml)
        zf.writestr("ref/Beadboard.png", _make_tiny_png_bytes(16, 16, (220, 210, 195, 255)))

    mat = skp_mats.import_skm_file(skm_path)
    assert mat.name == "Beadboard_SKM"
    w_m, h_m = skp_mats.get_material_tile_size(mat)
    assert abs(w_m - 0.9144) < 1e-4 and abs(h_m - 0.9144) < 1e-4, (w_m, h_m)
    assert mat["skp_material_type"] == 2 and mat["skp_colorize_type"] == 1
    assert abs(mat["skp_alpha"] - 0.85) < 1e-4 and mat["skp_use_alpha"] is True
    tex_node = next((n for n in mat.node_tree.nodes if n.type == 'TEX_IMAGE'), None)
    assert tex_node is not None and tex_node.image is not None and tex_node.image.packed_file is not None
    col_node = mat.node_tree.nodes.get("SKP_Colorize")
    assert col_node is not None and col_node.blend_type == 'MULTIPLY'
    print(f"  [PASS] .skm importer ('{mat.name}', {w_m:.4f}m x {h_m:.4f}m, packed PNG, alpha=0.85, Tint)")


def main():
    blenderskp.register()
    tests = [
        test_default_and_front_back_materials,
        test_component_and_group_inheritance,
        test_world_scale_uvs_and_projected_texture,
        test_modifiers_smooth_ctrl_shift_and_ctrl_shift,
        test_skm_native_importer,
    ]
    failed = 0
    print("=== Running SketchUp 2021 Paint Bucket & Materials Parity Suite ===")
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
    print(f"ALL {len(tests)}/{len(tests)} PAINT BUCKET & MATERIALS TESTS PASSED!")


if __name__ == "__main__":
    main()
