"""SketchUp 2021 Materials System for Blender 5.3.

Implements:
- Default two-sided material (`SKP_Default`: #FFFFFF front / #A2B7C6 back).
- Group/Component container inheritance via slot 0 (`MaterialSlot.link = 'OBJECT'`)
  while explicit face overrides live on slots 1..N (`link = 'DATA'`).
- Independent Front / Back face materials via `ShaderNodeNewGeometry.Backfacing`.
- World-scale real-meter UVs (`skp_width_m`, `skp_height_m`) that never stretch
  after Push/Pull or face edits, plus SketchUp Projected Texture axis projection.
- Native SketchUp `.skm` archive importer (`zipfile` + `xml.etree.ElementTree`),
  converting SketchUp inch dimensions (`xScale`/`yScale`) to meters and packing
  textures directly into the `.blend` file.
"""

from __future__ import annotations

import math
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Optional

import bmesh
import bpy
from mathutils import Matrix, Vector

DEFAULT_MAT_NAME = "SKP_Default"
TWOSIDED_GROUP_NAME = "SKP_TwoSided"
MONOCHROME_NODE_NAME = "SKP_Monochrome"
FACE_FRONT_RGBA = (1.0, 1.0, 1.0, 1.0)            # SketchUp FaceFrontColor #FFFFFF
FACE_BACK_RGBA = (0.635, 0.718, 0.776, 1.0)       # SketchUp FaceBackColor #A2B7C6 (sRGB)
FACE_BACK_LINEAR = (0.3613, 0.4735, 0.5647, 1.0)  # Exact sRGB->Linear for #A2B7C6 in Blender shaders
UV_LAYER_NAME = "UVMap"
UV_PIN_LAYER_NAME = "skp_uv_pinned"
INCH_TO_METER = 0.0254


