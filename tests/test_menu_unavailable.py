"""UI-04. A disabled Close Group command must explain why it did not run."""
import sys
from pathlib import Path
from types import SimpleNamespace
import bpy
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import blenderskp as addon
from blenderskp.ui import toolbar
addon.register()
messages=[]
def popup(draw, **kw):
    draw(SimpleNamespace(layout=SimpleNamespace(label=lambda **v:messages.append(v['text']))),None)
ctx=SimpleNamespace(mode=bpy.context.mode,edit_object=bpy.context.edit_object,selected_objects=bpy.context.selected_objects,window_manager=SimpleNamespace(popup_menu=popup))
assert not bpy.ops.skp.exit_edit_context.poll()
toolbar.run(ctx,'skp.exit_edit_context')
assert len(messages)==1 and 'Close Group/Component' in messages[0] and 'unavailable' in messages[0]
assert bpy.context.mode=='OBJECT'
addon.unregister()
print('PASS unavailable command explains context and preserves mode')
