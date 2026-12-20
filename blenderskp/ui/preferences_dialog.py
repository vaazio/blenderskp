"""Isolated BlenderSKP Preferences dialog (Accessibility, Shortcuts, Workspace)."""

from __future__ import annotations

import copy

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatVectorProperty, StringProperty

from .. import keymap_manager, preferences_store

_DRAFT: dict | None = None
_ACTIVE_OP: "SKP_OT_preferences | None" = None
_SYNCING = False


def _shortcut_command_items(_self, _context):
    items = []
    seen = set()
    for op, *_ in keymap_manager.SKETCHUP_VIEW3D_SHORTCUTS:
        if op in seen:
            continue
        seen.add(op)
        label = op.removeprefix("skp.").replace("tool_", "").replace("_", " ").title()
        items.append((op, f"{label} ({op})", op))
    return items


def _shortcut_key_items(_self, _context):
    keys = [
        ("SPACE", "Space", "Spacebar"),
        ("ESC", "Esc", "Escape"),
        ("RET", "Enter", "Return / Enter"),
        ("DEL", "Delete", "Delete"),
        ("BACK_SPACE", "Backspace", "Backspace"),
        ("TAB", "Tab", "Tab"),
    ]
    for ch in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
        keys.append((ch, ch, f"Key {ch}"))
    for d in "0123456789":
        keys.append((d, d, f"Digit {d}"))
    return keys


def _sync_shortcut_fields(op: "SKP_OT_preferences"):
    global _SYNCING
    if _DRAFT is None:
        return
    _SYNCING = True
    try:
        cmd = op.shortcut_command
        ov = _DRAFT["shortcuts"].get(cmd)
        if ov:
            op.shortcut_key = ov["key"]
            op.shortcut_shift = bool(ov.get("shift", False))
            op.shortcut_ctrl = bool(ov.get("ctrl", False))
            op.shortcut_alt = bool(ov.get("alt", False))
        else:
            for entry_op, key, _, shift, ctrl, alt, _ in keymap_manager.SKETCHUP_VIEW3D_SHORTCUTS:
                if entry_op == cmd:
                    op.shortcut_key = key
                    op.shortcut_shift = shift
                    op.shortcut_ctrl = ctrl
                    op.shortcut_alt = alt
                    break
    finally:
        _SYNCING = False


def _on_shortcut_command_changed(self, _context):
    _sync_shortcut_fields(self)


def _on_shortcut_binding_changed(self, _context):
    if _SYNCING or _DRAFT is None:
        return
    _DRAFT["shortcuts"][self.shortcut_command] = {
        "key": self.shortcut_key,
        "shift": bool(self.shortcut_shift),
        "ctrl": bool(self.shortcut_ctrl),
        "alt": bool(self.shortcut_alt),
    }


def _sync_all_fields(op: "SKP_OT_preferences"):
    global _SYNCING
    if _DRAFT is None:
        return
    _SYNCING = True
    try:
        acc = _DRAFT["accessibility"]
        op.show_axes = bool(acc["show_axes"])
        op.show_inferences = bool(acc["show_inferences"])
        op.axis_x_color = tuple(acc["axis_x_color"])
        op.axis_y_color = tuple(acc["axis_y_color"])
        op.axis_z_color = tuple(acc["axis_z_color"])
        op.inference_color = tuple(acc["inference_color"])
        op.large_tool_buttons = bool(_DRAFT["workspace"]["large_tool_buttons"])
    finally:
        _SYNCING = False
    _sync_shortcut_fields(op)


class SKP_OT_prefs_reset_section(bpy.types.Operator):
    bl_idname = "skp.prefs_reset_section"
    bl_label = "Restore Defaults"
    bl_options = {"INTERNAL"}

    section: StringProperty(default="all")

    def execute(self, _context):
        global _DRAFT
        if _DRAFT is None:
            return {"CANCELLED"}
        _DRAFT = preferences_store.reset_section(_DRAFT, self.section)
        if _ACTIVE_OP is not None:
            _sync_all_fields(_ACTIVE_OP)
        return {"FINISHED"}


class SKP_OT_prefs_reset_selected_shortcut(bpy.types.Operator):
    bl_idname = "skp.prefs_reset_selected_shortcut"
    bl_label = "Reset Selected"
    bl_options = {"INTERNAL"}

    def execute(self, _context):
        if _DRAFT is None or _ACTIVE_OP is None:
            return {"CANCELLED"}
        _DRAFT["shortcuts"].pop(_ACTIVE_OP.shortcut_command, None)
        _sync_shortcut_fields(_ACTIVE_OP)
        return {"FINISHED"}


