"""Selection-dependent command state shared by search and menus."""
import bpy
import bmesh
from ..tools.cad_geometry import container_path

DESCRIPTIONS = {
    'copy': 'Copy the selected entities to the geometry clipboard.',
    'skp.copy': 'Copy selected entities to the BlenderSKP session clipboard.',
    'cut': 'Copy and remove the selected entities.',
    'skp.cut': 'Copy and remove the selected entities to the BlenderSKP session clipboard.',
    'paste': 'Place geometry from the clipboard.',
    'skp.paste': 'Place geometry from the BlenderSKP session clipboard.',
    'delete_selected': 'Erase the selected entities.',
    'hide': 'Hide the selected entities.',
    'skp.hide': 'Hide the selected entities without deleting geometry.',
    'make_group': 'Create a group from the selection.',
    'make_component': 'Create a reusable component from the selection.',
    'skp.exit_edit_context': 'Close the current group or component editing context.',
}
SHORTCUTS = {'skp.copy':'Ctrl+C', 'copy':'Ctrl+C', 'skp.cut':'Ctrl+X', 'cut':'Ctrl+X', 'paste':'Ctrl+V', 'skp.paste':'Ctrl+V',
             'delete_selected':'Delete', 'make_group':'Ctrl+G', 'make_component':'G'}

def selection_kinds(ctx):
    if ctx.mode == 'EDIT_MESH' and ctx.edit_object:
        bm=bmesh.from_edit_mesh(ctx.edit_object.data)
        return ['geometry'] if any(e.select and not e.hide for seq in (bm.verts,bm.edges,bm.faces) for e in seq) else []
    return [('component' if o.get('skp_is_component') else 'group' if o.get('skp_is_group') else 'geometry')
            for o in ctx.selected_objects if o.type == 'MESH']


def context_rule(key, kinds, opened, clipboard=False):
    """Measured SketchUp rules, independent of operator implementation."""
    key=key.removeprefix('skp.')
    if key in {'copy','cut','delete_selected','hide'}:
        return bool(kinds)
    if key=='paste':
        return clipboard
    if key=='make_group':
        return not kinds or not all(k in {'group','component'} for k in kinds)
    if key=='make_component':
        return not kinds or not all(k=='component' for k in kinds)
    if key=='exit_edit_context':
        return opened
    return True


def enabled(ctx,key):
    opened = bool(ctx.edit_object and container_path(ctx.edit_object))
    from . import geometry_clipboard
    if not context_rule(key,selection_kinds(ctx),opened,bool(geometry_clipboard.entries())):
        return False
    from . import toolbar
    opkey = ('skp.'+key if key in {'make_group','make_component','delete_selected'} else key)
    if key in toolbar.TOOLS:
        opkey='skp.'+(key if key=='zoom_extents' else 'tool_'+key)
    if '.' in opkey and '_MT_' not in opkey:
        namespace,name=opkey.split('.',1)
        try:
            return getattr(getattr(bpy.ops,namespace),name).poll()
        except (AttributeError,RuntimeError):
            return False
    return True


def details(key):
    from . import toolbar
    if key in toolbar.TOOLS:
        return toolbar.TOOLS[key][2], toolbar.TOOLS[key][1]
    description=DESCRIPTIONS.get(key)
    if description is None and '.' in key:
        namespace,name=key.split('.',1)
        try:
            description=getattr(getattr(bpy.ops,namespace),name).get_rna_type().description
        except (AttributeError,RuntimeError):
            pass
    return description or ('Run '+toolbar.label(key)+'.'), SHORTCUTS.get(key,'')
