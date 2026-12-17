"""SketchUp Mode <-> Native Blender Mode manager, lossless restore & multi-window isolation."""

from __future__ import annotations

import shutil
from pathlib import Path

import bpy
from bpy.types import Operator

from . import keymap_manager, theme_manager

SKETCHUP_WORKSPACE_NAME = "SketchUp"
_MSGBUS_OWNER = object()
# Window pointers only live until load_pre. Never store a Screen or Area across
# fullscreen transitions, since Blender swaps their contents and frees the copy.
_origins = {}
_fullscreen = set()


def clear_window_state():
    _origins.clear()
    _fullscreen.clear()
    if bpy.app.timers.is_registered(_maximize_views):
        bpy.app.timers.unregister(_maximize_views)


def _toggle_fullscreen(window):
    views = [a for a in window.screen.areas if a.type == 'VIEW_3D']
    if not views:
        return False
    area = max(views, key=lambda a: a.width * a.height)
    try:
        with bpy.context.temp_override(window=window, area=area):
            op = bpy.ops.screen.screen_full_area
            return op.poll() and 'FINISHED' in op(use_hide_panels=True)
    except RuntimeError:
        # A busy editor can refuse maximization. Region hiding still works.
        return False


def _maximize_views():
    wm = bpy.context.window_manager
    if not wm or not hasattr(wm, "skp") or not wm.skp.sketchup_mode:
        return
    for win in wm.windows:
        if is_sketchup_workspace(win.workspace) and not win.screen.show_fullscreen:
            if _toggle_fullscreen(win):
                _fullscreen.add(win.as_pointer())


def _leave_fullscreen(win):
    ptr = win.as_pointer()
    if ptr in _fullscreen:
        _fullscreen.discard(ptr)
        if is_sketchup_workspace(win.workspace) and win.screen.show_fullscreen:
            _toggle_fullscreen(win)


def is_sketchup_workspace(workspace) -> bool:
    return bool(workspace and workspace.name.startswith(SKETCHUP_WORKSPACE_NAME))


def is_sketchup_context(context: bpy.types.Context) -> bool:
    """Return True only when SketchUp Mode is active for this specific window/workspace.

    Supports multi-window setups (e.g., Window 1 on 'SketchUp' workspace and
    Window 2 on 'Layout'/'Shading') without leaking SketchUp hotkeys, toolbar,
    axes, VCB, or mode button state into native Blender windows.
    """
    if not context:
        return False
    wm = context.window_manager
    if not wm or not hasattr(wm, "skp") or not wm.skp.sketchup_mode:
        return False

    if context.window and context.window.workspace:
        return is_sketchup_workspace(context.window.workspace) or (
            bpy.app.background and not any(is_sketchup_workspace(ws) for ws in bpy.data.workspaces)
        )
    return False


def _tag_all_redraws(wm: bpy.types.WindowManager):
    if not wm:
        return
    for w in wm.windows:
        if w.screen:
            for area in w.screen.areas:
                area.tag_redraw()


def _other_sketchup_windows(wm: bpy.types.WindowManager, exclude_window=None) -> list:
    if not wm:
        return []
    return [
        w for w in wm.windows
        if w != exclude_window and is_sketchup_workspace(w.workspace)
    ]


def _resolve_origin_workspace(wm: bpy.types.WindowManager, preferred_name: str = ""):
    """Return the user's previous native workspace, falling back to Layout or any non-SketchUp workspace."""
    candidates = [
        preferred_name,
        getattr(wm.skp, "previous_workspace_name", "") if wm and hasattr(wm, "skp") else "",
        "Layout",
    ]
    for name in candidates:
        if not name:
            continue
        ws = bpy.data.workspaces.get(name)
        if ws is not None and not is_sketchup_workspace(ws):
            return ws
    return next(
        (ws for ws in bpy.data.workspaces if not is_sketchup_workspace(ws)),
        None,
    )


def _configure_view3d_regions(context, screens_override=None):
    """Keep only the window region, including when native fullscreen is unavailable."""
    for screen in theme_manager._target_screens(context, screens_override):
        for area in screen.areas:
            if area.type != 'VIEW_3D':
                continue
            v3d = area.spaces.active
            v3d.show_region_toolbar = False
            v3d.show_region_tool_header = False
            v3d.show_region_ui = False
            v3d.show_region_header = False
            v3d.show_gizmo = False
            v3d.overlay.show_extras = False
            v3d.overlay.show_text = False
            v3d.overlay.show_stats = False
            area.tag_redraw()


