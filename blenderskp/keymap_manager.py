"""SketchUp shortcuts scoped to the modeling viewport."""

from __future__ import annotations

import bpy

_ADDED_KEYMAPS: list[tuple[bpy.types.KeyMap, bpy.types.KeyMapItem]] = []

# SketchUp mode bindings
# (idname, key, value, shift, ctrl, alt, properties_dict)
SKETCHUP_VIEW3D_SHORTCUTS = [
    ('skp.paste', 'V', 'PRESS', False, True, False, {}),
    ('skp.copy', 'C', 'PRESS', False, True, False, {}),
    ('skp.cut', 'X', 'PRESS', False, True, False, {}),
    ('skp.search_commands', 'S', 'PRESS', True, False, False, {}),
    # Core Selection & Drawing
    ("skp.exit_edit_context", 'ESC', 'PRESS', False, False, False, {}),
    ("skp.tool_select", 'SPACE', 'PRESS', False, False, False, {}),
    ("skp.tool_line", 'L', 'PRESS', False, False, False, {}),
    ("skp.tool_rectangle", 'R', 'PRESS', False, False, False, {}),
    ("skp.tool_circle", 'C', 'PRESS', False, False, False, {}),
    ("skp.tool_arc", 'A', 'PRESS', False, False, False, {}),
    # Core Modification
    ("skp.tool_pushpull", 'P', 'PRESS', False, False, False, {}),
    ("skp.tool_offset", 'F', 'PRESS', False, False, False, {}),
    ("skp.tool_move", 'M', 'PRESS', False, False, False, {}),
    ("skp.tool_rotate", 'Q', 'PRESS', False, False, False, {}),
    ("skp.tool_scale", 'S', 'PRESS', False, False, False, {}),
    # Utility & Materials
    ("skp.tool_tape", 'T', 'PRESS', False, False, False, {}),
    ("skp.tool_paint", 'B', 'PRESS', False, False, False, {}),
    ("skp.tool_eraser", 'E', 'PRESS', False, False, False, {}),
    # Camera & Navigation (SketchUp exact keys)
    ("skp.tool_orbit", 'O', 'PRESS', False, False, False, {}),
    ("skp.tool_pan", 'H', 'PRESS', False, False, False, {}),
    ("skp.tool_zoom", 'Z', 'PRESS', False, False, False, {}),
    ("skp.zoom_extents", 'Z', 'PRESS', True, False, False, {}),
    ("skp.zoom_extents", 'E', 'PRESS', True, True, False, {}),
    ("skp.zoom_window", 'W', 'PRESS', True, True, False, {}),
    ("skp.select_all", 'A', 'PRESS', False, True, False, {}),
    ("skp.select_none", 'T', 'PRESS', False, True, False, {}),
    ("skp.select_inverse", 'I', 'PRESS', True, True, False, {}),
    ("skp.redo", 'Y', 'PRESS', False, True, False, {}),
    ("skp.undo", 'BACK_SPACE', 'PRESS', False, False, True, {}),
    # Groups / Components / Display
    ("skp.make_component", 'G', 'PRESS', False, False, False, {}),
    ("skp.make_group", 'G', 'PRESS', False, True, False, {}),
    ("skp.back_edges", 'K', 'PRESS', False, False, False, {}),
    ("skp.delete_selected", 'DEL', 'PRESS', False, False, False, {}),
    ("skp.delete_selected", 'BACK_SPACE', 'PRESS', False, False, False, {}),
]


_TARGETS = {(key, shift, ctrl, alt): op
            for op, key, _, shift, ctrl, alt, _ in SKETCHUP_VIEW3D_SHORTCUTS}


def effective_shortcuts(overrides: dict | None = None):
    """Return SKETCHUP_VIEW3D_SHORTCUTS with local BlenderSKP overrides applied."""
    if overrides is None:
        try:
            from . import preferences_store
            overrides = preferences_store.load().get("shortcuts", {})
        except Exception:
            overrides = {}
    entries = []
    seen_overridden = set()
    for op, key, value, shift, ctrl, alt, props in SKETCHUP_VIEW3D_SHORTCUTS:
        ov = overrides.get(op) if overrides else None
        if ov and ov.get("key"):
            if op in seen_overridden:
                continue
            seen_overridden.add(op)
            entries.append((
                op,
                ov["key"].upper(),
                value,
                bool(ov.get("shift", False)),
                bool(ov.get("ctrl", False)),
                bool(ov.get("alt", False)),
                props,
            ))
        else:
            entries.append((op, key, value, shift, ctrl, alt, props))
    return entries


