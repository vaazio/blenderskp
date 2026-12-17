"""One-level navigation of parented BlenderSKP mesh containers."""
import bpy

from .cad_geometry import container_path

# Local view belongs to a SpaceView3D, never hide objects in a shared view layer.
_local_views = set()


def boundary(hit, current=None):
    """First closed container on this path. None for a hit outside the current branch."""
    path = container_path(hit)
    if current is None:
        return path[0] if path else None
    if current not in path:
        return None
    i = path.index(current) + 1
    return path[i] if i < len(path) else None


def release(context):
    space = context.space_data
    if not space or space.type != 'VIEW_3D' or space.as_pointer() not in _local_views:
        return
    if space.local_view:
        if not bpy.ops.view3d.localview.poll():
            return
        bpy.ops.view3d.localview(frame_selected=False)
    _local_views.discard(space.as_pointer())


def release_window(window):
    if not _local_views:
        return
    for area in window.screen.areas:
        if area.type != 'VIEW_3D' or area.spaces.active.as_pointer() not in _local_views:
            continue
        region = next((r for r in area.regions if r.type == 'WINDOW'), None)
        with bpy.context.temp_override(window=window, area=area, region=region):
            release(bpy.context)


def sync_visibility(context):
    space = context.space_data
    if not space or space.type != 'VIEW_3D':
        return
    current = context.edit_object
    skp = context.scene.skp
    rest = skp.hide_rest_of_model
    similar = skp.hide_similar_components and current and current.get('skp_is_component')
    if not current or not (rest or similar):
        release(context)
        return
    if space.local_view and space.as_pointer() not in _local_views:
        return  # Never replace a local view created by the user.
    if not space.local_view:
        if not bpy.ops.view3d.localview.poll():
            return
        if 'FINISHED' not in bpy.ops.view3d.localview(frame_selected=False):
            return
        _local_views.add(space.as_pointer())
    for obj in context.view_layer.objects:
        include = not rest or current in container_path(obj)
        if similar and obj != current and obj.data == current.data:
            include = False
        if obj.local_view_get(space) != include:
            obj.local_view_set(space, include)
    context.area.tag_redraw()


def can_open(context, obj):
    return (obj is not None and obj.type == 'MESH' and obj.is_editable and obj.data.is_editable
            and not obj.hide_select and obj.visible_get(viewport=context.space_data))


def enter(context, obj):
    """Keep one edit mesh active. Object.matrix_world already includes every parent."""
    if not can_open(context, obj):
        return False
    release(context)
    if context.mode == 'EDIT_MESH':
        bpy.ops.object.mode_set(mode='OBJECT')
    for selected in list(context.selected_objects):
        selected.select_set(False)
    obj.select_set(True)
    context.view_layer.objects.active = obj
    bpy.ops.object.mode_set(mode='EDIT')
    # Entering a container must not revive face selections from earlier edits.
    bpy.ops.mesh.select_all(action='DESELECT')
    sync_visibility(context)
    return True


def leave(context):
    obj = context.edit_object
    path = container_path(obj)
    if path and path[-1] == obj:
        bpy.ops.mesh.select_all(action='DESELECT')
    release(context)
    bpy.ops.object.mode_set(mode='OBJECT')
    if len(path) > 1 and path[-1] == obj:
        enter(context, path[-2])
    elif path and path[-1] == obj:
        for selected in list(context.selected_objects):
            if obj in container_path(selected):
                selected.select_set(False)
        context.view_layer.objects.active = None