def get_or_create_twosided_node_group() -> bpy.types.NodeTree:
    """Shared SketchUp two-sided shader node group with 1-click global Monochrome switch.

    - Geometry.Backfacing selects Front (0) vs Back (1).
    - Global Value node `SKP_Monochrome` (0=Shaded/Textured, 1=Monochrome) forces
      #FFFFFF front / #A2B7C6 back across every SketchUp material without losing slots.
    - Roughness=1.0, Specular=0.0 gives clean SketchUp diffuse shading on both +N and -N.
    """
    ng = bpy.data.node_groups.get(TWOSIDED_GROUP_NAME)
    if ng is not None and ng.nodes.get(MONOCHROME_NODE_NAME) is not None:
        return ng
    if ng is None:
        ng = bpy.data.node_groups.new(TWOSIDED_GROUP_NAME, 'ShaderNodeTree')
    else:
        ng.nodes.clear()
        for item in list(ng.interface.items_tree):
            ng.interface.remove(item)

    s_fc = ng.interface.new_socket("Front Color", in_out='INPUT', socket_type='NodeSocketColor')
    s_fc.default_value = FACE_FRONT_RGBA
    s_bc = ng.interface.new_socket("Back Color", in_out='INPUT', socket_type='NodeSocketColor')
    s_bc.default_value = FACE_BACK_LINEAR
    s_fa = ng.interface.new_socket("Front Alpha", in_out='INPUT', socket_type='NodeSocketFloat')
    s_fa.default_value = 1.0
    s_ba = ng.interface.new_socket("Back Alpha", in_out='INPUT', socket_type='NodeSocketFloat')
    s_ba.default_value = 1.0
    s_rg = ng.interface.new_socket("Roughness", in_out='INPUT', socket_type='NodeSocketFloat')
    s_rg.default_value = 1.0
    s_mt = ng.interface.new_socket("Metallic", in_out='INPUT', socket_type='NodeSocketFloat')
    s_mt.default_value = 0.0
    s_sp = ng.interface.new_socket("Specular", in_out='INPUT', socket_type='NodeSocketFloat')
    s_sp.default_value = 0.0
    ng.interface.new_socket("BSDF", in_out='OUTPUT', socket_type='NodeSocketShader')

    gi = ng.nodes.new("NodeGroupInput")
    gi.location = (-680, 0)
    go = ng.nodes.new("NodeGroupOutput")
    go.location = (520, 0)

    geom = ng.nodes.new("ShaderNodeNewGeometry")
    geom.location = (-440, 260)

    mono_val = ng.nodes.new("ShaderNodeValue")
    mono_val.name = MONOCHROME_NODE_NAME
    mono_val.label = "SKP Monochrome"
    mono_val.outputs[0].default_value = 0.0
    mono_val.location = (-440, 420)

    # Shaded color: Backfacing ? Back Color : Front Color
    mix_shaded = ng.nodes.new("ShaderNodeMix")
    mix_shaded.data_type = 'RGBA'
    mix_shaded.location = (-200, 120)
    ng.links.new(geom.outputs["Backfacing"], mix_shaded.inputs["Factor"])
    ng.links.new(gi.outputs["Front Color"], mix_shaded.inputs["A"])
    ng.links.new(gi.outputs["Back Color"], mix_shaded.inputs["B"])

    # Monochrome color: Backfacing ? #A2B7C6 (linear) : #FFFFFF
    mix_mono = ng.nodes.new("ShaderNodeMix")
    mix_mono.data_type = 'RGBA'
    mix_mono.inputs["A"].default_value = FACE_FRONT_RGBA
    mix_mono.inputs["B"].default_value = FACE_BACK_LINEAR
    mix_mono.location = (-200, -100)
    ng.links.new(geom.outputs["Backfacing"], mix_mono.inputs["Factor"])

    # Final color: SKP_Monochrome ? mix_mono : mix_shaded
    mix_color = ng.nodes.new("ShaderNodeMix")
    mix_color.data_type = 'RGBA'
    mix_color.location = (20, 80)
    ng.links.new(mono_val.outputs[0], mix_color.inputs["Factor"])
    ng.links.new(mix_shaded.outputs["Result"], mix_color.inputs["A"])
    ng.links.new(mix_mono.outputs["Result"], mix_color.inputs["B"])

    # Shaded alpha -> forced opaque (1.0) in Monochrome mode
    mix_alpha = ng.nodes.new("ShaderNodeMix")
    mix_alpha.data_type = 'FLOAT'
    mix_alpha.location = (-200, -280)
    ng.links.new(geom.outputs["Backfacing"], mix_alpha.inputs["Factor"])
    ng.links.new(gi.outputs["Front Alpha"], mix_alpha.inputs["A"])
    ng.links.new(gi.outputs["Back Alpha"], mix_alpha.inputs["B"])

    mix_alpha_final = ng.nodes.new("ShaderNodeMix")
    mix_alpha_final.data_type = 'FLOAT'
    mix_alpha_final.inputs["B"].default_value = 1.0
    mix_alpha_final.location = (20, -240)
    ng.links.new(mono_val.outputs[0], mix_alpha_final.inputs["Factor"])
    ng.links.new(mix_alpha.outputs["Result"], mix_alpha_final.inputs["A"])

    bsdf = ng.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (240, 0)
    ng.links.new(mix_color.outputs["Result"], bsdf.inputs["Base Color"])
    ng.links.new(gi.outputs["Roughness"], bsdf.inputs["Roughness"])
    ng.links.new(gi.outputs["Metallic"], bsdf.inputs["Metallic"])
    if "Specular IOR Level" in bsdf.inputs:
        ng.links.new(gi.outputs["Specular"], bsdf.inputs["Specular IOR Level"])
    if "Alpha" in bsdf.inputs:
        ng.links.new(mix_alpha_final.outputs["Result"], bsdf.inputs["Alpha"])

    ng.links.new(bsdf.outputs["BSDF"], go.inputs["BSDF"])
    return ng


def set_monochrome_mode(enabled: bool):
    """Toggle SketchUp Monochrome diagnostic mode globally across all SKP_TwoSided materials."""
    ng = bpy.data.node_groups.get(TWOSIDED_GROUP_NAME)
    if ng is None:
        if not enabled:
            return
        ng = get_or_create_twosided_node_group()
    val_node = ng.nodes.get(MONOCHROME_NODE_NAME)
    if val_node is not None:
        val_node.outputs[0].default_value = 1.0 if enabled else 0.0
    # Also update any dual-sided materials that have their own monochrome driver node
    for mat in bpy.data.materials:
        if mat.get("skp_is_dual_sided") and mat.node_tree:
            mnode = mat.node_tree.nodes.get(MONOCHROME_NODE_NAME)
            if mnode is not None:
                mnode.outputs[0].default_value = 1.0 if enabled else 0.0


def is_monochrome_mode() -> bool:
    ng = bpy.data.node_groups.get(TWOSIDED_GROUP_NAME)
    if ng is None:
        return False
    val_node = ng.nodes.get(MONOCHROME_NODE_NAME)
    return bool(val_node and val_node.outputs[0].default_value > 0.5)


def _make_plane_basis(normal: Vector) -> tuple[Vector, Vector, Vector]:
    n = normal.normalized() if normal.length > 1e-6 else Vector((0.0, 0.0, 1.0))
    ref = Vector((0.0, 0.0, 1.0)) if abs(n.z) < 0.99 else Vector((0.0, 1.0, 0.0))
    u = ref.cross(n)
    if u.length < 1e-6:
        u = Vector((1.0, 0.0, 0.0))
    else:
        u.normalize()
    v = n.cross(u).normalized()
    return u, v, n


