"""Value Control Box (VCB / Measurements) parser and 2D/3D GPU viewport overlays.

Draws:
1. SketchUp Model Axes (vivid solid R/G/B positive + dashed negative axes) in 3D.
2. Active CAD tool 3D preview geometry (rubberband lines, rectangles, circles,
   axis inference lines, snap markers, and Tape Measure construction guides).
3. SketchUp Measurements Box (VCB) in the bottom-right corner + inference badge
   near the mouse cursor.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Optional

import blf
import bpy
import gpu
from bpy_extras import view3d_utils
from gpu_extras.batch import batch_for_shader
from mathutils import Vector
from mathutils.geometry import tessellate_polygon

# ---------------------------------------------------------------------------
# Unit-aware VCB Parsing
# ---------------------------------------------------------------------------

_UNIT_FACTORS = {
    "m": 1.0,
    "cm": 0.01,
    "mm": 0.001,
    "km": 1000.0,
    "in": 0.0254,
    '"': 0.0254,
    "ft": 0.3048,
    "'": 0.3048,
}


def default_unit_factor(scene: Optional[bpy.types.Scene]) -> float:
    """Return meters-per-typed-unit based on scene unit settings."""
    if not scene:
        return 1.0
    lu = scene.unit_settings.length_unit
    return {
        'METERS': 1.0,
        'CENTIMETERS': 0.01,
        'MILLIMETERS': 0.001,
        'KILOMETERS': 1000.0,
        'INCHES': 0.0254,
        'FEET': 0.3048,
    }.get(lu, 1.0)


def format_length(meters: float, scene: Optional[bpy.types.Scene] = None) -> str:
    """Format a length in meters according to the active SketchUp unit preset."""
    lu = scene.unit_settings.length_unit if scene else 'METERS'
    if lu == 'MILLIMETERS':
        return f"{meters * 1000.0:.1f} mm"
    if lu == 'CENTIMETERS':
        return f"{meters * 100.0:.2f} cm"
    if lu == 'INCHES':
        return f'{meters / 0.0254:.2f}"'
    if lu == 'FEET':
        return f"{meters / 0.3048:.2f}'"
    return f"{meters:.3f} m"


def parse_length(text: str, scene: Optional[bpy.types.Scene] = None) -> Optional[float]:
    """Parse a SketchUp length string into Blender meters.

    Examples:
        "3.5" -> 3.5m (if meters active)
        "3,5" -> 3.5m (Brazilian/EU decimal comma supported)
        "120cm" -> 1.2m
        "450mm" -> 0.45m
        "4'6\"" -> 1.3716m
    """
    s = text.strip().lower()
    if not s:
        return None

    # Feet + inches shorthand: e.g. 4'6"
    m_fi = re.fullmatch(r"([+-]?\d+(?:[.,]\d+)?)'\s*(\d+(?:[.,]\d+)?)?\"?", s)
    if m_fi:
        ft = float(m_fi.group(1).replace(",", "."))
        inch = float(m_fi.group(2).replace(",", ".")) if m_fi.group(2) else 0.0
        sign = -1.0 if ft < 0 else 1.0
        return sign * (abs(ft) * 0.3048 + inch * 0.0254)

    m = re.fullmatch(r"([+-]?\d+(?:[.,]\d+)?)\s*(mm|cm|km|m|in|ft|\"|')?", s)
    if not m:
        return None
    val = float(m.group(1).replace(",", "."))
    unit = m.group(2)
    factor = _UNIT_FACTORS[unit] if unit else default_unit_factor(scene)
    return val * factor


def parse_pair_lengths(text: str, scene: Optional[bpy.types.Scene] = None) -> Optional[tuple[float, float]]:
    """Parse a 2D dimension pair like '4, 2.5', '4;2.5', or '400cm;250cm'."""
    s = text.strip()
    if not s:
        return None
    if ";" in s:
        parts = [p.strip() for p in s.split(";")]
    elif "," in s:
        parts = [p.strip() for p in s.split(",")]
    else:
        return None
    if len(parts) != 2:
        return None
    a = parse_length(parts[0], scene)
    b = parse_length(parts[1], scene)
    if a is None or b is None:
        return None
    return (a, b)


def parse_float(text: str) -> Optional[float]:
    s = text.strip().lower().replace("deg", "").replace("°", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def parse_sides(text: str) -> Optional[int]:
    """Parse SketchUp polygon/circle side count like '32s' or '6s'."""
    m = re.fullmatch(r"(\d+)\s*s", text.strip().lower())
    if not m:
        return None
    return max(3, min(256, int(m.group(1))))


def parse_array_count(text: str) -> Optional[tuple[str, int]]:
    """Parse SketchUp copy array modifier: '3x', '*3', 'x3', '/4'."""
    s = text.strip().lower()
    m_mul = re.fullmatch(r"(?:(\d+)\s*[x*]|[x*]\s*(\d+))", s)
    if m_mul:
        n = int(m_mul.group(1) or m_mul.group(2))
        return ("MULTIPLY", max(1, min(200, n)))
    m_div = re.fullmatch(r"/\s*(\d+)", s)
    if m_div:
        n = int(m_div.group(1))
        return ("DIVIDE", max(1, min(200, n)))
    return None


def _has_explicit_unit(token: str) -> bool:
    s = token.strip().lower()
    if not s:
        return False
    if "'" in s or '"' in s:
        return True
    return bool(re.search(r"(mm|cm|km|in|ft|m)$", s))


def parse_scale_vcb(
    text: str,
    scene: Optional[bpy.types.Scene] = None,
) -> Optional[list[Optional[tuple[str, float]]]]:
    """Parse SketchUp Scale VCB input into per-axis ('FACTOR', val) or ('LENGTH', meters) entries.

    Examples:
        "1.5" / "1,5"      -> [('FACTOR', 1.5)]
        "-1"               -> [('FACTOR', -1.0)]
        "250cm" / "3m"     -> [('LENGTH', 2.5)] / [('LENGTH', 3.0)]
        "2;0,5" / "2, 0.5" -> [('FACTOR', 2.0), ('FACTOR', 0.5)]
        ";2" / ",2"        -> [None, ('FACTOR', 2.0)]
        "3m;2m;1m"         -> [('LENGTH', 3.0), ('LENGTH', 2.0), ('LENGTH', 1.0)]
    """
    s = text.strip()
    if not s:
        return None

    if ";" in s:
        raw_tokens = [p.strip() for p in s.split(";")]
    elif "," in s:
        parts = [p.strip() for p in s.split(",")]
        # Distinguish pt-BR single decimal ("1,5") from multi-axis ("2, 1.5", ",2", "3m,2m", "2,1,0.5")
        is_multi = (
            len(parts) > 2
            or any(p == "" or "." in p or _has_explicit_unit(p) for p in parts)
            or ", " in s
            or " ," in s
        )
        raw_tokens = parts if is_multi else [s]
    else:
        raw_tokens = [s]

    if len(raw_tokens) > 3:
        return None

    out: list[Optional[tuple[str, float]]] = []
    any_valid = False
    for tok in raw_tokens:
        if not tok:
            out.append(None)
            continue
        if _has_explicit_unit(tok):
            length = parse_length(tok, scene)
            if length is None or abs(length) < 1e-6:
                return None
            out.append(('LENGTH', length))
            any_valid = True
        else:
            factor = parse_float(tok)
            if factor is None or abs(factor) < 1e-6:
                return None
            out.append(('FACTOR', factor))
            any_valid = True

    return out if any_valid else None


def parse_coords(
    text: str,
    scene: Optional[bpy.types.Scene] = None,
) -> Optional[tuple[str, Vector]]:
    """Parse SketchUp absolute ``[x, y, z]`` or relative ``<x, y, z>`` VCB coordinates.

    Supports both ``,`` (en-US) and ``;`` (pt-BR) separators and unit suffixes (m, cm, mm, in, ft).
    Returns ``('ABS', Vector)`` or ``('REL', Vector)`` or ``None``.
    """
    s = text.strip()
    if len(s) < 3:
        return None
    if s[0] == "[" and s[-1] == "]":
        mode = 'ABS'
    elif s[0] == "<" and s[-1] == ">":
        mode = 'REL'
    else:
        return None

    inner = s[1:-1].strip()
    if not inner:
        return None
    sep = ";" if ";" in inner else ","
    parts = [p.strip() for p in inner.split(sep)]
    if len(parts) not in (2, 3):
        return None
    vals: list[float] = []
    for p in parts:
        v = parse_length(p, scene)
        if v is None:
            return None
        vals.append(v)
    if len(vals) == 2:
        vals.append(0.0)
    return (mode, Vector((vals[0], vals[1], vals[2])))


def handle_vcb_key_event(event: bpy.types.Event, scene: bpy.types.Scene) -> str:
    """Process numeric/text input keys into ``scene.skp.vcb_buffer``.

    Returns:
        'CONSUMED' if a character was appended/deleted,
        'COMMIT' if Enter/NumpadEnter was pressed with non-empty buffer,
        'IGNORE' otherwise.
    """
    if event.value != 'PRESS':
        return 'IGNORE'

    skp = scene.skp
    if event.type in {'RET', 'NUMPAD_ENTER'}:
        if skp.vcb_buffer.strip():
            return 'COMMIT'
        return 'IGNORE'

    if event.ctrl or event.alt or event.oskey:
        return 'IGNORE'

    if event.type == 'BACK_SPACE':
        if skp.vcb_buffer:
            skp.vcb_buffer = skp.vcb_buffer[:-1]
            return 'CONSUMED'
        return 'IGNORE'

    # Accept digits, decimal separators, units, semicolon, minus, slash, quotes, brackets, x, s
    ch = event.unicode
    if ch and ch in "0123456789.,;-/x*mcikftsn'\" []<>":
        # Avoid consuming single-letter tool hotkeys unless buffer already started or it's numeric
        if ch.isalpha() and not skp.vcb_buffer and ch not in ("x",):
            return 'IGNORE'
        if ch == " " and not skp.vcb_buffer:
            return 'IGNORE'
        skp.vcb_buffer += ch
        return 'CONSUMED'

    return 'IGNORE'


# ---------------------------------------------------------------------------
# Shared live draw state for 3D CAD tools & inference feedback
# ---------------------------------------------------------------------------

@dataclass
class OverlayState:
    """Mutable preview geometry shared between active modal tools and GPU draw hooks."""

    # List of (p1, p2, rgba, width, dashed)
    lines: list[tuple[Vector, Vector, tuple[float, float, float, float], float, bool]] = field(default_factory=list)
    # List of (triangle_verts, rgba) for translucent face previews
    polys: list[tuple[list[Vector], tuple[float, float, float, float]]] = field(default_factory=list)
    # List of world-space polygon vertex loops rendered with SketchUp 2027 #0001FF 8x8 stipple (Push/Pull hover)
    stipple_polys: list[list[Vector]] = field(default_factory=list)
    # List of (point_3d, rgba, size) for legacy 3D snap dots
    points: list[tuple[Vector, tuple[float, float, float, float], float]] = field(default_factory=list)
    # List of (point_3d, shape, rgba, size_px) for authentic SketchUp 2D vector markers
    # Supported shapes: 'CIRCLE', 'SQUARE', 'DIAMOND', 'CROSS_X'
    markers: list[tuple[Vector, str, tuple[float, float, float, float], float]] = field(default_factory=list)
    # Construction guides persisted across tools (Tape Measure): list of (p1, p2)
    guides: list[tuple[Vector, Vector]] = field(default_factory=list)
    # Cursor tooltip (screen_xy, text, badge_rgba)
    cursor_pos: Optional[tuple[float, float]] = None
    cursor_label: str = ""
    cursor_color: tuple[float, float, float, float] = (0.15, 0.72, 0.30, 1.0)

    def add_marker(
        self,
        point_3d: Vector,
        shape: str,
        rgba: tuple[float, float, float, float],
        size_px: float = 9.0,
    ):
        self.markers.append((point_3d, shape, rgba, size_px))

    def clear_preview(self):
        self.lines.clear()
        self.polys.clear()
        self.stipple_polys.clear()
        self.points.clear()
        self.markers.clear()
        self.cursor_label = ""


OVERLAY_STATE = OverlayState()

_DRAW_HANDLE_3D = None
_DRAW_HANDLE_2D = None


# ---------------------------------------------------------------------------
# GPU 3D Drawing (Model Axes + Tool Previews + Guides)
# ---------------------------------------------------------------------------

def _dashed_segments(p1: Vector, p2: Vector, dash: float = 0.22, gap: float = 0.16) -> list[Vector]:
    delta = p2 - p1
    dist = delta.length
    if dist < 1e-5:
        return []
    direction = delta / dist
    verts: list[Vector] = []
    t = 0.0
    step = dash + gap
    while t < dist:
        t_end = min(dist, t + dash)
        verts.append(p1 + direction * t)
        verts.append(p1 + direction * t_end)
        t += step
    return verts


_BACK_SHADER = None
_EDGE_SHADER = None
_STIPPLE_SHADER = None


def _skp_stipple_shader():
    """Exact SketchUp 2027 screen-space 8x8 staggered blue stipple shader for selected faces.

    Measured live from SketchUp Pro 27.0.300:
    100% opaque #0001FF dots at (x%8, y%8) in {(1,1), (5,1), (3,5), (7,5)} (density 6.25%).
    """
    global _STIPPLE_SHADER
    if _STIPPLE_SHADER is None:
        info = gpu.types.GPUShaderCreateInfo()
        info.push_constant('MAT4', 'mvp')
        info.push_constant('VEC4', 'stipple_color')
        info.push_constant('INT', 'dot_scale')
        info.vertex_in(0, 'VEC3', 'pos')
        info.fragment_out(0, 'VEC4', 'fragColor')
        info.vertex_source("""
            void main() {
                vec4 p = mvp * vec4(pos, 1.0);
                p.z -= 0.0000025 * p.w;
                gl_Position = p;
            }
        """)
        info.fragment_source("""
            void main() {
                int sc = max(dot_scale, 1);
                ivec2 p = (ivec2(gl_FragCoord.xy) / sc) & 7;
                bool hit = (p.y == 1 && (p.x == 1 || p.x == 5)) ||
                           (p.y == 5 && (p.x == 3 || p.x == 7));
                if (!hit) discard;
                fragColor = stipple_color;
            }
        """)
        _STIPPLE_SHADER = gpu.shader.create_from_info(info)
    return _STIPPLE_SHADER


def _skp_edge_shader():
    """Crisp depth-biased SketchUp edge shader (prevents Z-fighting & skips hidden bridge edges)."""
    global _EDGE_SHADER
    if _EDGE_SHADER is None:
        info = gpu.types.GPUShaderCreateInfo()
        info.push_constant('MAT4', 'mvp')
        info.push_constant('VEC4', 'edge_color')
        info.vertex_in(0, 'VEC3', 'pos')
        info.fragment_out(0, 'VEC4', 'fragColor')
        info.vertex_source("""
            void main() {
                vec4 p = mvp * vec4(pos, 1.0);
                // Slight depth bias (~2mm in view space) keeps crisp #000000 edges without wall bleed-through
                p.z -= 0.000003 * p.w;
                gl_Position = p;
            }
        """)
        info.fragment_source("""
            void main() {
                fragColor = edge_color;
            }
        """)
        _EDGE_SHADER = gpu.shader.create_from_info(info)
    return _EDGE_SHADER


def _back_edge_shader():
    """Screen-space dashes independent of model scale and zoom."""
    global _BACK_SHADER
    if _BACK_SHADER is None:
        interface = gpu.types.GPUStageInterfaceInfo('skp_back_edges')
        interface.flat('VEC2', 'edge_dir')
        info = gpu.types.GPUShaderCreateInfo()
        info.push_constant('MAT4', 'mvp')
        info.push_constant('VEC2', 'viewport')
        info.vertex_in(0, 'VEC3', 'pos')
        info.vertex_in(1, 'VEC3', 'other')
        info.vertex_out(interface)
        info.fragment_out(0, 'VEC4', 'fragColor')
        info.vertex_source("""
            void main() {
                vec4 p = mvp * vec4(pos, 1.0);
                vec4 q = mvp * vec4(other, 1.0);
                vec2 delta = (p.xy * q.w - q.xy * p.w) * viewport;
                edge_dir = delta / max(length(delta), 1e-8);
                // Pull slightly forward so visible edges fail the GREATER test.
                p.z -= 0.000002 * p.w;
                gl_Position = p;
            }
        """)
        info.fragment_source("""
            void main() {
                if (mod(dot(gl_FragCoord.xy, edge_dir), 9.0) >= 5.0) discard;
                fragColor = vec4(0.09, 0.10, 0.12, 0.68);
            }
        """)
        _BACK_SHADER = gpu.shader.create_from_info(info)
    return _BACK_SHADER


def _edge_positions(obj, graph):
    """Return flat (2*E, 3) float32 positions of all visible non-bridge edges of ``obj``."""
    normal_pos, profile_pos = _split_edge_positions(obj, graph, skip_soft_smooth=False)
    import numpy as np
    if len(normal_pos) and len(profile_pos):
        return np.vstack((normal_pos, profile_pos))
    return normal_pos if len(normal_pos) else profile_pos


def _split_edge_positions(obj, graph, *, skip_soft_smooth: bool = True, rv3d=None):
    """Extract ``(normal_edges_pos, profile_edges_pos)`` skipping hidden & ``skp_bridge_edge == 1`` edges,
    and promoting dynamic camera-tracked silhouette edges on smooth curved surfaces into profiles."""
    import numpy as np
    empty = np.empty((0, 3), dtype=np.float32)

    cam_local = None
    view_dir_local = None
    is_persp = True
    if rv3d is not None:
        try:
            obj_inv = obj.matrix_world.inverted()
            is_persp = bool(rv3d.is_perspective)
            if is_persp:
                cam_local = obj_inv @ rv3d.view_matrix.inverted().translation
            else:
                vdir_w = -(rv3d.view_rotation @ Vector((0.0, 0.0, 1.0)))
                view_dir_local = (obj_inv.to_3x3() @ vdir_w).normalized()
        except Exception:
            cam_local = None
            view_dir_local = None

    if obj.mode == 'EDIT':
        import bmesh
        bm = bmesh.from_edit_mesh(obj.data)
        bridge_layer = bm.edges.layers.int.get("skp_bridge_edge")
        norm_pts = []
        prof_pts = []
        for e in bm.edges:
            if e.hide:
                continue
            if bridge_layer is not None and e[bridge_layer] != 0:
                continue
            nf = len(e.link_faces)
            if skip_soft_smooth and nf == 2 and e.smooth and e.link_faces[0].smooth and e.link_faces[1].smooth:
                if cam_local is not None or view_dir_local is not None:
                    f0, f1 = e.link_faces[0], e.link_faces[1]
                    if is_persp and cam_local is not None:
                        fr0 = (f0.calc_center_median() - cam_local).dot(f0.normal) < 0.0
                        fr1 = (f1.calc_center_median() - cam_local).dot(f1.normal) < 0.0
                    elif view_dir_local is not None:
                        fr0 = f0.normal.dot(view_dir_local) < 0.0
                        fr1 = f1.normal.dot(view_dir_local) < 0.0
                    else:
                        fr0 = fr1 = True
                    if fr0 != fr1:
                        p0, p1 = tuple(e.verts[0].co), tuple(e.verts[1].co)
                        prof_pts.append(p0)
                        prof_pts.append(p1)
                continue
            p0, p1 = tuple(e.verts[0].co), tuple(e.verts[1].co)
            if nf <= 1:
                prof_pts.append(p0)
                prof_pts.append(p1)
            else:
                norm_pts.append(p0)
                norm_pts.append(p1)
        norm_arr = np.asarray(norm_pts, dtype=np.float32).reshape(-1, 3) if norm_pts else empty
        prof_arr = np.asarray(prof_pts, dtype=np.float32).reshape(-1, 3) if prof_pts else empty
        return norm_arr, prof_arr

    mesh = obj.evaluated_get(graph).data
    n_verts = len(mesh.vertices)
    n_edges = len(mesh.edges)
    if n_verts == 0 or n_edges == 0:
        return empty, empty

    vertices = np.empty((n_verts, 3), dtype=np.float32)
    indices = np.empty((n_edges, 2), dtype=np.int32)
    mesh.vertices.foreach_get('co', vertices.ravel())
    mesh.edges.foreach_get('vertices', indices.ravel())

    visible = np.ones(n_edges, dtype=bool)
    hidden = mesh.attributes.get('.hide_edge')
    if hidden and len(hidden.data) == n_edges:
        h_mask = np.empty(n_edges, dtype=bool)
        hidden.data.foreach_get('value', h_mask)
        visible &= ~h_mask

    # 100% invisible artificial bridge edges (Virtual Face + Hidden Bridge Edges)
    bridge_attr = mesh.attributes.get('skp_bridge_edge')
    if bridge_attr and bridge_attr.domain == 'EDGE' and len(bridge_attr.data) == n_edges:
        b_vals = np.empty(n_edges, dtype=np.int32)
        bridge_attr.data.foreach_get('value', b_vals)
        visible &= (b_vals == 0)

    n_loops = len(mesh.loops)
    if n_loops > 0:
        loop_edges = np.empty(n_loops, dtype=np.int32)
        mesh.loops.foreach_get('edge_index', loop_edges)
        edge_face_counts = np.bincount(loop_edges, minlength=n_edges)[:n_edges]
    else:
        edge_face_counts = np.zeros(n_edges, dtype=np.int32)

    sil_mask = np.zeros(n_edges, dtype=bool)
    # Hide SketchUp soft+smooth interior edges (e.g. cylinder/sphere meridians) while promoting
    # dynamic camera-tracked silhouette edges into crisp 2.2px black profiles!
    if skip_soft_smooth and len(mesh.polygons) > 0 and n_loops > 0:
        n_polys = len(mesh.polygons)
        poly_smooth = np.empty(n_polys, dtype=bool)
        mesh.polygons.foreach_get('use_smooth', poly_smooth)
        if poly_smooth.any():
            loop_totals = np.empty(n_polys, dtype=np.int32)
            mesh.polygons.foreach_get('loop_total', loop_totals)
            loop_smooth = np.repeat(poly_smooth, loop_totals)
            smooth_face_cnt = np.bincount(loop_edges[loop_smooth], minlength=n_edges)[:n_edges]
            is_sharp = np.zeros(n_edges, dtype=bool)
            sharp_attr = mesh.attributes.get('sharp_edge')
            if sharp_attr and sharp_attr.domain == 'EDGE' and len(sharp_attr.data) == n_edges:
                sharp_attr.data.foreach_get('value', is_sharp)
            soft_smooth = visible & (edge_face_counts == 2) & (smooth_face_cnt == 2) & (~is_sharp)
            if soft_smooth.any():
                visible &= ~soft_smooth
                if cam_local is not None or view_dir_local is not None:
                    p_normals = np.empty((n_polys, 3), dtype=np.float32)
                    mesh.polygons.foreach_get('normal', p_normals.ravel())
                    if is_persp and cam_local is not None:
                        p_centers = np.empty((n_polys, 3), dtype=np.float32)
                        mesh.polygons.foreach_get('center', p_centers.ravel())
                        cam_arr = np.array((cam_local.x, cam_local.y, cam_local.z), dtype=np.float32)
                        front = ((p_centers - cam_arr) * p_normals).sum(axis=1) < 0.0
                    else:
                        vdir_arr = np.array((view_dir_local.x, view_dir_local.y, view_dir_local.z), dtype=np.float32)
                        front = (p_normals @ vdir_arr) < 0.0
                    loop_front = np.repeat(front, loop_totals)
                    front_cnt = np.bincount(loop_edges[loop_front], minlength=n_edges)[:n_edges]
                    sil_mask = soft_smooth & (front_cnt == 1)

    prof_mask = (visible & (edge_face_counts <= 1)) | sil_mask
    norm_mask = visible & (edge_face_counts >= 2)
    norm_arr = vertices[indices[norm_mask].ravel()] if norm_mask.any() else empty
    prof_arr = vertices[indices[prof_mask].ravel()] if prof_mask.any() else empty
    return norm_arr, prof_arr


def _draw_sketchup_edges(context):
    """Draw SketchUp #000000 edges (1.2px) and Profiles (2.2px), skipping ``skp_bridge_edge == 1``."""
    skp = context.scene.skp
    if not skp.show_edges and not skp.show_profiles:
        return
    space = context.space_data
    if space and space.shading.type == 'WIREFRAME':
        return

    shader = _skp_edge_shader()
    graph = context.evaluated_depsgraph_get()
    persp = context.region_data.perspective_matrix
    gpu.state.depth_test_set('LESS_EQUAL')
    shader.bind()

    for obj in context.visible_objects:
        if obj.type != 'MESH' or obj.display_type == 'BOUNDS' or obj.data is None:
            continue
        # Ensure Blender's own per-object wireframe never reveals bridge edges
        if obj.show_wire:
            obj.show_wire = False
        norm_pos, prof_pos = _split_edge_positions(obj, graph, skip_soft_smooth=True, rv3d=context.region_data)
        mvp = persp @ obj.matrix_world
        shader.uniform_float('mvp', mvp)

        # In Edit Mode, Blender renders active edit-object edges natively; still render crisp profiles
        if skp.show_edges and obj.mode != 'EDIT' and len(norm_pos):
            gpu.state.line_width_set(1.2)
            shader.uniform_float('edge_color', (0.04, 0.04, 0.05, 0.92))
            batch_for_shader(shader, 'LINES', {'pos': norm_pos}).draw(shader)

        if len(prof_pos) and (skp.show_profiles or (skp.show_edges and obj.mode != 'EDIT')):
            gpu.state.line_width_set(2.2 if skp.show_profiles else 1.2)
            shader.uniform_float('edge_color', (0.0, 0.0, 0.0, 0.96))
            batch_for_shader(shader, 'LINES', {'pos': prof_pos}).draw(shader)


