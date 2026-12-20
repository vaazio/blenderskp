"""UI-06: Tray panel order, expand/collapse, scroll to last, strict clipping and click blocking."""

import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import blenderskp as addon
from blenderskp.ui import toolbar, tray_overlay


def _fake_ctx(width=1280, height=720, scale=1.0):
    ctx = bpy.context
    win = SimpleNamespace(as_pointer=lambda: 9001)
    area = SimpleNamespace(tag_redraw=lambda: None)
    region = SimpleNamespace(width=width, height=height, type='WINDOW')
    return SimpleNamespace(
        window=win,
        area=area,
        region=region,
        scene=ctx.scene,
        view_layer=ctx.view_layer,
        active_object=ctx.active_object,
        selected_objects=ctx.selected_objects,
        preferences=SimpleNamespace(system=SimpleNamespace(ui_scale=scale)),
    )


def _check_hits_clipped(state, ctx, scale, bottom, top):
    w = tray_overlay._width(ctx, state, scale)
    tray_left = ctx.region.width - round(w * scale)
    tray_right = tray_left + round(w * scale)
    body_top = top - round(19 * scale)
    for left, low, right, high, action in state.hits:
        assert tray_left <= left < right <= tray_right, (left, right, tray_left, tray_right, action)
        if action == ('close', ''):
            assert bottom <= low < high <= top, (low, high, bottom, top, action)
        else:
            assert bottom <= low < high <= body_top, (low, high, bottom, body_top, action)


def run():
    addon.register()
    try:
        mock_shader = MagicMock()
        with (
            patch.object(tray_overlay.gpu.shader, 'from_builtin', return_value=mock_shader),
            patch.object(tray_overlay, 'batch_for_shader', return_value=MagicMock()),
            patch.object(tray_overlay, '_draw_rect_2d'),
            patch.object(tray_overlay.blf, 'size'),
            patch.object(tray_overlay.blf, 'dimensions', return_value=(40.0, 12.0)),
            patch.object(tray_overlay.blf, 'color'),
            patch.object(tray_overlay.blf, 'position'),
            patch.object(tray_overlay.blf, 'draw'),
        ):
            expected_order = (
                'Entity Info', 'Materials', 'Components', 'Styles',
                'Tags', 'Shadows', 'Scenes', 'Instructor',
            )
            assert tray_overlay.PANELS == expected_order, tray_overlay.PANELS

            for scale in (1.0, 1.5):
                tray_overlay.reset_trays()
                width, height = 1024, 600
                ctx = _fake_ctx(width, height, scale)
                state = tray_overlay._state(ctx)
                bottom = round(27 * scale)
                top = round(((height / scale) - 59) * scale)

                # Expand all panels so Instructor overflows below viewport and requires scrolling
                state.expanded = set(tray_overlay.PANELS)
                tray_overlay.draw_tray(ctx, scale, bottom, top)
                assert state.limit > 0, (scale, state.limit)
                _check_hits_clipped(state, ctx, scale, bottom, top)

                # Before scrolling, Instructor is below viewport -> not in hits
                toggle_targets = {a[1] for *_, a in state.hits if a[0] == 'toggle'}
                assert 'Instructor' not in toggle_targets, toggle_targets

                # Scroll to bottom -> stale hits cleared, redraw reveals Instructor strictly clipped
                ev_scroll = SimpleNamespace(
                    type='WHEELDOWNMOUSE', value='PRESS',
                    mouse_region_x=width - 20, mouse_region_y=(bottom + top) // 2,
                )
                assert tray_overlay.handle_tray(ctx, ev_scroll, scale, bottom, top) is True
                assert state.hits == []
                state.scroll = state.limit
                tray_overlay.draw_tray(ctx, scale, bottom, top)
                _check_hits_clipped(state, ctx, scale, bottom, top)
                toggle_targets = {a[1] for *_, a in state.hits if a[0] == 'toggle'}
                assert 'Instructor' in toggle_targets, toggle_targets

                # Collapse a panel and verify hits update cleanly without out-of-bounds rects
                tray_overlay._action(ctx, state, ('toggle', 'Instructor'))
                assert 'Instructor' not in state.expanded
                assert state.hits == []
                tray_overlay.draw_tray(ctx, scale, bottom, top)
                _check_hits_clipped(state, ctx, scale, bottom, top)

                # Click inside tray is consumed and does not select cube behind it
                cube = bpy.data.objects.get('Cube')
                if cube:
                    cube.select_set(False)
                ev_press = SimpleNamespace(
                    type='LEFTMOUSE', value='PRESS',
                    mouse_region_x=width - 20, mouse_region_y=(bottom + top) // 2,
                    ctrl=False, shift=False, alt=False,
                )
                assert tray_overlay.handle_tray(ctx, ev_press, scale, bottom, top) is True
                if cube:
                    assert not cube.select_get()

        print('PASS UI-06 tray order, expand/collapse, scroll, clipping and click blocking', flush=True)
    finally:
        tray_overlay.reset_trays()
        addon.unregister()


if __name__ == '__main__':
    run()
