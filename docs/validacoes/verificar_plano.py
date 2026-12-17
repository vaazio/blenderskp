"""Verifica vistas e simula erros do backlog em cópias temporárias."""
from pathlib import Path
import json
import subprocess
import sys
import tempfile
import shutil

root = Path(__file__).resolve().parents[1]
subprocess.run([sys.executable,root/'planejar.py','--check'],check=True)
with tempfile.TemporaryDirectory() as folder:
    out = Path(folder)/'docs'
    shutil.copytree(root,out)
    file = out/'backlog.json'
    original = file.read_text(encoding='utf8')
    def test(label,change,expected):
        d=json.loads(original)
        # Keep the simulated initial state independent of actual project progress.
        for task in d['tarefas']:
            task.update(estado='Pendente', evidencia='')
        change(d['tarefas'],d['grupos'])
        file.write_text(json.dumps(d,ensure_ascii=False),encoding='utf8')
        r=subprocess.run([sys.executable,out/'planejar.py'],capture_output=True,text=True)
        if expected not in r.stdout+r.stderr or (r.returncode==0) != (expected.startswith('Elegíveis')):
            raise RuntimeError((label,r.stdout,r.stderr))
        print('OK',label)
    test('ID repetido',lambda t,g:t[1].update(id=t[0]['id']),'ValueError: INF-01')
    test('Ciclo',lambda t,g:t[2].update(depende=[t[3]['id']]),'circular')
    test('Comando duplicado',lambda t,g:g[0]['comandos'].append('tools/line'),'repetidos')
    test('Sem evidência',lambda t,g:t[0].update(estado='Concluído'),'Falta evidência')
    test('Sem caminho ao piloto',lambda t,g:t[-1].update(depende=['INF-01']),'fora do caminho')
    test('Avanço simulado',lambda t,g:t[0].update(estado='Concluído',evidencia='especificacoes/INF-01.md'),"Elegíveis: ['INF-02']")
