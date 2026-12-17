#!/usr/bin/env python3
"""Package the Blender extension without replacing a published version."""

from __future__ import annotations

import os
import re
import tempfile
import tomllib
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXT_DIR = ROOT / "blenderskp"
DIST_DIR = ROOT / "dist"


def build_zip() -> Path:
    manifest = tomllib.loads((EXT_DIR / "blender_manifest.toml").read_text(encoding="utf8"))
    version = manifest["version"]
    if manifest["id"] != "blenderskp" or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
        raise ValueError("Expected blenderskp and a numeric major.minor.patch version")
    DIST_DIR.mkdir(parents=True, exist_ok=True)
    out = DIST_DIR / f"blenderskp-{version}.zip"
    files = {f"app_template/{name}": ROOT / "app_template" / name
             for name in ("__init__.py", "startup.blend")}
    for path in sorted(EXT_DIR.rglob("*")):
        if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc":
            files[path.relative_to(EXT_DIR).as_posix()] = path
    if out.exists():
        with zipfile.ZipFile(out) as archive:
            if sorted(archive.namelist()) == sorted(files) and all(
                archive.read(key) == path.read_bytes() for key, path in files.items()
            ):
                print(f"Already packaged (unchanged): {out}")
                return out
        raise FileExistsError(f"{out} already published. Bump version in blender_manifest.toml.")
    with tempfile.TemporaryDirectory(dir=DIST_DIR) as temp:
        candidate = Path(temp) / out.name
        with zipfile.ZipFile(candidate, "x", compression=zipfile.ZIP_DEFLATED) as archive:
            for key, path in files.items():
                archive.write(path, key)
        # Atomic no-clobber publish, even when two agents package concurrently.
        os.link(candidate, out)
    print(f"Packaged: {out} ({out.stat().st_size} bytes)")
    return out


if __name__ == "__main__":
    build_zip()
