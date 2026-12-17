"""Valida o plano e publica as vistas Markdown. Somente biblioteca padrão."""
from pathlib import Path
from collections import Counter
import json
import sys

ROOT = Path(__file__).resolve().parent
def read(name):
    return json.loads((ROOT/name).read_text(encoding='utf8'))

def check(condition, message):
    if not condition:
        raise ValueError(message)

def publish(name, rows):
    path = ROOT/(name if name.endswith('.html') else name+'.md')
    content = '\n'.join(rows)+'\n'
    if '--check' in sys.argv:
        check(path.is_file() and path.read_text(encoding='utf8') == content, f'Atualizar {name}')
    else:
        path.write_text(content,encoding='utf8')

data = read('backlog.json')
stages, groups, tasks = (data[x] for x in ('etapas','grupos','tarefas'))
src = read('evidencias/skp27.json')
commands = {x['key']:x for x in src['commands']}
check(len(commands)==len(src['commands'])==201,'Reconciliar catálogo da VM')
check(Counter(k for g in groups for k in g['comandos'])==Counter(commands.keys()),'Comandos ausentes ou repetidos')
teams = {'Coordenador':'C','MOSAICO':'M','MOSAICO-VM':'V'}
states = ['Pendente','Em investigação','Especificado','Pronto','Em desenvolvimento','Em validação','Bloqueado','Concluído']
by_id = {}
done = set()
ready = []
hours = Counter()
last = -1
for t in tasks:
    k=t['id']
    check(k not in by_id and all(t[x] for x in ('tarefa','aceite','base','referencia','complexidade')),k)
    check(last<=t['etapa']<len(stages) and t['responsavel'] in teams and t['estado'] in states and t['horas']>0,k)
    last=t['etapa']
    deps=set(t['depende'])
    check(deps<=by_id.keys() and (deps or k=='INF-01'),f'Dependência ausente, invertida ou circular em {k}')
    if t['evidencia'] or t['estado'] in ('Concluído','Bloqueado'):
        evidence = (ROOT/t['evidencia']).resolve()
        check(evidence.is_relative_to(ROOT) and evidence.is_file() and evidence.stat().st_size>0, f'Falta evidência em {k}')
    if t['estado']=='Concluído':
        check(deps<=done,f'Falta pré-requisito em {k}')
        done.add(k)
    elif deps<=done and t['estado']!='Bloqueado':
        ready.append(k)
    by_id[k]=t
    hours[t['responsavel']]+=t['horas']
check(set(x.split('-')[0] for x in by_id)=={g['id'] for g in groups},'Grupos incompletos')
needed = {tasks[-1]['id']}
for t in reversed(tasks):
    if t['id'] in needed:
        needed.update(t['depende'])
check(needed==by_id.keys(), 'Há tarefas fora do caminho do piloto')
def members(g):
    return [t for t in tasks if t['id'].split('-')[0]==g['id']]
def info(g):
    ts=members(g)
    return f"{ts[0]['id']} a {ts[-1]['id']}"
def anchor(g):
    return '['+g['id']+'](CRONOGRAMA.md#'+g['id'].lower()+')'
inv=['# Inventário funcional','', 'SketchUp 27.0.300 en-US · [dados locais](evidencias/skp27.json) · [índice de ajuda](pesquisas/ajuda.md). O ID identifica o recurso local. A presença no catálogo não comprova que o comando esteja habilitado.','']
matrix=['# Matriz de paridade','','A = aparência, I = interação, G = geometria, P = precisão, L = limites, B = integração Blender. ? indica ausência de ensaio comparativo, D indica divergência observada. A conclusão de tarefas e a paridade têm contagens independentes. Editar o campo paridade do grupo no JSON com a evidência para registrar avanços.','','Grupo|Tema|A|I|G|P|L|B|Evidência ou pendência','---|---|---|---|---|---|---|---|---']
schedule=['# Cronograma de implementação','','Sequência recomendada com uma peça ativa por vez. C = Coordenador, V = MOSAICO-VM, M = MOSAICO. Horas de trabalho, incluindo ensaios e revisão. Semanas relativas ao início, com 40 h de esforço agregado por semana. Faixas que se sobrepõem compartilham uma semana. [Como executar](PLANO_DIRETOR.md) · [Estado](STATUS.md) · [Grafo](DEPENDENCIAS.md).','','Etapa|Semanas|Horas|Marco de saída','---|---|---:|---']
graph=['# Dependências','','Cada seta exige a revisão final do grupo de origem. Dentro de cada grupo vale a coluna de dependências do [cronograma](CRONOGRAMA.md). INF-01 abre a sequência.','','```mermaid','flowchart TD']
elapsed=0
for i,s in enumerate(stages):
    h=sum(t['horas'] for t in tasks if t['etapa']==i)
    schedule.append(f"[{i:02} · {s['nome']}](#etapa-{i:02})|{elapsed//40+1}–{(elapsed+h+39)//40}|{h}|{s['marco']}")
    elapsed+=h
