"""SketchUp 2021 3D Navigation, Dynamic Auto-Clip & Camera FOV (35 deg / 57.09mm).

Transparent Navigation (works during ANY active CAD tool without cancelling it):
- MMB + Drag: Z-up gravity Orbit around 3D point under cursor
- Ctrl + MMB + Drag: Free Orbit (no gravity, allows roll)
- MMB + LMB + Drag (1-hand SketchUp classic) or Shift + MMB + Drag: Pan
- Double-Click MMB: Center camera orbit pivot on clicked 3D point
- Scroll Wheel: Zoom toward 3D point under cursor + Dynamic Auto-Clip
- Orbit (O) + LMB (Shift=Pan, Ctrl=Free Roll), Pan (H) + LMB, Zoom (Z) + LMB (Shift=FOV)
- Dynamic Auto-Clip: keeps 5mm..1m near clip and >=5km far clip (ratio <= 100,000) in Perspective,
  and full-scene linear range in Parallel Projection (zero clipping).
"""

from __future__ import annotations

import math
import re
import time
from typing import Optional

import bpy
from bpy.types import Operator
from mathutils import Euler, Matrix, Quaternion, Vector
from mathutils.geometry import intersect_line_plane

from .. import cursors
from ..mode_manager import is_sketchup_context
from ..vcb import OVERLAY_STATE
from .inference import raycast_scene, view_ray

SKP_DEFAULT_VFOV_DEG = 35.0
SKP_DEFAULT_LENS_MM = 57.09  # 18.0 / tan(radians(35.0) / 2) = 57.0894 mm on 36mm sensor

_LAST_MMB_PRESS: Optional[tuple[int, float, tuple[int, int]]] = None


# ---------------------------------------------------------------------------
# FOV & Dynamic Auto-Clip Math (SketchUp 2021 Report 2)
# ---------------------------------------------------------------------------

def lens_from_vfov_deg(vfov_deg: float) -> float:
    """Convert SketchUp vertical FOV degrees (35 deg -> 57.089mm on 36mm sensor) to focal length."""
    clamped = max(1.0, min(120.0, float(vfov_deg)))
    return 18.0 / math.tan(math.radians(clamped) * 0.5)


def vfov_deg_from_lens(lens_mm: float) -> float:
    """Convert Blender focal length (mm) to SketchUp vertical FOV degrees."""
    safe_lens = max(1.0, float(lens_mm))
    return math.degrees(2.0 * math.atan(18.0 / safe_lens))


def parse_fov_vcb(text: str) -> Optional[float]:
    """Parse VCB FOV input ('35 deg', '35°', '35', '50mm', '50 mm') and return Blender lens in mm."""
    s = text.strip().lower().replace(",", ".")
    if not s:
        return None
    m_mm = re.fullmatch(r"([0-9]+(?:\.[0-9]+)?)\s*mm", s)
    if m_mm:
        return max(5.0, min(500.0, float(m_mm.group(1))))
    m_deg = re.fullmatch(r"([0-9]+(?:\.[0-9]+)?)\s*(?:deg|°|d)?", s)
    if m_deg:
        return lens_from_vfov_deg(float(m_deg.group(1)))
    return None


def compute_scene_radius(context: bpy.types.Context, ref_point: Optional[Vector] = None) -> float:
    """Compute bounding radius of all visible scene meshes around ``ref_point``."""
    center = ref_point if ref_point is not None else Vector((0.0, 0.0, 0.0))
    max_r2 = 0.0
    objs = context.visible_objects if context and context.visible_objects else (
        context.scene.objects if context and context.scene else ()
    )
    for obj in objs:
        if obj.type != 'MESH' or obj.hide_viewport:
            continue
        mw = obj.matrix_world
        for corner in obj.bound_box:
            d2 = ((mw @ Vector(corner)) - center).length_squared
            if d2 > max_r2:
                max_r2 = d2
    return math.sqrt(max_r2) if max_r2 > 0.0 else 50.0