def get_default_material() -> bpy.types.Material:
    """Return SketchUp's two-sided Default Material (#FFFFFF front / #A2B7C6 back)."""
    mat = bpy.data.materials.get(DEFAULT_MAT_NAME)
    if mat is None:
        mat = bpy.data.materials.new(DEFAULT_MAT_NAME)
    mat.diffuse_color = FACE_FRONT_RGBA
    mat.use_backface_culling = False
    if hasattr(mat, "use_backface_culling_shadow"):
        mat.use_backface_culling_shadow = False
    mat["skp_is_default"] = True
    mat["skp_material_type"] = 0
    mat["skp_width_m"] = 1.0
    mat["skp_height_m"] = 1.0
    mat["skp_alpha"] = 1.0
    if mat.node_tree and mat.node_tree.nodes.get(TWOSIDED_GROUP_NAME) is None:
        nt = mat.node_tree
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        out.location = (360, 0)
        grp = nt.nodes.new("ShaderNodeGroup")
        grp.name = TWOSIDED_GROUP_NAME
        grp.node_tree = get_or_create_twosided_node_group()
        grp.location = (60, 0)
        grp.inputs["Front Color"].default_value = FACE_FRONT_RGBA
        grp.inputs["Back Color"].default_value = FACE_BACK_LINEAR
        grp.inputs["Front Alpha"].default_value = 1.0
        grp.inputs["Back Alpha"].default_value = 1.0
        grp.inputs["Roughness"].default_value = 1.0
        grp.inputs["Metallic"].default_value = 0.0
        grp.inputs["Specular"].default_value = 0.0
        nt.links.new(grp.outputs["BSDF"], out.inputs["Surface"])
    return mat


def is_default_material(mat: Optional[bpy.types.Material]) -> bool:
    return mat is None or mat.name == DEFAULT_MAT_NAME or bool(mat.get("skp_is_default"))


def is_textured_material(mat: Optional[bpy.types.Material]) -> bool:
    if mat is None:
        return False
    if int(mat.get("skp_material_type", 0)) in (1, 2):
        return True
    if mat.node_tree:
        return any(n.type == 'TEX_IMAGE' and n.image is not None for n in mat.node_tree.nodes)
    return False


def get_material_tile_size(mat: Optional[bpy.types.Material]) -> tuple[float, float]:
    """Return physical tile ``(width_m, height_m)`` in meters for a material."""
    if mat is None:
        return (1.0, 1.0)
    w = float(mat.get("skp_width_m", 1.0))
    h = float(mat.get("skp_height_m", 1.0))
    return (max(1e-4, w), max(1e-4, h))


def _ensure_principled_nodes(
    mat: bpy.types.Material,
    rgba: tuple[float, float, float, float],
    roughness: float = 1.0,
    metallic: float = 0.0,
    alpha: float = 1.0,
    image: Optional[bpy.types.Image] = None,
    colorize: bool = False,
    colorize_type: int = 0,
):
    """Build or update a SketchUp two-sided shader graph (`SKP_TwoSided`) with Monochrome support."""
    mat.diffuse_color = (rgba[0], rgba[1], rgba[2], alpha)
    mat.use_backface_culling = False
    if hasattr(mat, "use_backface_culling_shadow"):
        mat.use_backface_culling_shadow = False
    if not mat.node_tree:
        return
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (420, 0)
    grp = nt.nodes.new("ShaderNodeGroup")
    grp.name = TWOSIDED_GROUP_NAME
    grp.node_tree = get_or_create_twosided_node_group()
    grp.location = (120, 0)
    grp.inputs["Front Color"].default_value = (rgba[0], rgba[1], rgba[2], 1.0)
    # SketchUp: unpainted back faces keep FaceBackColor #A2B7C6 (linear)
    grp.inputs["Back Color"].default_value = FACE_BACK_LINEAR
    grp.inputs["Front Alpha"].default_value = alpha
    grp.inputs["Back Alpha"].default_value = 1.0
    grp.inputs["Roughness"].default_value = roughness
    grp.inputs["Metallic"].default_value = metallic
    grp.inputs["Specular"].default_value = 0.0
    nt.links.new(grp.outputs["BSDF"], out.inputs["Surface"])

    if image is not None:
        tex_coord = nt.nodes.new("ShaderNodeTexCoord")
        tex_coord.location = (-620, 0)
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.name = "SKP_Texture"
        tex.location = (-360, 0)
        tex.image = image
        tex.extension = 'REPEAT'
        nt.links.new(tex_coord.outputs["UV"], tex.inputs["Vector"])

        if colorize:
            mix = nt.nodes.new("ShaderNodeMix")
            mix.name = "SKP_Colorize"
            mix.data_type = 'RGBA'
            # SketchUp colorize_type: 0 = Shift (COLOR), 1 = Tint (MULTIPLY)
            mix.blend_type = 'COLOR' if colorize_type == 0 else 'MULTIPLY'
            mix.inputs["Factor"].default_value = 0.85 if colorize_type == 0 else 1.0
            mix.inputs["B"].default_value = (rgba[0], rgba[1], rgba[2], 1.0)
            mix.location = (-80, 0)
            nt.links.new(tex.outputs["Color"], mix.inputs["A"])
            nt.links.new(mix.outputs["Result"], grp.inputs["Front Color"])
        else:
            nt.links.new(tex.outputs["Color"], grp.inputs["Front Color"])

        if alpha < 0.999:
            math_mul = nt.nodes.new("ShaderNodeMath")
            math_mul.operation = 'MULTIPLY'
            math_mul.location = (-80, -180)
            math_mul.inputs[1].default_value = alpha
            nt.links.new(tex.outputs["Alpha"], math_mul.inputs[0])
            nt.links.new(math_mul.outputs["Value"], grp.inputs["Front Alpha"])


