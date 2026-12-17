"""SketchUp Default Tray sidebar panels & tray helper operators.

Panels on the right-hand 3D View sidebar (tab: "Default Tray"):
1. Entity Info
2. Materials
3. Tags (Collections)
4. Outliner
5. Styles
6. Shadows
7. Soften Edges
8. Scenes & Views / Blender Access
"""

from __future__ import annotations

import bmesh
import bpy
from bpy.types import Operator, Panel

from ..materials import (
    apply_world_scale_uvs_bm,
    build_sketchup_material,
    get_default_material,
    get_material_tile_size,
    get_slot_index_for_face_material,
    import_skm_file,
    is_default_material,
    is_textured_material,
    refresh_material_users_uvs,
    refresh_object_world_uvs,
    setup_container_material_slot,
)
from ..vcb import format_length
from .tray_overlay import draw_tray, handle_tray, reset_trays, toggle_tray, tray_contains


# ---------------------------------------------------------------------------
# Architectural Material Library Presets
# ---------------------------------------------------------------------------

ARCH_MATERIAL_PRESETS = [
    ("SKP_Plaster_White", (0.94, 0.93, 0.90, 1.0), 0.78, 0.0, 1.0),
    ("SKP_Concrete", (0.62, 0.63, 0.62, 1.0), 0.85, 0.0, 1.0),
    ("SKP_Brick_Red", (0.58, 0.22, 0.16, 1.0), 0.82, 0.0, 1.0),
    ("SKP_Wood_Oak", (0.56, 0.38, 0.22, 1.0), 0.55, 0.0, 1.0),
    ("SKP_Glass_Clear", (0.65, 0.84, 0.92, 0.35), 0.05, 0.0, 0.35),
    ("SKP_Metal_Brushed", (0.72, 0.74, 0.77, 1.0), 0.32, 0.88, 1.0),
    ("SKP_Asphalt_Dark", (0.20, 0.21, 0.22, 1.0), 0.92, 0.0, 1.0),
    ("SKP_Grass_Green", (0.28, 0.52, 0.22, 1.0), 0.88, 0.0, 1.0),
    ("SKP_Water_Blue", (0.18, 0.54, 0.78, 0.72), 0.06, 0.0, 0.72),
    ("SKP_Sandstone", (0.82, 0.72, 0.55, 1.0), 0.83, 0.0, 1.0),
    ("SKP_Wood_Walnut", (0.38, 0.24, 0.17, 1.0), 0.66, 0.0, 1.0),
    ("SKP_Roof_Terracotta", (0.68, 0.30, 0.18, 1.0), 0.76, 0.0, 1.0),
]


def _ensure_principled_material(
    name: str,
    rgba: tuple[float, float, float, float],
    roughness: float = 0.65,
    metallic: float = 0.0,
    alpha: float = 1.0,
) -> bpy.types.Material:
    return build_sketchup_material(
        name=name,
        rgba=rgba,
        roughness=roughness,
        metallic=metallic,
        alpha=alpha,
        material_type=0,
    )


# ---------------------------------------------------------------------------
# Default Tray Operators
# ---------------------------------------------------------------------------

class SKP_OT_init_material_library(Operator):
    """Populate the Materials tray with essential SketchUp architectural materials"""

    bl_idname = "skp.init_material_library"
    bl_label = "Load Architectural Palette"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        first = None
        for name, rgba, rough, metal, alpha in ARCH_MATERIAL_PRESETS:
            mat = _ensure_principled_material(name, rgba, rough, metal, alpha)
            if first is None:
                first = mat
        if context.scene.skp.active_material is None and first is not None:
            context.scene.skp.active_material = first
        self.report({'INFO'}, f"Loaded {len(ARCH_MATERIAL_PRESETS)} architectural materials")
        return {'FINISHED'}


class SKP_OT_create_material(Operator):
    """Create a new SketchUp material using the current swatch color"""

    bl_idname = "skp.create_material"
    bl_label = "Create Material"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        skp = context.scene.skp
        name = skp.new_material_name.strip() or "Material"
        rgba = tuple(skp.paint_color)
        mat = _ensure_principled_material(name, rgba, roughness=0.6, metallic=0.0, alpha=rgba[3])
        skp.active_material = mat
        return {'FINISHED'}