def update_dynamic_clip(
    context: bpy.types.Context,
    space: Optional[bpy.types.SpaceView3D] = None,
    rv3d: Optional[bpy.types.RegionView3D] = None,
) -> tuple[float, float]:
    """Adjust ``clip_start`` and ``clip_end`` dynamically from camera distance & scene bounds.

    - Perspective:
        clip_start = max(0.005, min(1.0, d * 0.01))
        clip_end   = max(5000.0, d + R_scene * 2.5)
        enforces clip_end / clip_start <= 100,000 to prevent 24-bit Z-fighting.
    - Parallel Projection (Orthographic):
        wide linear range covering entire scene radius (zero parallel clipping!).
    """
    v3d = space or (context.space_data if context and getattr(context, "space_data", None) else None)
    r3d = rv3d or (context.region_data if context else None)
    if v3d is None or r3d is None or not hasattr(v3d, "clip_start"):
        return (0.05, 5000.0)

    d = max(1e-3, float(r3d.view_distance))
    r_scene = compute_scene_radius(context, r3d.view_location)

    if r3d.view_perspective != 'ORTHO':
        clip_start = max(0.005, min(1.0, d * 0.01))
        clip_end = max(5000.0, d + r_scene * 2.5)
        if clip_end / clip_start > 100_000.0:
            clip_start = clip_end / 100_000.0
    else:
        clip_start = 0.01
        clip_end = max(5000.0, d + r_scene * 4.0)

    v3d.clip_start = clip_start
    v3d.clip_end = clip_end
    return (clip_start, clip_end)


# ---------------------------------------------------------------------------
# Orbit / Pan / Zoom Helpers
# ---------------------------------------------------------------------------

def _apply_orbit_step(
    rv3d: bpy.types.RegionView3D,
    dx: float,
    dy: float,
    pivot: Vector,
    free_roll: bool = False,
):
    """Apply SketchUp Orbit around ``pivot`` (Z-up turntable by default, free trackball when ``free_roll``)."""
    sens = 0.0065
    old_rot = rv3d.view_rotation.copy()
    old_loc = rv3d.view_location.copy()

    if free_roll:
        cam_x = old_rot @ Vector((1.0, 0.0, 0.0))
        cam_y = old_rot @ Vector((0.0, 1.0, 0.0))
        q_delta = Quaternion(cam_y, -dx * sens) @ Quaternion(cam_x, dy * sens)
        new_rot = (q_delta @ old_rot).normalized()
    else:
        # Turntable Z-up gravity via canonical spherical (yaw, tilt) angles:
        # immune to pole flip, gimbal lock, inverted pitch clamps, or roll drift!
        cam_x = old_rot @ Vector((1.0, 0.0, 0.0))
        cam_z = old_rot @ Vector((0.0, 0.0, 1.0))
        cur_tilt = math.acos(max(-1.0, min(1.0, cam_z.z)))  # 0=top-down, pi=bottom-up
        if math.hypot(cam_x.x, cam_x.y) > 1e-4:
            cur_yaw = math.atan2(cam_x.y, cam_x.x)
        else:
            cur_yaw = math.atan2(cam_z.x, -cam_z.y)
        new_yaw = cur_yaw - dx * sens
        new_tilt = max(0.001, min(math.pi - 0.001, cur_tilt + dy * sens))
        new_rot = Euler((new_tilt, 0.0, new_yaw), 'XYZ').to_quaternion()
        q_delta = new_rot @ old_rot.conjugated()

    # Rotate view_location around the 3D pivot point under the cursor!
    rv3d.view_rotation = new_rot
    rv3d.view_location = pivot + (q_delta @ (old_loc - pivot))


def _apply_pan_step(
    context: bpy.types.Context,
    rv3d: bpy.types.RegionView3D,
    dx: float,
    dy: float,
):
    """Pan camera parallel to the screen scaled accurately by view distance & FOV."""
    region = context.region
    if not region or region.height <= 0:
        return
    v3d = context.space_data
    lens = getattr(v3d, "lens", SKP_DEFAULT_LENS_MM)
    if rv3d.view_perspective != 'ORTHO':
        world_h = 2.0 * rv3d.view_distance * math.tan(math.atan(18.0 / max(1.0, lens)))
    else:
        world_h = 2.0 * rv3d.view_distance * (36.0 / max(1.0, lens)) * 0.5
    per_px = world_h / max(1.0, float(region.height))
    cam_x = rv3d.view_rotation @ Vector((1.0, 0.0, 0.0))
    cam_y = rv3d.view_rotation @ Vector((0.0, 1.0, 0.0))
    rv3d.view_location -= cam_x * (dx * per_px) + cam_y * (dy * per_px)


