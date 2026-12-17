"""SketchUp Scale Tool (S) — Authentic 26/8/2-grip OBB/AABB interface, Shift/Ctrl modifiers,
reference snapping, mirror (-1), and VCB factors + absolute unit dimensions.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import bmesh
import bpy
from bpy.types import Operator
from bpy_extras import view3d_utils
from mathutils import Matrix, Vector
from mathutils.geometry import intersect_line_line, intersect_line_plane

from ..keymap_manager import viewport_modal, finish_shortcut, modal_shortcut
from ..mode_manager import is_sketchup_context
from ..vcb import (
    OVERLAY_STATE,
    handle_vcb_key_event,
    parse_scale_vcb,
)
from .cad_geometry import bake_loose_transform_to_mesh
from .inference import _find_screen_snap, raycast_scene, view_ray

# Authentic SketchUp 2021 Scale visual palette
COL_SCALE_BOX = (1.0, 0.816, 0.0, 0.96)     # Yellow #FFD000
COL_GRIP_GREEN = (0.0, 0.784, 0.0, 1.0)     # Green #00C800
COL_GRIP_RED = (1.0, 0.0, 0.0, 1.0)         # Red #FF0000 (hovered/active grip & anchor)
_AXIS_NAMES = ("Red", "Green", "Blue")


@dataclass
class ScaleGrip:
    signs: tuple[int, int, int]
    world_pos: Vector
    active_axes: tuple[int, ...]
    is_corner: bool

    def default_uniform(self) -> bool:
        return self.is_corner

    def anchor_signs(self, about_center: bool) -> tuple[int, int, int]:
        if about_center:
            return (0, 0, 0)
        return (-self.signs[0], -self.signs[1], -self.signs[2])

    def label(self, uniform: bool, about_center: bool) -> str:
        pivot_txt = "Center" if about_center else "Opposite Point"
        if uniform:
            return f"Uniform Scale about {pivot_txt}"
        axis_txt = ", ".join(_AXIS_NAMES[i] for i in self.active_axes)
        return f"{axis_txt} Scale about {pivot_txt}"


@dataclass
class ScaleBox:
    origin_world: Vector
    axes: tuple[Vector, Vector, Vector]  # Orthonormal world-space (ax, ay, az)
    half_extents: Vector                 # Half-sizes (hx, hy, hz) along axes
    active_dims: tuple[int, ...]         # Indices in (0, 1, 2) with extent > 1e-4

    def point_world(self, signs: tuple[int, int, int]) -> Vector:
        ax, ay, az = self.axes
        return (
            self.origin_world
            + ax * (signs[0] * self.half_extents.x)
            + ay * (signs[1] * self.half_extents.y)
            + az * (signs[2] * self.half_extents.z)
        )

    def world_to_local(self, pt: Vector) -> Vector:
        d = pt - self.origin_world
        return Vector((d.dot(self.axes[0]), d.dot(self.axes[1]), d.dot(self.axes[2])))

    def local_to_world(self, local_pt: Vector) -> Vector:
        return (
            self.origin_world
            + self.axes[0] * local_pt.x
            + self.axes[1] * local_pt.y
            + self.axes[2] * local_pt.z
        )

    def rotation_matrix_4x4(self) -> Matrix:
        ax, ay, az = self.axes
        return Matrix((
            (ax.x, ay.x, az.x, 0.0),
            (ax.y, ay.y, az.y, 0.0),
            (ax.z, ay.z, az.z, 0.0),
            (0.0, 0.0, 0.0, 1.0),
        ))

    def grips(self) -> list[ScaleGrip]:
        """Generate exact SketchUp grips: 26 (3D), 8 (2D), or 2 (1D)."""
        dim_count = len(self.active_dims)
        if dim_count == 0:
            return []
        ranges = [(-1, 0, 1) if i in self.active_dims else (0,) for i in range(3)]
        out: list[ScaleGrip] = []
        for sx in ranges[0]:
            for sy in ranges[1]:
                for sz in ranges[2]:
                    if sx == 0 and sy == 0 and sz == 0:
                        continue
                    signs = (sx, sy, sz)
                    active_axes = tuple(i for i, s in enumerate(signs) if s != 0)
                    is_corner = (dim_count >= 2 and len(active_axes) == dim_count)
                    out.append(ScaleGrip(
                        signs=signs,
                        world_pos=self.point_world(signs),
                        active_axes=active_axes,
                        is_corner=is_corner,
                    ))
        return out

    def wireframe_edges(self, transform: Optional[Matrix] = None) -> list[tuple[Vector, Vector]]:
        """Return world-space wireframe edge pairs for 3D box, 2D rectangle, or 1D segment."""
        def _pt(s):
            p = self.point_world(s)
            return (transform @ p) if transform is not None else p

        dims = self.active_dims
        if len(dims) == 3:
            c = [
                _pt((-1, -1, -1)), _pt((1, -1, -1)), _pt((1, 1, -1)), _pt((-1, 1, -1)),
                _pt((-1, -1, 1)), _pt((1, -1, 1)), _pt((1, 1, 1)), _pt((-1, 1, 1)),
            ]
            idx_pairs = (
                (0, 1), (1, 2), (2, 3), (3, 0),
                (4, 5), (5, 6), (6, 7), (7, 4),
                (0, 4), (1, 5), (2, 6), (3, 7),
            )
            return [(c[a], c[b]) for a, b in idx_pairs]
        if len(dims) == 2:
            d0, d1 = dims
            def _s2(a, b):
                v = [0, 0, 0]
                v[d0] = a
                v[d1] = b
                return tuple(v)
            c = [_pt(_s2(-1, -1)), _pt(_s2(1, -1)), _pt(_s2(1, 1)), _pt(_s2(-1, 1))]
            return [(c[0], c[1]), (c[1], c[2]), (c[2], c[3]), (c[3], c[0])]
        if len(dims) == 1:
            d0 = dims[0]
            s_neg = [0, 0, 0]
            s_pos = [0, 0, 0]
            s_neg[d0] = -1
            s_pos[d0] = 1
            return [(_pt(tuple(s_neg)), _pt(tuple(s_pos)))]
        return []


def _orthonormal_axes_from_matrix(mw: Matrix) -> tuple[Vector, Vector, Vector]:
    """Extract clean orthonormal world-space axes matching ``mw``'s local orientation."""
    m3 = mw.to_3x3()
    c0 = Vector((m3[0][0], m3[1][0], m3[2][0]))
    c1 = Vector((m3[0][1], m3[1][1], m3[2][1]))
    c2 = Vector((m3[0][2], m3[1][2], m3[2][2]))

    ax = c0.normalized() if c0.length > 1e-6 else Vector((1.0, 0.0, 0.0))
    # Gram-Schmidt to keep basis orthonormal even if object has prior shear/scale
    c1_orth = c1 - ax * c1.dot(ax)
    if c1_orth.length > 1e-6:
        ay = c1_orth.normalized()
    else:
        ref = Vector((0.0, 1.0, 0.0)) if abs(ax.y) < 0.9 else Vector((0.0, 0.0, 1.0))
        ay = (ref - ax * ref.dot(ax)).normalized()
    az = ax.cross(ay).normalized()
    if c2.length > 1e-6 and az.dot(c2) < 0.0:
        az = -az
    return (ax, ay, az)


