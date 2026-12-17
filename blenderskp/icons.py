"""SketchUp 2027 Trimble-Modus 64x64 HiDPI vector icon generator & hybrid local loader.

1. Built-in clean-room 64x64 anti-aliased RGBA icons styled after SketchUp 2027's
   flat line-art palette (Navy #0E416C, Cyan #009AD9/#005F9E, Light Fill #DCEDF9,
   Red Accent #FF0404, White #FFFFFF) — zero copyright risk, ships inside the .zip.
2. Optional local user override: any PNG placed in ``~/.config/blenderskp/custom_icons/<key>.png``
   (or ``custom_cursors/<key>.png``) is loaded automatically for personal customization.
"""

from __future__ import annotations

import math
import struct
import zlib
from pathlib import Path
from typing import Optional

import bpy
import bpy.utils.previews

_PREVIEW_COLLECTION = None
_ICON_DIR = Path(__file__).resolve().parent / "_generated_icons_2027"
CUSTOM_ICON_DIR = Path.home() / ".config" / "blenderskp" / "custom_icons"
CUSTOM_CURSOR_DIR = Path.home() / ".config" / "blenderskp" / "custom_cursors"


# ---------------------------------------------------------------------------
# Minimal 2D HiDPI rasterizer (anti-aliased SDF primitives in logical 0..32)
# ---------------------------------------------------------------------------