class SKP_OT_preferences(bpy.types.Operator):
    """BlenderSKP Local Preferences (isolated from native Blender preferences)."""

    bl_idname = "skp.preferences"
    bl_label = "BlenderSKP Preferences"
    bl_options = {"INTERNAL"}

    page: EnumProperty(
        name="Page",
        items=[
            ("ACCESSIBILITY", "Accessibility", "Axis and inference display & colors"),
            ("SHORTCUTS", "Shortcuts", "Local BlenderSKP viewport shortcuts"),
            ("WORKSPACE", "Workspace", "Toolbar and workspace defaults"),
        ],
        default="ACCESSIBILITY",
    )

    # Accessibility
    show_axes: BoolProperty(name="Show Model Axes", default=True)
    show_inferences: BoolProperty(name="Show Inference HUD", default=True)
    axis_x_color: FloatVectorProperty(name="Red Axis", subtype="COLOR", size=3, min=0.0, max=1.0, default=(0.88, 0.14, 0.14))
    axis_y_color: FloatVectorProperty(name="Green Axis", subtype="COLOR", size=3, min=0.0, max=1.0, default=(0.18, 0.72, 0.22))
    axis_z_color: FloatVectorProperty(name="Blue Axis", subtype="COLOR", size=3, min=0.0, max=1.0, default=(0.16, 0.42, 0.90))
    inference_color: FloatVectorProperty(name="Inference Color", subtype="COLOR", size=3, min=0.0, max=1.0, default=(0.00, 0.55, 0.85))

    # Shortcuts
    shortcut_command: EnumProperty(
        name="Command",
        items=_shortcut_command_items,
        update=_on_shortcut_command_changed,
    )
    shortcut_key: EnumProperty(
        name="Key",
        items=_shortcut_key_items,
        update=_on_shortcut_binding_changed,
    )
    shortcut_shift: BoolProperty(name="Shift", default=False, update=_on_shortcut_binding_changed)
    shortcut_ctrl: BoolProperty(name="Ctrl", default=False, update=_on_shortcut_binding_changed)
    shortcut_alt: BoolProperty(name="Alt", default=False, update=_on_shortcut_binding_changed)

    # Workspace
    large_tool_buttons: BoolProperty(name="Use large tool buttons", default=False)

    def invoke(self, context, _event):
        global _DRAFT, _ACTIVE_OP
        _DRAFT = copy.deepcopy(preferences_store.load())
        _ACTIVE_OP = self
        _sync_all_fields(self)
        return context.window_manager.invoke_props_dialog(self, width=520)

    def _collect_draft(self) -> dict:
        shortcuts = copy.deepcopy(_DRAFT["shortcuts"]) if _DRAFT else {}
        return {
            "version": 1,
            "accessibility": {
                "show_axes": bool(self.show_axes),
                "show_inferences": bool(self.show_inferences),
                "axis_x_color": [float(c) for c in self.axis_x_color],
                "axis_y_color": [float(c) for c in self.axis_y_color],
                "axis_z_color": [float(c) for c in self.axis_z_color],
                "inference_color": [float(c) for c in self.inference_color],
            },
            "workspace": {
                "large_tool_buttons": bool(self.large_tool_buttons),
            },
            "shortcuts": shortcuts,
        }

    def draw(self, _context):
        layout = self.layout
        row = layout.row()
        row.prop(self, "page", expand=True)
        layout.separator()

        if self.page == "ACCESSIBILITY":
            col = layout.column(align=True)
            col.prop(self, "show_axes")
            col.prop(self, "show_inferences")
            layout.separator()
            grid = layout.grid_flow(columns=2, even_columns=True, align=True)
            grid.prop(self, "axis_x_color")
            grid.prop(self, "axis_y_color")
            grid.prop(self, "axis_z_color")
            grid.prop(self, "inference_color")
            layout.separator()
            op = layout.operator("skp.prefs_reset_section", text="Reset Accessibility")
            op.section = "accessibility"
            box = layout.box()
            box.label(text="Not implemented yet: Color-blind / High-contrast UI theme presets", icon="INFO")
            box.label(text="Reason: BlenderSKP currently uses the fixed Modus Light palette.")

        elif self.page == "SHORTCUTS":
            layout.prop(self, "shortcut_command")
            row = layout.row(align=True)
            row.prop(self, "shortcut_key")
            row.prop(self, "shortcut_ctrl", toggle=True)
            row.prop(self, "shortcut_shift", toggle=True)
            row.prop(self, "shortcut_alt", toggle=True)
            draft_shortcuts = _DRAFT["shortcuts"] if _DRAFT else {}
            active_lbl = keymap_manager.shortcut_label(self.shortcut_command, draft_shortcuts)
            layout.label(text=f"Active local shortcut: {active_lbl or 'Unassigned'} (scoped to SketchUp Mode)")
            row = layout.row(align=True)
            row.operator("skp.prefs_reset_selected_shortcut", text="Reset Selected")
            op = row.operator("skp.prefs_reset_section", text="Reset All")
            op.section = "shortcuts"
            box = layout.box()
            box.label(text="Not implemented yet: Import / Export .dat shortcut files", icon="INFO")
            box.label(text="Reason: Shortcuts are stored locally in BlenderSKP preferences.json.")

        else:
            layout.prop(self, "large_tool_buttons")
            op = layout.operator("skp.prefs_reset_section", text="Reset to Default")
            op.section = "workspace"
            box = layout.box()
            box.label(text="Not implemented yet: Floating toolbars & multi-monitor tray docking", icon="INFO")
            box.label(text="Reason: Top bar and right Default Tray positions are fixed in this release.")

    def execute(self, context):
        global _DRAFT, _ACTIVE_OP
        data = self._collect_draft()
        preferences_store.save(data)
        preferences_store.apply_to_context(context, data)
        _DRAFT = None
        _ACTIVE_OP = None
        return {"FINISHED"}

    def cancel(self, _context):
        global _DRAFT, _ACTIVE_OP
        _DRAFT = None
        _ACTIVE_OP = None


CLASSES = (
    SKP_OT_prefs_reset_section,
    SKP_OT_prefs_reset_selected_shortcut,
    SKP_OT_preferences,
)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)


def unregister():
    global _DRAFT, _ACTIVE_OP
    _DRAFT = None
    _ACTIVE_OP = None
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
