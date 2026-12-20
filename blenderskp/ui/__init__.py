"""UI modules for BlenderSKP (Toolbar, Default Tray, Status Bar)."""

import bmesh
import bpy

from . import default_tray, toolbar, command_search, hide_selection, geometry_clipboard, geometry_paste, preferences_dialog

_pending_undo_deselect = False


@bpy.app.handlers.persistent
def _on_undo_pre(scene, *_):
    global _pending_undo_deselect
    sc = scene or getattr(bpy.context, 'scene', None)
    _pending_undo_deselect = bool(sc and getattr(sc, 'skp', None) and sc.skp.undo_deselect)


@bpy.app.handlers.persistent
def _on_undo_post(scene, *_):
    global _pending_undo_deselect
    if not _pending_undo_deselect:
        return
    _pending_undo_deselect = False
    ctx = bpy.context
    sc = scene or getattr(ctx, 'scene', None)
    if sc and getattr(sc, 'skp', None):
        sc.skp.undo_deselect = False
    if ctx.mode == 'EDIT_MESH' and ctx.edit_object and ctx.edit_object.type == 'MESH':
        bm = bmesh.from_edit_mesh(ctx.edit_object.data)
        for seq in (bm.faces, bm.edges, bm.verts):
            for elem in seq:
                elem.select_set(False)
        bm.select_flush_mode()
        bmesh.update_edit_mesh(ctx.edit_object.data, loop_triangles=False, destructive=False)
    else:
        for obj in list(getattr(ctx, 'selected_objects', ())):
            obj.select_set(False)
        if getattr(ctx, 'view_layer', None):
            ctx.view_layer.objects.active = None


def register():
    geometry_clipboard.register()
    geometry_paste.register()
    hide_selection.register()
    command_search.register()
    preferences_dialog.register()
    toolbar.register()
    default_tray.register()
    bpy.app.handlers.undo_pre.append(_on_undo_pre)
    bpy.app.handlers.undo_post.append(_on_undo_post)


def unregister():
    bpy.app.handlers.undo_post.remove(_on_undo_post)
    bpy.app.handlers.undo_pre.remove(_on_undo_pre)
    default_tray.unregister()
    toolbar.unregister()
    preferences_dialog.unregister()
    command_search.unregister()
    hide_selection.unregister()
    geometry_paste.unregister()
    geometry_clipboard.unregister()