def _pick_cursor_3d_target(context: bpy.types.Context, mouse_xy: tuple[int, int]) -> Vector:
    """Return 3D point under cursor (raycast hit on geometry, else plane through view_location)."""
    hit, loc, *_ = raycast_scene(context, mouse_xy)
    if hit:
        return loc.copy()
    rv3d = context.region_data
    origin, direction = view_ray(context, mouse_xy)
    cam_fwd = rv3d.view_rotation @ Vector((0.0, 0.0, -1.0))
    pt = intersect_line_plane(origin, origin + direction, rv3d.view_location, cam_fwd)
    if pt is not None and (pt - origin).dot(direction) > 0.0:
        return pt
    return rv3d.view_location.copy()


def center_view_on_cursor(context: bpy.types.Context, mouse_xy: tuple[int, int]) -> bool:
    """SketchUp Double-Click MMB: recenter orbit pivot onto clicked 3D point keeping zoom."""
    rv3d = context.region_data
    if rv3d is None:
        return False
    hit, loc, *_ = raycast_scene(context, mouse_xy)
    if not hit:
        return False
    rv3d.view_location = loc.copy()
    update_dynamic_clip(context)
    if context.area:
        context.area.tag_redraw()
    return True


def zoom_toward_cursor(context: bpy.types.Context, mouse_xy: tuple[int, int], direction_sign: float) -> bool:
    """SketchUp Scroll Zoom: zoom smoothly toward the 3D point under the cursor + update Auto-Clip."""
    rv3d = context.region_data
    if rv3d is None:
        return False
    target = _pick_cursor_3d_target(context, mouse_xy)
    factor = 0.84 if direction_sign > 0 else (1.0 / 0.84)
    old_d = max(1e-3, float(rv3d.view_distance))
    new_d = max(0.02, min(100_000.0, old_d * factor))
    ratio = new_d / old_d
    # Move view_location proportionally toward target so the cursor stays anchored on the 3D point!
    rv3d.view_location = target + (rv3d.view_location - target) * ratio
    rv3d.view_distance = new_d
    update_dynamic_clip(context)
    if context.area:
        context.area.tag_redraw()
    return True


# ---------------------------------------------------------------------------
# Transparent MMB Orbit/Pan + 2x MMB Center + Scroll Zoom Operators
# ---------------------------------------------------------------------------

class SKP_OT_mmb_navigate(Operator):
    """Transparent SketchUp MMB Navigation: MMB=Orbit (Z-up), Ctrl+MMB=Free Roll, MMB+LMB or Shift+MMB=Pan, 2x MMB=Center"""

    bl_idname = "skp.mmb_navigate"
    bl_label = "SketchUp MMB Navigate"
    bl_options = {'INTERNAL'}

    @classmethod
    def poll(cls, context):
        return (is_sketchup_context(context) and context.area is not None
                and context.area.type == 'VIEW_3D' and context.region is not None
                and context.region.type == 'WINDOW' and context.region_data is not None)

    def invoke(self, context, event):
        global _LAST_MMB_PRESS
        from ..ui.toolbar import route
        if route(context, event):
            return {'FINISHED'}

        now = time.monotonic()
        xy = (event.mouse_region_x, event.mouse_region_y)
        win_ptr = context.window.as_pointer()
        prev = _LAST_MMB_PRESS
        is_double = (
            prev is not None
            and prev[0] == win_ptr
            and (now - prev[1]) <= context.preferences.inputs.mouse_double_click_time / 1000.0
            and ((prev[2][0] - xy[0]) ** 2 + (prev[2][1] - xy[1]) ** 2) <= 36
        )
        if is_double:
            _LAST_MMB_PRESS = None
            center_view_on_cursor(context, xy)
            return {'FINISHED'}
        _LAST_MMB_PRESS = (win_ptr, now, xy)

        self.last_xy = xy
        self.lmb_down = False
        self.pan_mode = bool(event.shift)
        self.free_roll = bool(event.ctrl)
        self.pivot = _pick_cursor_3d_target(context, xy)
        cursors.update_pointer(
            context, event, in_canvas=True,
            pan_dragging=self.pan_mode, orbit_dragging=not self.pan_mode,
        )
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def modal(self, context, event):
        rv3d = context.region_data
        if rv3d is None or (event.type == 'MIDDLEMOUSE' and event.value == 'RELEASE'):
            cursors.update_pointer(context, event, in_canvas=True, pan_dragging=False, orbit_dragging=False)
            update_dynamic_clip(context)
            if context.area:
                context.area.tag_redraw()
            return {'FINISHED'}
        if event.type == 'ESC' and event.value == 'PRESS':
            cursors.update_pointer(context, event, in_canvas=True, pan_dragging=False, orbit_dragging=False)
            return {'CANCELLED'}

        # Dynamic MMB + LMB = Pan switching (classic 1-hand SketchUp mouse gesture!)
        if event.type == 'LEFTMOUSE':
            self.lmb_down = (event.value == 'PRESS')
            self.pan_mode = self.lmb_down or event.shift
            return {'RUNNING_MODAL'}

        if event.type in {'LEFT_SHIFT', 'RIGHT_SHIFT'}:
            self.pan_mode = self.lmb_down or (event.value == 'PRESS')
            return {'RUNNING_MODAL'}

        if event.type in {'LEFT_CTRL', 'RIGHT_CTRL'}:
            self.free_roll = (event.value == 'PRESS')
            return {'RUNNING_MODAL'}

        if event.type == 'MOUSEMOVE':
            xy = (event.mouse_region_x, event.mouse_region_y)
            dx = xy[0] - self.last_xy[0]
            dy = xy[1] - self.last_xy[1]
            self.last_xy = xy
            is_pan = bool(self.pan_mode or self.lmb_down or event.shift)
            cursors.update_pointer(context, event, in_canvas=True, pan_dragging=is_pan, orbit_dragging=not is_pan)
            if dx or dy:
                if is_pan:
                    _apply_pan_step(context, rv3d, dx, dy)
                else:
                    _apply_orbit_step(rv3d, dx, dy, self.pivot, free_roll=self.free_roll or event.ctrl)
                update_dynamic_clip(context)
                if context.area:
                    context.area.tag_redraw()
            return {'RUNNING_MODAL'}

        return {'RUNNING_MODAL'}