_SKP_SEL_BLUE = (0.0, 0.004, 1.0, 1.0)     # #0001FF SketchUp HighlightColor
_SKP_LOCK_RED = (1.0, 0.0, 0.0, 1.0)       # #FF0000 SketchUp LockedColor
_BBOX_EDGE_PAIRS = (
    (0, 1), (1, 2), (2, 3), (3, 0),
    (4, 5), (5, 6), (6, 7), (7, 4),
    (0, 4), (1, 5), (2, 6), (3, 7),
)


def _draw_sketchup_selection(context):
    """Render authentic SketchUp 2027 selection visuals:
    - Selected Faces: #0001FF 8x8 staggered screen-space stipple (100% opaque, zero orange tint)
    - Selected Edges: solid #0001FF 2.2px lines (skipping hidden skp_bridge_edge == 1)
    - Selected Closed Groups/Components: 3D local bounding box in #0001FF (or #FF0000 if Locked)
    """
    import numpy as np

    rv3d = context.region_data
    if rv3d is None:
        return
    persp = rv3d.perspective_matrix
    ui_scale = float(getattr(getattr(context.preferences, "system", None), "ui_scale", 1.0))
    dot_scale = 2 if ui_scale >= 1.6 else 1

    edge_shader = _skp_edge_shader()
    stipple_shader = _skp_stipple_shader()
    gpu.state.depth_test_set('LESS_EQUAL')

    for obj in context.visible_objects:
        if obj.type != 'MESH' or obj.data is None or obj.display_type == 'BOUNDS':
            continue
        is_container = bool(obj.get("skp_is_group") or obj.get("skp_is_component"))

        # 1. Closed Group / Component selected -> 3D local bounding box (#0001FF or #FF0000 Locked)
        if obj.mode != 'EDIT' and is_container:
            if not obj.select_get():
                continue
            bb = [Vector(c) for c in obj.bound_box]
            if len(bb) == 8:
                center_l = sum(bb, Vector((0.0, 0.0, 0.0))) / 8.0
                pts = [center_l + (c - center_l) * 1.003 for c in bb]
                line_pts = []
                for i0, i1 in _BBOX_EDGE_PAIRS:
                    line_pts.append(pts[i0])
                    line_pts.append(pts[i1])
                is_locked = bool(obj.lock_location[0])
                edge_shader.bind()
                edge_shader.uniform_float('mvp', persp @ obj.matrix_world)
                edge_shader.uniform_float('edge_color', _SKP_LOCK_RED if is_locked else _SKP_SEL_BLUE)
                gpu.state.line_width_set(2.0)
                batch_for_shader(edge_shader, 'LINES', {'pos': line_pts}).draw(edge_shader)
            continue

        # 2. Edit Mode -> draw #0001FF 8x8 stipple on selected BMFaces & 2.2px #0001FF on selected BMEdges
        if obj.mode == 'EDIT':
            import bmesh
            bm = bmesh.from_edit_mesh(obj.data)
            bridge_layer = bm.edges.layers.int.get("skp_bridge_edge")
            mvp = persp @ obj.matrix_world

            sel_tri_pts = []
            for lt in bm.calc_loop_triangles():
                f = lt[0].face
                if f.is_valid and f.select and not f.hide:
                    sel_tri_pts.append(tuple(lt[0].vert.co))
                    sel_tri_pts.append(tuple(lt[1].vert.co))
                    sel_tri_pts.append(tuple(lt[2].vert.co))
            if sel_tri_pts:
                stipple_shader.bind()
                stipple_shader.uniform_float('mvp', mvp)
                stipple_shader.uniform_float('stipple_color', _SKP_SEL_BLUE)
                stipple_shader.uniform_int('dot_scale', dot_scale)
                batch_for_shader(stipple_shader, 'TRIS', {'pos': sel_tri_pts}).draw(stipple_shader)

            sel_edge_pts = []
            for e in bm.edges:
                if e.is_valid and e.select and not e.hide:
                    if bridge_layer is not None and e[bridge_layer] != 0:
                        continue
                    sel_edge_pts.append(tuple(e.verts[0].co))
                    sel_edge_pts.append(tuple(e.verts[1].co))
            if sel_edge_pts:
                edge_shader.bind()
                edge_shader.uniform_float('mvp', mvp)
                edge_shader.uniform_float('edge_color', _SKP_SEL_BLUE)
                gpu.state.line_width_set(2.2)
                batch_for_shader(edge_shader, 'LINES', {'pos': sel_edge_pts}).draw(edge_shader)
            continue

        # 3. Object Mode LOOSE mesh -> draw native sub-element selection (poly.select + edge.select)!
        me = obj.data
        n_verts = len(me.vertices)
        n_edges = len(me.edges)
        n_polys = len(me.polygons)
        if n_verts == 0:
            continue

        poly_sel = np.empty(n_polys, dtype=bool)
        if n_polys > 0:
            me.polygons.foreach_get('select', poly_sel)
        edge_sel = np.empty(n_edges, dtype=bool)
        if n_edges > 0:
            me.edges.foreach_get('select', edge_sel)
            # Exclude hidden edges and skp_bridge_edge == 1 from blue highlight
            hide_attr = me.attributes.get('.hide_edge')
            if hide_attr and len(hide_attr.data) == n_edges:
                h_mask = np.empty(n_edges, dtype=bool)
                hide_attr.data.foreach_get('value', h_mask)
                edge_sel &= ~h_mask
            b_attr = me.attributes.get('skp_bridge_edge')
            if b_attr and b_attr.domain == 'EDGE' and len(b_attr.data) == n_edges:
                b_vals = np.empty(n_edges, dtype=np.int32)
                b_attr.data.foreach_get('value', b_vals)
                edge_sel &= (b_vals == 0)

        has_sub_sel = bool((n_polys > 0 and poly_sel.any()) or (n_edges > 0 and edge_sel.any()))
        if not has_sub_sel:
            # Fallback for non-loose native Blender objects selected in Object Mode
            if obj.select_get() and not obj.get("skp_is_loose"):
                bb = [Vector(c) for c in obj.bound_box]
                if len(bb) == 8:
                    line_pts = []
                    for i0, i1 in _BBOX_EDGE_PAIRS:
                        line_pts.append(bb[i0])
                        line_pts.append(bb[i1])
                    edge_shader.bind()
                    edge_shader.uniform_float('mvp', persp @ obj.matrix_world)
                    edge_shader.uniform_float('edge_color', _SKP_SEL_BLUE)
                    gpu.state.line_width_set(1.8)
                    batch_for_shader(edge_shader, 'LINES', {'pos': line_pts}).draw(edge_shader)
            continue

        mvp = persp @ obj.matrix_world
        vertices = np.empty((n_verts, 3), dtype=np.float32)
        me.vertices.foreach_get('co', vertices.ravel())

        if n_polys > 0 and poly_sel.any():
            me.calc_loop_triangles()
            n_tris = len(me.loop_triangles)
            if n_tris > 0:
                tri_poly = np.empty(n_tris, dtype=np.int32)
                me.loop_triangles.foreach_get('polygon_index', tri_poly)
                t_mask = poly_sel[tri_poly]
                if t_mask.any():
                    tri_verts = np.empty((n_tris, 3), dtype=np.int32)
                    me.loop_triangles.foreach_get('vertices', tri_verts.ravel())
                    pos_arr = vertices[tri_verts[t_mask].ravel()]
                    stipple_shader.bind()
                    stipple_shader.uniform_float('mvp', mvp)
                    stipple_shader.uniform_float('stipple_color', _SKP_SEL_BLUE)
                    stipple_shader.uniform_int('dot_scale', dot_scale)
                    batch_for_shader(stipple_shader, 'TRIS', {'pos': pos_arr}).draw(stipple_shader)

        if n_edges > 0 and edge_sel.any():
            e_idx = np.empty((n_edges, 2), dtype=np.int32)
            me.edges.foreach_get('vertices', e_idx.ravel())
            e_pos = vertices[e_idx[edge_sel].ravel()]
            edge_shader.bind()
            edge_shader.uniform_float('mvp', mvp)
            edge_shader.uniform_float('edge_color', _SKP_SEL_BLUE)
            gpu.state.line_width_set(2.2)
            batch_for_shader(edge_shader, 'LINES', {'pos': e_pos}).draw(edge_shader)

    gpu.state.line_width_set(1.0)


