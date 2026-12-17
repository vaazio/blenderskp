"""UI-03/05. Logical layout and hit regions, without resizing the desktop."""
import sys
from itertools import combinations
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from blenderskp.ui import toolbar, tray_overlay as tray


def check_controls(items, width, height):
    for key, x, y, w, h in items:
        assert 0 <= x < x+w <= width + 1e-6, key
        assert 27 <= y < y+h <= height + 1e-6, key
    for a, b in combinations(items, 2):
        for axis in (1, 2):
            if a[axis]+a[axis+2] <= b[axis] or b[axis]+b[axis+2] <= a[axis]:
                break
        else:
            raise AssertionError((a,b))


def run(width, height, scale):
    ctx = SimpleNamespace(window=SimpleNamespace(as_pointer=lambda: 42),
                          region=SimpleNamespace(width=width, height=height))
    w, h = width/scale, height/scale
    controls = toolbar.layout(w, h)
    check_controls(controls, w, h)
    keys = {c[0] for c in controls}
    reachable = keys.copy()
    for menu in keys:
        if menu in toolbar.MENUS or menu.startswith('+') or menu == 'more':
            entries = [i for i in toolbar.layout(w,h,menu) if i[0].startswith('/')]
            assert entries, menu
            check_controls(entries, w, h)
            reachable.update(i[0][1:] for i in entries)
    assert set(toolbar.TOOLS) <= reachable, set(toolbar.TOOLS)-reachable
    bottom, top = round(27*scale), round((h-59)*scale)
    assert bottom < top
    for size in (280, width):
        state = tray._state(ctx)
        state.width = size
        state.visible = True
        def hit(x,y):
            return tray.tray_contains(ctx,x,y,scale,bottom,top)
        assert hit(width-1,bottom) and hit(width-1,top-1)
        assert not hit(width-1,bottom-1) and not hit(width-1,top)
        assert not hit(width//3, height//2)
        state.visible = False
        assert not hit(width-1,bottom)
    print('PASS', width, height, scale, 'overflow', 'more' in keys, 'tools', len(toolbar.TOOLS))


for size in [(1366,768), (1920,1080), (1024,768)]:
    for factor in (1, 1.25, 1.5):
        run(*size, factor)