schedule+=['',f'**{len(tasks)} tarefas · {elapsed} h**. O detalhamento abaixo fixa a ordem de referência. As dependências permitem antecipar pesquisas independentes.']
for i,s in enumerate(stages):
    schedule+=['',f'<a id="etapa-{i:02}"></a>',f"## {i:02} · {s['nome']}",'',s['marco']]
    for g in groups:
        if g['etapa']!=i:continue
        a=g['id']
        ts=members(g)
        check(all(t['etapa']==i for t in ts),a)
        graph.append(f'  {a}["{a} · {g["nome"]}"]')
        for b in sorted({p.split('-')[0] for t in ts for p in t['depende']}-{a}):
            graph.append(f'  {b} --> {a}')
        label=f'<a id="{a.lower()}"></a>'
        schedule+=['',label,f"### {a} · {g['nome']}","",f"[Inventário](INVENTARIO.md#{a.lower()}) · {g['base']}","",'ID|Peça|Quem|Após|h|Aceite|Estado','---|---|---|---|---:|---|---']
        for t in ts:
            schedule.append('|'.join([t['id'],t['tarefa'],teams[t['responsavel']],', '.join(t['depende']) or '—',str(t['horas']),t['aceite'],f"[{t['estado']}]({t['evidencia']})" if t['evidencia'] else t['estado']]))
        inv+=[label,f"## {a} · {g['nome']}",'',f"{anchor(g)} · {info(g)} · {g['base']}",'']
        inv+=['Leituras sugeridas · '+' · '.join(g['leituras']),'']
        for k in g['comandos']:
            c=commands[k]
            inv.append(f"- {c['skoreId']} · {c['title']} · `{k}`"+(' · ajuda local' if str(c['skoreId']) in src['help'] else ''))
        if not g['comandos']:inv.append('Sistema transversal ou fluxo composto. Ver critérios individuais no cronograma.')
        inv.append('')
        status=g.get('paridade','??????')
        check(len(status)==6 and set(status)<=set('?DPVN') and (status=='??????' or g.get('prova')),a)
        matrix.append('|'.join([anchor(g),g['nome'],*status,g.get('prova','Ensaio pendente')]))
graph.append('```')
missing=set(src['help'])-{str(c['skoreId']) for c in commands.values()}
check(missing=={'900','10631','21075','21162','23006'},'Reconciliar ajuda local')
inv+=['## Ajuda sem correspondência direta de ID','','- CAM · 900 Photo Point, 10631 Image Igloo e 23006 Match Photo','- LUZ · 21162 North Angle','- TER · 21075 Classifier','','Validar a disponibilidade pela interface antes de especificar implementações.']
history=[f"- [{t['id']} · {t['tarefa']}]({t['evidencia']}) · {t.get('versao','')}" for t in tasks if t['id'] in done]
status=['# Estado do plano','',f'**Próxima tarefa elegível** · {ready[0] if ready else "nenhuma"} · [Detalhes](CRONOGRAMA.md) · [Primeira especificação](especificacoes/INF-01.md)','',f'{len(done)} de {len(tasks)} tarefas de execução concluídas. A auditoria anterior e a existência de código não contam como validação de paridade.','', 'Elegíveis pelas dependências, em ordem recomendada: '+(', '.join(ready) or 'nenhuma'),'', 'Responsável|Horas estimadas','---|---:']+[f'{n}|{h}' for n,h in hours.items()]+['',f'Esforço restante de referência · {sum(t["horas"] for t in tasks if t["id"] not in done)} h. Consultar [auditoria e riscos](ARQUITETURA.md) antes de começar.']
panel = (ROOT/'painel.template').read_text(encoding='utf8')
payload = json.dumps(dict(data,ready=ready),ensure_ascii=False).replace('<',r'\u003c')
publish('painel.html',[panel.rstrip().replace('__PLAN__',payload)])
ongoing = [f"- [{t['id']} · {t['tarefa']}]({t['evidencia']}) · {t['estado']}" for t in tasks if t['evidencia'] and t['id'] not in done]
if ongoing:
    status += ['', '## Evidências em aberto', '', *ongoing]
if history:
    status+=['','## Evidências das tarefas concluídas','',*history]
for name,rows in [('CRONOGRAMA',schedule),('INVENTARIO',inv),('DEPENDENCIAS',graph),('MATRIZ_PARIDADE',matrix),('STATUS',status)]:
    publish(name,rows)
print(len(commands),'comandos,',len(groups),'grupos,',len(tasks),'tarefas,',elapsed,'h. Elegíveis:',ready)
