"""Window-local SketchUp tray. All coordinates in the layout are logical pixels."""
from dataclasses import dataclass, field
from textwrap import wrap

import blf
import bpy
import gpu
from gpu_extras.batch import batch_for_shader

from ..vcb import _draw_rect_2d, format_length

PANELS = ('Entity Info', 'Materials', 'Components', 'Styles', 'Tags', 'Shadows', 'Scenes', 'Instructor')
# SketchUp 2027 Default Tray Qt6 / Trimble Modus Light Palette
PAPER = (1.0, 1.0, 1.0, 1.0)          # #FFFFFF clean item rows
PANEL = (0.957, 0.969, 0.988, 1.0)    # #F4F7FC tray body
HEADER = (0.878, 0.882, 0.914, 1.0)   # #E0E1E9 collapsible section header
LINE = (0.780, 0.788, 0.820, 1.0)     # subtle border
INK = (0.055, 0.145, 0.220, 1.0)      # #0E2538 crisp ink
BLUE = (0.871, 0.933, 0.976, 1.0)     # #DEEEF9 active/hover tint
ACCENT = (0.000, 0.373, 0.620, 1.0)   # #005F9E Trimble blue accent


@dataclass
class Tray:
    visible: bool = True
    width: float = 280
    scroll: float = 0
    limit: float = 0
    expanded: set = field(default_factory=lambda: set(PANELS[:2]))
    resizing: bool = False
    hits: list = field(default_factory=list)
    hover: tuple = ()
    pressed_action: tuple = ()


_windows = {}


def _state(context):
    key = context.window.as_pointer()
    if key not in _windows:
        _windows[key] = Tray()
    return _windows[key]


def reset_trays(*_):
    _windows.clear()


def toggle_tray(context):
    state = _state(context)
    state.visible = not state.visible
    state.resizing = False
    state.hits.clear()
    context.area.tag_redraw()


def _width(context, state, scale):
    return min(state.width, context.region.width * .62 / scale)


def tray_contains(context, x, y, scale, bottom, top):
    state = _state(context)
    left = context.region.width - (_width(context, state, scale) + 3) * scale
    return state.visible and (state.resizing or
                              (bottom <= y < top and left <= x < context.region.width))


def _action(context, state, action):
    command, name = action
    skp = context.scene.skp
    if command == 'toggle':
        state.expanded.symmetric_difference_update({name})
        state.hits.clear()
    elif command == 'close':
        toggle_tray(context)
    elif command == 'panel':
        bpy.ops.wm.call_panel('INVOKE_REGION_WIN', name='VIEW3D_PT_skp_' + name, keep_open=True)
    elif command == 'option':
        setattr(skp, name, not getattr(skp, name))
    elif command == 'preset':
        from .default_tray import ARCH_MATERIAL_PRESETS, _ensure_principled_material
        preset = next(item for item in ARCH_MATERIAL_PRESETS if item[0] == name)
        skp.active_material = bpy.data.materials.get(name) or _ensure_principled_material(*preset)
        if skp.active_tool == 'PAINT':
            skp.vcb_value = name
    elif command == 'paint':
        bpy.ops.skp.apply_material_selected('EXEC_REGION_WIN', True)
    elif command == 'default_mat':
        bpy.ops.skp.set_default_material('EXEC_REGION_WIN', True)
    elif command == 'import_skm':
        bpy.ops.skp.import_skm('INVOKE_REGION_WIN')
    elif command == 'monochrome':
        skp.style_preset = 'ARCHITECTURAL' if skp.style_preset == 'MONOCHROME' else 'MONOCHROME'
    elif command == 'style_preset':
        skp.style_preset = name
    elif command == 'reverse_faces':
        bpy.ops.skp.reverse_faces('EXEC_REGION_WIN', True)
    elif command == 'orient_faces':
        bpy.ops.skp.orient_faces('EXEC_REGION_WIN', True)
    elif command == 'component':
        if name in context.view_layer.objects:
            bpy.ops.skp.outliner_select('EXEC_REGION_WIN', True, object_name=name)
    elif command == 'tag':
        coll = context.view_layer.layer_collection.children.get(name)
        if coll:
            coll.hide_viewport = not coll.hide_viewport
    elif command == 'save':
        bpy.ops.skp.save_scene_view('EXEC_REGION_WIN', True)
    elif command == 'scene':
        bpy.ops.skp.goto_scene_view(camera_name=name)


