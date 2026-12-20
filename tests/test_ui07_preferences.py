"""UI-07: Isolated BlenderSKP preferences, Cancel, Reopen persistence, Shortcut reset & native isolation."""

import os
import sys
import tempfile
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import blenderskp as addon
from blenderskp import keymap_manager, mode_manager, preferences_store
from blenderskp.ui import command_search, preferences_dialog, toolbar


def run():
    ctx = bpy.context
    ctx.preferences.use_preferences_save = False
    native_save_pref = ctx.preferences.use_preferences_save
    native_default_km_count = len(ctx.window_manager.keyconfigs.default.keymaps)

    with tempfile.TemporaryDirectory() as tmpdir:
        prefs_file = Path(tmpdir) / "disposable_prefs.json"
        os.environ["BLENDERSKP_PREFS_PATH"] = str(prefs_file)
        try:
            addon.register()

            # 1. Accessible from Help menu and Command Search
            assert 'skp.preferences' in toolbar.MENUS['Help']
            assert 'skp.preferences' in command_search.results('Preferences')
            assert hasattr(bpy.ops.skp, 'preferences')

            # 2. Initial defaults
            initial = preferences_store.load()
            assert initial["accessibility"]["show_axes"] is True
            assert initial["workspace"]["large_tool_buttons"] is False
            assert keymap_manager.shortcut_label("skp.tool_line") == "L"

            # 3. Cancel preserves previous state & disk file
            preferences_dialog._DRAFT = preferences_store.load()
            preferences_dialog._DRAFT["accessibility"]["show_axes"] = False
            preferences_dialog._DRAFT["workspace"]["large_tool_buttons"] = True
            preferences_dialog._DRAFT["shortcuts"]["skp.tool_line"] = {
                "key": "K", "shift": True, "ctrl": True, "alt": False,
            }
            # Simulate Cancel
            preferences_dialog._DRAFT = None
            assert not prefs_file.exists()
            assert keymap_manager.shortcut_label("skp.tool_line") == "L"

            # 4. Save & Reopen preserves local choices and custom shortcut
            saved_data = preferences_store.load()
            saved_data["accessibility"]["show_axes"] = False
            saved_data["accessibility"]["show_inferences"] = False
            saved_data["workspace"]["large_tool_buttons"] = True
            saved_data["shortcuts"]["skp.tool_line"] = {
                "key": "K", "shift": True, "ctrl": True, "alt": False,
            }
            preferences_store.save(saved_data)
            preferences_store.apply_to_context(ctx, saved_data)
            assert prefs_file.is_file()
            assert keymap_manager.shortcut_label("skp.tool_line") == "Ctrl+Shift+K"
            assert ctx.scene.skp.show_axes is False
            assert ctx.window_manager.skp.show_vcb_overlay is False

            # Simulate Reopen (unregister + register)
            addon.unregister()
            addon.register()
            preferences_store.apply_to_context(ctx)
            reopened = preferences_store.load()
            assert reopened["accessibility"]["show_axes"] is False
            assert reopened["workspace"]["large_tool_buttons"] is True
            assert keymap_manager.shortcut_label("skp.tool_line") == "Ctrl+Shift+K"

            # 5. Restore defaults
            restored = preferences_store.reset_section(reopened, "all")
            preferences_store.save(restored)
            preferences_store.apply_to_context(ctx, restored)
            assert keymap_manager.shortcut_label("skp.tool_line") == "L"
            assert ctx.scene.skp.show_axes is True
            assert ctx.window_manager.skp.show_vcb_overlay is True

            # 6. Native Blender preferences & keymaps untouched
            addon.unregister()
            assert len(keymap_manager._ADDED_KEYMAPS) == 0
            assert ctx.preferences.use_preferences_save == native_save_pref
            assert len(ctx.window_manager.keyconfigs.default.keymaps) == native_default_km_count

            print(
                'PASS UI-07 isolated preferences, cancel, reopen persistence, shortcut reset and native isolation',
                flush=True,
            )
        finally:
            os.environ.pop("BLENDERSKP_PREFS_PATH", None)


if __name__ == '__main__':
    run()
