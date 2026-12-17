"""BlenderSKP Application Template startup hook.

When launched via ``File > New > BlenderSKP`` or ``blender --app-template BlenderSKP``,
enable the extension and activate the dedicated workspace if it is open.
"""

from __future__ import annotations

import addon_utils

import bpy
from bpy.app.handlers import persistent

_MAX_RETRIES = 30
_PENDING_ATTEMPTS = {"count": 0}


def _enable_extension():
    """Enable only for this session, leaving the user's add-on preferences intact."""
    for mod_name in (
        "bl_ext.user_default.blenderskp",
        "bl_ext.local.blenderskp",
        "blenderskp",
    ):
        if addon_utils.enable(mod_name, default_set=False) is not None:
            return


def _timer_init():
    _PENDING_ATTEMPTS["count"] += 1
    wm = bpy.context.window_manager
    if not wm or not wm.windows:
        return 0.1 if _PENDING_ATTEMPTS["count"] < _MAX_RETRIES else None

    # Let the extension's own load handler activate every open SketchUp window.
    # Loading another file from this template must never switch a native window.
    if not any(win.workspace.name == "SketchUp" for win in wm.windows):
        return None
    if not hasattr(wm, "skp"):
        _enable_extension()
    return None


def _schedule_init(delay: float = 0.1):
    _PENDING_ATTEMPTS["count"] = 0
    if not bpy.app.timers.is_registered(_timer_init):
        bpy.app.timers.register(_timer_init, first_interval=delay)


@persistent
def _load_post(_dummy):
    _schedule_init(delay=0.1)


def register():
    if _load_post not in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.append(_load_post)
    _schedule_init(delay=0.15)


def unregister():
    if _load_post in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(_load_post)
    if bpy.app.timers.is_registered(_timer_init):
        bpy.app.timers.unregister(_timer_init)