def _draw_back_edges(context):
    shader = _back_edge_shader()
    graph = context.evaluated_depsgraph_get()
    old_mask = gpu.state.depth_mask_get()
    gpu.state.depth_mask_set(False)
    gpu.state.depth_test_set('GREATER')
    gpu.state.line_width_set(1.0)
    try:
        shader.bind()
        shader.uniform_float('viewport', (context.region.width, context.region.height))
        for obj in context.visible_objects:
            if obj.type != 'MESH' or obj.display_type == 'BOUNDS':
                continue
            pos = _edge_positions(obj, graph)
            if len(pos):
                other = pos.reshape(-1, 2, 3)[:, ::-1, :].copy().reshape(-1, 3)
                shader.uniform_float('mvp', context.region_data.perspective_matrix @ obj.matrix_world)
                batch_for_shader(shader, 'LINES', {'pos': pos, 'other': other}).draw(shader)
    finally:
        gpu.state.depth_mask_set(old_mask)
        gpu.state.depth_test_set('LESS_EQUAL')


def _draw_3d_callback():
    from .mode_manager import is_sketchup_context

    context = bpy.context
    if not context or not context.scene or not hasattr(context.scene, "skp"):
        return
    if not is_sketchup_context(context):
        return

    skp = context.scene.skp
    try:
        shader = gpu.shader.from_builtin('UNIFORM_COLOR')
    except Exception:
        return

    gpu.state.blend_set('ALPHA')
    gpu.state.depth_test_set('LESS_EQUAL')

    if skp.show_back_edges:
        _draw_back_edges(context)

    # 0. SketchUp GPU Edge & Profile Renderer (100% skips skp_bridge_edge == 1 and soft+smooth edges!)
    _draw_sketchup_edges(context)

    # 0b. Authentic SketchUp 2027 Selection Visuals (#0001FF 8x8 stipple, #0001FF 2px edges, 3D bbox)
    _draw_sketchup_selection(context)

    # 1. SketchUp Model Axes (solid positive R/G/B + dashed negative R/G/B)
    if skp.show_axes:
        axis_len = 250.0
        axes = [
            (Vector((1, 0, 0)), (0.86, 0.14, 0.14, 0.95)),  # Red X
            (Vector((0, 1, 0)), (0.12, 0.65, 0.22, 0.95)),  # Green Y
            (Vector((0, 0, 1)), (0.12, 0.38, 0.88, 0.95)),  # Blue Z
        ]
        gpu.state.line_width_set(1.6)
        shader.bind()
        for vec, col in axes:
            # Solid positive axis
            batch_pos = batch_for_shader(shader, 'LINES', {"pos": [Vector((0, 0, 0)), vec * axis_len]})
            shader.uniform_float("color", col)
            batch_pos.draw(shader)
            # Dashed negative axis (nearer range for crisp dotted SketchUp look)
            neg_verts = _dashed_segments(Vector((0, 0, 0)), -vec * 60.0, dash=0.35, gap=0.35)
            if neg_verts:
                batch_neg = batch_for_shader(shader, 'LINES', {"pos": neg_verts})
                shader.uniform_float("color", (col[0], col[1], col[2], 0.65))
                batch_neg.draw(shader)

    # 2. Persistent Tape Measure Construction Guides (dashed dark grey)
    if skp.show_guides and OVERLAY_STATE.guides:
        gpu.state.line_width_set(1.3)
        shader.bind()
        shader.uniform_float("color", (0.15, 0.15, 0.18, 0.80))
        all_guide_verts: list[Vector] = []
        for g1, g2 in OVERLAY_STATE.guides:
            all_guide_verts.extend(_dashed_segments(g1, g2, dash=0.18, gap=0.14))
        if all_guide_verts:
            batch_g = batch_for_shader(shader, 'LINES', {"pos": all_guide_verts})
            batch_g.draw(shader)

    # 2b. Authentic SketchUp Group/Component Edit Context dashed grey 3D bounding box
    if context.mode == 'EDIT_MESH' and context.edit_object and context.edit_object.type == 'MESH':
        edit_obj = context.edit_object
        mw = edit_obj.matrix_world
        bb = [Vector(c) for c in edit_obj.bound_box]
        if len(bb) == 8:
            center_l = sum(bb, Vector((0.0, 0.0, 0.0))) / 8.0
            # Pad slightly outward so the dashed context box frames the geometry cleanly
            corners = [mw @ (center_l + (c - center_l) * 1.015) for c in bb]
            bb_edges = (
                (0, 1), (1, 2), (2, 3), (3, 0),
                (4, 5), (5, 6), (6, 7), (7, 4),
                (0, 4), (1, 5), (2, 6), (3, 7),
            )
            box_verts: list[Vector] = []
            for i0, i1 in bb_edges:
                edge_len = (corners[i1] - corners[i0]).length
                dash_s = max(0.03, min(0.14, edge_len * 0.04))
                box_verts.extend(_dashed_segments(corners[i0], corners[i1], dash=dash_s, gap=dash_s))
            if box_verts:
                gpu.state.depth_test_set('LESS_EQUAL')
                gpu.state.line_width_set(1.4)
                shader.bind()
                shader.uniform_float("color", (0.42, 0.44, 0.48, 0.85))
                batch_for_shader(shader, 'LINES', {"pos": box_verts}).draw(shader)

    # 3. Active Tool 3D Stipple Preview Polygons (authentic SketchUp 2027 Push/Pull #0001FF 8x8 stipple hover)
    if OVERLAY_STATE.stipple_polys and context.region_data is not None:
        tri_pts: list[tuple[float, float, float]] = []
        for verts in OVERLAY_STATE.stipple_polys:
            if len(verts) < 3:
                continue
            tri_indices = tessellate_polygon([verts])
            if tri_indices:
                for i0, i1, i2 in tri_indices:
                    a, b, c = verts[i0], verts[i1], verts[i2]
                    tri_pts.append((a.x, a.y, a.z))
                    tri_pts.append((b.x, b.y, b.z))
                    tri_pts.append((c.x, c.y, c.z))
            else:
                for i in range(1, len(verts) - 1):
                    a, b, c = verts[0], verts[i], verts[i + 1]
                    tri_pts.append((a.x, a.y, a.z))
                    tri_pts.append((b.x, b.y, b.z))
                    tri_pts.append((c.x, c.y, c.z))
        if tri_pts:
            ui_scale = float(getattr(getattr(context.preferences, "system", None), "ui_scale", 1.0))
            dot_scale = 2 if ui_scale >= 1.6 else 1
            stipple_shader = _skp_stipple_shader()
            gpu.state.depth_test_set('LESS_EQUAL')
            stipple_shader.bind()
            stipple_shader.uniform_float('mvp', context.region_data.perspective_matrix)
            stipple_shader.uniform_float('stipple_color', _SKP_SEL_BLUE)
            stipple_shader.uniform_int('dot_scale', dot_scale)
            batch_for_shader(stipple_shader, 'TRIS', {'pos': tri_pts}).draw(stipple_shader)

    # 3b. Active Tool 3D Preview Polygons (exact concave NGon triangulation via tessellate_polygon)
    if OVERLAY_STATE.polys:
        gpu.state.depth_test_set('LESS_EQUAL')
        shader.bind()
        for verts, col in OVERLAY_STATE.polys:
            if len(verts) >= 3:
                tris = []
                tri_indices = tessellate_polygon([verts])
                if tri_indices:
                    for i0, i1, i2 in tri_indices:
                        tris.extend((verts[i0], verts[i1], verts[i2]))
                else:
                    for i in range(1, len(verts) - 1):
                        tris.extend((verts[0], verts[i], verts[i + 1]))
                if tris:
                    batch_p = batch_for_shader(shader, 'TRIS', {"pos": tris})
                    shader.uniform_float("color", col)
                    batch_p.draw(shader)

    # 4. Active Tool 3D Preview Lines
    if OVERLAY_STATE.lines:
        gpu.state.depth_test_set('NONE')
        shader.bind()
        for p1, p2, col, width, dashed in OVERLAY_STATE.lines:
            gpu.state.line_width_set(width)
            verts = _dashed_segments(p1, p2, dash=0.12, gap=0.09) if dashed else [p1, p2]
            if verts:
                batch_l = batch_for_shader(shader, 'LINES', {"pos": verts})
                shader.uniform_float("color", col)
                batch_l.draw(shader)

    # 5. Active Inference Snap Points
    if OVERLAY_STATE.points:
        gpu.state.depth_test_set('NONE')
        shader.bind()
        for pt, col, size in OVERLAY_STATE.points:
            gpu.state.point_size_set(size)
            batch_pt = batch_for_shader(shader, 'POINTS', {"pos": [pt]})
            shader.uniform_float("color", col)
            batch_pt.draw(shader)

    gpu.state.line_width_set(1.0)
    gpu.state.point_size_set(1.0)
    gpu.state.depth_test_set('NONE')
    gpu.state.blend_set('NONE')