class SKP_OT_scroll_zoom(Operator):
    """Transparent SketchUp Scroll Wheel Zoom toward cursor with Dynamic Auto-Clip"""

    bl_idname = "skp.scroll_zoom"
    bl_label = "SketchUp Scroll Zoom"
    bl_options = {'INTERNAL'}

    direction: bpy.props.IntProperty(default=1)

    @classmethod
    def poll(cls, context):
        return (is_sketchup_context(context) and context.area is not None
                and context.area.type == 'VIEW_3D' and context.region is not None
                and context.region.type == 'WINDOW' and context.region_data is not None)

    def invoke(self, context, event):
        from ..ui.toolbar import route
        if route(context, event):
            return {'FINISHED'}
        zoom_toward_cursor(context, (event.mouse_region_x, event.mouse_region_y), float(self.direction))
        return {'FINISHED'}


# ---------------------------------------------------------------------------
# Dedicated Orbit (O), Pan (H), Zoom (Z) Tool Modes
# ---------------------------------------------------------------------------

class SKP_OT_navigation_drag(Operator):
    """Handle LMB drag when Orbit (O), Pan (H), or Zoom (Z) is the active SketchUp tool."""

    bl_idname = "skp.navigation_drag"
    bl_label = "Navigate SketchUp View"
    bl_options = {'INTERNAL'}

    @classmethod
    def poll(cls, context):
        return (is_sketchup_context(context) and context.area is not None
                and context.area.type == 'VIEW_3D' and context.region is not None
                and context.region.type == 'WINDOW'
                and context.scene.skp.active_tool in {'ORBIT', 'PAN', 'ZOOM'})

    def invoke(self, context, event):
        from ..ui.toolbar import route
        result = route(context, event)
        if result:
            return result
        if event.type == 'ESC':
            return bpy.ops.skp.tool_select()

        xy = (event.mouse_region_x, event.mouse_region_y)
        self.tool = context.scene.skp.active_tool
        self.last_xy = xy
        self.pivot = _pick_cursor_3d_target(context, xy)
        self.shift_down = bool(event.shift)
        self.ctrl_down = bool(event.ctrl)
        is_pan = (self.tool == 'PAN') or (self.tool == 'ORBIT' and self.shift_down)
        cursors.update_pointer(context, event, in_canvas=True, pan_dragging=is_pan, orbit_dragging=(self.tool == 'ORBIT' and not is_pan))
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def modal(self, context, event):
        rv3d = context.region_data
        v3d = context.space_data
        if rv3d is None or (event.type == 'LEFTMOUSE' and event.value == 'RELEASE'):
            cursors.update_pointer(context, event, in_canvas=True, pan_dragging=False, orbit_dragging=False)
            update_dynamic_clip(context)
            if context.area:
                context.area.tag_redraw()
            return {'FINISHED'}
        if event.type == 'ESC' and event.value == 'PRESS':
            cursors.update_pointer(context, event, in_canvas=True, pan_dragging=False, orbit_dragging=False)
            return {'CANCELLED'}
        if event.type in {'LEFT_SHIFT', 'RIGHT_SHIFT'}:
            self.shift_down = (event.value == 'PRESS')
            return {'RUNNING_MODAL'}
        if event.type in {'LEFT_CTRL', 'RIGHT_CTRL'}:
            self.ctrl_down = (event.value == 'PRESS')
            return {'RUNNING_MODAL'}

        if event.type == 'MOUSEMOVE':
            xy = (event.mouse_region_x, event.mouse_region_y)
            dx = xy[0] - self.last_xy[0]
            dy = xy[1] - self.last_xy[1]
            self.last_xy = xy
            is_pan = (self.tool == 'PAN' or (self.tool == 'ORBIT' and (self.shift_down or event.shift)))
            cursors.update_pointer(context, event, in_canvas=True, pan_dragging=is_pan, orbit_dragging=(self.tool == 'ORBIT' and not is_pan))
            if dx or dy:
                if is_pan:
                    _apply_pan_step(context, rv3d, dx, dy)
                elif self.tool == 'ORBIT':
                    _apply_orbit_step(rv3d, dx, dy, self.pivot, free_roll=self.ctrl_down or event.ctrl)
                elif self.tool == 'ZOOM':
                    if self.shift_down or event.shift:
                        # SketchUp Zoom + Shift + vertical drag adjusts Field of View (FOV)!
                        cur_fov = vfov_deg_from_lens(v3d.lens)
                        new_fov = max(5.0, min(115.0, cur_fov - dy * 0.25))
                        v3d.lens = lens_from_vfov_deg(new_fov)
                        context.scene.skp.vcb_label = "Field of View"
                        context.scene.skp.vcb_value = f"{new_fov:.1f}° ({v3d.lens:.0f} mm)"
                    else:
                        zoom_factor = math.exp(-dy * 0.008)
                        rv3d.view_distance = max(0.02, min(100_000.0, rv3d.view_distance * zoom_factor))
                update_dynamic_clip(context)
                if context.area:
                    context.area.tag_redraw()
            return {'RUNNING_MODAL'}
        return {'RUNNING_MODAL'}


