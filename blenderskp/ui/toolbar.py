"""Viewport controls. Layout and hit testing share the same logical pixels."""
from dataclasses import dataclass
from functools import lru_cache

import blf
import bpy
import gpu
from gpu_extras.presets import draw_texture_2d

from .. import cursors, icons
from ..mode_manager import is_sketchup_context
from ..vcb import _draw_rect_2d
from . import default_tray, statusbar


TOOLS = {
    'select': ('Select', 'Space', 'Click or drag to select entities.'),
    'eraser': ('Eraser', 'E', 'Erase edges or hold Ctrl to soften/smooth.'),
    'line': ('Line', 'L', 'Draw edges from point to point.'),
    'arc': ('Arc', 'A', 'Set start, end, and bulge for a 2-Point Arc.'),
    'rectangle': ('Rectangle', 'R', 'Draw a rectangle between two opposite corners.'),
    'circle': ('Circle', 'C', 'Set center point and radius.'),
    'pushpull': ('Push/Pull', 'P', 'Push or pull any face into 3D or type distance.'),
    'offset': ('Offset', 'F', 'Create a parallel offset copy of face edges.'),
    'move': ('Move', 'M', 'Move selection. Press Ctrl to toggle Copy.'),
    'rotate': ('Rotate', 'Q', 'Set pivot, reference arm, and rotation angle.'),
    'scale': ('Scale', 'S', 'Drag any green grip to scale selection.'),
    'followme': ('Follow Me', '', 'Extrude a profile face along a path.'),
    'tape': ('Tape Measure', 'T', 'Measure distances and create construction guides.'),
    'paint': ('Paint Bucket', 'B', 'Apply materials. Hold Alt to Sample Paint.'),
    'orbit': ('Orbit', 'O', 'Drag to orbit the camera around the model.'),
    'pan': ('Pan', 'H', 'Drag to pan the camera parallel to screen.'),
    'zoom': ('Zoom', 'Z', 'Drag vertically to zoom in or out.'),
    'zoom_extents': ('Zoom Extents', 'Shift+Z', 'Frame the entire model in the viewport.'),
}
GROUPS = (('skp.search_commands', 'select'), ('eraser', 'line', 'arc', 'rectangle'),
          ('pushpull', 'offset', 'move', 'rotate', 'scale'),
          ('tape', 'paint'), ('orbit', 'pan', 'zoom', 'zoom_extents'))
DROPS = {'rectangle': ('rectangle', 'circle'), 'pushpull': ('pushpull', 'followme'),
         'zoom': ('zoom', 'zoom_window', 'zoom_extents')}