# ---------------------------------------------------------------------------
# GPU 2D Drawing (Measurements Box / VCB + Inference Tooltip)
# ---------------------------------------------------------------------------

def _draw_rect_2d(shader, x: float, y: float, w: float, h: float, fill_col, border_col=None):
    verts = [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]
    tris = [verts[0], verts[1], verts[2], verts[0], verts[2], verts[3]]
    shader.bind()
    shader.uniform_float("color", fill_col)
    batch_for_shader(shader, 'TRIS', {"pos": tris}).draw(shader)
    if border_col is not None:
        gpu.state.line_width_set(1.2)
        loop = [verts[0], verts[1], verts[1], verts[2], verts[2], verts[3], verts[3], verts[0]]
        shader.uniform_float("color", border_col)
        batch_for_shader(shader, 'LINES', {"pos": loop}).draw(shader)


def _draw_marker_2d(shader, x: float, y: float, shape: str, fill_col, size_px: float = 9.0):
    """Draw a crisp constant-pixel-size SketchUp inference or grip marker at screen (x, y)."""
    r = max(3.0, size_px * 0.5)
    outline = (0.06, 0.06, 0.08, 0.95)
    shader.bind()

    if shape == 'SQUARE':
        _draw_rect_2d(shader, x - r, y - r, r * 2.0, r * 2.0, fill_col, outline)
        return

    if shape == 'DIAMOND':
        pts = [(x, y + r * 1.2), (x + r * 1.2, y), (x, y - r * 1.2), (x - r * 1.2, y)]
        tris = [pts[0], pts[1], pts[2], pts[0], pts[2], pts[3]]
        shader.uniform_float("color", fill_col)
        batch_for_shader(shader, 'TRIS', {"pos": tris}).draw(shader)
        gpu.state.line_width_set(1.3)
        loop = [pts[0], pts[1], pts[1], pts[2], pts[2], pts[3], pts[3], pts[0]]
        shader.uniform_float("color", outline)
        batch_for_shader(shader, 'LINES', {"pos": loop}).draw(shader)
        return

    if shape == 'CROSS_X':
        d = r * 1.15
        segs = [(x - d, y - d), (x + d, y + d), (x - d, y + d), (x + d, y - d)]
        gpu.state.line_width_set(3.4)
        shader.uniform_float("color", outline)
        batch_for_shader(shader, 'LINES', {"pos": segs}).draw(shader)
        gpu.state.line_width_set(1.8)
        shader.uniform_float("color", fill_col)
        batch_for_shader(shader, 'LINES', {"pos": segs}).draw(shader)
        return

    # Default: 'CIRCLE' (Endpoint green, Midpoint cyan, Origin yellow, Center green)
    segs_n = 16
    ring = [
        (x + r * math.cos(2.0 * math.pi * i / segs_n), y + r * math.sin(2.0 * math.pi * i / segs_n))
        for i in range(segs_n)
    ]
    tris = []
    for i in range(segs_n):
        tris.extend(((x, y), ring[i], ring[(i + 1) % segs_n]))
    shader.uniform_float("color", fill_col)
    batch_for_shader(shader, 'TRIS', {"pos": tris}).draw(shader)
    loop = []
    for i in range(segs_n):
        loop.extend((ring[i], ring[(i + 1) % segs_n]))
    gpu.state.line_width_set(1.3)
    shader.uniform_float("color", outline)
    batch_for_shader(shader, 'LINES', {"pos": loop}).draw(shader)