class _Canvas:
    def __init__(self, size: int = 64):
        self.size = size
        self.scale = size / 32.0
        self.buf = bytearray(size * size * 4)

    def blend(self, x: int, y: int, rgba: tuple[int, int, int, int]):
        if x < 0 or y < 0 or x >= self.size or y >= self.size:
            return
        idx = (y * self.size + x) * 4
        sr, sg, sb, sa = rgba
        if sa <= 0:
            return
        dr, dg, db, da = self.buf[idx : idx + 4]
        a = sa / 255.0
        inv = 1.0 - a
        out_a = a + (da / 255.0) * inv
        if out_a <= 1e-6:
            return
        self.buf[idx] = int(min(255, (sr * a + dr * (da / 255.0) * inv) / out_a))
        self.buf[idx + 1] = int(min(255, (sg * a + dg * (da / 255.0) * inv) / out_a))
        self.buf[idx + 2] = int(min(255, (sb * a + db * (da / 255.0) * inv) / out_a))
        self.buf[idx + 3] = int(min(255, out_a * 255.0))

    def fill_rect(self, x0: float, y0: float, x1: float, y1: float, rgba):
        s = self.scale
        ax0, ay0, ax1, ay1 = x0 * s, y0 * s, x1 * s, y1 * s
        for y in range(max(0, int(ay0)), min(self.size, int(math.ceil(ay1)))):
            for x in range(max(0, int(ax0)), min(self.size, int(math.ceil(ax1)))):
                self.blend(x, y, rgba)

    def stroke_line(self, x0: float, y0: float, x1: float, y1: float, width: float, rgba):
        s = self.scale
        ax0, ay0, ax1, ay1 = x0 * s, y0 * s, x1 * s, y1 * s
        dx = ax1 - ax0
        dy = ay1 - ay0
        l2 = dx * dx + dy * dy
        r = width * s * 0.5
        pad = int(math.ceil(r + 1.5))
        xmin = max(0, int(min(ax0, ax1)) - pad)
        xmax = min(self.size, int(math.ceil(max(ax0, ax1))) + pad + 1)
        ymin = max(0, int(min(ay0, ay1)) - pad)
        ymax = min(self.size, int(math.ceil(max(ay0, ay1))) + pad + 1)
        for y in range(ymin, ymax):
            py = y + 0.5
            for x in range(xmin, xmax):
                px = x + 0.5
                if l2 < 1e-6:
                    d = math.hypot(px - ax0, py - ay0)
                else:
                    t = max(0.0, min(1.0, ((px - ax0) * dx + (py - ay0) * dy) / l2))
                    d = math.hypot(px - (ax0 + t * dx), py - (ay0 + t * dy))
                cov = max(0.0, min(1.0, r + 0.65 - d))
                if cov > 0:
                    self.blend(x, y, (rgba[0], rgba[1], rgba[2], int(rgba[3] * cov)))

    def fill_circle(self, cx: float, cy: float, radius: float, rgba):
        s = self.scale
        acx, acy, ar = cx * s, cy * s, radius * s
        pad = int(math.ceil(ar + 1.5))
        for y in range(max(0, int(acy) - pad), min(self.size, int(acy) + pad + 1)):
            for x in range(max(0, int(acx) - pad), min(self.size, int(acx) + pad + 1)):
                d = math.hypot(x + 0.5 - acx, y + 0.5 - acy)
                cov = max(0.0, min(1.0, ar + 0.65 - d))
                if cov > 0:
                    self.blend(x, y, (rgba[0], rgba[1], rgba[2], int(rgba[3] * cov)))

    def stroke_circle(self, cx: float, cy: float, radius: float, width: float, rgba):
        s = self.scale
        acx, acy, ar, half = cx * s, cy * s, radius * s, width * s * 0.5
        pad = int(math.ceil(ar + half + 1.5))
        for y in range(max(0, int(acy) - pad), min(self.size, int(acy) + pad + 1)):
            for x in range(max(0, int(acx) - pad), min(self.size, int(acx) + pad + 1)):
                d = abs(math.hypot(x + 0.5 - acx, y + 0.5 - acy) - ar)
                cov = max(0.0, min(1.0, half + 0.65 - d))
                if cov > 0:
                    self.blend(x, y, (rgba[0], rgba[1], rgba[2], int(rgba[3] * cov)))

    def fill_poly(self, pts: list[tuple[float, float]], rgba):
        n = len(pts)
        if n < 3:
            return
        s = self.scale
        spts = [(x * s, y * s) for x, y in pts]
        xmin = max(0, int(min(p[0] for p in spts)) - 1)
        xmax = min(self.size, int(math.ceil(max(p[0] for p in spts))) + 1)
        ymin = max(0, int(min(p[1] for p in spts)) - 1)
        ymax = min(self.size, int(math.ceil(max(p[1] for p in spts))) + 1)
        for y in range(ymin, ymax):
            py = y + 0.5
            for x in range(xmin, xmax):
                px = x + 0.5
                inside = False
                j = n - 1
                for i in range(n):
                    xi, yi = spts[i]
                    xj, yj = spts[j]
                    if ((yi > py) != (yj > py)) and (px < (xj - xi) * (py - yi) / ((yj - yi) or 1e-9) + xi):
                        inside = not inside
                    j = i
                if inside:
                    self.blend(x, y, rgba)

    def stroke_poly(self, pts: list[tuple[float, float]], width: float, rgba, closed: bool = True):
        count = len(pts) if closed else len(pts) - 1
        for i in range(count):
            a = pts[i]
            b = pts[(i + 1) % len(pts)]
            self.stroke_line(a[0], a[1], b[0], b[1], width, rgba)

    def to_png_bytes(self) -> bytes:
        raw = bytearray()
        stride = self.size * 4
        for y in range(self.size):
            raw.append(0)
            raw.extend(self.buf[y * stride : (y + 1) * stride])

        def chunk(tag: bytes, data: bytes) -> bytes:
            crc = zlib.crc32(tag + data) & 0xFFFFFFFF
            return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

        ihdr = struct.pack(">IIBBBBB", self.size, self.size, 8, 6, 0, 0, 0)
        idat = zlib.compress(bytes(raw), level=6)
        return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")

    def to_gpu_texture(self):
        import gpu
        stride = self.size * 4
        pixels = [v / 255.0 for row in reversed(range(self.size)) for v in self.buf[row * stride : (row + 1) * stride]]
        data = gpu.types.Buffer('FLOAT', len(pixels), pixels)
        return gpu.types.GPUTexture((self.size, self.size), format='RGBA8', data=data)