LABELS = {
    'skp.cut': 'Cut', 'skp.copy': 'Copy', 'skp.paste': 'Paste', 'skp.search_commands': 'Search', 'skp.hide': 'Hide',
    'exit': 'Native Blender', 'wm.read_homefile': 'New…', 'wm.open_mainfile': 'Open…',
    'wm.save_mainfile': 'Save', 'wm.save_as_mainfile': 'Save As…',
    'ed.undo': 'Undo', 'ed.redo': 'Redo', 'select_all': 'Select All',
    'select_none': 'Select None', 'delete_selected': 'Erase',
    'make_group': 'Make Group', 'make_component': 'Make Component',
    'skp.explode_group': 'Explode', 'skp.exit_edit_context': 'Close Group/Component',
    'hide_rest_of_model': 'Hide Rest of Model', 'hide_similar_components': 'Hide Similar Components',
    'skp.reverse_faces': 'Reverse Faces', 'skp.orient_faces': 'Orient Faces',
    'tray': 'Default Tray', 'skp.toggle_xray': 'X-Ray', 'back_edges': 'Back Edges',
    'monochrome': 'Monochrome', 'shadows': 'Shadows',
    'skp.toggle_projection': 'Perspective / Parallel',
    'ISO': 'Iso', 'TOP': 'Top', 'FRONT': 'Front', 'RIGHT': 'Right',
    'LEFT': 'Left', 'BACK': 'Back', 'zoom_window': 'Zoom Window',
    'skp.clear_guides': 'Delete Guides', 'wm.search_menu': 'Search Commands…',
    'skp.preferences': 'Preferences…',
    'help': 'Shortcuts & Navigation', 'skp.install_app_template': 'Install Startup Template',
    'TOPBAR_MT_file_import': 'Import…', 'TOPBAR_MT_file_export': 'Export…',
}
MENUS = {
    'File': ('wm.read_homefile', 'wm.open_mainfile', 'wm.save_mainfile',
             'wm.save_as_mainfile', 'TOPBAR_MT_file_import', 'TOPBAR_MT_file_export', 'exit'),
    'Edit': ('skp.cut', 'skp.copy', 'skp.paste', 'ed.undo', 'ed.redo', 'select_all', 'select_none', 'delete_selected', 'skp.hide',
             'make_group', 'make_component', 'skp.explode_group', 'skp.exit_edit_context',
             'skp.reverse_faces', 'skp.orient_faces'),
    'View': ('tray', 'monochrome', 'skp.toggle_xray', 'back_edges', 'shadows',
             'hide_rest_of_model', 'hide_similar_components'),
    'Camera': (*GROUPS[-1], 'zoom_window', 'skp.toggle_projection',
               'ISO', 'TOP', 'FRONT', 'BACK', 'LEFT', 'RIGHT'),
    'Draw': ('line', 'arc', 'rectangle', 'circle'),
    'Tools': ('select', 'eraser', *GROUPS[2], 'followme', 'tape', 'paint', 'skp.clear_guides'),
    'Help': ('help', 'skp.search_commands', 'wm.search_menu', 'skp.preferences', 'skp.install_app_template', 'exit'),
}
# SketchUp 2027 Qt6 / Trimble Modus Light UI Palette (measured from SketchUp 27.0.300)
BAR = (0.945, 0.945, 0.965, 1.0)     # #F1F1F6 toolbar / menubar
INK = (0.055, 0.145, 0.220, 1.0)     # crisp dark slate/navy ink
EDGE = (0.780, 0.788, 0.820, 1.0)    # subtle Trimble Modus separator
HOVER = (0.910, 0.955, 0.990, 1.0)   # soft hover fill
ACTIVE = (0.871, 0.933, 0.976, 1.0)  # #DEEEF9 active tool fill
BLUE = (0.000, 0.373, 0.620, 1.0)    # #005F9E Trimble active border
_HANDLE = None
_TEXTURES = {}
_STATES = {}


@dataclass
class State:
    hover: str = ''
    menu: str = ''
    pressed: bool = False
    pressed_key: str = ''
    opened_on_press: bool = False


def state(context):
    return _STATES.setdefault(context.window.as_pointer(), State())