class SKP_OT_select_material_preset(Operator):
    """Select this material as the active Paint Bucket material"""

    bl_idname = "skp.select_material_preset"
    bl_label = "Pick Material"

    material_name: bpy.props.StringProperty()

    def execute(self, context):
        mat = bpy.data.materials.get(self.material_name)
        if mat:
            context.scene.skp.active_material = mat
        return {'FINISHED'}


class SKP_OT_set_default_material(Operator):
    """Switch active Paint Bucket material back to SketchUp Default (Front White / Back Blue-Grey)"""

    bl_idname = "skp.set_default_material"
    bl_label = "Default Material"

    def execute(self, context):
        context.scene.skp.active_material = None
        if context.scene.skp.active_tool == "PAINT":
            context.scene.skp.vcb_value = "Default"
        return {'FINISHED'}


class SKP_OT_import_skm(Operator):
    """Import a native SketchUp .skm material archive with real-meter scale"""

    bl_idname = "skp.import_skm"
    bl_label = "Import SketchUp .skm"
    bl_options = {'REGISTER', 'UNDO'}

    filepath: bpy.props.StringProperty(subtype='FILE_PATH')
    filter_glob: bpy.props.StringProperty(default="*.skm", options={'HIDDEN'})

    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def execute(self, context):
        if not self.filepath:
            return {'CANCELLED'}
        try:
            mat = import_skm_file(self.filepath)
        except Exception as exc:
            self.report({'ERROR'}, f"Failed to import .skm: {exc}")
            return {'CANCELLED'}
        context.scene.skp.active_material = mat
        if context.scene.skp.active_tool == "PAINT":
            context.scene.skp.vcb_value = mat.name
        w, h = get_material_tile_size(mat)
        self.report({'INFO'}, f"Imported '{mat.name}' ({w:.3f}m × {h:.3f}m)")
        return {'FINISHED'}


class SKP_OT_set_material_size(Operator):
    """Edit physical tile width/height (in meters) for the active SketchUp material"""

    bl_idname = "skp.set_material_size"
    bl_label = "Tile Size (m)"
    bl_options = {'REGISTER', 'UNDO'}

    width_m: bpy.props.FloatProperty(name="Width (m)", default=1.0, min=0.001, max=1000.0, unit='LENGTH')
    height_m: bpy.props.FloatProperty(name="Height (m)", default=1.0, min=0.001, max=1000.0, unit='LENGTH')

    def invoke(self, context, event):
        mat = context.scene.skp.active_material
        if mat is None:
            self.report({'WARNING'}, "Select a material first")
            return {'CANCELLED'}
        self.width_m, self.height_m = get_material_tile_size(mat)
        return context.window_manager.invoke_props_dialog(self)

    def execute(self, context):
        mat = context.scene.skp.active_material
        if mat is None:
            return {'CANCELLED'}
        mat["skp_width_m"] = max(1e-4, float(self.width_m))
        mat["skp_height_m"] = max(1e-4, float(self.height_m))
        refresh_material_users_uvs(mat)
        self.report({'INFO'}, f"Tile size for '{mat.name}': {self.width_m:.3f}m × {self.height_m:.3f}m")
        return {'FINISHED'}


class SKP_OT_apply_material_selected(Operator):
    """Apply the active material (or Default) to all selected objects or faces"""

    bl_idname = "skp.apply_material_selected"
    bl_label = "Paint Selection"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        mat = context.scene.skp.active_material
        eff_mat = get_default_material() if is_default_material(mat) else mat

        if context.mode == 'EDIT_MESH' and context.edit_object:
            obj = context.edit_object
            me = obj.data
            mat_idx = get_slot_index_for_face_material(obj, eff_mat)
            bm = bmesh.from_edit_mesh(me)
            sel_faces = [f for f in bm.faces if f.is_valid and f.select]
            for f in sel_faces:
                f.material_index = mat_idx
            if sel_faces and is_textured_material(eff_mat):
                apply_world_scale_uvs_bm(bm, obj, faces=sel_faces, mat_override=eff_mat)
            bmesh.update_edit_mesh(me)
        else:
            for obj in context.selected_objects:
                if obj.type != 'MESH' or obj.data is None:
                    continue
                if obj.get("skp_is_group") or obj.get("skp_is_component"):
                    setup_container_material_slot(obj, eff_mat)
                    if is_textured_material(eff_mat):
                        refresh_object_world_uvs(obj, respect_pins=True)
                else:
                    mat_idx = get_slot_index_for_face_material(obj, eff_mat)
                    for p in obj.data.polygons:
                        p.material_index = mat_idx
                    obj.data.update()
                    if is_textured_material(eff_mat):
                        refresh_object_world_uvs(obj, respect_pins=True)
        return {'FINISHED'}


