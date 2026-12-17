"""SketchUp styling confined to the current viewport. Blender themes are global."""

from __future__ import annotations

import json
import math
from typing import Any

import bpy
from mathutils import Matrix, Vector


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _to_json_val(val):
    if isinstance(val, (bool, int, float, str)):
        return val
    if hasattr(val, "__len__"):
        return [float(c) for c in val]
    return val


_SHADING_ATTRS = (
    "type",
    "light",
    "studio_light",
    "use_scene_lights",
    "use_scene_world",
    "studiolight_intensity",
    "studiolight_background_alpha",
    "studiolight_rotate_z",
    "use_studiolight_view_rotation",
    "color_type",
    "single_color",
    "background_type",
    "background_color",
    "show_xray_wireframe",
    "show_backface_culling",
    "show_specular_highlight",
    "show_xray",
    "xray_alpha",
    "show_cavity",
    "cavity_type",
    "cavity_ridge_factor",
    "cavity_valley_factor",
    "curvature_ridge_factor",
    "curvature_valley_factor",
    "show_object_outline",
    "object_outline_color",
    "show_shadows",
    "shadow_intensity",
)

_OVERLAY_ATTRS = (
    "show_wireframes",
    "show_extras",
    "show_text",
    "show_stats",
    "wireframe_threshold",
    "wireframe_opacity",
    "show_floor",
    "show_axis_x",
    "show_axis_y",
    "show_axis_z",
    "show_cursor",
    "show_relationship_lines",
    "show_object_origins",
    "show_face_orientation",
    "show_faces",
    "show_outline_selected",
    "show_fade_inactive",
    "fade_inactive_alpha",
)

_REGION_ATTRS = (
    "show_gizmo",
    "show_region_header",
    "show_region_toolbar",
    "show_region_tool_header",
    "show_region_ui",
)

_CAMERA_ATTRS = (
    "lens",
    "clip_start",
    "clip_end",
)

_INPUT_PREF_ATTRS = (
    "use_zoom_to_mouse",
    "use_mouse_depth_navigate",
    "view_rotate_method",
)


def _target_screens(context: bpy.types.Context, screens_override=None) -> list[bpy.types.Screen]:
    if screens_override is not None:
        return [s for s in screens_override if s is not None]
    if context and context.screen:
        return [context.screen]
    return list(bpy.data.screens)


_SAVED_USER_WORLDS: dict[str, str] = {}
_SKP_SHADOW_WORLD_NAME = "SKP_ShadowWorld"
# Session IDs survive renaming and do not hold references to removed RNA data.
_shadow_world_uid = None
_sun_states = {}


def _get_or_create_shadow_world(ambient_strength: float = 0.72) -> bpy.types.World:
    """Return a clean procedural hemisphere World with ``use_sun_shadow = False``.

    Replaces ``studio.exr`` while Display Shadows is ON so EEVEE Next NEVER extracts
    a second phantom HDRI sun shadow alongside ``SKP_Sun``.
    """
    global _shadow_world_uid
    # Never rebuild a user's node tree just because its name matches ours.
    world = next((w for w in bpy.data.worlds if w.session_uid == _shadow_world_uid), None)
    if world is None:
        world = bpy.data.worlds.new(_SKP_SHADOW_WORLD_NAME)
        _shadow_world_uid = world.session_uid
    world["skp_managed_world"] = True
    if hasattr(world, "use_sun_shadow"):
        world.use_sun_shadow = False
    if world.node_tree is None:
        world.use_nodes = True

    nt = world.node_tree
    bg = nt.nodes.get("SKP_AmbientBG")
    if bg is None:
        nt.nodes.clear()
        n_tc = nt.nodes.new("ShaderNodeTexCoord")
        n_sep = nt.nodes.new("ShaderNodeSeparateXYZ")
        n_map = nt.nodes.new("ShaderNodeMapRange")
        n_map.clamp = True
        n_map.inputs["From Min"].default_value = -0.35
        n_map.inputs["From Max"].default_value = 0.85
        n_map.inputs["To Min"].default_value = 0.0
        n_map.inputs["To Max"].default_value = 1.0

        n_mix = nt.nodes.new("ShaderNodeMix")
        n_mix.data_type = 'RGBA'
        n_mix.inputs[6].default_value = (0.76, 0.78, 0.76, 1.0)  # Gentle ground bounce
        n_mix.inputs[7].default_value = (0.94, 0.96, 1.00, 1.0)  # Clean neutral-cool sky fill

        bg = nt.nodes.new("ShaderNodeBackground")
        bg.name = "SKP_AmbientBG"
        out = nt.nodes.new("ShaderNodeOutputWorld")

        nt.links.new(n_tc.outputs["Generated"], n_sep.inputs["Vector"])
        nt.links.new(n_sep.outputs["Z"], n_map.inputs["Value"])
        nt.links.new(n_map.outputs["Result"], n_mix.inputs[0])
        nt.links.new(n_mix.outputs[2], bg.inputs["Color"])
        nt.links.new(bg.outputs["Background"], out.inputs["Surface"])

    bg.inputs["Strength"].default_value = float(ambient_strength)
    return world