def compute_scale_box(
    context: bpy.types.Context,
    targets: list[bpy.types.Object],
    edit_mode: bool = False,
) -> Optional[ScaleBox]:
    """Compute SketchUp Scale bounding box: OBB local for 1 object, AABB global for multi/Edit Mode."""
    pts_world: list[Vector] = []

    if edit_mode and context.edit_object and context.edit_object.type == 'MESH':
        edit_obj = context.edit_object
        mw = edit_obj.matrix_world
        bm = bmesh.from_edit_mesh(edit_obj.data)
        sel_verts = [v for v in bm.verts if v.select and not v.hide]
        if not sel_verts:
            sel_verts = [v for v in bm.verts if not v.hide]
        pts_world = [mw @ v.co for v in sel_verts]
        axes = (Vector((1.0, 0.0, 0.0)), Vector((0.0, 1.0, 0.0)), Vector((0.0, 0.0, 1.0)))
    else:
        if not targets:
            return None
        if len(targets) == 1:
            axes = _orthonormal_axes_from_matrix(targets[0].matrix_world)
        else:
            axes = (Vector((1.0, 0.0, 0.0)), Vector((0.0, 1.0, 0.0)), Vector((0.0, 0.0, 1.0)))

        for obj in targets:
            mw = obj.matrix_world
            if obj.type == 'MESH' and len(obj.data.vertices) > 0:
                pts_world.extend(mw @ v.co for v in obj.data.vertices)
            else:
                pts_world.extend(mw @ Vector(c) for c in obj.bound_box)

    if not pts_world:
        return None

    ax, ay, az = axes
    xs = [p.dot(ax) for p in pts_world]
    ys = [p.dot(ay) for p in pts_world]
    zs = [p.dot(az) for p in pts_world]

    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    min_z, max_z = min(zs), max(zs)

    cx = 0.5 * (min_x + max_x)
    cy = 0.5 * (min_y + max_y)
    cz = 0.5 * (min_z + max_z)

    origin = ax * cx + ay * cy + az * cz
    half_extents = Vector((0.5 * (max_x - min_x), 0.5 * (max_y - min_y), 0.5 * (max_z - min_z)))
    active_dims = tuple(i for i in range(3) if half_extents[i] * 2.0 > 1e-4)
    if not active_dims:
        return None

    return ScaleBox(origin_world=origin, axes=axes, half_extents=half_extents, active_dims=active_dims)


