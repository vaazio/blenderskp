# Inventário estático · 17/12/2026

Leitura da árvore sintática. O número de operadores declarados indica pontos de entrada candidatos. Execução e cobertura constam na [auditoria](../ARQUITETURA.md).

Arquivo|Linhas|Operadores ou descrição de teste
---|---:|---
[blenderskp/__init__.py](../../blenderskp/__init__.py)|83|BlenderSKP — Authentic SketchUp Interface, Default Tray, VCB & CAD Tools for Blender 5.2+/5.3.
[blenderskp/cursors.py](../../blenderskp/cursors.py)|221|SketchUp 2027 per-tool mouse cursor mini-icon overlay & native OS cursor sync.
[blenderskp/icons.py](../../blenderskp/icons.py)|494|SketchUp 2027 Trimble-Modus 64x64 HiDPI vector icon generator & hybrid local loader.
[blenderskp/keymap_manager.py](../../blenderskp/keymap_manager.py)|197|skp.viewport_action
[blenderskp/materials.py](../../blenderskp/materials.py)|829|SketchUp 2021 Materials System for Blender 5.3.
[blenderskp/mode_manager.py](../../blenderskp/mode_manager.py)|393|skp.toggle_sketchup_mode, skp.switch_to_blender_workspace, skp.setup_sketchup_workspace, skp.install_app_template
[blenderskp/properties.py](../../blenderskp/properties.py)|328|Scene and WindowManager properties for BlenderSKP.
[blenderskp/theme_manager.py](../../blenderskp/theme_manager.py)|691|SketchUp styling confined to the current viewport. Blender themes are global.
[blenderskp/tools/__init__.py](../../blenderskp/tools/__init__.py)|43|SketchUp CAD & Navigation tools registration.
[blenderskp/tools/cad_geometry.py](../../blenderskp/tools/cad_geometry.py)|4264|skp.make_group, skp.make_component, skp.explode_group, skp.divide_edge, skp.delete_selected, skp.reverse_faces, skp.orient_faces, skp.clear_guides
[blenderskp/tools/inference.py](../../blenderskp/tools/inference.py)|866|SketchUp-style 3D Inference Engine (Endpoints, Midpoints, On Face, RGB Axes).
[blenderskp/tools/tool_eraser.py](../../blenderskp/tools/tool_eraser.py)|295|skp.tool_eraser
[blenderskp/tools/tool_followme.py](../../blenderskp/tools/tool_followme.py)|617|skp.tool_followme
[blenderskp/tools/tool_line.py](../../blenderskp/tools/tool_line.py)|281|skp.tool_line
[blenderskp/tools/tool_move_rot_scale.py](../../blenderskp/tools/tool_move_rot_scale.py)|558|skp.tool_move, skp.tool_rotate
[blenderskp/tools/tool_navigation.py](../../blenderskp/tools/tool_navigation.py)|611|skp.mmb_navigate, skp.scroll_zoom, skp.navigation_drag, skp.tool_orbit, skp.tool_pan, skp.tool_zoom, skp.zoom_extents, skp.set_standard_view, skp.toggle_projection, skp.toggle_xray
[blenderskp/tools/tool_offset.py](../../blenderskp/tools/tool_offset.py)|215|skp.tool_offset
[blenderskp/tools/tool_paint.py](../../blenderskp/tools/tool_paint.py)|545|skp.toggle_projected_texture, skp.tool_paint
[blenderskp/tools/tool_pushpull.py](../../blenderskp/tools/tool_pushpull.py)|671|skp.tool_pushpull
[blenderskp/tools/tool_rectangle.py](../../blenderskp/tools/tool_rectangle.py)|610|skp.tool_rectangle, skp.tool_circle, skp.tool_arc
[blenderskp/tools/tool_scale.py](../../blenderskp/tools/tool_scale.py)|775|skp.tool_scale
[blenderskp/tools/tool_select.py](../../blenderskp/tools/tool_select.py)|1331|skp.exit_edit_context, skp.box_select, skp.select_click, skp.tool_select, skp.make_unique, skp.flip_along, skp.toggle_lock, VIEW3D_MT_skp_context, skp.context_menu
[blenderskp/tools/tool_tape.py](../../blenderskp/tools/tool_tape.py)|148|skp.tool_tape
[blenderskp/ui/__init__.py](../../blenderskp/ui/__init__.py)|13|UI modules for BlenderSKP (Toolbar, Default Tray, Status Bar).
[blenderskp/ui/default_tray.py](../../blenderskp/ui/default_tray.py)|775|skp.init_material_library, skp.create_material, skp.select_material_preset, skp.set_default_material, skp.import_skm, skp.set_material_size, skp.apply_material_selected, skp.add_tag, skp.remove_tag, skp.assign_selected_to_tag, skp.outliner_select, skp.soften_edges, skp.save_scene_view, skp.goto_scene_view, VIEW3D_PT_skp_entity_info, VIEW3D_PT_skp_materials, VIEW3D_PT_skp_tags, VIEW3D_PT_skp_outliner, VIEW3D_PT_skp_styles, VIEW3D_PT_skp_shadows, VIEW3D_PT_skp_soften_edges, VIEW3D_PT_skp_scenes_and_blender
[blenderskp/ui/statusbar.py](../../blenderskp/ui/statusbar.py)|18|Single viewport footer for instructions and live measurements.
[blenderskp/ui/toolbar.py](../../blenderskp/ui/toolbar.py)|438|skp.chrome
[blenderskp/ui/tray_overlay.py](../../blenderskp/ui/tray_overlay.py)|377|Window-local SketchUp tray. All coordinates in the layout are logical pixels.
[blenderskp/vcb.py](../../blenderskp/vcb.py)|1145|Value Control Box (VCB / Measurements) parser and 2D/3D GPU viewport overlays.
[app_template/__init__.py](../../app_template/__init__.py)|65|BlenderSKP Application Template startup hook.
[app_template/build_startup_blend.py](../../app_template/build_startup_blend.py)|241|Generate ``app_template/startup.blend`` programmatically using Blender 5.3.
[scripts/install_local.py](../../scripts/install_local.py)|63|Install BlenderSKP Extension + Application Template into local Blender 5.3 (Flatpak or native).
[scripts/package_extension.py](../../scripts/package_extension.py)|41|Package the ``blenderskp`` Blender 5.2+/5.3 Extension into ``dist/blenderskp-0.1.0.zip``.
[scripts/test_in_blender.py](../../scripts/test_in_blender.py)|138|End-to-end automated verification suite executed directly inside Blender 5.3.
[tests/review_blender.py](../../tests/review_blender.py)|74|Run in background Blender with --factory-startup --python-exit-code 1.
[tests/test_backfaces_skp2021.py](../../tests/test_backfaces_skp2021.py)|308|Blender 5.3 headless verification suite for SketchUp 2021 Backfaces, Monochrome & English UI.
[tests/test_cad_robustness.py](../../tests/test_cad_robustness.py)|71|Run with Blender --factory-startup -b --python-exit-code 1 --python ...
[tests/test_followme.py](../../tests/test_followme.py)|280|Run with Blender --factory-startup --python-exit-code 1 and -b or --enable-event-simulate.
[tests/test_immersive.py](../../tests/test_immersive.py)|142|GUI test. Open app_template/startup.blend with --enable-event-simulate.
[tests/test_inference_pushpull_delete_2027.py](../../tests/test_inference_pushpull_delete_2027.py)|335|Blender 5.3 headless & GUI verification suite for:
[tests/test_loose_and_line_parity.py](../../tests/test_loose_and_line_parity.py)|359|Blender 5.3 headless verification suite for SketchUp 2021 Loose Geometry & Line/Eraser parity.
[tests/test_navigation_and_selection_skp2021.py](../../tests/test_navigation_and_selection_skp2021.py)|289|Blender 5.3 headless & GUI verification suite for SketchUp 2021 Mouse Actions,
[tests/test_paint_materials_skp2021.py](../../tests/test_paint_materials_skp2021.py)|406|Blender 5.3 headless verification suite for SketchUp 2021 Paint Bucket (B) & Materials System.
[tests/test_pencil_pushpull.py](../../tests/test_pencil_pushpull.py)|228|Run with Blender --factory-startup --python-exit-code 1 [--enable-event-simulate] --python ...
[tests/test_pushpull_sketchup2021.py](../../tests/test_pushpull_sketchup2021.py)|397|Automated verification of all 14 live SketchUp 2021.1.332 Push/Pull benchmarks.
[tests/test_shadows_eevee_fix.py](../../tests/test_shadows_eevee_fix.py)|251|Blender 5.3 headless & GUI verification suite for single-sun EEVEE Shadows fix:
[tests/test_shortcuts.py](../../tests/test_shortcuts.py)|142|Blender --factory-startup --enable-event-simulate --python tests/test_shortcuts.py.
[tests/test_sketchup_parity.py](../../tests/test_sketchup_parity.py)|298|Blender --factory-startup --python-exit-code 1 [-b / --enable-event-simulate] --python ...
[tests/test_skp2027_ui_select_cursors.py](../../tests/test_skp2027_ui_select_cursors.py)|416|Blender 5.3 headless & GUI verification suite for SketchUp 2027 UI Refresh,
[tests/test_ux_styles_and_internal_snaps.py](../../tests/test_ux_styles_and_internal_snaps.py)|288|Regression tests for Ground/Sky colors, Default Tray/Styles & Menubar clicks, and Internal Line Snaps.
[tests/test_virtual_faces_holes_skp2021.py](../../tests/test_virtual_faces_holes_skp2021.py)|374|Verification suite for SketchUp 2021 Virtual Face + Hidden Bridge Edges (skp_bridge_edge).
[tests/test_workspace_isolation.py](../../tests/test_workspace_isolation.py)|155|Run in a disposable graphical Blender with --factory-startup --python-exit-code 1.