def _ensure_managed_sun(scene: bpy.types.Scene) -> bpy.types.Object:
    """Find or create the single BlenderSKP-managed architectural sun light."""
    sun = next(
        (
            o for o in scene.objects
            if o.type == 'LIGHT' and o.data and o.data.type == 'SUN' and o.get("skp_managed_sun") is True
        ),
        None,
    )
    created = sun is None
    if created:
        sun_data = bpy.data.lights.new("SKP_Sun", type='SUN')
        sun_data.energy = 1.8
        sun_data.angle = math.radians(0.4)
        sun_data.use_shadow = True
        sun = bpy.data.objects.new("SKP_Sun", sun_data)
        sun["skp_managed_sun"] = True
        scene.collection.objects.link(sun)
    if sun.session_uid not in _sun_states:
        _sun_states[sun.session_uid] = (
            scene.session_uid, sun.data.session_uid, created, tuple(sun.rotation_euler),
            sun.data.energy, sun.data.angle, sun.data.use_shadow,
        )
    return sun


def _restore_suns(scene=None):
    """Undo only changes made to lights during this mode session."""
    for uid, state in list(_sun_states.items()):
        scene_uid, data_uid, created, rotation, energy, angle, shadows = state
        if scene and scene.session_uid != scene_uid:
            continue
        del _sun_states[uid]
        sun = next((o for o in bpy.data.objects if o.session_uid == uid), None)
        if not sun or not sun.data or sun.data.session_uid != data_uid:
            continue
        light = sun.data
        if created:
            owner = next((s for s in bpy.data.scenes if s.session_uid == scene_uid), None)
            if owner and sun.name in owner.collection.objects:
                owner.collection.objects.unlink(sun)
                if not sun.users:
                    bpy.data.objects.remove(sun)
                if not light.users:
                    bpy.data.lights.remove(light)
        else:
            sun.rotation_euler = rotation
            light.energy, light.angle, light.use_shadow = energy, angle, shadows


def _release_shadow_world():
    global _shadow_world_uid
    world = next((w for w in bpy.data.worlds if w.session_uid == _shadow_world_uid), None)
    if world and not world.users:
        bpy.data.worlds.remove(world)
    _shadow_world_uid = None


def _restore_user_world(scene: bpy.types.Scene) -> None:
    """Restore the user's original scene.world when SketchUp shadow world is no longer active."""
    if scene.world is not None and scene.world.get("skp_managed_world") is True:
        orig_name = _SAVED_USER_WORLDS.get(scene.name, "")
        scene.world = bpy.data.worlds.get(orig_name) if orig_name else None