def activate_sketchup_mode(context: bpy.types.Context, screens_override=None):
    """Snapshot viewport state and style only the dedicated modeling screens."""
    wm = context.window_manager
    if not wm or not hasattr(wm, "skp"):
        return

    # Capture fresh snapshots when transitioning OFF -> ON,
    # when already ON (e.g. second window entering SketchUp), append new screens only.
    if not wm.skp.sketchup_mode:
        wm.skp.viewport_snapshot_json = theme_manager.snapshot_viewports(context, screens_override)
    else:
        wm.skp.viewport_snapshot_json = theme_manager.snapshot_viewports(
            context,
            screens_override,
            existing_json=wm.skp.viewport_snapshot_json,
        )

    wm.skp.sketchup_mode = True
    theme_manager.apply_viewport_style(context, screens_override)
    theme_manager.apply_shadows_settings(context, screens_override)
    if not keymap_manager._ADDED_KEYMAPS:
        keymap_manager.install_sketchup_keymaps()
    _configure_view3d_regions(context, screens_override)
    if not bpy.app.background and not bpy.app.timers.is_registered(_maximize_views):
        bpy.app.timers.register(_maximize_views, first_interval=0.08)
    _tag_all_redraws(wm)


def deactivate_sketchup_mode(context: bpy.types.Context):
    """Restore fullscreen, viewport state and shortcuts on the last exit."""
    wm = context.window_manager
    if not wm or not hasattr(wm, "skp"):
        return

    wm.skp.sketchup_mode = False
    keymap_manager.remove_sketchup_keymaps()
    from .materials import set_monochrome_mode
    set_monochrome_mode(False)

    from .tools.edit_context import release_window
    for win in wm.windows:
        release_window(win)
        _leave_fullscreen(win)

    # Restore exact per-viewport shading/overlay/region state & scene light_direction
    if wm.skp.viewport_snapshot_json:
        if theme_manager.restore_viewports_from_snapshot(context, wm.skp.viewport_snapshot_json):
            wm.skp.viewport_snapshot_json = ""

    _tag_all_redraws(wm)


def _schedule_post_switch_activate(window_ptr: int, target_ws_name: str):
    """Wait for Blender's asynchronous workspace switch to settle, then apply SketchUp styling."""
    if bpy.app.background:
        return
    state = {"attempts": 0}

    def _tick():
        state["attempts"] += 1
        wm = bpy.context.window_manager
        if not wm or not hasattr(wm, "skp"):
            return None
        win = next((w for w in wm.windows if w.as_pointer() == window_ptr), None)
        if win is None:
            return None
        if not win.workspace or win.workspace.name != target_ws_name:
            if state["attempts"] < 25:
                return 0.05
            return None
        # Changing an inactive area can leave area.type and spaces.active
        # inconsistent. Convert only the new workspace after its screen is live.
        areas = win.screen.areas
        if areas and not any(a.type == 'VIEW_3D' for a in areas):
            area = max(areas, key=lambda a: a.width * a.height)
            with bpy.context.temp_override(window=win, area=area):
                area.type = 'VIEW_3D'
            return 0.05
        with bpy.context.temp_override(window=win, screen=win.screen):
            activate_sketchup_mode(bpy.context, screens_override=[win.screen])
        return None

    bpy.app.timers.register(_tick, first_interval=0.05)


def _on_workspace_changed():
    """MessageBus callback: auto-toggle SketchUp Mode respecting multi-window layouts."""
    context = bpy.context
    if not context or not context.window or not context.window_manager:
        return
    wm = context.window_manager
    if not hasattr(wm, "skp") or not wm.skp.auto_switch_workspace:
        return

    for win in wm.windows:
        if win.workspace and not is_sketchup_workspace(win.workspace):
            _origins[win.as_pointer()] = win.workspace.name

    # Apply only to SketchUp screens. The original snapshot survives later entries.
    skp_windows = [w for w in wm.windows if is_sketchup_workspace(w.workspace)
                   and any(a.type == 'VIEW_3D' for a in w.screen.areas)]
    if skp_windows:
        activate_sketchup_mode(context, screens_override=[w.screen for w in skp_windows])
    elif wm.skp.sketchup_mode:
        deactivate_sketchup_mode(context)


def subscribe_workspace_changes():
    bpy.msgbus.clear_by_owner(_MSGBUS_OWNER)
    for win in getattr(bpy.context.window_manager, "windows", ()):
        if win.workspace and not is_sketchup_workspace(win.workspace):
            _origins[win.as_pointer()] = win.workspace.name
    bpy.msgbus.subscribe_rna(
        key=(bpy.types.Window, "workspace"),
        owner=_MSGBUS_OWNER,
        args=(),
        notify=_on_workspace_changed,
    )