class SKP_OT_tool_orbit(Operator):
    """Orbit Tool (O) — Drag to Orbit. Hold Shift to Pan, Ctrl for free roll."""

    bl_idname = "skp.tool_orbit"
    bl_label = "Orbit (O)"

    @classmethod
    def poll(cls, context):
        return is_sketchup_context(context) and context.area and context.area.type == 'VIEW_3D'

    def invoke(self, context, event):
        if context.area.type != 'VIEW_3D':
            return {'CANCELLED'}
        OVERLAY_STATE.clear_preview()
        skp = context.scene.skp
        skp.active_tool = "ORBIT"
        skp.vcb_label = "Camera"
        skp.vcb_value = "Orbit"
        skp.vcb_hint = "Drag to Orbit. Shift+Drag to Pan. Ctrl+Drag for free roll. Space returns to Select."
        return {'FINISHED'}


class SKP_OT_tool_pan(Operator):
    """Pan Tool (H) — Drag to pan camera parallel to screen"""

    bl_idname = "skp.tool_pan"
    bl_label = "Pan (H)"

    @classmethod
    def poll(cls, context):
        return is_sketchup_context(context) and context.area and context.area.type == 'VIEW_3D'

    def invoke(self, context, event):
        if context.area.type != 'VIEW_3D':
            return {'CANCELLED'}
        OVERLAY_STATE.clear_preview()
        skp = context.scene.skp
        skp.active_tool = "PAN"
        skp.vcb_label = "Camera"
        skp.vcb_value = "Pan"
        skp.vcb_hint = "Drag to Pan camera. Space returns to Select."
        return {'FINISHED'}