# SketchUp 2027 Trimble Modus flat vector palette (measured from SketchUp 27.0.300)
NAVY = (14, 65, 108, 255)        # #0E416C — primary structural ink
CYAN = (0, 154, 217, 255)        # #009AD9 — Trimble bright cyan
BLUE_DEEP = (0, 95, 158, 255)    # #005F9E — Trimble deep accent blue
LIGHT_FILL = (220, 237, 249, 255)  # #DCEDF9 — soft modern blue face fill
MID_FILL = (176, 214, 240, 255)    # #B0D6F0 — shaded isometric side fill
RED = (255, 4, 4, 255)           # #FF0404 — signature SketchUp action red
WHITE = (255, 255, 255, 255)     # #FFFFFF
SOFT_RED = (255, 118, 118, 255)


def _draw_select(c: _Canvas):
    pts = [(8, 4), (8, 26), (14, 20), (19, 28), (22.5, 26.2), (17.5, 18), (25, 18)]
    c.fill_poly(pts, NAVY)
    c.stroke_poly(pts, 1.3, WHITE)


def _draw_eraser(c: _Canvas):
    # SketchUp 2027 angled navy/white eraser with cyan erase stroke underneath
    body = [(6, 18), (17, 7), (26, 15), (15, 26)]
    sleeve = [(12, 12), (17, 7), (26, 15), (21, 20)]
    c.fill_poly(body, WHITE)
    c.fill_poly(sleeve, LIGHT_FILL)
    c.stroke_poly(body, 1.6, NAVY)
    c.stroke_line(12, 12, 21, 20, 1.5, NAVY)
    c.stroke_line(5, 27, 24, 27, 1.8, CYAN)


def _draw_line(c: _Canvas):
    # SketchUp 2027 red/white pencil with navy tip
    body = [(8, 20), (22, 6), (27, 11), (13, 25)]
    c.fill_poly(body, RED)
    c.stroke_line(11, 20, 22, 9, 1.4, SOFT_RED)
    c.stroke_poly(body, 1.4, NAVY)
    band = [(20, 8), (22, 6), (27, 11), (25, 13)]
    c.fill_poly(band, WHITE)
    c.stroke_poly(band, 1.2, NAVY)
    tip = [(4, 28), (8, 20), (13, 25)]
    c.fill_poly(tip, LIGHT_FILL)
    c.stroke_poly(tip, 1.3, NAVY)
    c.fill_poly([(4, 28), (6, 24), (8, 26)], NAVY)


def _draw_rectangle(c: _Canvas):
    face = [(5, 5), (27, 5), (27, 27), (5, 27)]
    c.fill_poly(face, LIGHT_FILL)
    c.stroke_poly(face, 1.7, NAVY)
    c.stroke_line(6, 26, 26, 6, 1.5, RED)
    c.fill_circle(6, 26, 2.0, RED)
    c.fill_circle(26, 6, 2.0, RED)


def _draw_circle(c: _Canvas):
    c.fill_circle(16, 16, 10.5, LIGHT_FILL)
    c.stroke_circle(16, 16, 10.5, 1.8, NAVY)
    c.stroke_line(16, 16, 26, 16, 1.5, RED)
    c.fill_circle(16, 16, 2.0, RED)


def _draw_arc(c: _Canvas):
    pts = []
    for i in range(15):
        ang = math.radians(205 - i * 13.5)
        pts.append((16 + math.cos(ang) * 11, 22 - math.sin(ang) * 11))
    c.stroke_poly(pts, 2.0, NAVY, closed=False)
    c.fill_circle(pts[0][0], pts[0][1], 2.1, CYAN)
    c.fill_circle(pts[-1][0], pts[-1][1], 2.1, CYAN)
    c.fill_circle(pts[7][0], pts[7][1], 2.2, RED)


def _draw_pushpull(c: _Canvas):
    # SketchUp 2027 isometric cyan/light-blue block + crisp red upward arrow
    top = [(6, 16), (16, 11), (26, 16), (16, 21)]
    left = [(6, 16), (16, 21), (16, 29), (6, 24)]
    right = [(26, 16), (16, 21), (16, 29), (26, 24)]
    c.fill_poly(top, LIGHT_FILL)
    c.fill_poly(left, WHITE)
    c.fill_poly(right, MID_FILL)
    c.stroke_poly(top, 1.5, NAVY)
    c.stroke_poly(left, 1.5, NAVY)
    c.stroke_poly(right, 1.5, NAVY)
    c.stroke_line(16, 15.5, 16, 6.5, 2.6, RED)
    c.fill_poly([(16, 2.5), (10.5, 9), (21.5, 9)], RED)


