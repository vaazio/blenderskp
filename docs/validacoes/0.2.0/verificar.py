"""Check the 12 diagnostic sequences, without changing the original shortcut test."""
from pathlib import Path
import json

root = Path(__file__).parent
for mode in ('EDIT', 'OBJECT'):
    for scene in ('factory', 'cube'):
        log = (root / f'{mode}-{scene}.log').read_text()
        assert f'INF01_DONE {mode} {scene}' in log
        data = [json.loads(line[6:]) for line in log.splitlines() if line.startswith('INF01 ')]
        assert len(data) == 15
        for trial in range(1, 4):
            steps = [r for r in data if r['trial'] == trial]
            assert [r['gesture'] for r in steps] == ['start','clear','invert','clear2','all']
            for r in steps:
                assert r['scene'] == scene and r['mode'] == ('EDIT_MESH' if mode == 'EDIT' else mode)
                assert r['tool'] == 'SELECT' and r['eligible'] == ['Cube']
                assert len(r['visible']) == (3 if scene == 'factory' else 1)
                assert not r['bridge_layer']
                if r['gesture'] == 'start':
                    continue
                full = r['gesture'] in ('invert', 'all')
                for kind,n in [('vertices',8),('edges',12),('faces',6)]:
                    assert r[kind] == (list(range(n)) if full else []), r
                if mode == 'OBJECT':
                    assert r['selected'] == ([['Cube','MESH']] if full else []), r
            print(mode,scene,trial,'OK', 'original expects 3 objects, measured 1' if mode=='OBJECT' else '8 vertices')