def compute_scale_matrix(box: ScaleBox, pivot_world: Vector, factors: Vector) -> Matrix:
    """Build world-space scale matrix around ``pivot_world`` in ``box``'s OBB frame."""
    rot = box.rotation_matrix_4x4()
    scl = Matrix.Diagonal((factors.x, factors.y, factors.z, 1.0))
    return Matrix.Translation(pivot_world) @ rot @ scl @ rot.inverted() @ Matrix.Translation(-pivot_world)


def compute_scale_factors_from_vcb(
    box: ScaleBox,
    grip: ScaleGrip,
    vcb_entries: list[Optional[tuple[str, float]]],
    uniform: bool,
) -> Vector:
    """Convert parsed SketchUp Scale VCB entries into per-axis factors ``(sx, sy, sz)``."""
    factors = Vector((1.0, 1.0, 1.0))

    def _entry_to_factor(entry: tuple[str, float], axis_idx: int) -> float:
        kind, val = entry
        if kind == 'LENGTH':
            dim = box.half_extents[axis_idx] * 2.0
            if dim < 1e-6:
                return 1.0
            return val / dim
        return val

    if len(vcb_entries) == 1 and vcb_entries[0] is not None:
        entry = vcb_entries[0]
        if uniform:
            # For uniform length entry on a corner/edge grip, reference the first active axis
            ref_axis = grip.active_axes[0] if grip.active_axes else box.active_dims[0]
            f = _entry_to_factor(entry, ref_axis)
            for i in box.active_dims:
                factors[i] = f
        else:
            for i in grip.active_axes:
                factors[i] = _entry_to_factor(entry, i)
        return factors

    # Multiple comma/semicolon entries map in order onto the grip's active axes (or box active_dims)
    axis_order = grip.active_axes if len(vcb_entries) <= len(grip.active_axes) else box.active_dims
    for entry, axis_idx in zip(vcb_entries, axis_order):
        if entry is not None:
            factors[axis_idx] = _entry_to_factor(entry, axis_idx)
    return factors


def apply_scale_to_targets(
    context: bpy.types.Context,
    targets: list[bpy.types.Object],
    orig_mats: dict[str, Matrix],
    orig_edit_verts: dict[int, Vector],
    box: ScaleBox,
    pivot_world: Vector,
    factors: Vector,
    edit_mode: bool = False,
) -> Matrix:
    """Apply scale around ``pivot_world`` to either Objects or selected Edit Mode BMesh verts."""
    m_scale = compute_scale_matrix(box, pivot_world, factors)

    if edit_mode and context.edit_object and context.edit_object.type == 'MESH':
        edit_obj = context.edit_object
        mw = edit_obj.matrix_world
        inv_mw = mw.inverted()
        local_xform = inv_mw @ m_scale @ mw
        bm = bmesh.from_edit_mesh(edit_obj.data)
        bm.verts.ensure_lookup_table()
        sel_verts = []
        for idx, orig_co in orig_edit_verts.items():
            if 0 <= idx < len(bm.verts) and bm.verts[idx].is_valid:
                bm.verts[idx].co = local_xform @ orig_co
                sel_verts.append(bm.verts[idx])
        bmesh.update_edit_mesh(edit_obj.data, loop_triangles=True, destructive=False)
        edit_obj.update_tag()
    else:
        for obj in targets:
            orig_m = orig_mats.get(obj.name)
            if orig_m is not None:
                obj.matrix_world = m_scale @ orig_m
                obj.update_tag()

    return m_scale