def snapshot_viewports(context: bpy.types.Context, screens_override=None, existing_json: str = "") -> str:
    """Capture exact shading, overlay, region, EEVEE, world, and scene display light direction state.

    When ``existing_json`` is provided, preserves previously captured screens/areas
    and only appends newly targeted screens (useful for multi-window transitions).
    """
    data: dict[str, Any] = {
        "scene_light_directions": {},
        "scene_tool_settings": {},
        "scene_eevee": {},
        "scene_worlds": {},
        "input_prefs": {},
        "viewports": [],
    }
    if existing_json:
        try:
            loaded = json.loads(existing_json)
            if isinstance(loaded, dict):
                data["scene_light_directions"] = dict(loaded.get("scene_light_directions", {}))
                data["scene_tool_settings"] = dict(loaded.get("scene_tool_settings", {}))
                data["scene_eevee"] = dict(loaded.get("scene_eevee", {}))
                data["scene_worlds"] = dict(loaded.get("scene_worlds", {}))
                data["input_prefs"] = dict(loaded.get("input_prefs", {}))
                data["viewports"] = list(loaded.get("viewports", []))
        except Exception:
            pass

    if not data["input_prefs"] and context and hasattr(context, "preferences"):
        inp = context.preferences.inputs
        for attr in _INPUT_PREF_ATTRS:
            if hasattr(inp, attr):
                data["input_prefs"][attr] = _to_json_val(getattr(inp, attr))

    existing_keys = {(vp.get("screen"), vp.get("area_idx")) for vp in data["viewports"]}
    scene = context.scene if context else None
    if scene and len(context.window_manager.windows) == 1 and hasattr(scene.display, "light_direction"):
        data["scene_light_directions"].setdefault(scene.name, _to_json_val(scene.display.light_direction))
    if (scene and len(context.window_manager.windows) == 1 and hasattr(scene, "tool_settings")
            and scene.name not in data["scene_tool_settings"]):
        ts = scene.tool_settings
        data["scene_tool_settings"][scene.name] = {
            "use_mesh_automerge": bool(getattr(ts, "use_mesh_automerge", False)),
            "use_mesh_automerge_and_split": bool(getattr(ts, "use_mesh_automerge_and_split", False)),
        }
    if (scene and len(context.window_manager.windows) == 1 and hasattr(scene, "eevee")
            and scene.name not in data["scene_eevee"]):
        ee = scene.eevee
        data["scene_eevee"][scene.name] = {
            "use_shadows": bool(getattr(ee, "use_shadows", True)),
            "use_fast_gi": bool(getattr(ee, "use_fast_gi", True)),
        }
    if scene and len(context.window_manager.windows) == 1 and scene.name not in data["scene_worlds"]:
        w = scene.world
        w_name = w.name if (w is not None and not w.get("skp_managed_world")) else ""
        data["scene_worlds"][scene.name] = w_name
        _SAVED_USER_WORLDS[scene.name] = w_name

    for screen in _target_screens(context, screens_override):
        for area_idx, area in enumerate(screen.areas):
            if area.type != 'VIEW_3D':
                continue
            if (screen.name, area_idx) in existing_keys:
                continue
            v3d = area.spaces.active
            vp = {
                "screen": screen.name,
                "area_idx": area_idx,
                "shading": {},
                "overlay": {},
                "regions": {},
                "camera": {},
            }
            for attr in _SHADING_ATTRS:
                if attr == "studio_light" and v3d.shading.type not in {'SOLID', 'MATERIAL'}:
                    continue
                if hasattr(v3d.shading, attr):
                    try:
                        val = getattr(v3d.shading, attr)
                        if attr == "studio_light" and not val:
                            continue
                        vp["shading"][attr] = _to_json_val(val)
                    except Exception:
                        pass
            for attr in _OVERLAY_ATTRS:
                if hasattr(v3d.overlay, attr):
                    try:
                        vp["overlay"][attr] = _to_json_val(getattr(v3d.overlay, attr))
                    except Exception:
                        pass
            for attr in _REGION_ATTRS:
                if hasattr(v3d, attr):
                    vp["regions"][attr] = bool(getattr(v3d, attr))
            for attr in _CAMERA_ATTRS:
                if hasattr(v3d, attr):
                    vp["camera"][attr] = float(getattr(v3d, attr))
            data["viewports"].append(vp)
            existing_keys.add((screen.name, area_idx))

    return json.dumps(data)


