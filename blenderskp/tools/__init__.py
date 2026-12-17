"""SketchUp CAD & Navigation tools registration."""

from . import (
    cad_geometry,
    tool_eraser,
    tool_followme,
    tool_line,
    tool_move_rot_scale,
    tool_navigation,
    tool_offset,
    tool_paint,
    tool_pushpull,
    tool_rectangle,
    tool_scale,
    tool_select,
    tool_tape,
)

_MODULES = (
    cad_geometry,
    tool_select,
    tool_line,
    tool_rectangle,
    tool_pushpull,
    tool_followme,
    tool_offset,
    tool_move_rot_scale,
    tool_scale,
    tool_tape,
    tool_paint,
    tool_eraser,
    tool_navigation,
)


def register():
    for mod in _MODULES:
        mod.register()


def unregister():
    for mod in reversed(_MODULES):
        mod.unregister()
