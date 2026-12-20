"""BlenderSKP — Authentic SketchUp Interface, Default Tray, VCB & CAD Tools for Blender 5.2+/5.3.

Designed so SketchUp users experience zero friction or hotkey conflicts while retaining
1-click access to all native Blender workspaces (Shading, Geometry Nodes, Rendering, etc.).
"""

from __future__ import annotations

import bpy
from bpy.app.handlers import persistent

from . import cursors, icons, keymap_manager, mode_manager, preferences_store, properties, tools, ui, vcb


def _activate_open_workspaces():
    ctx = bpy.context
    # Blender restricts access to the scene during add-on registration.
    if not hasattr(ctx, "scene"):
        if not bpy.app.timers.is_registered(_activate_open_workspaces):
            bpy.app.timers.register(_activate_open_workspaces, first_interval=0.1)
        return
    wm = ctx.window_manager
    if wm and hasattr(wm, "skp"):
        screens = [w.screen for w in wm.windows if mode_manager.is_sketchup_workspace(w.workspace)]
        if screens:
            mode_manager.activate_sketchup_mode(ctx, screens_override=screens)
            preferences_store.apply_to_context(ctx, reinstall_keymaps=False)


@persistent
def _on_load_pre(_dummy):
    # Drop session-only pointers before a new file replaces the window manager.
    ctx = bpy.context
    if ctx.window_manager and ctx.window_manager.skp.sketchup_mode:
        mode_manager.deactivate_sketchup_mode(ctx)
    mode_manager.clear_window_state()


@persistent
def _on_load_post(_dummy):
    mode_manager.subscribe_workspace_changes()
    _activate_open_workspaces()


def register():
    properties.register()
    icons.register()
    cursors.register()
    vcb.register()
    keymap_manager.register()
    mode_manager.register()
    tools.register()
    ui.register()

    if _on_load_post not in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.append(_on_load_post)

    if _on_load_pre not in bpy.app.handlers.load_pre:
        bpy.app.handlers.load_pre.append(_on_load_pre)
    _activate_open_workspaces()


def unregister():
    if bpy.app.timers.is_registered(_activate_open_workspaces):
        bpy.app.timers.unregister(_activate_open_workspaces)
    if _on_load_pre in bpy.app.handlers.load_pre:
        bpy.app.handlers.load_pre.remove(_on_load_pre)
    if _on_load_post in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(_on_load_post)

    # Restore native Blender theme & keymaps if currently in SketchUp Mode
    ctx = bpy.context
    if ctx and getattr(ctx, "window_manager", None) and hasattr(ctx.window_manager, "skp"):
        if ctx.window_manager.skp.sketchup_mode:
            mode_manager.deactivate_sketchup_mode(ctx)

    ui.unregister()
    tools.unregister()
    mode_manager.unregister()
    keymap_manager.unregister()
    vcb.unregister()
    cursors.unregister()
    icons.unregister()
    properties.unregister()