@lru_cache(maxsize=32)
def layout(width, height, menu=''):
    """Return (command, x, y, width, height) for each control in draw order."""
    controls = []
    x = 4
    for name, size in zip(MENUS, (38, 38, 44, 58, 44, 46, 42)):
        if x + size > width - 26:
            controls.append(('menus', x, height-21, 24, 21))
            break
        controls.append((name, x, height-21, size, 21))
        x += size
    exit_w = min(129, max(48, width - 34)) if width >= 52 else max(1, width)
    right = max(0, width - exit_w - 4) if width >= 52 else 0
    y = height - 57
    x = 9
    overflow = []
    for group in GROUPS:
        for key in group:
            size = 60 if key == 'skp.search_commands' else 48 if key in DROPS else 34
            if overflow or x + size > right - 30:
                overflow.extend(DROPS.get(key, (key,)))
                continue
            controls.append((key, x, y, 60 if key == 'skp.search_commands' else 34, 34))
            if key in DROPS:
                controls.append(('+' + key, x+34, y, 14, 34))
            x += size
        x += 7
    if overflow and right >= 26:
        controls.append(('more', right-26, y, 24, 34))
    controls.append(('exit', right, y, min(width - right, exit_w), 34))
    if menu:
        anchor = next((c for c in controls if c[0] == menu), None)
        if not anchor and menu in MENUS:
            anchor = next((c for c in controls if c[0] == 'menus'), None)
        if anchor:
            items = (overflow if menu == 'more' else tuple(MENUS) if menu == 'menus'
                     else DROPS[menu[1:]] if menu.startswith('+') else MENUS[menu])
            items = tuple(dict.fromkeys(items))
            ceiling = anchor[2]
            if right < 218 or 23*len(items) > ceiling-28:
                ceiling = height-59
            rows = max(1, int((ceiling-28)//23))
            size = min(218, width / ((len(items)+rows-1)//rows))
            available = right if ceiling > height-59 else width
            left = max(0, min(anchor[1], available-size*((len(items)+rows-1)//rows)))
            for i, item in enumerate(items):
                controls.append(('/'+item, left + size*(i//rows), max(27, ceiling-23*(i%rows+1)), size, 23))
    return tuple(controls)


def label(key):
    if key in TOOLS:
        name, shortcut, _ = TOOLS[key]
        return f'{name}  ({shortcut})' if shortcut else name
    return LABELS.get(key, key)


def icon(key):
    if key not in _TEXTURES:
        _TEXTURES[key] = icons.load_gpu_texture(key, size=64, custom_dir=icons.CUSTOM_ICON_DIR)
    return _TEXTURES[key]


def draw():
    ctx = bpy.context
    if not is_sketchup_context(ctx):
        return
    s = ctx.preferences.system.ui_scale
    w, h = ctx.region.width/s, ctx.region.height/s
    st = state(ctx)
    skp = ctx.scene.skp
    shader = gpu.shader.from_builtin('UNIFORM_COLOR')

    def rect(x, y, width, height, fill, border=None):
        _draw_rect_2d(shader, round(x*s), round(y*s), round(width*s), round(height*s), fill, border)

    def text(value, x, y, width, center=False):
        blf.size(0, round(12*s))
        original = value
        while value and blf.dimensions(0, value)[0] > width*s:
            original = original[:-1]
            value = original+'…' if original else ''
        if center:
            x += (width-blf.dimensions(0, value)[0]/s)/2
        blf.position(0, round(x*s), round(y*s), 0)
        blf.color(0, *INK)
        blf.draw(0, value)

    blend = gpu.state.blend_get()
    try:
        gpu.state.blend_set('ALPHA')
        rect(0, h-59, w, 38, BAR)
        rect(0, h-21, w, 21, BAR)
        rect(0, h-22, w, 1, (0.86, 0.865, 0.89, 1.0))
        rect(0, h-59, w, 1, EDGE)
        statusbar.draw(skp, w, rect, text)
        default_tray.draw_tray(ctx, s, round(27*s), round((h-59)*s))
        gpu.state.blend_set('ALPHA')
        tip = None
        for key, x, y, width, height in layout(w, h, st.menu):
            hover = key == st.hover
            active = key.upper() == skp.active_tool or key == st.menu
            if key.startswith('/'):
                rect(x, y, width, height, HOVER if hover else BAR)
                rect(x, y, 1, height, EDGE)
                rect(x+width-1, y, 1, height, EDGE)
                checked = key[1:] in {'hide_rest_of_model', 'hide_similar_components'} and getattr(skp,key[1:])
                text(('✓ ' if checked else '')+label(key[1:]), x+9, y+7, width-14)
                continue
            if active or hover or key == 'exit':
                rect(x, y, width, height, ACTIVE if active else HOVER if hover else BAR,
                     BLUE if active or hover else EDGE)
            if key in TOOLS:
                if any(key == group[0] for group in GROUPS[1:]):
                    rect(x-4, y+3, 1, 28, EDGE)
                gpu.state.blend_set("ALPHA")
                draw_texture_2d(icon(key), (round((x+2)*s), round((y+2)*s)), 30*s, 30*s)
                if hover:
                    tip = (x, label(key)+'  ·  '+TOOLS[key][2])
            else:
                title = '▾' if key.startswith('+') else '»' if key in ('more', 'menus') else label(key)
                text(title, x, y+(height-9)/2, width, True)
                if hover and key == 'exit':
                    tip = (x, 'Native Blender  (Ctrl+Alt+B)  ·  Cancel preview and switch back.')
        if tip and not st.menu:
            blf.size(0, round(12*s))
            size = min(w-4, blf.dimensions(0, tip[1])[0]/s+18)
            left = min(tip[0], w-size-2)
            rect(left, h-86, size, 24, (1, 1, .92, 1), EDGE)
            text(tip[1], left+8, h-79, size-14)
    finally:
        gpu.state.blend_set(blend)
        gpu.state.line_width_set(1)


def run(ctx, key):
    from .command_state import enabled
    if not enabled(ctx,key):
        message = label(key) + ' is unavailable in the current selection or editing context.'
        ctx.window_manager.popup_menu(lambda self, context: self.layout.label(text=message),
                                      title='Command unavailable',icon='INFO')
        return
    if key == 'exit':
        if ctx.scene.skp.active_tool in {'ZOOM', 'PAN', 'ORBIT'}:
            bpy.ops.skp.tool_select()
        _STATES.pop(ctx.window.as_pointer(), None)
        bpy.ops.skp.toggle_sketchup_mode()
    elif key == 'tray':
        default_tray.toggle_tray(ctx)
    elif key == 'monochrome':
        skp = ctx.scene.skp
        skp.style_preset = 'ARCHITECTURAL' if skp.style_preset == 'MONOCHROME' else 'MONOCHROME'
    elif key in {'hide_rest_of_model', 'hide_similar_components'}:
        setattr(ctx.scene.skp, key, not getattr(ctx.scene.skp, key))
    elif key == 'shadows':
        ctx.scene.skp.shadows_enabled = not ctx.scene.skp.shadows_enabled
    elif key == 'help':
        def hints(self, context):
            for group in GROUPS:
                self.layout.label(text='   ·   '.join(map(label, group)))
            self.layout.label(text='Circle (C)   ·   Scroll to Zoom   ·   Ctrl+Alt+B for Native Blender')
        ctx.window_manager.popup_menu(hints, title='BlenderSKP')
    elif '_MT_' in key:
        bpy.ops.wm.call_menu(name=key)
    elif key.isupper():
        bpy.ops.skp.set_standard_view(view=key)
    elif key in TOOLS:
        getattr(bpy.ops.skp, key if key == 'zoom_extents' else 'tool_'+key)('INVOKE_REGION_WIN')
    elif '.' in key:
        namespace, name = key.split('.')
        op = getattr(getattr(bpy.ops, namespace), name)
        if op.poll():
            op('INVOKE_REGION_WIN')
        else:
            message = label(key) + ' is unavailable in the current selection or editing context.'
            ctx.window_manager.popup_menu(
                lambda self, context: self.layout.label(text=message),
                title='Command unavailable', icon='INFO')
    else:
        bpy.ops.skp.viewport_action('INVOKE_REGION_WIN', action='skp.'+key)


def route(ctx, event, tool=None):
    """Consume chrome before any tool sees a click, including during preview."""
    emergency = event.type == 'B' and event.ctrl and event.alt and event.value == 'PRESS'
    if not emergency and event.type not in {'MOUSEMOVE', 'LEFTMOUSE', 'RIGHTMOUSE', 'MIDDLEMOUSE',
                                            'WHEELUPMOUSE', 'WHEELDOWNMOUSE', 'ESC', 'WINDOW_DEACTIVATE'}:
        return
    if not is_sketchup_context(ctx) or not ctx.region or ctx.region.type != 'WINDOW':
        return
    st = state(ctx)
    consumed = {'RUNNING_MODAL'} if tool else {'FINISHED'}
    if event.type == 'WINDOW_DEACTIVATE':
        st.pressed = False
        st.pressed_key = ''
        st.opened_on_press = False
        cursors.update_pointer(ctx, event, in_canvas=False, pan_dragging=False, orbit_dragging=False)
        default_tray.handle_tray(ctx, event, ctx.preferences.system.ui_scale, 0, 0)
        return
    if event.type == 'ESC':
        if st.menu:
            st.menu = ''
            st.pressed = False
            st.pressed_key = ''
            st.opened_on_press = False
            ctx.area.tag_redraw()
            return consumed
        return
    s = ctx.preferences.system.ui_scale
    w, h = ctx.region.width/s, ctx.region.height/s
    x, y = event.mouse_region_x/s, event.mouse_region_y/s
    in_tray = default_tray.tray_contains(ctx, event.mouse_region_x, event.mouse_region_y, s, round(27*s), round((h-59)*s))
    in_canvas = (not st.menu) and (not in_tray) and (27 <= y < h - 59)
    cursors.update_pointer(ctx, event, in_canvas=in_canvas)
    if event.type == 'MOUSEMOVE' and in_canvas and ctx.area:
        ctx.area.tag_redraw()
    key = next((k for k, a, b, dx, dy in reversed(layout(w, h, st.menu))
                if a <= x < a+dx and b <= y < b+dy), '')
    if key != st.hover:
        st.hover = key
        # Authentic desktop/SketchUp menubar: hovering across top menus switches the open menu smoothly
        if event.type == 'MOUSEMOVE' and st.menu in MENUS and key in MENUS and key != st.menu:
            st.menu = key
            st.opened_on_press = False
        ctx.area.tag_redraw()

    def _activate(act_key):
        if act_key in MENUS:
            st.menu = act_key
            ctx.area.tag_redraw()
            return consumed
        st.menu = ''
        if tool:
            if hasattr(tool, 'cancel_preview'):
                tool.cancel_preview(ctx)
            if hasattr(tool, '_finish'):
                tool._finish(ctx)
            else:
                tool.cancel(ctx)
            bpy.ops.skp.tool_select()
        try:
            run(ctx, act_key)
        except RuntimeError as exc:
            message = str(exc)
            ctx.window_manager.popup_menu(lambda self, context: self.layout.label(text=message),
                                          title=label(act_key), icon='ERROR')
        return {'FINISHED'}

    if emergency:
        return _activate('exit')

    # Route Default Tray events when no top dropdown menu is open
    if not st.menu and default_tray.handle_tray(ctx, event, s, round(27*s), round((h-59)*s)):
        if event.type == 'LEFTMOUSE' and event.value == 'PRESS':
            st.pressed = True
        elif event.type == 'LEFTMOUSE' and event.value == 'RELEASE':
            st.pressed = False
            if tool and hasattr(tool, 'erasing'):
                tool.erasing = False
        return consumed

    # Handle LEFTMOUSE RELEASE for chrome buttons and menu items (prevents ghost clicks on popovers!)
    if event.type == 'LEFTMOUSE' and event.value == 'RELEASE' and (st.pressed or st.pressed_key):
        pressed_key = st.pressed_key
        opened_on_press = st.opened_on_press
        st.pressed = False
        st.pressed_key = ''
        st.opened_on_press = False
        if tool and hasattr(tool, 'erasing'):
            tool.erasing = False
        # Opening click on a top-menu header keeps the menu open on release unless user dragged onto a /item
        if opened_on_press and key and not key.startswith('/'):
            ctx.area.tag_redraw()
            return consumed
        # Press-drag-release onto a dropdown item, or normal press+release on same control
        if key and (key == pressed_key or (opened_on_press and key.startswith('/'))):
            clean = key.removeprefix('/')
            if clean:
                return _activate(clean)
        ctx.area.tag_redraw()
        return consumed

    # Pass canvas events through to 3D viewport when no dropdown menu is open
    if not st.menu and 27 <= y < h-59:
        return

    # Consume non-PRESS mouse events (MOUSEMOVE, DOUBLE_CLICK, CLICK, CLICK_DRAG, RMB) over chrome/menus
    # so DOUBLE_CLICK never double-toggles menus and clicks never leak through to the 3D canvas!
    if event.type != 'LEFTMOUSE' or event.value != 'PRESS':
        if tool and hasattr(tool, 'erasing') and event.value == 'RELEASE':
            tool.erasing = False
        return consumed

    # LEFTMOUSE PRESS on toolbar, menubar, or open menu
    st.pressed = True
    st.opened_on_press = False
    ctx.area.tag_redraw()
    if key in MENUS or key.startswith('+') or key in {'more', 'menus'}:
        if st.menu == key:
            st.menu = ''
            st.pressed_key = ''
        else:
            st.menu = key
            st.pressed_key = key
            st.opened_on_press = True
        return consumed
    if not key:
        st.menu = ''
        st.pressed_key = ''
        return consumed
    st.pressed_key = key
    return consumed


class SKP_OT_chrome(bpy.types.Operator):
    bl_idname = 'skp.chrome'
    bl_label = 'BlenderSKP'
    bl_options = {'INTERNAL'}

    @classmethod
    def poll(cls, context):
        return (context.area and context.area.type == 'VIEW_3D' and context.region
                and context.region.type == 'WINDOW' and is_sketchup_context(context))

    def invoke(self, context, event):
        return route(context, event) or {'PASS_THROUGH'}


def draw_topbar_mode_switcher(self, context):
    if context.region.alignment == 'RIGHT' and not is_sketchup_context(context):
        self.layout.operator('skp.toggle_sketchup_mode', text='SketchUp Mode',
                             icon_value=icons.get_icon_id('skp_logo'))


@bpy.app.handlers.persistent
def reset_controls(*_):
    _STATES.clear()
    _TEXTURES.clear()


def register():
    global _HANDLE
    bpy.app.handlers.load_pre.append(reset_controls)
    bpy.app.handlers.exit_pre.append(reset_controls)
    bpy.utils.register_class(SKP_OT_chrome)
    bpy.types.TOPBAR_HT_upper_bar.append(draw_topbar_mode_switcher)
    _HANDLE = bpy.types.SpaceView3D.draw_handler_add(draw, (), 'WINDOW', 'POST_PIXEL')


def unregister():
    global _HANDLE
    bpy.types.SpaceView3D.draw_handler_remove(_HANDLE, 'WINDOW')
    _HANDLE = None
    bpy.app.handlers.load_pre.remove(reset_controls)
    bpy.app.handlers.exit_pre.remove(reset_controls)
    reset_controls()
    bpy.types.TOPBAR_HT_upper_bar.remove(draw_topbar_mode_switcher)
    bpy.utils.unregister_class(SKP_OT_chrome)