def finalize_edit_mirror_normals(context: bpy.types.Context, orig_edit_verts: dict[int, Vector], factors: Vector):
    """If mirroring (-1) sub-geometry in Edit Mode inverted winding, fix normals on affected faces."""
    if factors.x * factors.y * factors.z >= 0.0:
        return
    if context.mode != 'EDIT_MESH' or not context.edit_object:
        return
    bm = bmesh.from_edit_mesh(context.edit_object.data)
    bm.verts.ensure_lookup_table()
    affected = {bm.verts[i] for i in orig_edit_verts if 0 <= i < len(bm.verts) and bm.verts[i].is_valid}
    faces = [f for f in bm.faces if f.is_valid and all(v in affected for v in f.verts)]
    if faces:
        for f in faces:
            f.normal_flip()
        bmesh.update_edit_mesh(context.edit_object.data, loop_triangles=True, destructive=False)


# ---------------------------------------------------------------------------
# Interactive SketchUp Scale Operator (S)
# ---------------------------------------------------------------------------

class SKP_OT_tool_scale(Operator):
    """Scale Tool (S) — Authentic SketchUp 26/8/2-grip OBB scale box, Shift uniform toggle, Ctrl center pivot, VCB units & -1 mirror"""

    bl_idname = "skp.tool_scale"
    bl_label = "Scale (S)"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return is_sketchup_context(context) and context.area and context.area.type == 'VIEW_3D'

    def invoke(self, context, event):
        if context.area is None or context.area.type != 'VIEW_3D':
            return {'CANCELLED'}
        if context.region is None or context.region.type != 'WINDOW':
            region = next((r for r in context.area.regions if r.type == 'WINDOW'), None)
            if region is None:
                return {'CANCELLED'}
            with context.temp_override(region=region):
                return bpy.ops.skp.tool_scale('INVOKE_REGION_WIN')

        self.edit_mode: bool = (context.mode == 'EDIT_MESH' and context.edit_object is not None)
        if self.edit_mode:
            self.targets = [context.edit_object]
        else:
            self.targets = list(context.selected_objects)
            if not self.targets and context.active_object:
                self.targets = [context.active_object]

        if not self.targets:
            self.report({'WARNING'}, "Select geometry or an object to Scale")
            return {'CANCELLED'}

        self.box = compute_scale_box(context, self.targets, edit_mode=self.edit_mode)
        if self.box is None:
            self.report({'WARNING'}, "Selected geometry has zero extent")
            return {'CANCELLED'}

        self.grips = self.box.grips()
        self.hover_grip_idx: int = -1
        self.active_grip: Optional[ScaleGrip] = None
        self.dragging: bool = False
        self.shift_held: bool = bool(event.shift)
        self.ctrl_held: bool = bool(event.ctrl)
        self.factors: Vector = Vector((1.0, 1.0, 1.0))
        self.current_xform: Optional[Matrix] = None
        self.orig_mats: dict[str, Matrix] = {}
        self.orig_edit_verts: dict[int, Vector] = {}
        self.snap_point: Optional[Vector] = None
        self.snap_label: str = ""
        self.snap_color = (0.0, 0.65, 0.0, 1.0)
        # Keep last committed operation so typing in VCB right after releasing works just like SketchUp!
        self.last_commit: Optional[dict] = None

        skp = context.scene.skp
        skp.active_tool = "SCALE"
        skp.vcb_label = "Scale"
        skp.vcb_value = "1.00"
        skp.vcb_buffer = ""
        skp.vcb_hint = "Clique numa alça verde | Shift: Uniforme/Livre | Ctrl: Centro | Digite fator (-1) ou medida (3m, 250cm)"

        context.window.cursor_modal_set('CROSSHAIR')
        context.window_manager.modal_handler_add(self)
        self._redraw(context, (event.mouse_region_x, event.mouse_region_y))
        return {'RUNNING_MODAL'}

    def _finish(self, context):
        if self.last_commit and not self.edit_mode:
            for o in self.targets:
                bake_loose_transform_to_mesh(o)
        OVERLAY_STATE.clear_preview()
        context.window.cursor_modal_restore()
        context.scene.skp.vcb_buffer = ""
        if context.area:
            context.area.tag_redraw()

    def _snapshot_originals(self, context):
        self.orig_mats = {o.name: o.matrix_world.copy() for o in self.targets}
        self.orig_edit_verts = {}
        if self.edit_mode and context.edit_object:
            bm = bmesh.from_edit_mesh(context.edit_object.data)
            bm.verts.index_update()
            sel = [v for v in bm.verts if v.select and not v.hide]
            if not sel:
                sel = [v for v in bm.verts if not v.hide]
            self.orig_edit_verts = {v.index: v.co.copy() for v in sel}

    def _revert_active(self, context):
        if self.active_grip is None:
            return
        apply_scale_to_targets(
            context, self.targets, self.orig_mats, self.orig_edit_verts,
            self.box, self.box.origin_world, Vector((1.0, 1.0, 1.0)), edit_mode=self.edit_mode,
        )
        self.factors = Vector((1.0, 1.0, 1.0))
        self.current_xform = None

    def _pick_grip(self, context, mouse_xy) -> int:
        """Pick nearest front-most Scale grip within screen pixel radius."""
        region = context.region
        rv3d = context.region_data
        if not region or not rv3d:
            return -1
        cursor = Vector(mouse_xy)
        cam_origin, cam_dir = view_ray(context, mouse_xy)
        best_idx = -1
        best_key = (float("inf"), float("inf"))
        for idx, g in enumerate(self.grips):
            xy = view3d_utils.location_3d_to_region_2d(region, rv3d, g.world_pos)
            if xy is None:
                continue
            dist_px = (xy - cursor).length
            if dist_px <= 15.0:
                depth = (g.world_pos - cam_origin).dot(cam_dir)
                # Prefer closer grip to cursor, tie-breaking by front-most depth
                key = (round(dist_px / 4.0), depth)
                if key < best_key:
                    best_key = key
                    best_idx = idx
        return best_idx

    def _effective_uniform(self, grip: ScaleGrip) -> bool:
        return (not grip.default_uniform()) if self.shift_held else grip.default_uniform()

    def _compute_drag_factors(self, context, mouse_xy) -> Vector:
        grip = self.active_grip
        assert grip is not None
        uniform = self._effective_uniform(grip)
        pivot_w = self.box.point_world(grip.anchor_signs(self.ctrl_held))
        grip_vec_w = grip.world_pos - pivot_w
        if grip_vec_w.length < 1e-6:
            return Vector((1.0, 1.0, 1.0))

        self.snap_point = None
        self.snap_label = ""
        target_pt_w: Optional[Vector] = None

        # 1. Try SketchUp reference snap on OTHER objects (match height/width/length!)
        snap = _find_screen_snap(context, mouse_xy, pixel_radius=11.0)
        if snap is not None and snap.obj is not None and snap.obj not in self.targets:
            target_pt_w = snap.point.copy()
            self.snap_point = target_pt_w
            self.snap_label = snap.label or snap.kind
            self.snap_color = snap.color
        else:
            hit, loc, _, _, robj, _, _ = raycast_scene(context, mouse_xy)
            if hit and robj is not None and robj not in self.targets:
                target_pt_w = loc.copy()
                self.snap_point = target_pt_w
                self.snap_label = "On Face"
                self.snap_color = (0.0, 0.12, 1.0, 1.0)

        # 2. Otherwise intersect view ray with grip line (1-axis or uniform) or active plane
        origin, direction = view_ray(context, mouse_xy)
        if target_pt_w is None:
            if uniform or len(grip.active_axes) == 1:
                axis_dir = grip_vec_w.normalized()
                res = intersect_line_line(pivot_w, pivot_w + axis_dir, origin, origin + direction)
                target_pt_w = res[0] if res is not None else grip.world_pos.copy()
            elif len(grip.active_axes) == 2:
                fixed_idx = next(i for i in range(3) if i not in grip.active_axes)
                plane_n = self.box.axes[fixed_idx]
                pt = intersect_line_plane(origin, origin + direction, grip.world_pos, plane_n)
                if pt is None:
                    rv3d = context.region_data
                    pt = intersect_line_plane(origin, origin + direction, grip.world_pos, rv3d.view_rotation @ Vector((0, 0, 1)))
                target_pt_w = pt if pt is not None else grip.world_pos.copy()
            else:
                rv3d = context.region_data
                view_n = rv3d.view_rotation @ Vector((0.0, 0.0, 1.0))
                pt = intersect_line_plane(origin, origin + direction, grip.world_pos, view_n)
                target_pt_w = pt if pt is not None else grip.world_pos.copy()

        # 3. Convert target world point into per-axis factors in box frame
        factors = Vector((1.0, 1.0, 1.0))
        if uniform:
            axis_dir = grip_vec_w.normalized()
            orig_len = grip_vec_w.length
            new_len = (target_pt_w - pivot_w).dot(axis_dir)
            f = new_len / orig_len
            if abs(f) < 0.02:
                f = 0.02 if f >= 0.0 else -0.02
            for i in self.box.active_dims:
                factors[i] = f
        else:
            for i in grip.active_axes:
                ax = self.box.axes[i]
                orig_d = grip_vec_w.dot(ax)
                if abs(orig_d) < 1e-6:
                    continue
                new_d = (target_pt_w - pivot_w).dot(ax)
                f = new_d / orig_d
                if abs(f) < 0.02:
                    f = 0.02 if f >= 0.0 else -0.02
                factors[i] = f
        return factors

    def _format_vcb(self, grip: ScaleGrip, factors: Vector, uniform: bool) -> str:
        if uniform:
            ref = grip.active_axes[0] if grip.active_axes else self.box.active_dims[0]
            return f"{factors[ref]:.2f}"
        return ", ".join(f"{factors[i]:.2f}" for i in grip.active_axes)

    def _redraw(self, context, mouse_xy):
        OVERLAY_STATE.clear_preview()
        xform = self.current_xform if self.dragging else None

        # 1. Yellow bounding box wireframe (#FFD000)
        for p1, p2 in self.box.wireframe_edges(xform):
            OVERLAY_STATE.lines.append((p1, p2, COL_SCALE_BOX, 1.8, False))

        # 2. Highlighted grip + anchor + dotted red line
        focus_grip = self.active_grip if self.dragging else (
            self.grips[self.hover_grip_idx] if 0 <= self.hover_grip_idx < len(self.grips) else None
        )
        anchor_signs = focus_grip.anchor_signs(self.ctrl_held) if focus_grip is not None else None
        anchor_w = self.box.point_world(anchor_signs) if anchor_signs is not None else None

        # Draw all 26/8/2 grips
        for idx, g in enumerate(self.grips):
            pos = (xform @ g.world_pos) if xform is not None else g.world_pos
            is_focus = (g == focus_grip)
            is_anchor = (anchor_signs is not None and g.signs == anchor_signs)
            col = COL_GRIP_RED if (is_focus or is_anchor) else COL_GRIP_GREEN
            sz = 11.0 if (is_focus or is_anchor) else 8.5
            OVERLAY_STATE.add_marker(pos, 'SQUARE', col, sz)

        if focus_grip is not None and anchor_w is not None:
            # If Ctrl center pivot is active, draw center red anchor marker too
            if self.ctrl_held:
                OVERLAY_STATE.add_marker(anchor_w, 'SQUARE', COL_GRIP_RED, 10.0)
            fg_pos = (xform @ focus_grip.world_pos) if xform is not None else focus_grip.world_pos
            OVERLAY_STATE.lines.append((anchor_w, fg_pos, COL_GRIP_RED, 1.8, True))

            uniform = self._effective_uniform(focus_grip)
            lbl = focus_grip.label(uniform, self.ctrl_held)
            if self.dragging and self.snap_point is not None:
                OVERLAY_STATE.add_marker(self.snap_point, 'CIRCLE', self.snap_color, 9.0)
                OVERLAY_STATE.lines.append((self.snap_point, fg_pos, self.snap_color, 1.5, True))
                lbl = f"{lbl} ({self.snap_label})"
            OVERLAY_STATE.cursor_pos = mouse_xy
            OVERLAY_STATE.cursor_label = lbl
            OVERLAY_STATE.cursor_color = COL_GRIP_RED

        if context.area:
            context.area.tag_redraw()

    def _commit_drag(self, context):
        if not self.dragging or self.active_grip is None:
            return
        finalize_edit_mirror_normals(context, self.orig_edit_verts, self.factors)
        pivot_w = self.box.point_world(self.active_grip.anchor_signs(self.ctrl_held))
        self.last_commit = {
            "box": self.box,
            "grip": self.active_grip,
            "pivot": pivot_w.copy(),
            "uniform": self._effective_uniform(self.active_grip),
            "orig_mats": dict(self.orig_mats),
            "orig_edit_verts": dict(self.orig_edit_verts),
            "factors": self.factors.copy(),
        }
        self.dragging = False
        self.active_grip = None
        self.current_xform = None
        self.snap_point = None
        # Recompute box around newly scaled geometry so user can keep scaling another grip!
        new_box = compute_scale_box(context, self.targets, edit_mode=self.edit_mode)
        if new_box is not None:
            self.box = new_box
            self.grips = new_box.grips()

    def _apply_vcb(self, context, buf: str):
        parsed = parse_scale_vcb(buf, context.scene)
        if parsed is None:
            return
        if self.dragging and self.active_grip is not None:
            uniform = self._effective_uniform(self.active_grip)
            pivot_w = self.box.point_world(self.active_grip.anchor_signs(self.ctrl_held))
            factors = compute_scale_factors_from_vcb(self.box, self.active_grip, parsed, uniform)
            self.factors = factors
            self.current_xform = apply_scale_to_targets(
                context, self.targets, self.orig_mats, self.orig_edit_verts,
                self.box, pivot_w, factors, edit_mode=self.edit_mode,
            )
            context.scene.skp.vcb_value = self._format_vcb(self.active_grip, factors, uniform)
            self._commit_drag(context)
        elif self.last_commit is not None:
            # Post-commit VCB override (classic SketchUp behavior!)
            lc = self.last_commit
            # Restore edit normals if previous commit was mirrored before re-applying
            finalize_edit_mirror_normals(context, lc["orig_edit_verts"], lc["factors"])
            factors = compute_scale_factors_from_vcb(lc["box"], lc["grip"], parsed, lc["uniform"])
            apply_scale_to_targets(
                context, self.targets, lc["orig_mats"], lc["orig_edit_verts"],
                lc["box"], lc["pivot"], factors, edit_mode=self.edit_mode,
            )
            finalize_edit_mirror_normals(context, lc["orig_edit_verts"], factors)
            lc["factors"] = factors.copy()
            context.scene.skp.vcb_value = self._format_vcb(lc["grip"], factors, lc["uniform"])
            new_box = compute_scale_box(context, self.targets, edit_mode=self.edit_mode)
            if new_box is not None:
                self.box = new_box
                self.grips = new_box.grips()

    def cancel_preview(self, context):
        if self.dragging:
            self._revert_active(context)

    @viewport_modal
    def modal(self, context, event):
        mouse_xy = (event.mouse_region_x, event.mouse_region_y)

        if not is_sketchup_context(context) or context.scene.skp.active_tool != "SCALE":
            if self.dragging:
                self._revert_active(context)
            self._finish(context)
            return {'FINISHED', 'PASS_THROUGH'}

        # Let clicks/moves over toolbar, header, and Default Tray reach Blender UI
        if event.type in {'MOUSEMOVE', 'LEFTMOUSE', 'RIGHTMOUSE'}:
            region = context.region
            outside = (
                not region
                or region.type != 'WINDOW'
                or not (0 <= mouse_xy[0] < region.width and 0 <= mouse_xy[1] < region.height)
            )
            if outside or any(
                r.type in {'UI', 'TOOLS', 'TOOL_HEADER', 'HEADER'}
                and r.width > 1
                and r.height > 1
                and r.x <= event.mouse_x < r.x + r.width
                and r.y <= event.mouse_y < r.y + r.height
                for r in context.area.regions
            ):
                return {'PASS_THROUGH'}

        if event.type in {'MIDDLEMOUSE', 'WHEELUPMOUSE', 'WHEELDOWNMOUSE', 'WHEELINMOUSE', 'WHEELOUTMOUSE'}:
            return {'PASS_THROUGH'}

        # Track Shift (invert Uniform <-> Non-uniform) & Ctrl (Opposite <-> Center) live
        if event.type in {'LEFT_SHIFT', 'RIGHT_SHIFT'}:
            self.shift_held = (event.value == 'PRESS')
            if self.dragging and self.active_grip is not None:
                self.factors = self._compute_drag_factors(context, mouse_xy)
                pivot_w = self.box.point_world(self.active_grip.anchor_signs(self.ctrl_held))
                self.current_xform = apply_scale_to_targets(
                    context, self.targets, self.orig_mats, self.orig_edit_verts,
                    self.box, pivot_w, self.factors, edit_mode=self.edit_mode,
                )
                context.scene.skp.vcb_value = self._format_vcb(
                    self.active_grip, self.factors, self._effective_uniform(self.active_grip)
                )
            self._redraw(context, mouse_xy)
            return {'RUNNING_MODAL'}

        if event.type in {'LEFT_CTRL', 'RIGHT_CTRL'}:
            self.ctrl_held = (event.value == 'PRESS')
            if self.dragging and self.active_grip is not None:
                self.factors = self._compute_drag_factors(context, mouse_xy)
                pivot_w = self.box.point_world(self.active_grip.anchor_signs(self.ctrl_held))
                self.current_xform = apply_scale_to_targets(
                    context, self.targets, self.orig_mats, self.orig_edit_verts,
                    self.box, pivot_w, self.factors, edit_mode=self.edit_mode,
                )
            self._redraw(context, mouse_xy)
            return {'RUNNING_MODAL'}

        vcb_res = handle_vcb_key_event(event, context.scene)
        if vcb_res == 'CONSUMED':
            if context.area:
                context.area.tag_redraw()
            return {'RUNNING_MODAL'}
        if vcb_res == 'COMMIT':
            buf = context.scene.skp.vcb_buffer
            context.scene.skp.vcb_buffer = ""
            self._apply_vcb(context, buf)
            self._redraw(context, mouse_xy)
            return {'RUNNING_MODAL'}

        if event.type == 'MOUSEMOVE':
            self.shift_held = bool(event.shift)
            self.ctrl_held = bool(event.ctrl)
            if self.dragging and self.active_grip is not None:
                self.factors = self._compute_drag_factors(context, mouse_xy)
                pivot_w = self.box.point_world(self.active_grip.anchor_signs(self.ctrl_held))
                self.current_xform = apply_scale_to_targets(
                    context, self.targets, self.orig_mats, self.orig_edit_verts,
                    self.box, pivot_w, self.factors, edit_mode=self.edit_mode,
                )
                context.scene.skp.vcb_value = self._format_vcb(
                    self.active_grip, self.factors, self._effective_uniform(self.active_grip)
                )
            else:
                self.hover_grip_idx = self._pick_grip(context, mouse_xy)
            self._redraw(context, mouse_xy)
            return {'RUNNING_MODAL'}

        if event.type == 'LEFTMOUSE' and event.value == 'PRESS':
            if not self.dragging:
                idx = self._pick_grip(context, mouse_xy)
                if 0 <= idx < len(self.grips):
                    bpy.ops.ed.undo_push(message="SketchUp Scale")
                    self._snapshot_originals(context)
                    self.active_grip = self.grips[idx]
                    self.dragging = True
                    self.factors = Vector((1.0, 1.0, 1.0))
                    self.current_xform = Matrix.Identity(4)
                    self._redraw(context, mouse_xy)
            else:
                self._commit_drag(context)
                self._redraw(context, mouse_xy)
            return {'RUNNING_MODAL'}

        if event.type in {'RIGHTMOUSE', 'ESC'} and event.value == 'PRESS':
            if self.dragging:
                self._revert_active(context)
                self.dragging = False
                self.active_grip = None
                self._redraw(context, mouse_xy)
                return {'RUNNING_MODAL'}
            self._finish(context)
            bpy.ops.skp.tool_select()
            return {'FINISHED'}

        target = modal_shortcut(event, self.bl_idname)
        if target in {'skp.zoom_extents', 'skp.back_edges'}:
            return {'PASS_THROUGH'}
        if target:
            if self.dragging:
                self._revert_active(context)
            return finish_shortcut(self, context, target)

        return {'RUNNING_MODAL'}


def register():
    bpy.utils.register_class(SKP_OT_tool_scale)


def unregister():
    bpy.utils.unregister_class(SKP_OT_tool_scale)