def shortcut_label(op_id: str, overrides: dict | None = None) -> str:
    """Format the active BlenderSKP shortcut for op_id."""
    for op, key, _, shift, ctrl, alt, _ in effective_shortcuts(overrides):
        if op == op_id:
            parts = []
            if ctrl:
                parts.append("Ctrl")
            if shift:
                parts.append("Shift")
            if alt:
                parts.append("Alt")
            parts.append(key.title() if len(key) > 1 else key)
            return "+".join(parts)
    return ""


def rebuild_targets(overrides: dict | None = None):
    """Rebuild modal shortcut targets without touching active Blender keymaps."""
    global _TARGETS
    entries = effective_shortcuts(overrides)
    _TARGETS = {(key, shift, ctrl, alt): op for op, key, _, shift, ctrl, alt, _ in entries}


def refresh_shortcuts(overrides: dict | None = None):
    """Rebuild modal shortcut targets and reinstall active SketchUp keymaps if enabled."""
    rebuild_targets(overrides)
    wm = getattr(bpy.context, "window_manager", None)
    if wm and hasattr(wm, "skp") and wm.skp.sketchup_mode:
        install_sketchup_keymaps(overrides=overrides)


def viewport_modal(modal):
    """Route UI events before handling geometry or measurements in any CAD tool."""
    def dispatch(self, context, event):
        from .ui.toolbar import route
        return route(context, event, self) or modal(self, context, event)
    return dispatch


def modal_shortcut(event, current):
    """Resolve switches after the tool has processed measurements and Esc."""
    if event.value != 'PRESS' or event.oskey:
        return None
    if event.ctrl and event.type == 'Z' and not event.alt:
        return 'undo'
    target = _TARGETS.get((event.type, event.shift, event.ctrl, event.alt))
    if target not in {current, 'skp.exit_edit_context'}:
        return target
    return None


def finish_shortcut(tool, context, target):
    tool._finish(context)
    if not target.startswith('skp.tool_'):
        bpy.ops.skp.tool_select()
    return {'FINISHED', 'PASS_THROUGH'}


def install_sketchup_keymaps(overrides: dict | None = None):
    """Register SketchUp shortcuts into the active addon keyconfig."""
    remove_sketchup_keymaps()
    wm = bpy.context.window_manager
    if not wm or not wm.keyconfigs.addon:
        return

    kc = wm.keyconfigs.addon
    entries = effective_shortcuts(overrides)
    # Object Mode and Mesh get events before the generic 3D View keymap.
    # Register once per mode so a cancelled operation cannot run twice.
    mode_maps = []
    for name in ('Object Mode', 'Mesh'):
        km = kc.keymaps.new(name=name, space_type='EMPTY')
        mode_maps.append(km)
        for key, mod_any in [('LEFTMOUSE', True), ('ESC', False)]:
            item = km.keymap_items.new('skp.navigation_drag', key, 'PRESS', any=mod_any, head=True)
            _ADDED_KEYMAPS.append((km, item))
        for operator, key, value, shift, ctrl, alt, props in entries:
            if operator in _ACTIONS:
                props = {'action': operator}
                operator = 'skp.viewport_action'
            item = km.keymap_items.new(operator, key, value, shift=shift, ctrl=ctrl,
                                       alt=alt, head=True)
            for prop, setting in props.items():
                setattr(item.properties, prop, setting)
            _ADDED_KEYMAPS.append((km, item))

    # Cover navigation and the exit button even in other native editing modes.
    v3d_km = kc.keymaps.new(name='3D View', space_type='VIEW_3D')
    # Selection and its context menu share the mode lifetime. Install before
    # chrome so head=True still gives the overlay priority over model clicks.
    for operator, key, any_mod in (
        ('skp.select_click', 'LEFTMOUSE', True),
        ('skp.context_menu', 'RIGHTMOUSE', False),
    ):
        item = v3d_km.keymap_items.new(operator, key, 'PRESS', any=any_mod, head=True)
        _ADDED_KEYMAPS.append((v3d_km, item))
    # Transparent SketchUp MMB Orbit/Pan/2x-Center & Scroll Zoom to cursor (below skp.chrome!)
    mmb_item = v3d_km.keymap_items.new('skp.mmb_navigate', 'MIDDLEMOUSE', 'PRESS', any=True, head=True)
    _ADDED_KEYMAPS.append((v3d_km, mmb_item))
    for wkey, wdir in (('WHEELUPMOUSE', 1), ('WHEELDOWNMOUSE', -1)):
        wi = v3d_km.keymap_items.new('skp.scroll_zoom', wkey, 'PRESS', head=True)
        if hasattr(wi.properties, 'direction'):
            wi.properties.direction = wdir
        _ADDED_KEYMAPS.append((v3d_km, wi))
    mode_maps.append(v3d_km)
    for km in mode_maps:
        for key in ('LEFTMOUSE', 'RIGHTMOUSE', 'MIDDLEMOUSE', 'MOUSEMOVE',
                    'WHEELUPMOUSE', 'WHEELDOWNMOUSE', 'ESC', 'WINDOW_DEACTIVATE'):
            item = km.keymap_items.new('skp.chrome', key, 'ANY', any=True, head=True)
            _ADDED_KEYMAPS.append((km, item))
        item = km.keymap_items.new('skp.chrome', 'B', 'PRESS', ctrl=True, alt=True, head=True)
        _ADDED_KEYMAPS.append((km, item))


