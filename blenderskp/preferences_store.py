"""Isolated local preferences for BlenderSKP (stored outside Blender native preferences)."""

from __future__ import annotations

import copy
import json
import os
from pathlib import Path

import bpy

DEFAULT_PREFERENCES = {
    "version": 1,
    "accessibility": {
        "show_axes": True,
        "show_inferences": True,
        "axis_x_color": [0.88, 0.14, 0.14],
        "axis_y_color": [0.18, 0.72, 0.22],
        "axis_z_color": [0.16, 0.42, 0.90],
        "inference_color": [0.00, 0.55, 0.85],
    },
    "workspace": {
        "large_tool_buttons": False,
    },
    "shortcuts": {},
}


def prefs_path(path: str | Path | None = None) -> Path:
    """Return the isolated JSON path for BlenderSKP local preferences."""
    if path is not None:
        return Path(path)
    override = os.environ.get("BLENDERSKP_PREFS_PATH")
    if override:
        return Path(override)
    try:
        base = Path(bpy.utils.extension_path_user("blenderskp", create=True))
    except Exception:
        base = Path(bpy.utils.user_resource('CONFIG', path="blenderskp", create=True))
    return base / "preferences.json"


def _merge_defaults(raw: object) -> dict:
    data = copy.deepcopy(DEFAULT_PREFERENCES)
    if not isinstance(raw, dict):
        return data
    for section in ("accessibility", "workspace"):
        src = raw.get(section)
        if isinstance(src, dict):
            for key, default_val in data[section].items():
                if key in src:
                    val = src[key]
                    if isinstance(default_val, bool):
                        data[section][key] = bool(val)
                    elif isinstance(default_val, list) and isinstance(val, (list, tuple)) and len(val) == 3:
                        data[section][key] = [max(0.0, min(1.0, float(c))) for c in val]
    shortcuts = raw.get("shortcuts")
    if isinstance(shortcuts, dict):
        cleaned = {}
        for cmd, entry in shortcuts.items():
            if isinstance(cmd, str) and isinstance(entry, dict) and isinstance(entry.get("key"), str):
                cleaned[cmd] = {
                    "key": entry["key"].upper(),
                    "shift": bool(entry.get("shift", False)),
                    "ctrl": bool(entry.get("ctrl", False)),
                    "alt": bool(entry.get("alt", False)),
                }
        data["shortcuts"] = cleaned
    return data


def load(path: str | Path | None = None) -> dict:
    """Load local BlenderSKP preferences, falling back to defaults on missing/invalid files."""
    target = prefs_path(path)
    if not target.is_file():
        return copy.deepcopy(DEFAULT_PREFERENCES)
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
    except Exception:
        return copy.deepcopy(DEFAULT_PREFERENCES)
    return _merge_defaults(raw)


def save(data: dict, path: str | Path | None = None) -> Path:
    """Persist local BlenderSKP preferences without touching Blender's native preferences."""
    target = prefs_path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    normalized = _merge_defaults(data)
    target.write_text(json.dumps(normalized, indent=2, sort_keys=True), encoding="utf-8")
    return target


def reset_section(data: dict, section: str) -> dict:
    """Return a copy of data with the requested section (or 'all') restored to defaults."""
    updated = _merge_defaults(data)
    if section == "all":
        return copy.deepcopy(DEFAULT_PREFERENCES)
    if section in ("accessibility", "workspace", "shortcuts"):
        updated[section] = copy.deepcopy(DEFAULT_PREFERENCES[section])
    return updated


def apply_to_context(context, data: dict | None = None, path: str | Path | None = None,
                     reinstall_keymaps: bool = True) -> dict:
    """Apply local BlenderSKP preferences to active BlenderSKP state and keymaps."""
    prefs = _merge_defaults(data) if data is not None else load(path)
    wm = getattr(context, "window_manager", None) if context else None
    if wm and hasattr(wm, "skp"):
        show_inf = bool(prefs["accessibility"]["show_inferences"])
        if wm.skp.show_vcb_overlay != show_inf:
            wm.skp.show_vcb_overlay = show_inf
    scene = getattr(context, "scene", None) if context else None
    if scene and hasattr(scene, "skp"):
        show_axes = bool(prefs["accessibility"]["show_axes"])
        if scene.skp.show_axes != show_axes:
            scene.skp.show_axes = show_axes
    from . import keymap_manager
    if reinstall_keymaps:
        keymap_manager.refresh_shortcuts(prefs["shortcuts"])
    else:
        keymap_manager.rebuild_targets(prefs["shortcuts"])
    if wm:
        for window in getattr(wm, "windows", ()):
            screen = getattr(window, "screen", None)
            if screen:
                for area in screen.areas:
                    if area.type == 'VIEW_3D':
                        area.tag_redraw()
    return prefs