class SKP_OT_tool_zoom(Operator):
    """Zoom Tool (Z) — Drag vertically to Zoom. Hold Shift+Drag to adjust Field of View (FOV)."""

    bl_idname = "skp.tool_zoom"
    bl_label = "Zoom (Z)"

    @classmethod
    def poll(cls, context):
        return is_sketchup_context(context) and context.area and context.area.type == 'VIEW_3D'

    def invoke(self, context, event):
        if context.area.type != 'VIEW_3D':
            return {'CANCELLED'}
        OVERLAY_STATE.clear_preview()
        skp = context.scene.skp
        skp.active_tool = "ZOOM"
        fov = vfov_deg_from_lens(context.space_data.lens)
        skp.vcb_label = "Field of View"
        skp.vcb_value = f"{fov:.1f}° ({context.space_data.lens:.0f} mm)"
        skp.vcb_hint = "Drag up/down to Zoom. Shift+Drag adjusts Field of View (FOV)."
        return {'FINISHED'}


class SKP_OT_zoom_extents(Operator):
    """Zoom Extents (Shift+Z) — Frame the entire model cleanly in the viewport"""

    bl_idname = "skp.zoom_extents"
    bl_label = "Zoom Extents (Shift+Z)"

    @classmethod
    def poll(cls, context):
        return is_sketchup_context(context) and context.area and context.area.type == 'VIEW_3D'

    def execute(self, context):
        if context.area and context.area.type == 'VIEW_3D':
            bpy.ops.view3d.view_all(center=False)
            update_dynamic_clip(context)
        return {'FINISHED'}


class SKP_OT_set_standard_view(Operator):
    """Set SketchUp Standard Camera View (Iso, Top, Front, Back, Left, Right)"""

    bl_idname = "skp.set_standard_view"
    bl_label = "Standard View"

    view: bpy.props.EnumProperty(
        items=[
            ('ISO', "Iso", "SketchUp Architectural Isometric View"),
            ('TOP', "Top", "Plan Top View"),
            ('FRONT', "Front", "Front Elevation"),
            ('BACK', "Back", "Back Elevation"),
            ('LEFT', "Left", "Left Elevation"),
            ('RIGHT', "Right", "Right Elevation"),
        ],
        default='ISO',
    )

    def execute(self, context):
        rv3d = context.region_data
        if rv3d is None:
            return {'CANCELLED'}

        if self.view == 'ISO':
            rot = Euler((math.radians(60.0), 0.0, math.radians(38.0)), 'XYZ').to_quaternion()
            rv3d.view_rotation = rot
            rv3d.view_perspective = 'PERSP'
        else:
            bpy.ops.view3d.view_axis(type=self.view)
        update_dynamic_clip(context)
        if context.area:
            context.area.tag_redraw()
        return {'FINISHED'}


class SKP_OT_toggle_projection(Operator):
    """Toggle between SketchUp Perspective and Parallel Projection"""

    bl_idname = "skp.toggle_projection"
    bl_label = "Parallel / Perspective"

    def execute(self, context):
        rv3d = context.region_data
        if rv3d is None:
            return {'CANCELLED'}
        rv3d.view_perspective = 'ORTHO' if rv3d.view_perspective != 'ORTHO' else 'PERSP'
        update_dynamic_clip(context)
        mode_name = "Perspective" if rv3d.view_perspective != 'ORTHO' else "Parallel Projection"
        context.scene.skp.vcb_label = "Camera"
        context.scene.skp.vcb_value = mode_name
        self.report({'INFO'}, f"Camera: {mode_name}")
        return {'FINISHED'}


class SKP_OT_toggle_xray(Operator):
    """Toggle SketchUp X-Ray transparency"""

    bl_idname = "skp.toggle_xray"
    bl_label = "Toggle X-Ray"

    def execute(self, context):
        skp = context.scene.skp
        skp.show_xray = not skp.show_xray
        return {'FINISHED'}


CLASSES = (
    SKP_OT_mmb_navigate,
    SKP_OT_scroll_zoom,
    SKP_OT_navigation_drag,
    SKP_OT_tool_orbit,
    SKP_OT_tool_pan,
    SKP_OT_tool_zoom,
    SKP_OT_zoom_extents,
    SKP_OT_set_standard_view,
    SKP_OT_toggle_projection,
    SKP_OT_toggle_xray,
)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)


def unregister():
    global _LAST_MMB_PRESS
    _LAST_MMB_PRESS = None
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
