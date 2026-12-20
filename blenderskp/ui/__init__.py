"""UI modules for BlenderSKP (Toolbar, Default Tray, Status Bar)."""

from . import default_tray, toolbar, command_search, hide_selection, geometry_clipboard, geometry_paste


def register():
    geometry_clipboard.register()
    geometry_paste.register()
    hide_selection.register()
    command_search.register()
    toolbar.register()
    default_tray.register()


def unregister():
    default_tray.unregister()
    toolbar.unregister()
    command_search.unregister()
    hide_selection.unregister()
    geometry_paste.unregister()
    geometry_clipboard.unregister()
