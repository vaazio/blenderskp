# UI-04 — Busca de comandos no SketchUp 27.0.300 (comparação com BlenderSKP 0.2.7)

Ensaio em aba temporária ("Untitled 2"), fechada sem salvar. Modelo original, plugin e atalhos não foram tocados. Nada foi instalado no Blender.

Execução em duas etapas: o Codex (t15) mediu a busca e a prévia da Linha e parou no limite de uso; o restante (contextos de Close Group/Component) foi concluído por Antigravity.

## Resultados observados (UI real, teclas/cliques; screenshots em C:\IA\BLENDERSKP\UI-04-*.png)
| Item | Resultado |
|---|---|
| Acesso | Botão da toolbar, Help > Search SketchUp e Shift+S abrem a mesma busca |
| Campo | Aceita digitação, Backspace, setas, Enter; lista rola |
| Sem resultados | Mostra mensagem de ausência |
| Esc | 1º limpa o texto; 2º fecha a busca |
| Clique fora | Fecha a busca, sem criar aresta |
| Prévia da Linha (1º ponto marcado) | Busca abre sem criar geometria; Esc fecha a busca e descarta a linha em curso; clicar no resultado "Select" encerra a prévia, ativa Seleção, 0 arestas novas |
| Close Group/Component — raiz sem seleção | **Desabilitado** (cinza); Copy também cinza (UI-04-close-root.png) |
| Close Group/Component — raiz com grupo selecionado | **Desabilitado** (UI-04-close-selection-full.png) |
| Close Group/Component — grupo aberto | **Habilitado** (UI-04-close-opengroup.png) |

## Divergências / expectativas para o BlenderSKP
- A busca nativa reflete estado habilitado/desabilitado pelo contexto de edição (não pela seleção): Close Group/Component só habilita com grupo aberto.
- Esc em duas etapas (limpa, depois fecha) e cancelamento da prévia da Linha ao fechar a busca por Esc são comportamentos a replicar.

## Limites
- A ferramenta `rea.observe_native_ui` não estava disponível nesta sessão: usei SendKeys + captura de tela e Ruby apenas para montar/restaurar estado. **O bundle REA não foi gerado.**
- Em um dos passos, digitar "close" sem a busca aberta disparou atalhos (ativou Borracha); estado restaurado (Seleção) e sem alteração de geometria.
- Não cobertos nesta etapa por mim: o comparativo desabilitado/habilitado de todos os demais comandos além de Close Group/Component e Copy (medição de Linha/busca feita pelo Codex, sem recapturar evidências individuais por tecla).

---
# Complemento (pedido do coordenador t4f)
Aba temporária "Untitled 2" criada por `Sketchup.file_new`, fechada sem salvar. Cena: grupo G1 (1 face), componente C1, 2 faces soltas. Busca aberta **somente por clique no botão da toolbar** (mouse real) antes de digitar; teclas por SendKeys.
Todas as capturas: C:\IA\BLENDERSKP\UI-04-*.png. Estados de seleção/contexto/geometria conferidos por Ruby (apenas leitura de estado) + captura de tela.

## 1) Prévia da Linha (capturas refeitas, hashes distintos)
- `UI-04-preview-line.png` e6ac…3d59: Linha com 1º ponto e prévia em curso (antes da busca).
- `UI-04-preview-open.png` bce0…45c7: busca aberta (campo vazio); **a prévia continua visível**, status "Click to set second endpoint", campo Length preenchido.
- `UI-04-preview-after-esc.png` 839c…fca1: após 2 Esc, busca fechada, **linha descartada**, ferramenta Linha segue ativa ("Click to set first endpoint"); 0 arestas criadas.