def handle_tray(context, event, scale, bottom, top):
    state = _state(context)
    x, y = event.mouse_region_x, event.mouse_region_y
    inside = tray_contains(context, x, y, scale, bottom, top)
    if event.type == 'WINDOW_DEACTIVATE':
        state.resizing = False
        state.pressed_action = ()
        return False
    if event.type not in {'MOUSEMOVE', 'LEFTMOUSE', 'RIGHTMOUSE', 'MIDDLEMOUSE',
                          'WHEELUPMOUSE', 'WHEELDOWNMOUSE'}:
        return False
    if state.resizing and event.type == 'LEFTMOUSE' and event.value == 'PRESS':
        # A previous drag may have ended outside Blender.
        state.resizing = False
        inside = tray_contains(context, x, y, scale, bottom, top)
    if state.resizing:
        if event.type == 'MOUSEMOVE':
            state.width = max(195, min(550, (context.region.width - x) / scale))
        elif event.type == 'LEFTMOUSE' and event.value == 'RELEASE':
            state.resizing = False
        context.area.tag_redraw()
        return True
    action = ()
    if inside:
        for left, low, right, high, item in reversed(state.hits):
            if left <= x < right and low <= y < high:
                action = item
                break
    if action != state.hover:
        state.hover = action
        context.area.tag_redraw()
    if not inside:
        if event.type == 'LEFTMOUSE' and event.value == 'RELEASE' and state.pressed_action:
            state.pressed_action = ()
            context.area.tag_redraw()
            return True
        return False
    if event.type in {'WHEELUPMOUSE', 'WHEELDOWNMOUSE'}:
        delta = 52 if event.type == 'WHEELDOWNMOUSE' else -52
        new_scroll = max(0, min(state.limit, state.scroll + delta))
        if new_scroll != state.scroll:
            state.scroll = new_scroll
            state.hits.clear()
            state.hover = ()
        context.area.tag_redraw()
    elif event.type == 'LEFTMOUSE' and event.value == 'PRESS':
        if x <= context.region.width - (_width(context, state, scale) - 4) * scale:
            state.resizing = True
            state.pressed_action = ()
        else:
            # Record press target; execute cleanly on RELEASE so popovers (wm.call_panel)
            # never receive the opening click's RELEASE on an option spawning under the cursor!
            state.pressed_action = action
        context.area.tag_redraw()
    elif event.type == 'LEFTMOUSE' and event.value == 'RELEASE':
        pressed = state.pressed_action
        state.pressed_action = ()
        if pressed and action == pressed:
            state.hover = ()
            _action(context, state, pressed)
        context.area.tag_redraw()
    # Consume DOUBLE_CLICK / CLICK / CLICK_DRAG inside tray without double-firing actions
    return True


