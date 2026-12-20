"""UI-05: Toolbar order vs Getting Started, 100%/150% overflow, and exit preserved."""

import sys
from itertools import combinations
from pathlib import Path
from types import SimpleNamespace

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import blenderskp as addon
from blenderskp.ui import toolbar


def _assert_non_overlapping(items, width, height):
    for key, x, y, w, h in items:
        assert 0 <= x < x + w <= width + 1e-6, (key, x, w, width)
        assert 27 <= y < y + h <= height + 1e-6, (key, y, h, height)
    for a, b in combinations(items, 2):
        for axis in (1, 2):
            if a[axis] + a[axis + 2] <= b[axis] or b[axis] + b[axis + 2] <= a[axis]:
                break
        else:
            raise AssertionError((a, b))


def _check_order():
    flat = [k for group in toolbar.GROUPS for k in group]
    assert flat[0] == 'skp.search_commands', flat
    expected_prefix = [
        'skp.search_commands', 'select', 'eraser', 'line', 'arc', 'rectangle',
        'pushpull', 'offset', 'move', 'rotate', 'scale',
        'tape', 'paint', 'orbit', 'pan', 'zoom', 'zoom_extents',
    ]
    assert flat == expected_prefix, (flat, expected_prefix)


def _check_layout(width, height, scale, expect_overflow):
    w, h = width / scale, height / scale
    controls = toolbar.layout(w, h)
    _assert_non_overlapping(controls, w, h)
    keys = {c[0] for c in controls}
    assert 'exit' in keys, (width, height, scale)
    exit_rect = next(c for c in controls if c[0] == 'exit')
    assert exit_rect[3] >= 48 and exit_rect[1] + exit_rect[3] <= w + 1e-6, exit_rect
    if expect_overflow:
        assert 'more' in keys, (width, height, scale, keys)
    reachable = set(keys)
    for menu in keys:
        if menu in toolbar.MENUS or menu.startswith('+') or menu == 'more':
            entries = [c for c in toolbar.layout(w, h, menu) if c[0].startswith('/')]
            assert entries, menu
            _assert_non_overlapping(entries, w, h)
            reachable.update(c[0][1:] for c in entries)
    assert set(toolbar.TOOLS) <= reachable, set(toolbar.TOOLS) - reachable
    assert 'skp.search_commands' in reachable


def run():
    addon.register()
    try:
        _check_order()
        # 100% and 150% across normal, reduced, and ultra-narrow windows
        _check_layout(1366, 768, 1.0, False)
        _check_layout(1366, 768, 1.5, False)
        _check_layout(1024, 768, 1.0, False)
        _check_layout(1024, 768, 1.5, True)
        _check_layout(800, 600, 1.0, True)
        _check_layout(800, 600, 1.5, True)
        _check_layout(210, 360, 1.5, True)  # 140x240 logical px

        # Verify overflow item can be invoked via toolbar.run
        ctx = bpy.context
        if ctx.window and ctx.area:
            toolbar.run(ctx, 'circle')
            assert ctx.scene.skp.active_tool == 'CIRCLE'
        print('PASS UI-05 toolbar order, 100%/150% overflow and exit preserved', flush=True)
    finally:
        addon.unregister()


if __name__ == '__main__':
    run()
