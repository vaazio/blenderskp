"""Scene and WindowManager properties for BlenderSKP."""

from __future__ import annotations

import bpy
from bpy.props import (
    BoolProperty,
    EnumProperty,
    FloatProperty,
    FloatVectorProperty,
    IntProperty,
    PointerProperty,
    StringProperty,
)
from bpy.types import PropertyGroup


def _on_style_changed(self, context):
    from .theme_manager import apply_viewport_style

    if context and context.screen:
        apply_viewport_style(context)


def _on_context_visibility(self, context):
    from .mode_manager import is_sketchup_context
    from .tools.edit_context import sync_visibility
    if is_sketchup_context(context):
        sync_visibility(context)
        _on_style_changed(self, context)


def _on_shadows_changed(self, context):
    from .theme_manager import apply_shadows_settings

    if context:
        apply_shadows_settings(context)


def _on_unit_preset_changed(self, context):
    scene = context.scene if context else None
    if not scene:
        return
    us = scene.unit_settings
    us.system = 'METRIC' if self.unit_preset != 'INCHES' else 'IMPERIAL'
    mapping = {
        'METERS': 'METERS',
        'CENTIMETERS': 'CENTIMETERS',
        'MILLIMETERS': 'MILLIMETERS',
        'INCHES': 'INCHES',
    }
    us.length_unit = mapping.get(self.unit_preset, 'METERS')


