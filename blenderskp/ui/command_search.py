"""Window-local command search with two-stage Escape cancellation."""
import bpy
import blf
import gpu
from ..mode_manager import is_sketchup_context
from ..vcb import _draw_rect_2d
from . import command_state

_active = {}


def results(query):
    from . import toolbar
    keys = dict.fromkeys(k for items in toolbar.MENUS.values() for k in items)
    return [k for k in keys if k != 'skp.search_commands'
            and all(word in toolbar.label(k).casefold() for word in query.casefold().split())]


class SKP_OT_search_commands(bpy.types.Operator):
    bl_idname = 'skp.search_commands'
    bl_label = 'Search BlenderSKP Commands'
    bl_options = {'INTERNAL'}

    @classmethod
    def poll(cls, ctx):
        return (is_sketchup_context(ctx) and ctx.area and ctx.area.type == 'VIEW_3D'
                and ctx.region and ctx.region.type == 'WINDOW')

    def invoke(self, ctx, event):
        self.key = ctx.window.as_pointer()
        if self.key in _active:
            return {'CANCELLED'}
        self.query = ''
        self.index = 0
        self.area = ctx.area
        self.region = ctx.region
        self.handle = bpy.types.SpaceView3D.draw_handler_add(self.draw_overlay, (), 'WINDOW', 'POST_PIXEL')
        _active[self.key] = self
        ctx.window_manager.modal_handler_add(self)
        self.area.tag_redraw()
        return {'RUNNING_MODAL'}

    def finish(self):
        if self.handle:
            bpy.types.SpaceView3D.draw_handler_remove(self.handle, 'WINDOW')
            self.handle = None
        _active.pop(self.key, None)
        self.area.tag_redraw()

    def geometry(self):
        s = bpy.context.preferences.system.ui_scale
        return s, 10*s, self.region.height-65*s, min(420*s, self.region.width-20*s), 48*s

    def visible_count(self):
        s,x,top,w,row = self.geometry()
        return max(1,min(8,int((top-30*s)/row)-1))

    def draw_overlay(self):
        ctx = bpy.context
        if ctx.region != self.region or ctx.window.as_pointer() != self.key:
            return
        from . import toolbar
        s,x,top,w,row = self.geometry()
        items = results(self.query)
        start = max(0,self.index-self.visible_count()+1)
        labels = [self.query+'|' if self.query else 'Search BlenderSKP…'] + [
            toolbar.label(k) for k in items[start:start+self.visible_count()]]
        if not items:
            labels.append('No matching commands')
        shader = gpu.shader.from_builtin('UNIFORM_COLOR')
        old = gpu.state.blend_get()
        try:
            gpu.state.blend_set('ALPHA')
            for i,label in enumerate(labels):
                y=top-(i+1)*row
                color=(.87,.93,.98,1) if i and start+i-1==self.index else (.96,.96,.97,1)
                _draw_rect_2d(shader,x,y,w,row,color,(.6,.65,.7,1))
                blf.size(0,round(12*s))
                while label and blf.dimensions(0,label)[0]>w-20*s:
                    label=label[:-1]
                enabled = not i or not items or command_state.enabled(ctx,items[start+i-1])
                blf.color(0,*( (.05,.1,.15,1) if enabled else (.5,.5,.5,1)))
                blf.position(0,x+8*s,y+29*s,0)
                blf.draw(0,label)
                if i and items:
                    description,shortcut = command_state.details(items[start+i-1])
                    text = (shortcut+'  '+description).strip()
                    blf.size(0,round(10*s))
                    while text and blf.dimensions(0,text)[0]>w-16*s:
                        text=text[:-1]
                    blf.position(0,x+8*s,y+10*s,0)
                    blf.draw(0,text)
        finally:
            gpu.state.blend_set(old)

    def modal(self, ctx, event):
        if not self.handle or not is_sketchup_context(ctx):
            self.finish()
            return {'CANCELLED'}
        items = results(self.query)
        if event.value == 'PRESS':
            if event.type == 'ESC':
                if self.query:
                    self.query=''
                    self.index=0
                else:
                    self.finish()
                    return {'CANCELLED'}
            elif event.type in {'UP_ARROW','DOWN_ARROW'}:
                self.index=max(0,min(len(items)-1,self.index+(1 if event.type=='DOWN_ARROW' else -1)))
            elif event.type == 'BACK_SPACE':
                self.query=self.query[:-1]
                self.index=0
            elif event.type in {'RET','NUMPAD_ENTER','LEFTMOUSE'}:
                if event.type=='LEFTMOUSE':
                    s,x,top,w,row=self.geometry()
                    i=int((top-event.mouse_region_y)//row)-1
                    if not (x<=event.mouse_region_x<x+w and 0<=i<min(self.visible_count(),len(items))):
                        if event.mouse_region_y>top-row and x<=event.mouse_region_x<x+w:
                            return {'RUNNING_MODAL'}
                        self.finish()
                        return {'CANCELLED'}
                    self.index=max(0,self.index-self.visible_count()+1)+i
                if items:
                    key=items[self.index]
                    if not command_state.enabled(ctx,key):
                        self.area.tag_redraw()
                        return {'RUNNING_MODAL'}
                    self.finish()
                    from .toolbar import run
                    run(ctx,key)
                    return {'FINISHED'}
            elif event.unicode and not event.ctrl and not event.alt and not event.oskey:
                self.query=(self.query+event.unicode)[:128]
                self.index=0
        self.area.tag_redraw()
        return {'RUNNING_MODAL'}

    def cancel(self, ctx):
        self.finish()


@bpy.app.handlers.persistent
def clear_searches(*_):
    for op in list(_active.values()):
        op.finish()


def register():
    bpy.app.handlers.load_pre.append(clear_searches)
    bpy.app.handlers.exit_pre.append(clear_searches)
    bpy.utils.register_class(SKP_OT_search_commands)


def unregister():
    clear_searches()
    bpy.app.handlers.load_pre.remove(clear_searches)
    bpy.app.handlers.exit_pre.remove(clear_searches)
    bpy.utils.unregister_class(SKP_OT_search_commands)