def _draw_2d_callback():
    from .mode_manager import is_sketchup_context

    context = bpy.context
    if not context or not context.scene or not hasattr(context.scene, "skp"):
        return
    wm = context.window_manager
    if not is_sketchup_context(context) or not wm.skp.show_vcb_overlay:
        return
    region = context.region
    if not region:
        return

    skp = context.scene.skp
    try:
        shader = gpu.shader.from_builtin('UNIFORM_COLOR')
    except Exception:
        return

    gpu.state.blend_set('ALPHA')

    # 0. SketchUp 2D vector snap / grip markers (projected from 3D at constant pixel size)
    rv3d = context.region_data
    if rv3d is not None and OVERLAY_STATE.markers:
        for pt3d, shape, col, size_px in OVERLAY_STATE.markers:
            xy = view3d_utils.location_3d_to_region_2d(region, rv3d, pt3d)
            if xy is not None:
                _draw_marker_2d(shader, xy.x, xy.y, shape, col, size_px)

    font_id = 0
    if OVERLAY_STATE.cursor_label and OVERLAY_STATE.cursor_pos:
        cx, cy = OVERLAY_STATE.cursor_pos
        blf.size(font_id, 11)
        tw, th = blf.dimensions(font_id, OVERLAY_STATE.cursor_label)
        bx = cx + 14.0
        by = cy + 14.0
        _draw_rect_2d(
            shader,
            bx,
            by,
            tw + 14.0,
            th + 9.0,
            fill_col=(0.99, 0.99, 0.96, 0.94),
            border_col=OVERLAY_STATE.cursor_color,
        )
        blf.color(font_id, 0.10, 0.12, 0.14, 1.0)
        blf.position(font_id, bx + 7.0, by + 4.5, 0)
        blf.draw(font_id, OVERLAY_STATE.cursor_label)

    gpu.state.blend_set('NONE')