def _draw_followme(c: _Canvas):
    base = [(5, 19), (16, 13), (27, 19), (16, 26)]
    side = [(5, 19), (16, 26), (16, 29.5), (5, 23.5)]
    c.fill_poly(base, LIGHT_FILL)
    c.fill_poly(side, MID_FILL)
    c.stroke_poly(base, 1.4, NAVY)
    c.stroke_poly(side, 1.3, NAVY)
    prof = [(6, 10), (14, 14), (14, 22), (6, 18)]
    c.fill_poly(prof, WHITE)
    c.stroke_poly(prof, 1.5, NAVY)
    c.stroke_line(12, 11.5, 22, 8, 2.4, RED)
    c.stroke_line(22, 8, 25.5, 14, 2.4, RED)
    c.fill_poly([(27.5, 17), (22, 14), (27, 10.5)], RED)


def _draw_offset(c: _Canvas):
    # SketchUp 2027 concentric arcs/frames in navy + red offset arrow
    outer = [(4, 6), (28, 6), (28, 26), (4, 26)]
    inner = [(10, 11), (22, 11), (22, 21), (10, 21)]
    c.fill_poly(outer, LIGHT_FILL)
    c.fill_poly(inner, WHITE)
    c.stroke_poly(outer, 1.7, NAVY)
    c.stroke_poly(inner, 1.7, CYAN)
    c.stroke_line(21, 16, 27.5, 16, 2.0, RED)
    c.fill_poly([(29, 16), (24.5, 13), (24.5, 19)], RED)


def _draw_move(c: _Canvas):
    # SketchUp 2027 4-way red cross arrows
    c.stroke_line(16, 6, 16, 26, 2.4, RED)
    c.stroke_line(6, 16, 26, 16, 2.4, RED)
    c.fill_poly([(16, 2.5), (12, 8), (20, 8)], RED)
    c.fill_poly([(16, 29.5), (12, 24), (20, 24)], RED)
    c.fill_poly([(2.5, 16), (8, 12), (8, 20)], RED)
    c.fill_poly([(29.5, 16), (24, 12), (24, 20)], RED)


def _draw_rotate(c: _Canvas):
    for sign in (-1, 1):
        points = [(16 + sign * 10.5 * math.cos(i / 10), 16 + sign * 10.0 * math.sin(i / 10)) for i in range(4, 28)]
        c.stroke_poly(points, 2.5, RED, False)
        arrow = [(16 + sign * x, 16 + sign * y) for x, y in [(-11.5, -2.5), (-13.5, 6.5), (-5.5, 3.8)]]
        c.fill_poly(arrow, RED)


def _draw_scale(c: _Canvas):
    outer = [(5, 5), (27, 5), (27, 27), (5, 27)]
    inner = [(5, 15), (17, 15), (17, 27), (5, 27)]
    c.fill_poly(outer, LIGHT_FILL)
    c.fill_poly(inner, MID_FILL)
    c.stroke_poly(outer, 1.6, NAVY)
    c.stroke_poly(inner, 1.6, BLUE_DEEP)
    c.stroke_line(17, 15, 24.5, 7.5, 2.2, RED)
    c.fill_poly([(27, 5), (21, 6), (26, 11)], RED)


def _draw_tape(c: _Canvas):
    # SketchUp 2027 navy/light-blue tape body + red hub + crisp hook/strip
    c.fill_circle(13, 17, 8.2, LIGHT_FILL)
    c.stroke_circle(13, 17, 8.2, 1.8, NAVY)
    c.fill_circle(13, 17, 3.0, RED)
    c.stroke_line(16, 24.5, 29, 24.5, 2.6, NAVY)
    c.stroke_line(16, 24.5, 29, 24.5, 1.2, WHITE)
    c.stroke_line(29, 22, 29, 26.5, 1.8, NAVY)