class _Layout:
    """Draw and record matching hit areas, clipping rows between the two bars."""

    def __init__(self, context, state, scale, bottom, top):
        self.state = state
        self.scale = scale
        self.w = _width(context, state, scale)
        self.x = context.region.width - round(self.w * scale)
        self.right = self.x + round(self.w * scale)
        self.bottom = bottom
        self.top = top
        self.height = (top - bottom) / scale
        self.shader = gpu.shader.from_builtin('UNIFORM_COLOR')
        self.y = 19 - state.scroll
        self.clip = 0
        state.hits.clear()

    def box(self, x, y, w, h, color, action=(), shade=None):
        left = max(self.x, self.x + round(x * self.scale))
        right = min(self.right, self.x + round((x + w) * self.scale))
        high = min(self.top, self.top - round(max(y, self.clip) * self.scale))
        low = max(self.bottom, self.top - round(min(y + h, self.height) * self.scale))
        if low >= high or left >= right:
            return
        if action:
            self.state.hits.append((left, low, right, high, action))
            if action == self.state.hover:
                color, shade = BLUE, None
        if shade:
            shader = gpu.shader.from_builtin('SMOOTH_COLOR')
            batch_for_shader(shader, 'TRI_FAN', {
                "pos": [(left, low), (right, low), (right, high), (left, high)],
                "color": [shade, shade, color, color],
            }).draw(shader)
            return
        _draw_rect_2d(self.shader, left, low, right - left, high - low, color)

    def text(self, x, y, value, width=None, size=12, color=INK):
        if y < self.clip or y + size + 3 > self.height:
            return
        blf.size(0, round(size * self.scale))
        limit = (width if width is not None else self.w - x - 20) * self.scale
        if blf.dimensions(0, value)[0] > limit:
            while value and blf.dimensions(0, value + '…')[0] > limit:
                value = value[:-1]
            value += '…'
        blf.color(0, *color)
        blf.position(0, self.x + round(x * self.scale), self.top - round((y + size) * self.scale), 0)
        blf.draw(0, value)

    def row(self, label, action=(), selected=False):
        if action:
            self.box(7, self.y, self.w - 26, 20, BLUE if selected else PAPER, action)
        self.text(12, self.y + 2, label, color=ACCENT if action else INK)
        self.y += 21

    def section(self, name):
        self.box(4, self.y, self.w-20, 20, LINE)
        self.box(5, self.y+1, self.w-22, 18, HEADER, ('toggle', name))
        if name in self.state.expanded:
            self.box(self.w-32, self.y+4, 12, 12, PAPER, ('toggle', name))
            self.text(self.w-30, self.y+2, '×', width=11)
        # Pixel triangles do not depend on glyph coverage of Blender's font.
        for i in range(4):
            if name in self.state.expanded:
                self.box(11+i, self.y+8+i, 7-i*2, 1, INK)
            else:
                self.box(13+i, self.y+6+i, 1, 7-i*2, INK)
        self.text(26, self.y + 2, name)
        self.y += 21

    def materials(self, skp):
        from .default_tray import ARCH_MATERIAL_PRESETS
        mat = skp.active_material
        self.box(7, self.y, 66, 66, LINE)
        self.box(8, self.y+1, 64, 64, (*mat.diffuse_color[:3], 1) if mat else PAPER)
        if not mat and self.clip <= self.y and self.y+66 <= self.height:
            x = self.x + round(8*self.scale)
            y = self.top - round((self.y+65)*self.scale)
            d = round(64*self.scale)
            self.shader.bind()
            self.shader.uniform_float("color", (.635, .718, .776, 1))
            batch_for_shader(self.shader, 'TRIS', {"pos": [(x,y), (x+d,y), (x,y+d)]}).draw(self.shader)
        self.box(78, self.y, self.w-100, 20, PAPER, ('panel', 'materials'))
        self.text(82, self.y + 2, mat.name if mat else 'Default')
        self.box(78, self.y+24, self.w-100, 20, PAPER, ('panel', 'materials'))
        self.text(82, self.y+26, 'Edit…', color=ACCENT)
        self.box(78, self.y+47, self.w-100, 20, PAPER, ('paint', ''))
        self.text(82, self.y+49, 'Paint Selection', color=ACCENT)
        self.y += 71
        half_w = (self.w - 30) / 2
        self.box(7, self.y, half_w, 19, PAPER, ('default_mat', ''))
        self.text(12, self.y+2, 'Default', width=half_w-8, color=ACCENT)
        self.box(11 + half_w, self.y, half_w, 19, PAPER, ('import_skm', ''))
        self.text(16 + half_w, self.y+2, 'Import .skm…', width=half_w-8, color=ACCENT)
        self.y += 23
        self.box(6, self.y, self.w-23, 1, LINE)
        self.y += 6
        hovered = self.state.hover
        label = hovered[1].removeprefix('SKP_').replace('_', ' ') if hovered and hovered[0] == 'preset' else 'Architecture'
        self.text(10, self.y, label)
        self.y += 20
        cell = min(52, (self.w - 26) / 4)
        rows = (len(ARCH_MATERIAL_PRESETS) + 3) // 4
        self.box(7, self.y, self.w-24, cell * rows + 4, PAPER)
        self.y += 3
        for i, (name, rgba, *_) in enumerate(ARCH_MATERIAL_PRESETS):
            x, y = 9 + (i % 4) * cell, self.y + (i // 4) * cell
            selected = mat and mat.name == name
            self.box(x, y, cell-2, cell-2, ACCENT if selected else LINE, ('preset', name))
            inset = 3 if selected or self.state.hover == ('preset', name) else 1
            material = bpy.data.materials.get(name)
            rgb = material.diffuse_color[:3] if material else rgba[:3]
            self.box(x+inset, y+inset, cell-2-2*inset, cell-2-2*inset, (*rgb, 1))
        self.y += cell * rows + 3

    def content(self, context, name):
        skp = context.scene.skp
        self.y += 6
        if name == 'Entity Info':
            start = self.y
            obj = context.active_object
            if obj and obj.select_get():
                self.row(obj.name, ('panel', 'entity_info'))
                if obj.type == 'MESH':
                    if obj.mode == 'EDIT':
                        self.row(f'{obj.data.total_face_sel} faces  /  {obj.data.total_edge_sel} edges')
                    else:
                        self.row(' × '.join(format_length(v, context.scene) for v in obj.dimensions))
                    self.row('Reverse Faces', ('reverse_faces', ''))
                    self.row('Orient Faces', ('orient_faces', ''))
            else:
                self.row('No Selection')
            self.box(8, self.y, self.w-25, 1, LINE)
            self.y = start + min(170, max(44, self.height-475))
        elif name == 'Materials':
            self.materials(skp)
        elif name == 'Components':
            self.row('Groups & Components…', ('panel', 'outliner'))
            for obj in context.view_layer.objects:
                if obj.get('skp_is_component') or obj.get('skp_is_group'):
                    self.row(obj.name, ('component', obj.name), obj == context.active_object)
        elif name == 'Styles':
            for lbl, pid in (
                ('Architectural', 'ARCHITECTURAL'),
                ('Simple Style', 'SIMPLE'),
                ('Monochrome', 'MONOCHROME'),
                ('X-Ray', 'XRAY'),
                ('Wireframe', 'WIREFRAME'),
            ):
                self.row(lbl, ('style_preset', pid), skp.style_preset == pid)
            self.box(8, self.y, self.w - 25, 1, LINE)
            self.y += 5
            for label, prop in (
                ('Edges', 'show_edges'),
                ('Profiles', 'show_profiles'),
                ('Sky & Ground', 'show_sky_ground'),
                ('Axes', 'show_axes'),
                ('Guides', 'show_guides'),
                ('Back Edges', 'show_back_edges'),
                ('X-Ray Overlay', 'show_xray'),
            ):
                self.row(label, ('option', prop), getattr(skp, prop))
            self.row('Colors & Edit Settings…', ('panel', 'styles'))
        elif name == 'Shadows':
            self.row('Display Shadows', ('option', 'shadows_enabled'), skp.shadows_enabled)
            self.row('Settings…', ('panel', 'shadows'))
        elif name == 'Tags':
            self.row('Manage Tags…', ('panel', 'tags'))
            for layer in context.view_layer.layer_collection.children:
                self.row(layer.name, ('tag', layer.name), not layer.hide_viewport)
        elif name == 'Scenes':
            self.row('+ Save Scene', ('save', ''))
            for obj in context.scene.objects:
                if obj.type == 'CAMERA' and obj.name.startswith('Scene '):
                    self.row(obj.name, ('scene', obj.name))
        else:
            for line in wrap(skp.vcb_hint, max(10, int((self.w-22)/7))):
                self.row(line)
        self.y += 6


def draw_tray(context, scale, bottom, top):
    state = _state(context)
    if not state.visible or top <= bottom:
        return
    ui = _Layout(context, state, scale, bottom, top)
    ui.box(0, 0, ui.w, ui.height, PANEL)
    ui.box(0, 0, 1, ui.height, LINE)
    ui.box(4, 0, ui.w-4, 18, (0.945, 0.945, 0.965, 1.0))
    ui.box(4, 18, ui.w-4, 1, LINE)
    ui.text(8, 1, 'Default Tray')
    ui.box(ui.w-18, 3, 13, 13, (.80,.26,.26,1), ('close', ''))
    ui.text(ui.w-16, 1, '×', width=13, size=12, color=PAPER)
    ui.clip = 19
    for name in PANELS:
        ui.section(name)
        if name in state.expanded:
            ui.content(context, name)
    state.limit = max(0, ui.y + state.scroll - ui.height)
    if state.scroll > state.limit:
        state.scroll = state.limit
        context.area.tag_redraw()
    if state.limit:
        ratio = (ui.height - ui.clip) / (ui.height - ui.clip + state.limit)
        ui.box(ui.w-10, ui.clip + state.scroll*ratio, 4, (ui.height-ui.clip)*ratio, LINE)
