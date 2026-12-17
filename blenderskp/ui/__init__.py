"""UI modules for BlenderSKP (Toolbar, Default Tray, Status Bar)."""

from . import default_tray, toolbar


def register():
    toolbar.register()
    default_tray.register()


def unregister():
    default_tray.unregister()
    toolbar.unregister()