def _draw_paint(c: _Canvas):
    # SketchUp 2027 tilted bucket pouring bright cyan drop
    bucket = [(10, 10), (19, 5), (27, 15), (18, 24), (10, 16)]
    c.fill_poly(bucket, WHITE)
    c.stroke_poly(bucket, 1.6, NAVY)
    c.fill_poly([(11, 10), (19, 6), (21, 11), (13, 15)], LIGHT_FILL)
    # Pouring cyan paint drop on bottom-left
    c.fill_poly([(11, 12), (7, 19), (5, 27), (9, 27), (10, 19), (13, 14)], CYAN)
    c.fill_circle(6.8, 26.5, 2.2, CYAN)
    c.stroke_poly([(14, 15), (20, 23), (26, 22)], 1.4, NAVY, False)


def _draw_eyedropper(c: _Canvas):
    # SketchUp 2027 Alt+Paint eyedropper with red target tip
    bulb = [(20, 5), (27, 12), (23, 16), (16, 9)]
    tube = [(8, 23), (17, 10), (21, 14), (12, 27)]
    c.fill_poly(tube, WHITE)
    c.stroke_poly(tube, 1.5, NAVY)
    c.fill_poly(bulb, NAVY)
    c.stroke_circle(7, 25, 3.0, 1.5, RED)
    c.fill_circle(7, 25, 1.2, RED)


def _draw_orbit(c: _Canvas):
    # SketchUp 2027 navy vertical axis + red horizontal orbiting arrows
    c.stroke_line(16, 5, 16, 27, 2.0, NAVY)
    pts_top = [(16 + math.cos(math.radians(a)) * 11, 16 + math.sin(math.radians(a)) * 5.2) for a in range(195, 350, 10)]
    pts_bot = [(16 + math.cos(math.radians(a)) * 11, 16 + math.sin(math.radians(a)) * 5.2) for a in range(15, 170, 10)]
    c.stroke_poly(pts_top, 2.2, RED, False)
    c.stroke_poly(pts_bot, 2.2, RED, False)
    c.fill_poly([(28, 16), (23, 12.5), (23.5, 18.5)], RED)
    c.fill_poly([(4, 16), (9, 13.5), (8.5, 19.5)], RED)


def _draw_pan(c: _Canvas):
    palm = [
        (5, 18), (8, 17), (11, 20), (9.5, 8.5), (11.8, 6.5), (14, 14),
        (14.2, 4.5), (17, 4), (18, 14), (20.8, 5.5), (23.5, 6.5), (22, 16),
        (26.5, 10.5), (28.5, 12.5), (24.5, 22), (19, 28.5), (11.5, 27),
    ]
    c.fill_poly(palm, WHITE)
    c.stroke_poly(palm, 1.6, NAVY)


def _draw_pan_closed(c: _Canvas):
    fist = [(8, 14), (10, 9), (22, 9), (25, 14), (24, 24), (19, 28), (11, 27), (7, 21)]
    c.fill_poly(fist, WHITE)
    c.stroke_poly(fist, 1.7, NAVY)
    for x in (13, 17, 21):
        c.stroke_line(x, 10, x, 17, 1.3, NAVY)


def _draw_zoom(c: _Canvas):
    c.fill_circle(13.5, 13.5, 7.8, LIGHT_FILL)
    c.stroke_circle(13.5, 13.5, 7.8, 2.0, NAVY)
    c.stroke_line(19.2, 19.2, 27.5, 27.5, 3.0, NAVY)
    c.stroke_line(9, 12, 12, 9, 1.8, WHITE)


def _draw_zoom_extents(c: _Canvas):
    c.fill_circle(13.5, 13.5, 7.0, LIGHT_FILL)
    c.stroke_circle(13.5, 13.5, 7.0, 1.9, NAVY)
    c.stroke_line(18.8, 18.8, 26.5, 26.5, 2.8, NAVY)
    for x, y, dx, dy in ((3.5, 3.5, 4.5, 4.5), (28.5, 3.5, -4.5, 4.5), (3.5, 28.5, 4.5, -4.5), (28.5, 28.5, -4.5, -4.5)):
        c.stroke_line(x, y, x + dx, y, 1.8, RED)
        c.stroke_line(x, y, x, y + dy, 1.8, RED)