def restore_viewports_from_snapshot(context: bpy.types.Context, snap_json: str) -> bool:
    """Restore exact per-viewport shading/overlay/region state & scene display light direction."""
    if not snap_json:
        return False
    try:
        data = json.loads(snap_json)
    except Exception:
        return False

    for sc_name, ldir in data.get("scene_light_directions", {}).items():
        sc = bpy.data.scenes.get(sc_name)
        if sc and hasattr(sc.display, "light_direction"):
            try:
                sc.display.light_direction = Vector(ldir)
            except Exception:
                pass

    for sc_name, ts_data in data.get("scene_tool_settings", {}).items():
        sc = bpy.data.scenes.get(sc_name)
        if sc and hasattr(sc, "tool_settings"):
            for attr, val in ts_data.items():
                if hasattr(sc.tool_settings, attr):
                    try:
                        setattr(sc.tool_settings, attr, bool(val))
                    except Exception:
                        pass

    for sc_name, ee_data in data.get("scene_eevee", {}).items():
        sc = bpy.data.scenes.get(sc_name)
        if sc and hasattr(sc, "eevee"):
            for attr, val in ee_data.items():
                if hasattr(sc.eevee, attr):
                    try:
                        setattr(sc.eevee, attr, bool(val))
                    except Exception:
                        pass

    for sc_name, w_name in data.get("scene_worlds", {}).items():
        sc = bpy.data.scenes.get(sc_name)
        if sc:
            try:
                sc.world = bpy.data.worlds.get(w_name) if w_name else None
            except Exception:
                pass
        _SAVED_USER_WORLDS.pop(sc_name, None)

    _restore_suns()
    _release_shadow_world()

    inp_data = data.get("input_prefs", {})
    if inp_data and context and hasattr(context, "preferences"):
        inp = context.preferences.inputs
        for attr, val in inp_data.items():
            if hasattr(inp, attr):
                try:
                    setattr(inp, attr, val)
                except Exception:
                    pass

    for vp in data.get("viewports", []):
        screen = bpy.data.screens.get(vp.get("screen", ""))
        if not screen:
            continue
        idx = vp.get("area_idx", -1)
        if idx < 0 or idx >= len(screen.areas):
            continue
        area = screen.areas[idx]
        if area.type != 'VIEW_3D':
            continue
        v3d = area.spaces.active

        # Restore shading.type first so mode-dependent attributes accept values cleanly
        sh_data = vp.get("shading", {})
        if "type" in sh_data:
            try:
                v3d.shading.type = sh_data["type"]
            except Exception:
                pass
        for attr, val in sh_data.items():
            if attr == "type" or not hasattr(v3d.shading, attr):
                continue
            if attr == "studio_light" and v3d.shading.type not in {'SOLID', 'MATERIAL'}:
                continue
            try:
                setattr(v3d.shading, attr, val)
            except Exception:
                pass

        for attr, val in vp.get("overlay", {}).items():
            if hasattr(v3d.overlay, attr):
                try:
                    setattr(v3d.overlay, attr, val)
                except Exception:
                    pass

        for attr, val in vp.get("regions", {}).items():
            if hasattr(v3d, attr):
                try:
                    setattr(v3d, attr, val)
                except Exception:
                    pass

        for attr, val in vp.get("camera", {}).items():
            if hasattr(v3d, attr):
                try:
                    setattr(v3d, attr, float(val))
                except Exception:
                    pass

        area.tag_redraw()

    return True


# ---------------------------------------------------------------------------
# Draw a distant backdrop behind the geometry without touching global themes.
# The projection of the horizontal plane follows pitch as the view orbits.

_background_handle = None


