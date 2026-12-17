"""SketchUp 2027 per-tool mouse cursor mini-icon overlay & native OS cursor sync.

Keeps the crisp native OS cursor for zero-lag pointing while rendering a clean
SketchUp 2027 tool mini-icon badge (+ live Ctrl/Shift/Alt modifier pill) right
beside the pointer over the 3D canvas. Automatically hides over menus/toolbar/tray
and supports optional user PNG overrides in ``~/.config/blenderskp/custom_cursors/``.
"""

from __future__ import annotations

from dataclasses import dataclass

import blf
import bpy
import gpu
from gpu_extras.presets import draw_texture_2d

from . import icons
from .mode_manager import is_sketchup_context
from .vcb import _draw_rect_2d

_HANDLE = None
_TEXTURES: dict = {}
_POINTER: dict[int, "PointerState"] = {}

# Map active_tool -> (icon_key, native_os_cursor)
TOOL_CURSOR_MAP: dict[str, tuple[str, str]] = {
    "SELECT": ("select", "DEFAULT"),
    "ERASER": ("eraser", "ERASER"),
    "LINE": ("line", "CROSSHAIR"),
    "ARC": ("arc", "CROSSHAIR"),
    "RECTANGLE": ("rectangle", "CROSSHAIR"),
    "CIRCLE": ("circle", "CROSSHAIR"),
    "PUSHPULL": ("pushpull", "MOVE_Y"),
    "OFFSET": ("offset", "DEFAULT"),
    "MOVE": ("move", "HAND"),
    "ROTATE": ("rotate", "CROSSHAIR"),
    "SCALE": ("scale", "DEFAULT"),
    "FOLLOWME": ("followme", "DEFAULT"),
    "TAPE": ("tape", "CROSSHAIR"),
    "PAINT": ("paint", "PAINT_BRUSH"),
    "ORBIT": ("orbit", "SCROLL_XY"),
    "PAN": ("pan", "HAND"),
    "ZOOM": ("zoom", "ZOOM_IN"),
}


@dataclass
class PointerState:
    x: float = -1000.0
    y: float = -1000.0
    in_canvas: bool = False
    ctrl: bool = False
    shift: bool = False
    alt: bool = False
    pan_dragging: bool = False
    orbit_dragging: bool = False


def pointer_state(context: bpy.types.Context) -> PointerState:
    key = context.window.as_pointer() if context and context.window else 0
    return _POINTER.setdefault(key, PointerState())


def update_pointer(
    context: bpy.types.Context,
    event: bpy.types.Event,
    *,
    in_canvas: bool,
    pan_dragging: bool | None = None,
    orbit_dragging: bool | None = None,
):
    """Update live pointer coordinates, modifiers, and canvas-vs-chrome visibility."""
    if not context or not context.window:
        return
    st = pointer_state(context)
    st.x = float(event.mouse_region_x)
    st.y = float(event.mouse_region_y)
    st.in_canvas = bool(in_canvas)
    st.ctrl = bool(event.ctrl)
    st.shift = bool(event.shift)
    st.alt = bool(event.alt)
    if pan_dragging is not None:
        st.pan_dragging = pan_dragging
    if orbit_dragging is not None:
        st.orbit_dragging = orbit_dragging


def resolve_cursor_badge(tool_name: str, st: PointerState) -> tuple[str, str]:
    """Return ``(icon_key, modifier_symbol)`` for the current tool & modifier state."""
    tool = (tool_name or "SELECT").upper()
    if st.pan_dragging:
        return ("pan_closed", "")
    if st.orbit_dragging:
        return ("orbit", "")
    if tool == "PAINT" and st.alt:
        return ("eyedropper", "")
    if tool == "PAN":
        return ("pan_closed" if st.pan_dragging else "pan", "")

    icon_key = TOOL_CURSOR_MAP.get(tool, ("select", "DEFAULT"))[0]
    mod = ""
    if tool == "SELECT":
        if st.ctrl and st.shift:
            mod = "-"
        elif st.ctrl:
            mod = "+"
        elif st.shift:
            mod = "±"
    elif tool == "PUSHPULL":
        if st.ctrl:
            mod = "+"
        elif st.alt:
            mod = "St"
    elif tool in {"MOVE", "ROTATE"} and st.ctrl:
        mod = "+"
    elif tool == "ERASER" and st.ctrl:
        mod = "S"
    elif tool == "PAINT":
        if st.ctrl and st.shift:
            mod = "All"
        elif st.shift:
            mod = "Ctx"
        elif st.ctrl:
            mod = "+"
    return (icon_key, mod)