class SKP_OT_add_tag(Operator):
    """Create a new SketchUp Tag (Blender Collection)"""

    bl_idname = "skp.add_tag"
    bl_label = "Add Tag"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        name = context.scene.skp.new_tag_name.strip() or "Tag"
        coll = bpy.data.collections.new(name)
        context.scene.collection.children.link(coll)
        return {'FINISHED'}


class SKP_OT_remove_tag(Operator):
    """Delete a Tag (Collection) and move its objects back to Untagged (Scene Collection)"""

    bl_idname = "skp.remove_tag"
    bl_label = "Remove Tag"
    bl_options = {'REGISTER', 'UNDO'}

    collection_name: bpy.props.StringProperty()

    def execute(self, context):
        coll = bpy.data.collections.get(self.collection_name)
        if not coll:
            return {'CANCELLED'}
        for obj in list(coll.objects):
            if obj.name not in context.scene.collection.objects:
                context.scene.collection.objects.link(obj)
            coll.objects.unlink(obj)
        bpy.data.collections.remove(coll)
        return {'FINISHED'}


class SKP_OT_assign_selected_to_tag(Operator):
    """Assign selected objects to this Tag (Collection)"""

    bl_idname = "skp.assign_selected_to_tag"
    bl_label = "Assign Selected to Tag"
    bl_options = {'REGISTER', 'UNDO'}

    collection_name: bpy.props.StringProperty()

    def execute(self, context):
        target = bpy.data.collections.get(self.collection_name)
        if not target:
            return {'CANCELLED'}
        for obj in context.selected_objects:
            for c in list(obj.users_collection):
                c.objects.unlink(obj)
            target.objects.link(obj)
        return {'FINISHED'}


class SKP_OT_outliner_select(Operator):
    """Select an object from the SketchUp Outliner tray"""

    bl_idname = "skp.outliner_select"
    bl_label = "Select Object"
    bl_options = {'REGISTER', 'UNDO'}

    object_name: bpy.props.StringProperty()

    def execute(self, context):
        obj = bpy.data.objects.get(self.object_name)
        if not obj:
            return {'CANCELLED'}
        if context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        bpy.ops.object.select_all(action='DESELECT')
        obj.select_set(True)
        context.view_layer.objects.active = obj
        return {'FINISHED'}


class SKP_OT_soften_edges(Operator):
    """Soften/smooth edges below the angle threshold (SketchUp Soften Edges tray)"""

    bl_idname = "skp.soften_edges"
    bl_label = "Soften / Smooth"
    bl_options = {'REGISTER', 'UNDO'}

    smooth: bpy.props.BoolProperty(default=True)

    def execute(self, context):
        angle = context.scene.skp.soften_angle
        objs = [o for o in context.selected_objects if o.type == 'MESH']
        if not objs and context.active_object and context.active_object.type == 'MESH':
            objs = [context.active_object]

        for obj in objs:
            me = obj.data
            if self.smooth:
                bm = bmesh.new()
                bm.from_mesh(me)
                for f in bm.faces:
                    f.smooth = True
                for e in bm.edges:
                    if len(e.link_faces) == 2:
                        ang = e.calc_face_angle(0.0)
                        e.smooth = (ang <= angle)
                bm.to_mesh(me)
                bm.free()
                me.update()
            else:
                for p in me.polygons:
                    p.use_smooth = False
                me.update()
        return {'FINISHED'}


class SKP_OT_save_scene_view(Operator):
    """Save the current 3D viewport camera angle as a SketchUp Scene tab (Camera object)"""

    bl_idname = "skp.save_scene_view"
    bl_label = "Add Scene View"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        rv3d = context.region_data
        if rv3d is None:
            self.report({'WARNING'}, "Run from 3D Viewport")
            return {'CANCELLED'}
        idx = sum(1 for o in context.scene.objects if o.type == 'CAMERA' and o.name.startswith("Scene ")) + 1
        cam_data = bpy.data.cameras.new(f"Scene {idx}")
        cam_data.type = 'ORTHO' if not rv3d.is_perspective else 'PERSP'
        cam_data.ortho_scale = rv3d.view_distance * 1.15
        cam_obj = bpy.data.objects.new(f"Scene {idx}", cam_data)
        context.scene.collection.objects.link(cam_obj)
        cam_obj.matrix_world = rv3d.view_matrix.inverted()
        self.report({'INFO'}, f"Saved viewpoint '{cam_obj.name}'")
        return {'FINISHED'}


