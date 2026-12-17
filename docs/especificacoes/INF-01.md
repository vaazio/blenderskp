# INF-01 · Diagnosticar inversão da seleção

MOSAICO · 4 h · primeira peça após a revisão do plano · sem pré-requisitos técnicos. O resultado é uma linha de base para SEL. Não alterar as asserções nem o operador nesta tarefa.

**Observação inicial.** No Blender 5.3.0, [teste gráfico](../../tests/test_shortcuts.py) interrompido na linha 92 após Ctrl+T e Ctrl+Shift+I. O [log](../validacoes/atalhos-gui.log) não identifica o modo nem a contagem efetiva. O teste espera três objetos ou oito vértices. Em Object, keymap_manager chama set_all_loose_subselection em tool_select, que exclui objetos diferentes de MESH. Uma cena de fábrica pode incluir câmera e luz. A diferença de universo selecionável é uma hipótese.

## Ensaio

1. Abrir uma instância de fábrica com preferências descartáveis. Em cópia diagnóstica do teste fora do pacote, manter a sequência inicial e registrar os valores antes das asserções. Executar cada modo isoladamente para que a primeira falha não esconda o segundo resultado.
2. Registrar três rodadas por modo com cubo, câmera e luz. Repetir com somente cubo como controle. Descrever modo, ferramenta, objetos visíveis e elegíveis, nomes e tipos selecionados, IDs de faces, arestas e vértices selecionados e presença de pontes internas.
3. Com Select ativo, registrar estado inicial e estado depois de cada gesto, aguardando um ciclo de eventos. Aplicar Ctrl+T, Ctrl+Shift+I, Ctrl+T e Ctrl+A. Comparar conjunto invertido com conjunto elegível menos seleção anterior. Se houver diferença, separar despacho do atalho e resultado direto do operador.
4. Encerrar a instância descartável, confirmar que nenhuma preferência foi salva e anexar saída a `docs/validacoes/INF-01.md`. Indicar em qual modo ocorreu a falha e se a diferença pede mudança de cenário, de teste ou de código. Se intermitente, registrar frequência e condição mínima.

Reprodução do teste original

```bash
flatpak run --env=BLENDER_USER_CONFIG=/tmp/blskp-plan --filesystem="$PWD:ro" org.blender.Blender --factory-startup --enable-event-simulate --python-exit-code 1 --python "$PWD/tests/test_shortcuts.py"
```

**Aceite.** Doze sequências documentadas, com a primeira divergência ou a ausência dela por rodada, sem inferir paridade do SketchUp pela quantidade de objetos do Blender. Revisão do coordenador antes de liberar INF-02. A correção funcional pertence a SEL-08.