def _draw_skp_logo(c: _Canvas):
    top = [(16, 4), (28, 10), (16, 16), (4, 10)]
    left = [(4, 10), (16, 16), (16, 28), (4, 22)]
    right = [(28, 10), (16, 16), (16, 28), (28, 22)]
    c.fill_poly(top, CYAN)
    c.fill_poly(left, BLUE_DEEP)
    c.fill_poly(right, NAVY)
    c.stroke_poly(top, 1.1, WHITE)
    c.stroke_poly(left, 1.1, WHITE)
    c.stroke_poly(right, 1.1, WHITE)


_ICON_DRAWERS = {
    "select": _draw_select,
    "eraser": _draw_eraser,
    "line": _draw_line,
    "rectangle": _draw_rectangle,
    "circle": _draw_circle,
    "arc": _draw_arc,
    "pushpull": _draw_pushpull,
    "followme": _draw_followme,
    "offset": _draw_offset,
    "move": _draw_move,
    "rotate": _draw_rotate,
    "scale": _draw_scale,
    "tape": _draw_tape,
    "paint": _draw_paint,
    "eyedropper": _draw_eyedropper,
    "orbit": _draw_orbit,
    "pan": _draw_pan,
    "pan_closed": _draw_pan_closed,
    "zoom": _draw_zoom,
    "zoom_extents": _draw_zoom_extents,
    "skp_logo": _draw_skp_logo,
}


def find_custom_png(name: str, custom_dir: Path = CUSTOM_ICON_DIR) -> Optional[Path]:
    """Return user-provided local PNG override path if present (never bundled in repo/ZIP)."""
    if not custom_dir.is_dir():
        return None
    for candidate in (f"{name}.png", f"tb_{name}.png", f"cursor_{name}.png", f"skp_{name}.png"):
        p = custom_dir / candidate
        if p.is_file():
            return p
    return None


def load_gpu_texture(name: str, *, size: int = 64, custom_dir: Path = CUSTOM_ICON_DIR):
    """Build a GPU texture for ``name`` using local PNG override if available, else 64x64 vector."""
    import gpu
    custom_path = find_custom_png(name, custom_dir=custom_dir)
    if custom_path is not None:
        img = None
        try:
            img = bpy.data.images.load(str(custom_path), check_existing=False)
            w, h = img.size[0], img.size[1]
            if w > 0 and h > 0:
                pixels = list(img.pixels[:])
                buf = gpu.types.Buffer('FLOAT', len(pixels), pixels)
                return gpu.types.GPUTexture((w, h), format='RGBA8', data=buf)
        except Exception:
            pass
        finally:
            if img is not None and img.name in bpy.data.images:
                bpy.data.images.remove(img)

    drawer = _ICON_DRAWERS.get(name)
    if drawer is None:
        return None
    canvas = _Canvas(size)
    drawer(canvas)
    return canvas.to_gpu_texture()


def ensure_icon_files() -> Path:
    """Generate 64x64 SketchUp 2027-style PNG icon files if missing and return directory path."""
    _ICON_DIR.mkdir(parents=True, exist_ok=True)
    for name, fn in _ICON_DRAWERS.items():
        path = _ICON_DIR / f"skp_{name}.png"
        if not path.exists():
            canvas = _Canvas(64)
            fn(canvas)
            path.write_bytes(canvas.to_png_bytes())
    return _ICON_DIR


def get_icon_id(name: str) -> int:
    """Return Blender icon_value integer for ``icon_value=`` in UILayout."""
    if _PREVIEW_COLLECTION is None:
        return 0
    icon = _PREVIEW_COLLECTION.get(name)
    return icon.icon_id if icon else 0


def register():
    global _PREVIEW_COLLECTION
    ensure_icon_files()
    pcoll = bpy.utils.previews.new()
    for name in _ICON_DRAWERS:
        custom = find_custom_png(name, CUSTOM_ICON_DIR)
        path = custom if custom is not None else (_ICON_DIR / f"skp_{name}.png")
        if path.exists():
            pcoll.load(name, str(path), 'IMAGE')
    _PREVIEW_COLLECTION = pcoll


def unregister():
    global _PREVIEW_COLLECTION
    if _PREVIEW_COLLECTION is not None:
        bpy.utils.previews.remove(_PREVIEW_COLLECTION)
        _PREVIEW_COLLECTION = None