class SKP_OT_goto_scene_view(Operator):
    """Jump the 3D viewport to a saved SketchUp Scene viewpoint"""

    bl_idname = "skp.goto_scene_view"
    bl_label = "Go to Scene View"

    camera_name: bpy.props.StringProperty()

    def execute(self, context):
        cam = bpy.data.objects.get(self.camera_name)
        rv3d = context.region_data
        if not cam or not rv3d:
            return {'CANCELLED'}
        rv3d.view_matrix = cam.matrix_world.inverted()
        rv3d.view_perspective = 'ORTHO' if cam.data.type == 'ORTHO' else 'PERSP'
        return {'FINISHED'}


# ---------------------------------------------------------------------------
# Default Tray Panels
# ---------------------------------------------------------------------------

class _TrayBasePanel(Panel):
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Default Tray"

    @classmethod
    def poll(cls, context):
        from ..mode_manager import is_sketchup_context
        return is_sketchup_context(context)


class VIEW3D_PT_skp_entity_info(_TrayBasePanel):
    bl_label = "Entity Info"
    bl_idname = "VIEW3D_PT_skp_entity_info"
    bl_order = 1

    def draw(self, context):
        layout = self.layout
        obj = context.active_object

        if obj is None:
            layout.label(text="Nothing selected", icon='INFO')
            return

        # Entity type badge (SketchUp terminology)
        entity_kind = "Group" if obj.get("skp_is_group") else (
            "Component" if obj.get("skp_is_component") else (
                "Mesh Geometry" if obj.type == 'MESH' else obj.type.title()
            )
        )
        row = layout.row()
        row.label(text=entity_kind, icon='CUBE' if obj.type == 'MESH' else 'OUTLINER_OB_EMPTY')
        row.label(text=f"({len(context.selected_objects)} sel)")

        col = layout.column(align=True)
        col.prop(obj, "name", text="Name")

        # Tag (Collection) display
        colls = obj.users_collection
        tag_label = colls[0].name if colls else "Untagged"
        col.label(text=f"Tag: {tag_label}", icon='OUTLINER_COLLECTION')

        # Live Geometry Measurements (Face Area / Edge Length / Dimensions)
        if obj.type == 'MESH':
            box = layout.box()
            if context.mode == 'EDIT_MESH':
                bm = bmesh.from_edit_mesh(obj.data)
                sel_faces = [f for f in bm.faces if f.select]
                sel_edges = [e for e in bm.edges if e.select]
                if sel_faces:
                    area = sum(f.calc_area() for f in sel_faces)
                    box.label(text=f"Faces: {len(sel_faces)}  |  Area: {area:.3f} m²")
                if sel_edges:
                    length = sum(e.calc_length() for e in sel_edges)
                    box.label(text=f"Edges: {len(sel_edges)}  |  Length: {format_length(length, context.scene)}")
                if not sel_faces and not sel_edges:
                    box.label(text="Select faces or edges to measure")
            else:
                dims = obj.dimensions
                box.label(
                    text=f"Size: {format_length(dims.x, context.scene)} × "
                         f"{format_length(dims.y, context.scene)} × "
                         f"{format_length(dims.z, context.scene)}"
                )
                box.label(text=f"Faces: {len(obj.data.polygons)}  |  Edges: {len(obj.data.edges)}")

        # Quick SketchUp Group / Component / Lock / Hide actions
        row = layout.row(align=True)
        row.prop(obj, "hide_viewport", text="Hidden", icon='HIDE_ON' if obj.hide_viewport else 'HIDE_OFF')
        row.prop(obj, "lock_location", index=0, text="Lock", icon='LOCKED' if obj.lock_location[0] else 'UNLOCKED')

        if context.mode == 'EDIT_MESH':
            layout.prop(context.scene.skp, "hide_rest_of_model", text="Hide Rest of Model", toggle=True, icon='GHOST_DISABLED')
            layout.operator("skp.divide_edge", text="Divide...", icon='MOD_SUBSURF')

        row_f = layout.row(align=True)
        row_f.operator("skp.reverse_faces", text="Reverse Faces", icon='NORMALS_FACE')
        row_f.operator("skp.orient_faces", text="Orient Faces", icon='ORIENTATION_NORMAL')

        row = layout.row(align=True)
        row.operator("skp.make_group", text="Make Group", icon='GROUP')
        row.operator("skp.make_component", text="Make Component", icon='LINKED')
        row.operator("skp.explode_group", text="Explode", icon='MOD_EXPLODE')