def register():
    global _DRAW_HANDLE_3D, _DRAW_HANDLE_2D
    if _DRAW_HANDLE_3D is None:
        _DRAW_HANDLE_3D = bpy.types.SpaceView3D.draw_handler_add(
            _draw_3d_callback, (), 'WINDOW', 'POST_VIEW'
        )
    if _DRAW_HANDLE_2D is None:
        _DRAW_HANDLE_2D = bpy.types.SpaceView3D.draw_handler_add(
            _draw_2d_callback, (), 'WINDOW', 'POST_PIXEL'
        )


def unregister():
    global _BACK_SHADER, _EDGE_SHADER, _STIPPLE_SHADER
    _BACK_SHADER = None
    _EDGE_SHADER = None
    _STIPPLE_SHADER = None
    global _DRAW_HANDLE_3D, _DRAW_HANDLE_2D
    OVERLAY_STATE.clear_preview()
    if _DRAW_HANDLE_3D is not None:
        bpy.types.SpaceView3D.draw_handler_remove(_DRAW_HANDLE_3D, 'WINDOW')
        _DRAW_HANDLE_3D = None
    if _DRAW_HANDLE_2D is not None:
        bpy.types.SpaceView3D.draw_handler_remove(_DRAW_HANDLE_2D, 'WINDOW')
        _DRAW_HANDLE_2D = None