def build_sketchup_material(
    name: str,
    rgba: tuple[float, float, float, float] = (0.85, 0.85, 0.85, 1.0),
    roughness: float = 1.0,
    metallic: float = 0.0,
    alpha: Optional[float] = None,
    image: Optional[bpy.types.Image] = None,
    width_m: float = 1.0,
    height_m: float = 1.0,
    material_type: Optional[int] = None,
    colorize_type: int = 0,
) -> bpy.types.Material:
    """Create or update a SketchUp-compatible material with real-meter tile metadata."""
    mat = bpy.data.materials.get(name)
    if mat is None:
        mat = bpy.data.materials.new(name=name)

    eff_alpha = float(rgba[3] if alpha is None else alpha)
    eff_alpha = max(0.0, min(1.0, eff_alpha))
    if material_type is None:
        material_type = 1 if image is not None else 0

    mat["skp_material_type"] = int(material_type)
    mat["skp_colorize_type"] = int(colorize_type)
    mat["skp_width_m"] = max(1e-4, float(width_m))
    mat["skp_height_m"] = max(1e-4, float(height_m))
    mat["skp_alpha"] = eff_alpha
    mat["skp_use_alpha"] = eff_alpha < 0.999
    mat["skp_color"] = [float(rgba[0]), float(rgba[1]), float(rgba[2]), eff_alpha]

    _ensure_principled_nodes(
        mat,
        rgba=rgba,
        roughness=roughness,
        metallic=metallic,
        alpha=eff_alpha,
        image=image,
        colorize=(material_type == 2 and image is not None),
        colorize_type=colorize_type,
    )
    return mat


# ---------------------------------------------------------------------------
# Independent Front / Back Face Material Compositor
# ---------------------------------------------------------------------------

def get_side_material(mat: Optional[bpy.types.Material], side: str = 'FRONT') -> Optional[bpy.types.Material]:
    """Extract the underlying front or back SketchUp material from a dual-sided wrapper."""
    if mat is None:
        return None
    if mat.get("skp_is_dual_sided"):
        key = "skp_front_mat" if side == 'FRONT' else "skp_back_mat"
        name = mat.get(key, "")
        return bpy.data.materials.get(name) if name else get_default_material()
    return mat


