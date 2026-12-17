#!/usr/bin/env python3
"""Install BlenderSKP Extension + Application Template into local Blender 5.3 (Flatpak or native)."""

from __future__ import annotations

import shutil
import zipfile
from pathlib import Path

if __package__:
    from .package_extension import build_zip
else:
    from package_extension import build_zip


def detect_blender_config_base() -> Path:
    candidates = [
        Path.home() / ".var/app/org.blender.Blender/config/blender/5.3",
        Path.home() / ".config/blender/5.3",
        Path.home() / ".var/app/org.blender.Blender/config/blender/5.2",
        Path.home() / ".config/blender/5.2",
    ]
    for c in candidates:
        if c.exists():
            return c
    return candidates[0]


def install():
    package = build_zip()
    base = detect_blender_config_base()
    ext_dest = base / "extensions" / "user_default" / "blenderskp"
    tpl_dest = base / "scripts" / "startup" / "bl_app_templates_user" / "BlenderSKP"

    print(f"Target Blender config: {base}")

    # 1. Install Extension into extensions/user_default/blenderskp
    if ext_dest.exists():
        shutil.rmtree(ext_dest)
    ext_dest.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(package) as archive:
        archive.extractall(ext_dest)
    print(f"[OK] Installed Extension -> {ext_dest}")

    # 2. Install Application Template into scripts/startup/bl_app_templates_user/BlenderSKP
    tpl_dest.mkdir(parents=True, exist_ok=True)
    for fname in ("__init__.py", "startup.blend"):
        src = ext_dest / "app_template" / fname
        if src.exists():
            shutil.copy2(src, tpl_dest / fname)
            print(f"[OK] Installed Template file -> {tpl_dest / fname}")
        else:
            print(f"[WARN] Missing {src}; run build_startup_blend.py first.")

    print("\nDone! Launch Blender 5.3 with:")
    print("  flatpak run org.blender.Blender --app-template BlenderSKP")
    print("Or open Blender normally -> File > New > BlenderSKP (or enable 'BlenderSKP' in Extensions).")


if __name__ == "__main__":
    install()