## 2) Habilitado/desabilitado na busca (contactos de 10 consultas em `UI-04-cmds-<contexto>.png`)
Legenda: ✔ habilitado, ✘ desabilitado (cinza). Colar = clipboard vazio no início.
| Comando | raiz sem sel. | raiz face+arestas soltas | raiz grupo sel. | raiz componente sel. | grupo aberto sem sel. | grupo aberto face+arestas |
|---|---|---|---|---|---|---|
| Copy | ✘ | ✔ | ✔ | ✔ | ✘ | ✔ |
| Cut | ✘ | ✔ | ✔ | ✔ | ✘ | ✔ |
| Paste | ✘ | ✘ | ✘ | ✘ | ✘ | ✘ |
| Delete | ✘ | ✔ | ✔ | ✔ | ✘ | ✔ |
| Make Group | **✔** | ✔ | **✘** | **✘** | ✔ | ✔ |
| Make Component | **✔** | ✔ | ✔ | **✘** | ✔ | ✔ |
| Explode | n/d: consulta "explode" não retorna comando Explode (só Walk, Look Around…) — não está na busca | | | | | |
| Close Group/Component | ✘ | ✘ | ✘ | ✘ | **✔** | ✔ |
| Hide | ✘ | ✔ | ✔ | ✔ | ✘ | ✔ |
| Intersect (sólidos) | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ |
| Intersect Faces with Model | ✘ | ✔ | ✔ | ✔ | ✘ | ✔ |
| Intersect Faces with Selection | ✘ | ✘ | ✔ | ✔ | ✘ | ✘ |
| Intersect Faces with Context | ✘ | ✘ | ✘ | ✘ | ✘ | ✔ |
Observações: Make Group/Component ficam habilitados sem seleção; Make Group desabilita se a seleção é só grupo/componente; Make Component desabilita só com componente. Intersect (sólidos) é sempre habilitado. Paste habilitado só após Copy (ver abaixo).

## 3) Efeito de executar comando pela busca (Enter no 1º resultado; capturas `UI-04-exec-*-before/after.png`)
| Comando / contexto | Ferramenta | Seleção | Contexto | Geometria |
|---|---|---|---|---|
| Copy (raiz, face+4 arestas) | Seleção (inalterada) | inalterada (1 face, 4 arestas) | raiz | inalterada (8 arestas, 2 faces, 1 grupo, 1 comp); Paste passa a ✔ na busca |
| Paste | **PasteTool** ativa (colagem presa ao cursor) | mantém a original | raiz | nada confirmado até clique; Esc → volta a Seleção, seleção mantida, geometria igual |
| Make Group (raiz, face+arestas soltas) | Seleção | **novo grupo (1)** | raiz | arestas 8→4, faces 2→1, grupos 1→2 |
| Hide (grupo selecionado) | Seleção | **limpa** | raiz | grupo fica oculto (hidden=1), geometria preservada |
| Close Group/Component (G1 aberto) | Seleção | vazia | **volta à raiz** | inalterada |
| Delete (componente sel.) | Seleção | **limpa** | raiz | componente removido (comps 1→0) |
Nota: com a busca aberta durante a prévia, executar/cancelar também encerra a prévia (ver item 1).

## Limites
- Bundle REA: pendente (aguarda Codex às 20:23). Medição via SendKeys/mouse + captura; estados lidos por Ruby só para conferência.
- "Explode" não existe na busca; Explode só foi checado como ausência de resultado.
- Coluna Paste: medida com clipboard vazio; depois de Copy ficou ✔ (consulta mostrada em UI-04-exec-paste-before.png).
- Paste: efeito sobre a geometria depois de confirmar o posicionamento não foi medido (cancelado com Esc).
- Resultado de Cut/Make Component/Intersect executados não foi medido (só habilitação).



---
# Bundle REA (2026-12-18)
REA 7.2.0 registrado no Antigravity em `C:\Users\vd\.gemini\config\mcp_config.json` (servidor `rea`, node.exe + rea.mjs mcp; backup `.bak`). Config do Codex não alterada.
Bundle: `C:\IA\BLENDERSKP\UI-04-REA-bundle\` — `rea-sequence.json` (chamadas), `rea-raw-results.json` (bruto, com base64), `rea-results-light.json` (sem imagens), `limitations.txt`, PNGs `observe-open-group-initial`, `scenario-step0-click-before/after`, `scenario-step1-wait-before/after` (SketchUp 2027 27.0.300, pid 14680, grupo G1 aberto, SHA-256 do exe 3b6915fc…8cfc).
Resultado: `observe_native_ui` e `capture_native_ui_scenario` responderam. O clique UIA (Invoke) no botão "Search SketchUp" (path [1,1,0]) deixou o botão realçado; **o popup de busca é janela separada e não aparece na captura da janela principal**, então o REA não registrou lista/estado dos comandos — essa parte segue baseada nas capturas de tela do SO acima. `key-entry` exige path de um nó da janela principal; o campo da busca não existe nela.
Aba temporária fechada sem salvar.