def _build_side_bsdf(nt: bpy.types.NodeTree, src_mat: Optional[bpy.types.Material], y_offset: float):
    """Clone a source material's visual response as a Principled BSDF inside a dual-sided tree."""
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (0, y_offset)
    bsdf.inputs["Roughness"].default_value = 1.0
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.0
    if src_mat is None or is_default_material(src_mat):
        col = FACE_FRONT_RGBA if y_offset >= 0 else FACE_BACK_LINEAR
        bsdf.inputs["Base Color"].default_value = col
        return bsdf

    dc = src_mat.diffuse_color
    alpha = float(src_mat.get("skp_alpha", dc[3]))
    bsdf.inputs["Base Color"].default_value = (dc[0], dc[1], dc[2], 1.0)
    if "Alpha" in bsdf.inputs:
        bsdf.inputs["Alpha"].default_value = alpha

    src_img = None
    if src_mat.node_tree:
        src_grp = src_mat.node_tree.nodes.get(TWOSIDED_GROUP_NAME)
        if src_grp:
            bsdf.inputs["Roughness"].default_value = src_grp.inputs["Roughness"].default_value
            bsdf.inputs["Metallic"].default_value = src_grp.inputs["Metallic"].default_value
            if not src_grp.inputs["Front Color"].is_linked:
                bsdf.inputs["Base Color"].default_value = src_grp.inputs["Front Color"].default_value
        else:
            src_bsdf = next((n for n in src_mat.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'), None)
            if src_bsdf:
                bsdf.inputs["Roughness"].default_value = src_bsdf.inputs["Roughness"].default_value
                bsdf.inputs["Metallic"].default_value = src_bsdf.inputs["Metallic"].default_value
                if not src_bsdf.inputs["Base Color"].is_linked:
                    bsdf.inputs["Base Color"].default_value = src_bsdf.inputs["Base Color"].default_value
        tex_node = next((n for n in src_mat.node_tree.nodes if n.type == 'TEX_IMAGE' and n.image), None)
        if tex_node:
            src_img = tex_node.image

    if src_img is not None:
        tc = nt.nodes.new("ShaderNodeTexCoord")
        tc.location = (-520, y_offset)
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.location = (-280, y_offset)
        tex.image = src_img
        tex.extension = 'REPEAT'
        nt.links.new(tc.outputs["UV"], tex.inputs["Vector"])
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    return bsdf


def get_or_create_dual_sided_material(
    front_mat: Optional[bpy.types.Material],
    back_mat: Optional[bpy.types.Material],
) -> bpy.types.Material:
    """Return a single Blender material combining independent SketchUp front & back face materials."""
    f_eff = get_side_material(front_mat, 'FRONT')
    b_eff = get_side_material(back_mat, 'BACK')
    if is_default_material(f_eff):
        f_eff = None
    if is_default_material(b_eff):
        b_eff = None

    if f_eff is None and b_eff is None:
        return get_default_material()
    if f_eff is not None and b_eff is None:
        # Standard painted front material (only wrap when back differs from front explicitly)
        return f_eff

    f_name = f_eff.name if f_eff else DEFAULT_MAT_NAME
    b_name = b_eff.name if b_eff else DEFAULT_MAT_NAME
    if f_name == b_name and f_eff is not None:
        return f_eff

    dual_name = f"SKP_Dual__{f_name}__{b_name}"
    mat = bpy.data.materials.get(dual_name)
    if mat is None:
        mat = bpy.data.materials.new(dual_name)

    mat["skp_is_dual_sided"] = True
    mat["skp_front_mat"] = f_name
    mat["skp_back_mat"] = b_name
    mat.use_backface_culling = False
    if hasattr(mat, "use_backface_culling_shadow"):
        mat.use_backface_culling_shadow = False
    primary = f_eff or b_eff
    w, h = get_material_tile_size(primary)
    mat["skp_width_m"] = w
    mat["skp_height_m"] = h
    mat["skp_material_type"] = int(primary.get("skp_material_type", 0)) if primary else 0
    mat.diffuse_color = (
        tuple(f_eff.diffuse_color) if f_eff else FACE_FRONT_RGBA
    )

    if mat.node_tree:
        nt = mat.node_tree
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        out.location = (760, 0)
        mix_sides = nt.nodes.new("ShaderNodeMixShader")
        mix_sides.location = (300, 60)
        geom = nt.nodes.new("ShaderNodeNewGeometry")
        geom.location = (60, 280)
        bsdf_front = _build_side_bsdf(nt, f_eff, 140.0)
        bsdf_back = _build_side_bsdf(nt, b_eff, -160.0)
        nt.links.new(geom.outputs["Backfacing"], mix_sides.inputs["Fac"])
        nt.links.new(bsdf_front.outputs["BSDF"], mix_sides.inputs[1])
        nt.links.new(bsdf_back.outputs["BSDF"], mix_sides.inputs[2])

        # Global Monochrome override branch
        mono_grp = nt.nodes.new("ShaderNodeGroup")
        mono_grp.name = TWOSIDED_GROUP_NAME
        mono_grp.node_tree = get_or_create_twosided_node_group()
        mono_grp.inputs["Front Color"].default_value = FACE_FRONT_RGBA
        mono_grp.inputs["Back Color"].default_value = FACE_BACK_LINEAR
        mono_grp.location = (300, -180)
        mono_val = nt.nodes.new("ShaderNodeValue")
        mono_val.name = MONOCHROME_NODE_NAME
        mono_val.outputs[0].default_value = 1.0 if is_monochrome_mode() else 0.0
        mono_val.location = (300, 240)
        mix_mono = nt.nodes.new("ShaderNodeMixShader")
        mix_mono.location = (540, 0)
        nt.links.new(mono_val.outputs[0], mix_mono.inputs["Fac"])
        nt.links.new(mix_sides.outputs["Shader"], mix_mono.inputs[1])
        nt.links.new(mono_grp.outputs["BSDF"], mix_mono.inputs[2])
        nt.links.new(mix_mono.outputs["Shader"], out.inputs["Surface"])

    return mat


# ---------------------------------------------------------------------------
# Group / Component Slot 0 Inheritance (SketchUp "Car Body" Model)
# ---------------------------------------------------------------------------

def ensure_default_slot(obj: bpy.types.Object) -> bpy.types.Material:
    """Ensure ``obj.data`` has slot 0 reserved for `SKP_Default`."""
    default_mat = get_default_material()
    me = obj.data
    if len(me.materials) == 0:
        me.materials.append(default_mat)
    elif me.materials[0] is None:
        me.materials[0] = default_mat
    return default_mat


def setup_container_material_slot(
    obj: bpy.types.Object,
    container_mat: Optional[bpy.types.Material] = None,
):
    """Configure slot 0 with ``link = 'OBJECT'`` so each Group/Component instance
    can inherit its own container material without altering internal ``DATA`` face overrides!
    """
    if obj is None or obj.type != 'MESH' or obj.data is None:
        return
    default_mat = ensure_default_slot(obj)
    if len(obj.material_slots) == 0:
        return
    slot0 = obj.material_slots[0]
    if slot0.link != 'OBJECT':
        slot0.link = 'OBJECT'
    slot0.material = default_mat if container_mat is None else container_mat


def get_effective_face_material(
    obj: bpy.types.Object,
    face_idx: int,
    side: str = 'FRONT',
) -> Optional[bpy.types.Material]:
    """Return the effective displayed SketchUp material on ``(obj, face_idx, side)``.

    Respects SketchUp priority:
      explicit face material (slot >= 1, link='DATA') > container override (slot 0, link='OBJECT') > Default.
    """
    if obj is None or obj.type != 'MESH' or obj.data is None:
        return None
    me = obj.data
    if obj.mode == 'EDIT':
        bm = bmesh.from_edit_mesh(me)
        bm.faces.ensure_lookup_table()
        if not (0 <= face_idx < len(bm.faces)):
            return None
        midx = bm.faces[face_idx].material_index
    else:
        if not (0 <= face_idx < len(me.polygons)):
            return None
        midx = me.polygons[face_idx].material_index

    raw_mat = None
    if 0 <= midx < len(obj.material_slots):
        raw_mat = obj.material_slots[midx].material
    elif 0 <= midx < len(me.materials):
        raw_mat = me.materials[midx]

    if raw_mat is None:
        return get_default_material()
    return get_side_material(raw_mat, side)


def get_slot_index_for_face_material(
    obj: bpy.types.Object,
    mat: Optional[bpy.types.Material],
) -> int:
    """Return the mesh material slot index for an explicit face assignment.

    - Default material (`None` / `SKP_Default`) ALWAYS maps to slot `0` (so the face inherits
      from its parent Group/Component container!).
    - Any explicit non-default material ALWAYS lives at slot `>= 1` with `link = 'DATA'`,
      so painting a container on slot `0` NEVER overwrites explicit face materials!
    """
    ensure_default_slot(obj)
    if is_default_material(mat):
        return 0
    me = obj.data
    # Search slots 1..N first so we never collide with slot 0's container inheritance slot
    for idx in range(1, len(me.materials)):
        if me.materials[idx] == mat:
            if idx < len(obj.material_slots) and obj.material_slots[idx].link != 'DATA':
                obj.material_slots[idx].link = 'DATA'
            return idx
    me.materials.append(mat)
    new_idx = len(me.materials) - 1
    if new_idx < len(obj.material_slots):
        obj.material_slots[new_idx].link = 'DATA'
        obj.material_slots[new_idx].material = mat
    return new_idx


# ---------------------------------------------------------------------------
# World-Scale Real-Meter UVs (Zero Stretching) & Projected Texture Mapping
# ---------------------------------------------------------------------------

def apply_world_scale_uvs_bm(
    bm: bmesh.types.BMesh,
    obj: bpy.types.Object,
    faces: Optional[list[bmesh.types.BMFace]] = None,
    mat_override: Optional[bpy.types.Material] = None,
    projection_axis: Optional[Vector] = None,
    origin_world: Optional[Vector] = None,
    rotation_rad: float = 0.0,
    scale_uv: tuple[float, float] = (1.0, 1.0),
    force_pinned: Optional[bool] = None,
    respect_pins: bool = False,
) -> int:
    """Compute real-meter UVs on ``faces`` in ``bm`` so textures tile at true physical scale.

    - Standard planar mode (`projection_axis is None`):
      Builds an orthonormal basis on each face's world plane (aligned to world horizontal/Z
      just like SketchUp's default UV projection) and divides by ``(skp_width_m, skp_height_m)``.
    - Projected Texture mode (`projection_axis is not None`):
      Projects world vertex positions orthogonally onto the plane perpendicular to
      ``projection_axis`` (allowing distortion-free transfer from a flat face to curved surfaces).
    """
    raw_faces = [f for f in (faces if faces is not None else bm.faces) if f.is_valid]
    if not raw_faces:
        return 0

    # Creating new BMesh customdata layers reallocates BMFace/BMLoop structs in Blender,
    # so capture integer face indices first and re-lookup after layer creation!
    bm.faces.index_update()
    target_indices = [f.index for f in raw_faces]

    uv_layer = bm.loops.layers.uv.get(UV_LAYER_NAME) or bm.loops.layers.uv.new(UV_LAYER_NAME)
    pin_layer = bm.faces.layers.int.get(UV_PIN_LAYER_NAME)
    if pin_layer is None and (force_pinned is not None or respect_pins):
        pin_layer = bm.faces.layers.int.new(UV_PIN_LAYER_NAME)

    bm.faces.ensure_lookup_table()
    target_faces = [bm.faces[i] for i in target_indices if 0 <= i < len(bm.faces) and bm.faces[i].is_valid]

    mw = obj.matrix_world
    mat3_inv_t = mw.to_3x3().inverted_safe().transposed()
    slots = obj.material_slots
    me_mats = obj.data.materials
    sx = max(1e-4, float(scale_uv[0]))
    sy = max(1e-4, float(scale_uv[1]))
    cos_r = math.cos(rotation_rad)
    sin_r = math.sin(rotation_rad)

    proj_u = proj_v = None
    if projection_axis is not None and projection_axis.length > 1e-6:
        proj_u, proj_v, _ = _make_plane_basis(projection_axis)

    updated = 0
    for f in target_faces:
        if respect_pins and pin_layer is not None and f[pin_layer] != 0:
            continue

        mat = mat_override
        if mat is None:
            midx = f.material_index
            if 0 <= midx < len(slots) and slots[midx].material:
                mat = slots[midx].material
            elif 0 <= midx < len(me_mats) and me_mats[midx]:
                mat = me_mats[midx]

        tile_w, tile_h = get_material_tile_size(mat)
        if proj_u is not None and proj_v is not None:
            u_ax, v_ax = proj_u, proj_v
        else:
            f.normal_update()
            wn = (mat3_inv_t @ f.normal)
            if wn.length < 1e-6:
                wn = Vector((0.0, 0.0, 1.0))
            else:
                wn.normalize()
            # SketchUp aligns wall U horizontally and V vertically (+Z)
            if abs(wn.z) < 0.99:
                u_ax = Vector((0.0, 0.0, 1.0)).cross(wn)
                if u_ax.length < 1e-6:
                    u_ax = Vector((1.0, 0.0, 0.0))
                else:
                    u_ax.normalize()
                v_ax = wn.cross(u_ax).normalized()
                if v_ax.z < 0.0:
                    u_ax = -u_ax
                    v_ax = -v_ax
            else:
                u_ax = Vector((1.0, 0.0, 0.0))
                v_ax = Vector((0.0, 1.0, 0.0))

        orig = origin_world if origin_world is not None else Vector((0.0, 0.0, 0.0))
        for lp in f.loops:
            pw = mw @ lp.vert.co
            rel = pw - orig
            pu = rel.dot(u_ax) * sx / tile_w
            pv = rel.dot(v_ax) * sy / tile_h
            if abs(rotation_rad) > 1e-6:
                ru = pu * cos_r - pv * sin_r
                rv = pu * sin_r + pv * cos_r
                pu, pv = ru, rv
            lp[uv_layer].uv = (pu, pv)

        if force_pinned is not None and pin_layer is not None:
            f[pin_layer] = 1 if force_pinned else 0
        updated += 1
    return updated


def refresh_object_world_uvs(obj: bpy.types.Object, respect_pins: bool = True) -> int:
    """Recompute world-scale real-meter UVs on an object (Object or Edit Mode)."""
    if obj is None or obj.type != 'MESH' or obj.data is None:
        return 0
    is_edit = (obj.mode == 'EDIT')
    bm = bmesh.from_edit_mesh(obj.data) if is_edit else bmesh.new()
    if not is_edit:
        bm.from_mesh(obj.data)
    count = apply_world_scale_uvs_bm(bm, obj, respect_pins=respect_pins)
    if is_edit:
        bmesh.update_edit_mesh(obj.data, loop_triangles=False, destructive=False)
    else:
        bm.to_mesh(obj.data)
        bm.free()
        obj.data.update()
    obj.update_tag()
    return count


def refresh_material_users_uvs(mat: bpy.types.Material):
    """Refresh world-scale UVs on all meshes using ``mat`` when physical width/height changes."""
    if mat is None:
        return
    for obj in bpy.data.objects:
        if obj.type != 'MESH' or obj.data is None:
            continue
        if any(s.material == mat for s in obj.material_slots):
            refresh_object_world_uvs(obj, respect_pins=True)


# ---------------------------------------------------------------------------
# SketchUp .skm Native Material Importer (zipfile + ElementTree)
# ---------------------------------------------------------------------------

def _attr_ci(elem: ET.Element, *names: str, default: Optional[str] = None) -> Optional[str]:
    """Case-insensitive XML attribute lookup (handles SketchUp XML namespace prefixes)."""
    low_map = {k.split("}")[-1].lower(): v for k, v in elem.attrib.items()}
    for n in names:
        v = low_map.get(n.lower())
        if v is not None:
            return v
    return default


def import_skm_file(filepath: str | Path) -> bpy.types.Material:
    """Import a native SketchUp `.skm` material ZIP archive into Blender with real-meter scale.

    Parses `document.xml` (name, RGB, alpha, type, colorizeType, texture xScale/yScale in inches)
    and loads + packs the embedded texture image from `ref/`.
    """
    path = Path(filepath)
    if not path.is_file():
        raise FileNotFoundError(f"SKM file not found: {path}")

    with zipfile.ZipFile(path, 'r') as zf:
        names = zf.namelist()
        doc_name = next((n for n in names if n.lower().endswith("document.xml")), None)
        if doc_name is None:
            raise ValueError(f"Invalid .skm archive (missing document.xml): {path.name}")

        root = ET.fromstring(zf.read(doc_name))
        mat_elem = None
        for el in root.iter():
            tag = el.tag.split("}")[-1].lower()
            if tag == "material":
                mat_elem = el
                break
        if mat_elem is None:
            mat_elem = root

        mat_name = _attr_ci(mat_elem, "name", default=path.stem) or path.stem
        r = float(_attr_ci(mat_elem, "colorRed", "red", default="255")) / 255.0
        g = float(_attr_ci(mat_elem, "colorGreen", "green", default="255")) / 255.0
        b = float(_attr_ci(mat_elem, "colorBlue", "blue", default="255")) / 255.0
        alpha = float(_attr_ci(mat_elem, "alpha", default="1.0"))
        has_alpha = (_attr_ci(mat_elem, "hasAlpha", default="0") in ("1", "true", "True")) or (alpha < 0.999)
        if not has_alpha:
            alpha = 1.0
        mat_type = int(float(_attr_ci(mat_elem, "type", "materialType", default="0")))
        colorize_type = int(float(_attr_ci(mat_elem, "colorizeType", default="0")))

        tex_elem = None
        for el in mat_elem.iter():
            if el.tag.split("}")[-1].lower() == "texture":
                tex_elem = el
                break

        img = None
        width_m = 1.0
        height_m = 1.0
        if tex_elem is not None:
            # SketchUp .skm stores physical texture tile dimensions in inches!
            x_in = float(_attr_ci(tex_elem, "xScale", "width", default="39.3700787"))
            y_in = float(_attr_ci(tex_elem, "yScale", "height", default="39.3700787"))
            width_m = max(1e-4, x_in * INCH_TO_METER)
            height_m = max(1e-4, y_in * INCH_TO_METER)
            tex_ref = _attr_ci(tex_elem, "textureFilename", "filename", "path", default="") or ""
            tex_base = Path(tex_ref).name.lower()

            member = None
            if tex_base:
                member = next((n for n in names if Path(n).name.lower() == tex_base), None)
            if member is None:
                member = next(
                    (n for n in names if n.lower().startswith("ref/") and Path(n).suffix.lower() in {
                        ".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".webp"
                    }),
                    None,
                )
            if member is not None:
                cache_dir = Path(tempfile.gettempdir()) / "blenderskp_skm_cache"
                cache_dir.mkdir(parents=True, exist_ok=True)
                out_img_path = cache_dir / f"{path.stem}_{Path(member).name}"
                out_img_path.write_bytes(zf.read(member))
                img = bpy.data.images.load(str(out_img_path), check_existing=True)
                try:
                    img.pack()
                except Exception:
                    pass
                if mat_type == 0:
                    mat_type = 1

    return build_sketchup_material(
        name=mat_name,
        rgba=(r, g, b, alpha),
        alpha=alpha,
        image=img,
        width_m=width_m,
        height_m=height_m,
        material_type=mat_type,
        colorize_type=colorize_type,
    )
