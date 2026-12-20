# Lote 0.2.11 · Paste e testes por impacto

Três subtarefas integradas: materialização do buffer, colocação com prévia/cancelamento e acesso por menu/busca/atalho. Implementação por agente Sol e integração pelo coordenador Codex. Ensaios funcionais em 18/12/2026; fechamento documental e validação do ZIP em 20/12/2026. Nenhuma instalação.

## Validação selecionada · Blender 5.3.0

- N1: [materialização, hierarquia, instâncias, rollback e vértice isolado](20261218T184315Z-paste-core-uezv4m4m/resumo.md).
- N1: [menu, busca, Ctrl+V, Esc, troca para Select, confirmação e Undo](20261218T184402Z-paste-gui-9ty76jur/resumo.md).
- N2: [Copy e disponibilidade de comandos](20261218T184328Z-ui-core-7fka6ann/resumo.md).
- N2: [busca e isolamento/registro em janelas](20261218T184415Z-ui-gui-45i04qbf/resumo.md).

Seis testes aprovados. Fontes, comandos, versão e duração estão nos `summary.json`. Após o ajuste final de cancelamento pelo toolbar, repetiu-se somente Paste GUI; o motor de materialização e Copy não mudaram. Hide e demais funções sem impacto não foram repetidos. A regressão periódica completa não está vencida; consultar [cadência](../../TESTES_ESTADO.md).

O primeiro ensaio gráfico falhou no registro do método `draw`, que foi renomeado para não conflitar com a API do Operator. O log inicial foi preservado. O novo cenário de vértice isolado reproduziu e corrigiu a remoção indevida do vértice pelo Copy. Relatório do agente: [implementação e limites](PASTE_IMPLEMENTACAO.md).

Executor: 11 testes unitários aprovados, incluindo seleção/deduplicação de testes e bloqueio de versão diferente de 5.3; cenários simulados não substituem ensaio Blender. `planejar.py --check` e `validacoes/verificar_plano.py` aprovados; UI-04 permanece em desenvolvimento, evidência atualizada para 0.2.11.

## Pacote

[ZIP 0.2.11](../../../dist/blenderskp-0.2.11.zip), gerado por `python3 scripts/package_extension.py`. [Validação do manifesto no Blender 5.3](pacote-53.log). SHA-256: `c65d0fa188f0ffae07454ff6e0e02d8ee3c000e98ff13f7c3400376eaedcd443`.

## Limitações

Paste na raiz em Object Mode, coleção editável/visível e fora de Local View. Buffer local, somente malhas base. Undo/Redo limpam o buffer; é necessário copiar novamente. Transformações de raiz não representáveis cancelam com rollback. Âncora de conjuntos provisória, observação no SketchUp bloqueada por quota da VM. Cut e paridade completa de UI-04 continuam pendentes. Não houve ensaio Blender 5.2 nesta revisão.