def _draw_sky():
    import gpu
    from gpu_extras.batch import batch_for_shader
    from .mode_manager import is_sketchup_context

    ctx = bpy.context
    if not is_sketchup_context(ctx):
        return
    skp = ctx.scene.skp
    view = ctx.region_data
    sh_type = ctx.space_data.shading.type
    if not view or sh_type not in {'SOLID', 'MATERIAL'}:
        return

    shader = gpu.shader.from_builtin('SMOOTH_COLOR')
    use_sky_ground = skp.show_sky_ground and skp.style_preset not in {'SIMPLE', 'MONOCHROME'}
    ground_rgb = tuple(skp.ground_color) if use_sky_ground else (0.93, 0.94, 0.92)
    ground_bot = (*ground_rgb, 1.0)
    # Subtle atmospheric horizon lighten on ground so looking downward feels bright & spatial like SketchUp 2021
    ground_top = tuple(min(1.0, c * 0.92 + 0.08) for c in ground_rgb) + (1.0,)
    draw_sky_grad = (use_sky_ground and view.is_perspective and view.view_perspective != 'CAMERA')

    if not draw_sky_grad and sh_type != 'MATERIAL':
        return

    height = 2.0
    slope = 0.0
    if draw_sky_grad:
        # A ray parallel to world XY has zero Z in world space.
        up = view.view_matrix.to_3x3() @ Vector((0, 0, 1))
        if abs(up.y) >= 1e-4:
            proj = view.window_matrix
            height = proj[1][1] * up.z / up.y
            slope = -proj[1][1] * up.x / (proj[0][0] * up.y)

    sky = (*skp.sky_color, 1.0)
    horizon = tuple(min(1.0, 0.55 + c * 0.45) for c in skp.sky_color) + (1.0,)
    depth = gpu.state.depth_test_get()
    try:
        with gpu.matrix.push_pop(), gpu.matrix.push_pop_projection():
            gpu.matrix.load_identity()
            gpu.matrix.load_projection_matrix(Matrix.Identity(4))
            gpu.state.depth_test_set('LESS_EQUAL')
            # In MATERIAL (EEVEE Preview), background_color is ignored so draw full ground backdrop at z=1
            if sh_type == 'MATERIAL':
                g_pos = [(-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1)]
                batch_g = batch_for_shader(shader, 'TRI_FAN', {"pos": g_pos, "color": [ground_bot, ground_bot, ground_top, ground_top]})
                batch_g.draw(shader)
            if draw_sky_grad and height - abs(slope) < 1:
                positions = [(-1, height - slope, 1), (1, height + slope, 1), (1, 1, 1), (-1, 1, 1)]
                batch = batch_for_shader(shader, 'TRI_FAN', {"pos": positions, "color": [horizon, horizon, sky, sky]})
                batch.draw(shader)
    finally:
        gpu.state.depth_test_set(depth)


def register():
    global _background_handle
    if not bpy.app.background and _background_handle is None:
        _background_handle = bpy.types.SpaceView3D.draw_handler_add(_draw_sky, (), 'WINDOW', 'POST_VIEW')


def unregister():
    global _background_handle
    if _background_handle is not None:
        bpy.types.SpaceView3D.draw_handler_remove(_background_handle, 'WINDOW')
        _background_handle = None