class SKP_SceneProperties(PropertyGroup):
    """Per-scene SketchUp settings stored inside the .blend file."""

    # Active SketchUp tool identifier for UI highlighting & status bar
    active_tool: StringProperty(
        name="Active Tool",
        default="SELECT",
    )
    undo_deselect: BoolProperty(
        default=False,
        options={'HIDDEN'},
    )

    # Measurements / VCB state (live readout & typed buffer)
    vcb_label: StringProperty(
        name="VCB Label",
        default="Length",
    )
    vcb_value: StringProperty(
        name="VCB Value",
        default="",
    )
    vcb_buffer: StringProperty(
        name="VCB Input Buffer",
        default="",
    )
    vcb_hint: StringProperty(
        name="Tool Hint",
        default="L: Line | P: Push/Pull | R: Rectangle | B: Paint Bucket | Space: Select",
    )
    last_pushpull_dist: FloatProperty(
        name="Last Push/Pull Distance",
        default=0.0,
        unit='LENGTH',
    )
    last_offset_dist: FloatProperty(
        name="Last Offset Distance",
        default=0.15,
        unit='LENGTH',
    )
    circle_sides: IntProperty(
        name="Circle Sides",
        default=24,
        min=3,
        max=256,
    )
    arc_sides: IntProperty(
        name="Arc Sides",
        default=12,
        min=2,
        max=128,
    )

    # Units preset
    unit_preset: EnumProperty(
        name="Units",
        items=[
            ('METERS', "Meters (m)", "Architectural Meters"),
            ('CENTIMETERS', "Centimeters (cm)", "Interior / Furniture Centimeters"),
            ('MILLIMETERS', "Millimeters (mm)", "Woodworking / Detail Millimeters"),
            ('INCHES', "Feet / Inches", "Imperial Inches"),
        ],
        default='METERS',
        update=_on_unit_preset_changed,
    )

    # Styles (SketchUp Styles tray)
    style_preset: EnumProperty(
        name="Style",
        items=[
            ('ARCHITECTURAL', "Architectural Design", "Clean white faces, crisp dark edges, blue sky & warm ground"),
            ('SHADED_TEXTURES', "Shaded with Textures", "Material preview shading with crisp edges"),
            ('SIMPLE', "Simple Style", "Minimal light grey background with clean shading"),
            ('MONOCHROME', "Monochrome", "Default front/back face colors for checking normals"),
            ('XRAY', "X-Ray", "Semi-transparent faces to inspect hidden geometry"),
            ('WIREFRAME', "Wireframe", "Edges only"),
        ],
        default='ARCHITECTURAL',
        update=_on_style_changed,
    )
    show_edges: BoolProperty(
        name="Edges",
        description="Display dark profile edges like SketchUp",
        default=True,
        update=_on_style_changed,
    )
    show_profiles: BoolProperty(
        name="Profiles",
        description="Emphasize silhouette/cavity profile lines",
        default=True,
        update=_on_style_changed,
    )
    show_sky_ground: BoolProperty(
        name="Sky & Ground",
        description="Show SketchUp-style blue sky and warm ground gradient",
        default=True,
        update=_on_style_changed,
    )
    show_axes: BoolProperty(
        name="Model Axes",
        description="Display vivid Red/Green/Blue SketchUp axes with dashed negative axes",
        default=True,
        update=_on_style_changed,
    )
    show_guides: BoolProperty(
        name="Guides",
        description="Show Tape Measure construction guides",
        default=True,
    )
    show_back_edges: BoolProperty(
        name="Back Edges",
        description="Show occluded edges as dashed lines (K)",
        default=False,
    )
    show_xray: BoolProperty(
        name="X-Ray",
        description="Toggle X-Ray face transparency",
        default=False,
        update=_on_style_changed,
    )
    hide_rest_of_model: BoolProperty(
        name="Hide Rest of Model",
        description="Hide inactive objects while editing a Group or Component (SketchUp InactiveHidden)",
        default=False,
        update=_on_context_visibility,
    )
    hide_similar_components: BoolProperty(
        name="Hide Similar Components",
        description="Hide other instances sharing the active component mesh",
        default=False,
        update=_on_context_visibility,
    )
    fade_rest_of_model: FloatProperty(
        name="Fade Rest of Model",
        description="Fade factor for inactive objects during Group/Component edit (SketchUp InactiveFade = 0.25)",
        default=0.25,
        min=0.0,
        max=1.0,
        subtype='FACTOR',
        update=_on_style_changed,
    )
    sky_color: FloatVectorProperty(
        name="Sky Color",
        subtype='COLOR_GAMMA',
        size=3,
        min=0.0,
        max=1.0,
        default=(0.74, 0.85, 0.94),
        update=_on_style_changed,
    )
    ground_color: FloatVectorProperty(
        name="Ground Color",
        subtype='COLOR_GAMMA',
        size=3,
        min=0.0,
        max=1.0,
        default=(0.84, 0.86, 0.82),
        update=_on_style_changed,
    )

    # Shadows (SketchUp Shadows tray)
    shadows_enabled: BoolProperty(
        name="Show Shadows",
        description="Display real-time sun shadows in the 3D viewport",
        default=False,
        update=_on_shadows_changed,
    )
    shadow_time_of_day: FloatProperty(
        name="Time",
        description="Solar time of day (hours)",
        default=13.5,
        min=5.0,
        max=19.5,
        update=_on_shadows_changed,
    )
    shadow_month: IntProperty(
        name="Month",
        description="Month of year (1-12) affecting sun elevation",
        default=6,
        min=1,
        max=12,
        update=_on_shadows_changed,
    )
    shadow_lightness: FloatProperty(
        name="Light",
        description="Sunlit surface brightness (SketchUp Light slider)",
        default=0.75,
        min=0.10,
        max=1.0,
        update=_on_shadows_changed,
    )
    shadow_intensity: FloatProperty(
        name="Darkness",
        description="Cast shadow darkness (SketchUp Dark slider)",
        default=0.45,
        min=0.05,
        max=1.0,
        update=_on_shadows_changed,
    )

    # Materials Tray
    active_material: PointerProperty(
        name="Active Material",
        type=bpy.types.Material,
    )
    paint_color: FloatVectorProperty(
        name="Quick Color",
        subtype='COLOR',
        size=4,
        min=0.0,
        max=1.0,
        default=(0.85, 0.83, 0.78, 1.0),
    )
    new_material_name: StringProperty(
        name="New Material",
        default="Material",
    )

    # Tags (Collections) Tray
    new_tag_name: StringProperty(
        name="New Tag",
        default="Tag",
    )

    # Soften Edges Tray
    soften_angle: FloatProperty(
        name="Angle Between Normals",
        subtype='ANGLE',
        default=0.349066,  # 20 degrees
        min=0.0,
        max=3.141593,
    )

    # Default Tray collapsible sections
    tray_entity_info: BoolProperty(name="Entity Info", default=True)
    tray_materials: BoolProperty(name="Materials", default=True)
    tray_tags: BoolProperty(name="Tags", default=True)
    tray_outliner: BoolProperty(name="Outliner", default=False)
    tray_styles: BoolProperty(name="Styles", default=False)
    tray_shadows: BoolProperty(name="Shadows", default=False)
    tray_soften: BoolProperty(name="Soften Edges", default=False)
    tray_scenes: BoolProperty(name="Scenes / Views", default=True)


class SKP_WindowManagerProperties(PropertyGroup):
    """Session-level SketchUp mode state."""

    sketchup_mode: BoolProperty(
        name="SketchUp Mode",
        description="Enable SketchUp interface, light theme, and conflict-free SketchUp keymaps",
        default=False,
    )
    auto_switch_workspace: BoolProperty(
        name="Auto-Switch with Workspace",
        description="Automatically enable SketchUp Mode on 'SketchUp' workspace and restore Blender Mode on other workspaces",
        default=True,
    )
    show_vcb_overlay: BoolProperty(
        name="Inference HUD",
        description="Display snap markers and cursor hints",
        default=True,
    )
    viewport_snapshot_json: StringProperty(
        name="Viewport Snapshot",
        default="",
    )
    previous_workspace_name: StringProperty(
        name="Previous Workspace",
        default="Layout",
    )


CLASSES = (
    SKP_SceneProperties,
    SKP_WindowManagerProperties,
)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Scene.skp = PointerProperty(type=SKP_SceneProperties)
    bpy.types.WindowManager.skp = PointerProperty(type=SKP_WindowManagerProperties)


def unregister():
    if hasattr(bpy.types.WindowManager, "skp"):
        del bpy.types.WindowManager.skp
    if hasattr(bpy.types.Scene, "skp"):
        del bpy.types.Scene.skp
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