def _ensure_sketchup_workspace(context: bpy.types.Context) -> bpy.types.WorkSpace | None:
    """Create a dedicated modeling workspace without touching native editors."""
    ws = next((w for w in bpy.data.workspaces if is_sketchup_workspace(w)), None)
    if ws is not None:
        return ws
    if not context.window or bpy.app.background:
        return None
    prev_names = set(bpy.data.workspaces.keys())
    try:
        bpy.ops.workspace.duplicate()
        new_names = set(bpy.data.workspaces.keys()) - prev_names
        if new_names:
            ws = bpy.data.workspaces[next(iter(new_names))]
            ws.name = SKETCHUP_WORKSPACE_NAME
            return ws
    except RuntimeError:
        return None
    return None


# ---------------------------------------------------------------------------
# Operators
# ---------------------------------------------------------------------------

class SKP_OT_toggle_mode(Operator):
    """Switch this window between SketchUp Mode and its origin Native Blender workspace"""

    bl_idname = "skp.toggle_sketchup_mode"
    bl_label = "Toggle SketchUp / Blender Mode"
    bl_options = {'INTERNAL'}

    def execute(self, context):
        if is_sketchup_context(context):
            return bpy.ops.skp.switch_to_blender_workspace()
        return bpy.ops.skp.setup_sketchup_workspace()


class SKP_OT_switch_to_blender_workspace(Operator):
    """Jump directly to a standard Blender workspace (Layout, Shading, Geometry Nodes, Rendering)"""

    bl_idname = "skp.switch_to_blender_workspace"
    bl_label = "Open Native Blender Workspace"

    workspace_name: bpy.props.StringProperty(default="")

    def execute(self, context):
        wm = context.window_manager
        win = context.window
        ptr = win.as_pointer()
        target = _resolve_origin_workspace(wm, self.workspace_name or _origins.get(ptr, "Layout"))
        from .tools.edit_context import release_window
        release_window(win)
        _leave_fullscreen(win)
        if target is not None and win is not None:
            win.workspace = target
        # Protect multi-window setups: only deactivate globally if no other SketchUp window remains
        if not _other_sketchup_windows(wm, exclude_window=win):
            deactivate_sketchup_mode(context)
        else:
            _tag_all_redraws(wm)
        return {'FINISHED'}


class SKP_OT_setup_sketchup_workspace(Operator):
    """Create or activate a clean 'SketchUp' workspace alongside your Blender workspaces"""

    bl_idname = "skp.setup_sketchup_workspace"
    bl_label = "Setup SketchUp Workspace"

    def execute(self, context):
        wm = context.window_manager
        win = context.window
        if win and win.workspace and not is_sketchup_workspace(win.workspace):
            wm.skp.previous_workspace_name = win.workspace.name
            _origins[win.as_pointer()] = win.workspace.name

        skp_ws = _ensure_sketchup_workspace(context)
        if skp_ws is None or win is None:
            if bpy.app.background:
                activate_sketchup_mode(context)
                return {'FINISHED'}
            self.report({'WARNING'}, "Não foi possível criar a área de trabalho SketchUp")
            return {'CANCELLED'}
        if win.workspace != skp_ws:
            win.workspace = skp_ws
            if bpy.app.background:
                activate_sketchup_mode(context, screens_override=list(skp_ws.screens))
            else:
                _schedule_post_switch_activate(win.as_pointer(), skp_ws.name)
        else:
            activate_sketchup_mode(context, screens_override=[win.screen])
        return {'FINISHED'}


class SKP_OT_install_app_template(Operator):
    """Install the BlenderSKP Application Template so File > New > BlenderSKP opens directly in SketchUp Mode"""

    bl_idname = "skp.install_app_template"
    bl_label = "Install SketchUp Startup Template"

    def execute(self, context):
        scripts_dir = Path(bpy.utils.user_resource('SCRIPTS'))
        dest = scripts_dir / "startup" / "bl_app_templates_user" / "BlenderSKP"
        package = Path(__file__).resolve().parent
        src = package / "app_template"
        if not src.is_dir():
            src = package.parent / "app_template"
        files = ("__init__.py", "startup.blend")
        if not all((src / name).is_file() for name in files):
            self.report({'WARNING'}, f"Template source not found at {src}")
            return {'CANCELLED'}
        dest.mkdir(parents=True, exist_ok=True)
        for fname in files:
            shutil.copy2(src / fname, dest / fname)
        self.report({'INFO'}, f"Installed Application Template to {dest}. Use File > New > BlenderSKP.")
        return {'FINISHED'}


CLASSES = (
    SKP_OT_toggle_mode,
    SKP_OT_switch_to_blender_workspace,
    SKP_OT_setup_sketchup_workspace,
    SKP_OT_install_app_template,
)


def register():
    theme_manager.register()
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    subscribe_workspace_changes()


def unregister():
    theme_manager.unregister()
    clear_window_state()
    bpy.msgbus.clear_by_owner(_MSGBUS_OWNER)
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