def apply_viewport_style(context: bpy.types.Context, screens_override=None):
    """Apply SketchUp Styles tray settings to targeted 3D Viewports."""
    from .mode_manager import is_sketchup_context
    if screens_override is None and not is_sketchup_context(context):
        return
    if not context or not context.scene or not hasattr(context.scene, "skp"):
        return
    skp = context.scene.skp
    wm = context.window_manager
    if not wm or not hasattr(wm, "skp") or not wm.skp.sketchup_mode:
        return

    if len(wm.windows) == 1 and hasattr(context.scene, "tool_settings") and screens_override is not None:
        ts = context.scene.tool_settings
        if hasattr(ts, "use_mesh_automerge"):
            ts.use_mesh_automerge = True
        if hasattr(ts, "use_mesh_automerge_and_split"):
            ts.use_mesh_automerge_and_split = True

    # SketchUp 2021 navigation input prefs (in-memory only, restored losslessly on exit!)
    if hasattr(context, "preferences"):
        inp = context.preferences.inputs
        if hasattr(inp, "use_zoom_to_mouse"):
            inp.use_zoom_to_mouse = True
        if hasattr(inp, "use_mouse_depth_navigate"):
            inp.use_mouse_depth_navigate = True
        if hasattr(inp, "view_rotate_method"):
            inp.view_rotate_method = 'TURNTABLE'

    from .tools.tool_navigation import SKP_DEFAULT_LENS_MM, update_dynamic_clip

    for screen in _target_screens(context, screens_override):
        for area in screen.areas:
            if area.type != 'VIEW_3D':
                continue
            v3d = area.spaces.active
            sh = v3d.shading
            ov = v3d.overlay

            # SketchUp 2021 camera lens (35 deg vertical FOV = 57.09mm) & dynamic auto-clip
            if abs(v3d.lens - 50.0) < 0.1 or abs(v3d.lens - 35.0) < 0.1:
                v3d.lens = SKP_DEFAULT_LENS_MM
            if v3d.region_3d is not None:
                update_dynamic_clip(context, space=v3d, rv3d=v3d.region_3d)
            else:
                v3d.clip_start = 0.05
                v3d.clip_end = 5000.0

            sh.background_type = 'VIEWPORT'
            sh.background_color = (tuple(skp.ground_color) if skp.show_sky_ground and skp.style_preset not in {'SIMPLE', 'MONOCHROME'}
                                   else (0.93, 0.94, 0.92))
            sh.show_backface_culling = False
            sh.show_specular_highlight = False

            preset = skp.style_preset
            from .materials import set_monochrome_mode
            set_monochrome_mode(preset == 'MONOCHROME')

            if preset == 'WIREFRAME':
                sh.type = 'WIREFRAME'
                sh.show_xray_wireframe = True
            elif preset == 'XRAY':
                sh.type = 'SOLID'
                sh.light = 'STUDIO'
                try:
                    sh.studio_light = 'outdoor.sl'
                except Exception:
                    pass
                sh.color_type = 'MATERIAL'
            else:
                # SketchUp-faithful two-sided Material Preview / EEVEE (evaluates SKP_TwoSided Backfacing
                # & SKP_Monochrome without Workbench's harsh blue/red face orientation overlay!)
                sh.type = 'MATERIAL'
                if hasattr(sh, "studio_light"):
                    try:
                        sh.studio_light = 'studio.exr'
                    except Exception:
                        pass
                if hasattr(sh, "use_studiolight_view_rotation"):
                    sh.use_studiolight_view_rotation = True
                if hasattr(sh, "studiolight_intensity"):
                    sh.studiolight_intensity = 1.0
                if hasattr(sh, "studiolight_background_alpha"):
                    sh.studiolight_background_alpha = 0.0
                # Shadow world & lights are configured cleanly below via apply_shadows_settings()
                if hasattr(sh, "use_scene_world"):
                    sh.use_scene_world = bool(skp.shadows_enabled)
                if hasattr(sh, "use_scene_lights"):
                    sh.use_scene_lights = bool(skp.shadows_enabled)

            is_xray = (preset == 'XRAY') or skp.show_xray
            sh.show_xray = is_xray
            sh.xray_alpha = 0.55 if is_xray else 1.0

            # Custom SketchUp GPU edge renderer in vcb.py draws crisp #000000 edges & 2px profiles
            # while 100% hiding artificial skp_bridge_edge == 1 seams & soft+smooth edges.
            ov.show_wireframes = False

            sh.show_cavity = skp.show_profiles
            if skp.show_profiles:
                sh.cavity_type = 'BOTH'
                sh.cavity_ridge_factor = 0.65
                sh.cavity_valley_factor = 1.25
                sh.curvature_ridge_factor = 0.35
                sh.curvature_valley_factor = 0.65

            sh.show_object_outline = skp.show_profiles
            sh.object_outline_color = (0.08, 0.08, 0.08)

            ov.show_floor = False
            ov.show_axis_x = False
            ov.show_axis_y = False
            ov.show_axis_z = False
            ov.show_cursor = False
            ov.show_relationship_lines = False
            ov.show_object_origins = False
            ov.show_face_orientation = False
            # Replace Blender's orange selection outline & orange face tint with authentic
            # SketchUp 2027 GPU #0001FF stipple, #0001FF edges, and #0001FF/#FF0000 3D bbox!
            if hasattr(ov, "show_outline_selected"):
                ov.show_outline_selected = False
            if hasattr(ov, "show_faces"):
                ov.show_faces = False
            # Authentic SketchUp Group/Component Edit context fade (InactiveFade = 0.25, Hide Rest = 1.0)
            if hasattr(ov, "show_fade_inactive"):
                ov.show_fade_inactive = True
            if hasattr(ov, "fade_inactive_alpha"):
                ov.fade_inactive_alpha = 1.0 if skp.hide_rest_of_model else float(skp.fade_rest_of_model)

            sh.show_shadows = skp.shadows_enabled
            sh.shadow_intensity = skp.shadow_intensity

            area.tag_redraw()

    # Keep EEVEE shadows, SKP_ShadowWorld, and SKP_Sun strictly synchronized with style changes
    apply_shadows_settings(context, screens_override=screens_override)