def _get_cursor_texture(key: str):
    if key not in _TEXTURES:
        tex = icons.load_gpu_texture(key, size=48, custom_dir=icons.CUSTOM_CURSOR_DIR)
        if tex is None:
            tex = icons.load_gpu_texture(key, size=48, custom_dir=icons.CUSTOM_ICON_DIR)
        _TEXTURES[key] = tex
    return _TEXTURES[key]


def _draw_cursor_badge():
    ctx = bpy.context
    if not ctx or not ctx.region or ctx.region.type != 'WINDOW' or not is_sketchup_context(ctx):
        return
    st = pointer_state(ctx)
    if not st.in_canvas:
        return
    if not (0 <= st.x < ctx.region.width and 0 <= st.y < ctx.region.height):
        return

    skp = ctx.scene.skp
    icon_key, mod = resolve_cursor_badge(skp.active_tool, st)
    tex = _get_cursor_texture(icon_key)
    if tex is None:
        return

    s = float(getattr(getattr(ctx.preferences, "system", None), "ui_scale", 1.0))
    badge_sz = round(20.0 * s)
    pad = round(2.0 * s)
    box_w = badge_sz + pad * 2
    box_h = badge_sz + pad * 2

    # Position mini-icon neatly to the bottom-right of the native OS cursor (never obscures click point!)
    bx = round(st.x + 13.0 * s)
    by = round(st.y - box_h - 10.0 * s)
    if bx + box_w > ctx.region.width - 4:
        bx = round(st.x - box_w - 10.0 * s)
    if by < 30 * s:
        by = round(st.y + 12.0 * s)

    shader = gpu.shader.from_builtin('UNIFORM_COLOR')
    blend = gpu.state.blend_get()
    try:
        gpu.state.blend_set('ALPHA')
        # Subtle SketchUp 2027 frosted pill behind the mini-icon for instant contrast on any face/shadow
        _draw_rect_2d(
            shader,
            bx,
            by,
            box_w,
            box_h,
            fill_col=(0.98, 0.99, 1.0, 0.88),
            border_col=(0.055, 0.255, 0.424, 0.72),
        )
        draw_texture_2d(tex, (bx + pad, by + pad), badge_sz, badge_sz)

        # Red modifier indicator badge (+, ±, -, etc.) like SketchUp 2027 cursors
        if mod:
            blf.size(0, round(10.0 * s))
            tw, th = blf.dimensions(0, mod)
            pw = round(tw + 6.0 * s)
            ph = round(th + 4.0 * s)
            px = bx + box_w - round(4.0 * s)
            py = by + box_h - round(6.0 * s)
            _draw_rect_2d(shader, px, py, pw, ph, fill_col=(1.0, 0.02, 0.02, 0.95), border_col=(1.0, 1.0, 1.0, 0.95))
            blf.color(0, 1.0, 1.0, 1.0, 1.0)
            blf.position(0, px + round(3.0 * s), py + round(2.5 * s), 0)
            blf.draw(0, mod)
    finally:
        gpu.state.blend_set(blend)


@bpy.app.handlers.persistent
def _reset_cursors(*_):
    _POINTER.clear()
    _TEXTURES.clear()


def register():
    global _HANDLE
    if _reset_cursors not in bpy.app.handlers.load_pre:
        bpy.app.handlers.load_pre.append(_reset_cursors)
    if not bpy.app.background and _HANDLE is None:
        _HANDLE = bpy.types.SpaceView3D.draw_handler_add(_draw_cursor_badge, (), 'WINDOW', 'POST_PIXEL')


def unregister():
    global _HANDLE
    if _HANDLE is not None:
        bpy.types.SpaceView3D.draw_handler_remove(_HANDLE, 'WINDOW')
        _HANDLE = None
    if _reset_cursors in bpy.app.handlers.load_pre:
        bpy.app.handlers.load_pre.remove(_reset_cursors)
    _reset_cursors()
