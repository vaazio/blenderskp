import sys
from pathlib import Path
import bpy
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import blenderskp as addon
from blenderskp.ui import command_state as state
addon.register()
contexts=[[],['geometry'],['group'],['component']]
expected={
 'copy':[False,True,True,True],'cut':[False,True,True,True],
 'delete_selected':[False,True,True,True],'hide':[False,True,True,True],
 'make_group':[True,True,False,False],'make_component':[True,True,True,False]}
for key,values in expected.items():
 assert [state.context_rule(key,c,False) for c in contexts]==values,key
assert not state.context_rule('paste',[],False)
assert state.context_rule('paste',[],False,clipboard=True)
assert not state.context_rule('skp.exit_edit_context',['group'],False)
assert state.context_rule('skp.exit_edit_context',[],True)
assert state.context_rule('make_group',['component','geometry'],False)
bpy.ops.object.select_all(action='DESELECT')
assert not state.enabled(bpy.context,'delete_selected')
obj=bpy.data.objects['Cube']
obj.select_set(True)
obj['skp_is_group']=True
assert not state.enabled(bpy.context,'make_group')
obj['skp_is_component']=True
assert not state.enabled(bpy.context,'make_component')
assert state.details('make_group')[1]=='Ctrl+G'
addon.unregister()
print('PASS availability matrix and live selection')