def apply_shadows_settings(context: bpy.types.Context, screens_override=None):
    """Synchronize SketchUp Shadows (OFF = 0 cast shadows; ON = single SKP_Sun + SKP_ShadowWorld)."""
    from .mode_manager import is_sketchup_context
    if screens_override is None and not is_sketchup_context(context):
        return
    if not context or not context.scene or not hasattr(context.scene, "skp"):
        return
    wm = context.window_manager
    if not wm or not hasattr(wm, "skp") or not wm.skp.sketchup_mode:
        return
    scene = context.scene
    skp = scene.skp

    hour_angle = (skp.shadow_time_of_day - 12.0) * 15.0
    season_factor = math.cos((skp.shadow_month - 6) * math.pi / 6.0)
    elevation_deg = max(8.0, min(78.0, 48.0 + 22.0 * season_factor - abs(hour_angle) * 0.32))
    azimuth_deg = 180.0 + hour_angle * 1.15

    elev = math.radians(elevation_deg)
    azim = math.radians(azimuth_deg)
    light_dir = Vector((
        math.cos(elev) * math.sin(azim),
        math.cos(elev) * math.cos(azim),
        math.sin(elev),
    )).normalized()

    dark = float(getattr(skp, "shadow_intensity", 0.45))
    light = float(getattr(skp, "shadow_lightness", 0.75))
    ambient_strength = max(0.14, (0.28 + 1.15 * light) * (1.0 - 0.74 * dark))
    sun_energy = max(0.35, (0.75 + 3.20 * light) * (0.30 + 1.25 * dark))

    single_window = (len(wm.windows) == 1)
    if single_window and hasattr(scene.display, "light_direction"):
        scene.display.light_direction = light_dir

    if single_window:
        if skp.shadows_enabled:
            # Record user's non-managed world before switching to SKP_ShadowWorld
            if scene.name not in _SAVED_USER_WORLDS:
                cur_w = scene.world
                _SAVED_USER_WORLDS[scene.name] = (
                    cur_w.name if (cur_w is not None and not cur_w.get("skp_managed_world")) else ""
                )
            shadow_world = _get_or_create_shadow_world(ambient_strength=ambient_strength)
            if scene.world != shadow_world:
                scene.world = shadow_world

            sun = _ensure_managed_sun(scene)
            rot_quat = (-light_dir).to_track_quat('-Z', 'Y')
            sun.rotation_euler = rot_quat.to_euler()
            sun.data.energy = sun_energy
            sun.data.angle = math.radians(0.4)
            sun.data.use_shadow = True

            if hasattr(scene, "eevee"):
                if hasattr(scene.eevee, "use_shadows"):
                    scene.eevee.use_shadows = True
                if hasattr(scene.eevee, "use_fast_gi"):
                    scene.eevee.use_fast_gi = False
        else:
            # Shadows OFF: disable EEVEE cast shadows & Fast GI so studio.exr NEVER casts a phantom shadow!
            _restore_user_world(scene)
            _restore_suns(scene)
            if hasattr(scene, "eevee"):
                if hasattr(scene.eevee, "use_shadows"):
                    scene.eevee.use_shadows = False
                if hasattr(scene.eevee, "use_fast_gi"):
                    scene.eevee.use_fast_gi = False

    for screen in _target_screens(context, screens_override):
        for area in screen.areas:
            if area.type == 'VIEW_3D':
                sh = area.spaces.active.shading
                sh.show_shadows = skp.shadows_enabled
                sh.shadow_intensity = skp.shadow_intensity
                if sh.type == 'MATERIAL':
                    if hasattr(sh, "use_scene_world"):
                        sh.use_scene_world = bool(skp.shadows_enabled)
                    if hasattr(sh, "use_scene_lights"):
                        sh.use_scene_lights = bool(skp.shadows_enabled)
                    if not skp.shadows_enabled and hasattr(sh, "use_studiolight_view_rotation"):
                        sh.use_studiolight_view_rotation = True
                area.tag_redraw()