class VIEW3D_PT_skp_materials(_TrayBasePanel):
    bl_label = "Materials"
    bl_idname = "VIEW3D_PT_skp_materials"
    bl_order = 2
    bl_options = {'DEFAULT_CLOSED'}

    def draw(self, context):
        layout = self.layout
        skp = context.scene.skp

        row = layout.row(align=True)
        row.prop(skp, "active_material", text="")
        row.operator("skp.apply_material_selected", text="Paint", icon='BRUSH_DATA')

        row2 = layout.row(align=True)
        row2.operator("skp.set_default_material", text="Default", icon='SHADING_SOLID')
        row2.operator("skp.import_skm", text="Import .skm", icon='IMPORT')

        # Active material live editor
        mat = skp.active_material
        if mat is not None:
            box = layout.box()
            box.prop(mat, "diffuse_color", text="Viewport Color")
            if mat.node_tree:
                grp = mat.node_tree.nodes.get("SKP_TwoSided")
                if grp is not None:
                    box.prop(grp.inputs["Front Color"], "default_value", text="Front Color")
                    box.prop(grp.inputs["Roughness"], "default_value", text="Roughness", slider=True)
                    box.prop(grp.inputs["Metallic"], "default_value", text="Metallic", slider=True)
                    box.prop(grp.inputs["Front Alpha"], "default_value", text="Opacity", slider=True)
                else:
                    bsdf = next((n for n in mat.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'), None)
                    if bsdf:
                        box.prop(bsdf.inputs["Base Color"], "default_value", text="Base Color")
                        box.prop(bsdf.inputs["Roughness"], "default_value", text="Roughness", slider=True)
                        box.prop(bsdf.inputs["Metallic"], "default_value", text="Metallic", slider=True)
                        if "Alpha" in bsdf.inputs:
                            box.prop(bsdf.inputs["Alpha"], "default_value", text="Opacity", slider=True)
            w_m, h_m = get_material_tile_size(mat)
            row_sz = box.row(align=True)
            row_sz.label(text=f"Tile: {w_m:.2f}m × {h_m:.2f}m")
            row_sz.operator("skp.set_material_size", text="Scale...", icon='TEXTURE')
            row_prj = box.row(align=True)
            op_p = row_prj.operator("skp.toggle_projected_texture", text="Projected UV", icon='UV')
            op_p.projected = True
            op_u = row_prj.operator("skp.toggle_projected_texture", text="Planar UV")
            op_u.projected = False

        # Quick Swatch Grid for existing materials
        mats = [m for m in bpy.data.materials if not m.name.startswith("Dots Stroke")]
        if mats:
            grid = layout.grid_flow(row_major=True, columns=2, even_columns=True, align=True)
            for m in mats[:12]:
                is_cur = (m == mat)
                op = grid.operator(
                    "skp.select_material_preset",
                    text=m.name.replace("SKP_", ""),
                    icon='MATERIAL',
                    depress=is_cur,
                )
                op.material_name = m.name
        else:
            layout.operator("skp.init_material_library", icon='ASSET_MANAGER')

        # Create new material / load architectural palette
        box = layout.box()
        row = box.row(align=True)
        row.prop(skp, "new_material_name", text="")
        row.prop(skp, "paint_color", text="")
        row.operator("skp.create_material", text="", icon='ADD')
        if mats:
            box.operator("skp.init_material_library", text="Add Arch Presets", icon='PRESET')


class VIEW3D_PT_skp_tags(_TrayBasePanel):
    bl_label = "Tags"
    bl_idname = "VIEW3D_PT_skp_tags"
    bl_order = 3
    bl_options = {'DEFAULT_CLOSED'}

    def draw(self, context):
        layout = self.layout
        skp = context.scene.skp

        row = layout.row(align=True)
        row.prop(skp, "new_tag_name", text="")
        row.operator("skp.add_tag", text="", icon='ADD')

        col = layout.column(align=True)
        # Always show Untagged (Scene root collection)
        row = col.row(align=True)
        row.label(text="Untagged", icon='OUTLINER_COLLECTION')

        for coll in context.scene.collection.children:
            row = col.row(align=True)
            row.prop(coll, "hide_viewport", text="", icon='HIDE_ON' if coll.hide_viewport else 'HIDE_OFF', emboss=False)
            row.prop(coll, "name", text="")
            op_assign = row.operator("skp.assign_selected_to_tag", text="", icon='IMPORT')
            op_assign.collection_name = coll.name
            op_rem = row.operator("skp.remove_tag", text="", icon='X')
            op_rem.collection_name = coll.name


class VIEW3D_PT_skp_outliner(_TrayBasePanel):
    bl_label = "Outliner"
    bl_idname = "VIEW3D_PT_skp_outliner"
    bl_order = 4
    bl_options = {'DEFAULT_CLOSED'}

    def draw(self, context):
        layout = self.layout
        col = layout.column(align=True)
        all_objs = [o for o in context.scene.objects if o.type in {'MESH', 'EMPTY', 'CURVE'}]
        # Like SketchUp's Outliner, prioritize Groups & Components cleanly (hide loose clutter)
        containers = [o for o in all_objs if o.get("skp_is_group") or o.get("skp_is_component")]
        loose_count = sum(1 for o in all_objs if not (o.get("skp_is_group") or o.get("skp_is_component")))
        if not containers and not loose_count:
            col.label(text="Empty Model", icon='INFO')
            return
        for obj in containers[:30]:
            row = col.row(align=True)
            icon = 'GROUP' if obj.get("skp_is_group") else 'LINKED'
            op = row.operator(
                "skp.outliner_select",
                text=obj.name,
                icon=icon,
                depress=(obj == context.active_object),
            )
            op.object_name = obj.name
            row.prop(obj, "hide_viewport", text="", emboss=False)
        if loose_count > 0:
            col.separator(factor=0.3)
            col.label(text=f"Loose Geometry ({loose_count} island{'s' if loose_count != 1 else ''})", icon='MESH_DATA')


class VIEW3D_PT_skp_styles(_TrayBasePanel):
    bl_label = "Styles"
    bl_idname = "VIEW3D_PT_skp_styles"
    bl_order = 5
    bl_options = {'DEFAULT_CLOSED'}

    def draw(self, context):
        layout = self.layout
        skp = context.scene.skp

        layout.prop(skp, "style_preset", text="Preset")

        col = layout.column(align=True)
        row = col.row(align=True)
        row.prop(skp, "show_edges", toggle=True)
        row.prop(skp, "show_profiles", toggle=True)
        row = col.row(align=True)
        row.prop(skp, "show_sky_ground", toggle=True)
        row.prop(skp, "show_axes", toggle=True)
        row = col.row(align=True)
        row.prop(skp, "show_guides", toggle=True)
        row.prop(skp, "show_xray", toggle=True)

        box = layout.box()
        box.label(text="Component / Group Edit", icon='MOD_WIREFRAME')
        box.prop(skp, "hide_rest_of_model", toggle=True)
        sub = box.column()
        sub.enabled = not skp.hide_rest_of_model
        sub.prop(skp, "fade_rest_of_model", text="Fade Rest", slider=True)

        if skp.show_sky_ground:
            box = layout.box()
            row = box.row(align=True)
            row.prop(skp, "sky_color", text="Sky")
            row.prop(skp, "ground_color", text="Ground")


class VIEW3D_PT_skp_shadows(_TrayBasePanel):
    bl_label = "Shadows"
    bl_idname = "VIEW3D_PT_skp_shadows"
    bl_order = 6
    bl_options = {'DEFAULT_CLOSED'}

    def draw(self, context):
        layout = self.layout
        skp = context.scene.skp

        layout.prop(skp, "shadows_enabled", text="Display Shadows", toggle=True, icon='LIGHT_SUN')
        col = layout.column(align=True)
        col.enabled = skp.shadows_enabled

        hrs = int(skp.shadow_time_of_day)
        mins = int((skp.shadow_time_of_day - hrs) * 60)
        col.prop(skp, "shadow_time_of_day", text=f"Time ({hrs:02d}:{mins:02d})", slider=True)
        col.prop(skp, "shadow_month", text="Month", slider=True)
        col.prop(skp, "shadow_lightness", text="Light", slider=True)
        col.prop(skp, "shadow_intensity", text="Darkness", slider=True)


class VIEW3D_PT_skp_soften_edges(_TrayBasePanel):
    bl_label = "Soften Edges"
    bl_idname = "VIEW3D_PT_skp_soften_edges"
    bl_order = 7
    bl_options = {'DEFAULT_CLOSED'}

    def draw(self, context):
        layout = self.layout
        skp = context.scene.skp
        layout.prop(skp, "soften_angle", slider=True)
        row = layout.row(align=True)
        op_s = row.operator("skp.soften_edges", text="Soften / Smooth")
        op_s.smooth = True
        op_f = row.operator("skp.soften_edges", text="Flat")
        op_f.smooth = False


class VIEW3D_PT_skp_scenes_and_blender(_TrayBasePanel):
    bl_label = "Scenes, Units & Blender"
    bl_idname = "VIEW3D_PT_skp_scenes_and_blender"
    bl_order = 8

    def draw(self, context):
        layout = self.layout
        skp = context.scene.skp
        wm = context.window_manager

        # Model Units
        layout.prop(skp, "unit_preset", text="Units")

        # Standard Views
        box = layout.box()
        box.label(text="Standard Views & Scenes", icon='CAMERA_DATA')
        grid = box.grid_flow(row_major=True, columns=3, even_columns=True, align=True)
        for lbl, vid in (("Iso", 'ISO'), ("Top", 'TOP'), ("Front", 'FRONT'), ("Back", 'BACK'), ("Left", 'LEFT'), ("Right", 'RIGHT')):
            op = grid.operator("skp.set_standard_view", text=lbl)
            op.view = vid

        row = box.row(align=True)
        row.operator("skp.save_scene_view", text="+ Add Scene", icon='ADD')
        row.operator("skp.toggle_projection", text="Persp / Ortho")

        cams = [o for o in context.scene.objects if o.type == 'CAMERA' and o.name.startswith("Scene ")]
        if cams:
            row = box.row(align=True)
            for c in cams[:6]:
                op = row.operator("skp.goto_scene_view", text=c.name)
                op.camera_name = c.name

        # Bridge to Native Blender features (zero lock-in!)
        box = layout.box()
        box.label(text="Native Blender Access", icon='BLENDER')
        box.prop(wm.skp, "auto_switch_workspace", text="Auto-switch by Workspace")
        col = box.column(align=True)
        col.operator("skp.toggle_sketchup_mode", text="Toggle SketchUp / Blender Mode", icon='FILE_REFRESH')
        row = col.row(align=True)
        for label, ws in (("Layout", "Layout"), ("Shading", "Shading"), ("GeoNodes", "Geometry Nodes"), ("Render", "Rendering")):
            op = row.operator("skp.switch_to_blender_workspace", text=label)
            op.workspace_name = ws
        col.operator("skp.install_app_template", text="Install Startup Template", icon='IMPORT')


CLASSES = (
    SKP_OT_init_material_library,
    SKP_OT_create_material,
    SKP_OT_select_material_preset,
    SKP_OT_set_default_material,
    SKP_OT_import_skm,
    SKP_OT_set_material_size,
    SKP_OT_apply_material_selected,
    SKP_OT_add_tag,
    SKP_OT_remove_tag,
    SKP_OT_assign_selected_to_tag,
    SKP_OT_outliner_select,
    SKP_OT_soften_edges,
    SKP_OT_save_scene_view,
    SKP_OT_goto_scene_view,
    VIEW3D_PT_skp_entity_info,
    VIEW3D_PT_skp_materials,
    VIEW3D_PT_skp_tags,
    VIEW3D_PT_skp_outliner,
    VIEW3D_PT_skp_styles,
    VIEW3D_PT_skp_shadows,
    VIEW3D_PT_skp_soften_edges,
    VIEW3D_PT_skp_scenes_and_blender,
)


def register():
    bpy.app.handlers.load_pre.append(bpy.app.handlers.persistent(reset_trays))
    for cls in CLASSES:
        bpy.utils.register_class(cls)


def unregister():
    if reset_trays in bpy.app.handlers.load_pre:
        bpy.app.handlers.load_pre.remove(reset_trays)
    reset_trays()
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