# These actions also serve buttons outside the viewport and have no tool poll.
_SELECTION = {'skp.select_all': 'SELECT', 'skp.select_none': 'DESELECT',
              'skp.select_inverse': 'INVERT'}
_ACTIONS = {'skp.make_group', 'skp.make_component', 'skp.back_edges', 'skp.delete_selected',
            'skp.redo', 'skp.undo', 'skp.zoom_window', 'skp.paste', *_SELECTION}


class SKP_OT_viewport_action(bpy.types.Operator):
    bl_idname = 'skp.viewport_action'
    bl_label = 'SketchUp viewport action'
    bl_options = {'INTERNAL'}

    action: bpy.props.StringProperty()

    @classmethod
    def poll(cls, context):
        from .mode_manager import is_sketchup_context
        return bool(context.area and context.area.type == 'VIEW_3D'
                    and context.region and context.region.type == 'WINDOW'
                    and is_sketchup_context(context))

    def invoke(self, context, event):
        if self.action not in _ACTIONS:
            return {'CANCELLED'}
        if self.action == 'skp.paste':
            from .ui.toolbar import run
            run(context, self.action)
            return {'FINISHED'}
        if self.action == 'skp.back_edges':
            skp = context.scene.skp
            skp.show_back_edges = not skp.show_back_edges
            for window in context.window_manager.windows:
                for area in window.screen.areas:
                    if area.type == 'VIEW_3D':
                        area.tag_redraw()
            return {'FINISHED'}
        if self.action in _SELECTION:
            if context.mode == 'EDIT_MESH':
                return bpy.ops.mesh.select_all(action=_SELECTION[self.action])
            from .tools.tool_select import set_all_loose_subselection
            set_all_loose_subselection(context, _SELECTION[self.action])
            for window in context.window_manager.windows:
                for area in window.screen.areas:
                    if area.type == 'VIEW_3D':
                        area.tag_redraw()
            return {'FINISHED'}
        if self.action in {'skp.redo', 'skp.undo'}:
            op = bpy.ops.ed.redo if self.action == 'skp.redo' else bpy.ops.ed.undo
            return op() if op.poll() else {'CANCELLED'}
        if self.action == 'skp.zoom_window':
            bpy.ops.view3d.zoom_border('INVOKE_REGION_WIN')
            return {'FINISHED'}
        operator = getattr(bpy.ops.skp, self.action.split('.')[1])
        result = operator('INVOKE_REGION_WIN', True)
        return {'CANCELLED'} if 'CANCELLED' in result else {'FINISHED'}


def remove_sketchup_keymaps():
    """Remove all SketchUp keymap entries, restoring 100% native Blender hotkeys."""
    for km, kmi in _ADDED_KEYMAPS:
        try:
            km.keymap_items.remove(kmi)
        except Exception:
            pass
    _ADDED_KEYMAPS.clear()


def register():
    bpy.utils.register_class(SKP_OT_viewport_action)


def unregister():
    remove_sketchup_keymaps()
    bpy.utils.unregister_class(SKP_OT_viewport_action)
