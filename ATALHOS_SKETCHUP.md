# Relatório de Atalhos do SketchUp (`dell2`)

- **Data da coleta:** 2026-12-15
- **Máquina:** `dell2` (Windows)
- **Modo de coleta:** somente leitura (sem alterações de preferências, sem abrir instâncias GUI do SketchUp)
- **Destino:** referência para `fedora/t3z` (projeto BlenderSKP)

---

## 1. Instalações e versões detectadas

| Instalação | Versão (`FileVersion`) | UI / Arquitetura | Executável | Locales | Execuções (`RunCounterSU`) |
|---|---|---|---|---|---|
| **SketchUp 2021** | `21.1.332` | MFC / Win32 | `C:\Program Files\SketchUp\SketchUp 2021\SketchUp.exe` | `en-US` | `6` |
| **SketchUp 2025** | `25.0.660` | Qt6 | `C:\Program Files\SketchUp\SketchUp 2025\SketchUp\SketchUp.exe` | `en-US`, `pt-br` | `1` |

### Fontes consultadas (somente leitura)
- **Status ao vivo / MCP:** nenhum processo `SketchUp.exe` estava em execução no momento da consulta (`sketchup:eval_ruby` indisponível sem abrir o app). Para preservar o modo estritamente somente leitura (abrir o SketchUp grava `RunCounterSU` e timestamps em `PrivatePreferences.json`/`SharedPreferences.json`), a leitura foi feita diretamente nos arquivos de preferências, registro e recursos/tabelas dos binários instalados.
- **Preferências do usuário:**
  - `%APPDATA%\SketchUp\SketchUp 2021\SketchUp\SharedPreferences.json` (contém `Windows Only -> Settings -> Num_Shortcuts: 20` e `Shortcut_1`..`Shortcut_20`)
  - `%LOCALAPPDATA%\SketchUp\SketchUp 2021\SketchUp\PrivatePreferences.json`
  - `%APPDATA%\SketchUp\SketchUp 2025\SketchUp\SharedPreferences.json` (sem bloco `Settings` — usa 100% os padrões internos)
  - `%LOCALAPPDATA%\SketchUp\SketchUp 2025\SketchUp\PrivatePreferences.json`
- **Registro do Windows:** `HKCU:\Software\SketchUp\SketchUp 2021\Settings` (vazio).
- **Tabelas nativas dos binários:**
  - **SketchUp 2021:** recursos Win32 `RT_ACCELERATOR` `TABLE #127` (28 aceleradores globais) e `TABLE #157` (20 atalhos padrão configuráveis).
  - **SketchUp 2025:** tabela de registro Qt6 em `SketchUp.exe` (28 aceleradores globais + 22 atalhos padrão configuráveis + 3 entradas condicionais por feature flags internas), cruzada com `Resources\en-US\commands.json` e `Resources\pt-br\commands.json`.
- **Extensões/Plugins instalados:**
  - SketchUp 2021: `su_advancedcameratools`, `su_dynamiccomponents`, `su_sandbox`, `su_trimble_connect`, `su_mcp`.
  - SketchUp 2025: `su_mcp`.
  - Nenhuma extensão instalada registra atalhos de teclado próprios.

---

## 2. Personalizações conhecidas do usuário

**Nenhuma personalização de atalho de teclado foi detectada no `dell2`.**

- **SketchUp 2021:** os 20 itens gravados em `SharedPreferences.json` (`Shortcut_1`..`Shortcut_20`, formato `"<Ctrl> <Alt> <Shift> <Tecla> <Comando>"`) correspondem **100% (1-para-1)** à tabela padrão de fábrica `TABLE #157` do `SketchUp.exe` (`21.1.332`).
- **SketchUp 2025:** não possui seção `Settings`/`Num_Shortcuts` salva; opera com 100% dos padrões de fábrica da versão `25.0.660`.
- **Arquivos exportados (`Preferences.dat` / `shortcuts.dat`):** nenhum encontrado nas pastas de perfil do usuário.
- **Nota sobre formato `Sketchup.get_shortcuts`:** no SketchUp Windows, `Sketchup.get_shortcuts` retorna strings `"<Modificadores+Tecla>\t<Comando>"` combinando os atalhos configuráveis ativos (Seção 3) e aceleradores de menu (Seção 4). No `SharedPreferences.json`, os três flags iniciais seguem a ordem `Ctrl Alt Shift` (ex.: `"0 0 1 Z viewZoomExtents:"` = `Shift+Z`).

---

## 3. Atalhos padrão de ferramentas e viewport (configuráveis)

Estes são os atalhos equivalentes ao bloco `Settings` / `TABLE #157` (SU 2021) e à lista configurável padrão do SU 2025:

| Tecla | Modificadores | Comando interno (`SharedPreferences` / ação) | `skoreId` | Nome (`en-US`) | Nome (`pt-br` SU 2025) | Versões |
|---|---|---|---|---|---|---|
| `Space` | nenhum | `selectSelectionTool:` | `21022` | Select | Selecionar | 2021, 2025 |
| `Space` | `Shift` | `tools/lasso` | `21027` | Lasso | Laço | **2025** |
| `L` | nenhum | `selectLineTool:` | `21020` | Line | Linha | 2021, 2025 |
| `R` | nenhum | `selectRectangleTool:` | `21094` | Rectangle | Retângulo | 2021, 2025 |
| `C` | nenhum | `selectCircleTool:` | `21096` | Circle | Círculo | 2021, 2025 |
| `A` | nenhum | `selectArcTool:` | `21065` | 2 Point Arc | Arco de 2 pontos | 2021, 2025 |
| `P` | nenhum | `selectPushPullTool:` | `21041` | Push/Pull | Empurre/Puxe | 2021, 2025 |
| `F` | nenhum | `selectOffsetTool:` | `21100` | Offset | Equidistância | 2021, 2025 |
| `M` | nenhum | `selectMoveTool:` | `21048` | Move | Mover | 2021, 2025 |
| `Q` | nenhum | `selectRotateTool:` | `21129` | Rotate | Rotar | 2021, 2025 |
| `S` | nenhum | `selectScaleTool:` | `21236` | Scale | Escala | 2021, 2025 |
| `T` | nenhum | `selectMeasureTool:` | `21024` | Tape Measure | Fita métrica | 2021, 2025 |
| `E` | nenhum | `selectEraseTool:` | `21019` | Eraser | Apagar | 2021, 2025 |
| `B` | nenhum | `selectPaintTool:` | `21074` | Paint Bucket | Pintura | 2021, 2025 |
| `G` | nenhum | `Edit/Make Component...` | `21083` | Make Component | Criar componente | 2021, 2025 |
| `K` | nenhum | `View/Edge Style/Back Edges` | `10619` | View Back Edges | Visualizar arestas posteriores | 2021, 2025 |
| `O` | nenhum | `selectOrbitTool:` | `10508` | Orbit | Orbitar | 2021, 2025 |
| `H` | nenhum | `selectDollyTool:` | `10523` | Pan | Panorâmica | 2021, 2025 |
| `Z` | nenhum | `selectZoomTool:` | `10509` | Zoom | Zoom | 2021, 2025 |
| `Z` | `Shift` | `viewZoomExtents:` | `10527` | Zoom Extents | Modelo centralizado | 2021, 2025 |
| `I` | nenhum | `selectImageIglooTool:` | `10631` | Image Igloo | *(legado Match Photo)* | 2021, 2025 |
| `S` | `Shift` | `search` | `24488` | Search SketchUp | Buscar no SketchUp | **2025** |

### Entradas condicionais por feature flag interna no binário do SketchUp 2025
Registradas apenas se a respectiva flag experimental estiver habilitada (inativas na build padrão):

| Tecla | Modificadores | `skoreId` | Feature flag |
|---|---|---|---|
| `Q` | `Shift` | `24491` | `ModelingGrid` |
| `W` | `Shift` | `24492` | `ModelingGrid` |
| `P` | `Shift` | `24497` | `PushPull2` |

---

## 4. Aceleradores globais padrão (menus e sistema)

Idênticos nas tabelas nativas do SketchUp 2021 (`TABLE #127`) e do SketchUp 2025 (`SketchUp.exe`):

| Tecla | Modificadores | `skoreId` | Comando (`en-US`) | Categoria |
|---|---|---|---|---|
| `N` | `Ctrl` | `57600` | File / New | Arquivo |
| `O` | `Ctrl` | `57601` | File / Open | Arquivo |
| `S` | `Ctrl` | `57603` | File / Save | Arquivo |
| `P` | `Ctrl` | `57607` | File / Print | Arquivo |
| `Z` | `Ctrl` | `57643` | Edit / Undo | Edição |
| `Backspace` | `Alt` | `57643` | Edit / Undo (alternativo) | Edição |
| `Y` | `Ctrl` | `57644` | Edit / Redo | Edição |
| `X` | `Ctrl` | `57635` | Edit / Cut | Edição |
| `Delete` | `Shift` | `57635` | Edit / Cut (alternativo) | Edição |
| `C` | `Ctrl` | `57634` | Edit / Copy | Edição |
| `Insert` | `Ctrl` | `57634` | Edit / Copy (alternativo) | Edição |
| `V` | `Ctrl` | `57637` | Edit / Paste | Edição |
| `Insert` | `Shift` | `57637` | Edit / Paste (alternativo) | Edição |
| `Delete` | nenhum | `21021` | Edit / Delete (Erase selected) | Edição |
| `A` | `Ctrl` | `21101` | Edit / Select All | Seleção |
| `T` | `Ctrl` | `21102` | Edit / Select None (Deselect All) | Seleção |
| `I` | `Ctrl+Shift` | `24447` | Edit / Invert Selection | Seleção |
| `E` | `Ctrl+Shift` | `10527` | Camera / Zoom Extents | Câmera |
| `W` | `Ctrl+Shift` | `10526` | Camera / Zoom Window | Câmera |
| `Page Down` | nenhum | `10535` | View / Animation / Next Scene | Cenas |
| `Page Up` | nenhum | `10536` | View / Animation / Previous Scene | Cenas |
| `F1` | nenhum | `57670` | Help | Ajuda |
| `F1` | `Shift` | `57669` | Context Help | Ajuda |
| `F6` | nenhum | `57680` | Next Pane | Janela |
| `F6` | `Shift` | `57681` | Previous Pane | Janela |
| `D` | `Ctrl+Shift` | `21135` | Toggle Debug Menu *(interno)* | Diagnóstico |
| `J` | `Ctrl+Shift` | `21134` | Toggle Journal Menu *(interno)* | Diagnóstico |
| `U` | `Ctrl+Shift` | `21323` | Toggle Utilities Menu *(interno)* | Diagnóstico |

---

## 5. Comportamentos contextuais (modificadores de ferramenta, inferência, mouse e VCB)

Estes comportamentos são embutidos nas ferramentas/viewport do SketchUp e **não aparecem** em `Sketchup.get_shortcuts` nem em `SharedPreferences.json`, mas definem a ergonomia real do programa:

### 5.1 Navegação de câmera (disponível temporariamente durante qualquer ferramenta)
- **`MMB` (arrastar):** Orbit temporário; ao soltar retorna à ferramenta anterior.
- **`Ctrl + MMB` (arrastar):** Orbit livre (suspende gravidade / eixo Z vertical).
- **`Shift + MMB` (arrastar) ou `LMB + MMB`:** Pan temporário.
- **Duplo clique `MMB`:** centraliza a câmera no ponto sob o cursor.
- **`Scroll`:** Zoom direcionado ao cursor.
- **`Esc`:** cancela a operação atual (ou fecha o contexto de edição de Grupo/Componente quando ocioso em Select).

### 5.2 Travamento de eixos e inferência (Line, Move, Push/Pull, Rotate, Tape Measure, Arc, Circle, Rectangle, etc.)
- **`Right Arrow`:** trava / destrava eixo **X (vermelho)**.
- **`Left Arrow`:** trava / destrava eixo **Y (verde)**.
- **`Up Arrow`:** trava / destrava eixo **Z (azul)**.
- **`Down Arrow`:** trava / destrava inferência **paralela / perpendicular** à aresta ou **no plano** da face sob o cursor.
- **`Shift` (manter pressionado):** trava a inferência atualmente ativa (eixo, plano, on-edge, on-face).

### 5.3 Modificadores específicos por ferramenta (Windows)
- **Select (`Space`) e Lasso (`Shift+Space`):**
  - `Ctrl`: adicionar à seleção (`+`).
  - `Shift`: alternar seleção (`+ / -`).
  - `Ctrl+Shift`: remover da seleção (`-`).
  - Arraste esquerda → direita = *Window* (somente totalmente contidos); direita → esquerda = *Crossing* (tocados). No SU 2025, `CcwLassoPerformsCrossingSelection: true` nas preferências lidas.
  - 1 clique = entidade; 2 cliques em face = face + arestas de contorno; 3 cliques = toda geometria conectada.
- **Move (`M`):**
  - `Ctrl` (toque): alterna modo **Copy** (duplicação).
  - `Alt` (toque/segurar): ativa **Auto-Fold** (dobra faces quando necessário).
  - Pós-ação no VCB: `*N` ou `Nx` (array multiplicativo) e `/N` (array divisivo entre origem e destino).
  - No SU 2025, `RotationGripsInMoveTool: true` habilita alças de rotação diretamente sobre caixas delimitadoras de grupos/componentes.
- **Rotate (`Q`):**
  - `Ctrl` (toque): cópia rotacionada (aceita `*N`/`Nx` e `/N` após confirmar).
  - Setas (`Right`/`Left`/`Up`/`Down`) ou clique-e-arraste a partir do pivô definem o plano/eixo do transferidor.
- **Push/Pull (`P`):**
  - `Ctrl` (toque): cria nova face inicial (extrusão segmentada mantendo a face original).
  - Duplo clique em face: repete a distância da última extrusão.
  - No SU 2025, `AllowPreselectPushPull: true` está ativo.
- **Scale (`S`):**
  - `Ctrl` (toque/segurar): escala simétrica a partir do centro.
  - `Shift` (toque/segurar): alterna escala uniforme vs. não uniforme.
- **Eraser (`E`):**
  - `Ctrl`: Soften / Smooth edges.
  - `Shift`: Hide edges.
  - `Ctrl+Shift`: Unsoften / Unsmooth edges.
- **Paint Bucket (`B`):**
  - `Alt`: conta-gotas (amostra material).
  - `Ctrl`: aplica em todas as faces conectadas com o mesmo material.
  - `Shift`: substitui todas as faces com o mesmo material no contexto atual.
  - `Ctrl+Shift`: substitui em todo o objeto/modelo.
- **Tape Measure (`T`):**
  - `Ctrl`: alterna criação de linhas/pontos-guia vs. somente medição.
- **Offset (`F`):**
  - Duplo clique em face: repete o último deslocamento.
- **Rectangle (`R`) / Circle (`C`) / Arc (`A`) / Polygon:**
  - `Ctrl` no Rectangle: desenha a partir do centro.
  - `Ctrl +` / `Ctrl -` (ou digitar `Ns`, ex. `24s` no VCB): altera número de segmentos de Circle/Arc/Polygon.
- **Measurements / VCB (entrada numérica contextual sem precisar focar):**
  - Comprimento/distância, dimensões `L,W` ou `L;W` (conforme separador regional), ângulo, fator de escala, `Ns` (segmentos), `*N`/`Nx` e `/N` (arrays), confirmados com `Enter`.

### 5.4 Comandos de menu dependentes de seleção (sem atalho padrão no `dell2`)
Comandos como `Make Group`, `Explode`, `Hide`, `Unhide`, `Paste In Place`, `Reverse Faces`, `Orient Faces`, `Flip Along`, `Lock` / `Unlock` e `Intersect Faces` existem apenas quando uma seleção compatível está ativa no contexto (`Edit/Item/...` ou menu de contexto) e **não possuem atalho atribuído por padrão** nas instalações do `dell2`.

### 5.5 Preferências de interação relevantes lidas em `SharedPreferences.json` (SU 2025)
- `ClickStyle: 2` (modo automático: aceita clique-arraste-solte e clique-mova-clique)
- `ContinueLineMode: true`
- `AutoDrawingPlane: true`
- `AllowPreselectPushPull: true`
- `RotationGripsInMoveTool: true`
- `CcwLassoPerformsCrossingSelection: true`
- `ShowInferenceTips: true`

## 6. Comparação do Codex com o BlenderSKP

Dos 20 atalhos configuráveis comuns às duas instalações, 19 têm comandos correspondentes na extensão. A contagem indica o mapeamento de teclas, sem garantir equivalência de cada modificador ou gesto. Falta I, ligado ao recurso legado Image Igloo. Não foram adicionados os exclusivos de 2025 nem os experimentais. Os aceleradores de arquivo, diagnóstico, ajuda e área de transferência seguem a configuração do Blender.

- Corrigida a prioridade das teclas no modo Objeto e na Edição de malha. O mapa agora é instalado nos dois contextos com filtro de viewport e workspace.
- K passou a mostrar arestas posteriores tracejadas. X-Ray mantém o controle separado. Ctrl+G e Backspace simples são conveniências do BlenderSKP.
- Ctrl+A, Ctrl+T e Ctrl+Shift+I operam sobre objetos ou elementos da malha em edição. Ctrl+Shift+E enquadra o modelo e Ctrl+Shift+W chama o zoom por região.
- Alt+Backspace e Ctrl+Y usam o histórico do Blender. O teste de exclusão restaura e remove novamente o grupo.
- A suíte gráfica em tests/test_shortcuts.py simula as 15 teclas de ferramentas nos dois modos, as trocas diretas, seleção, panorâmica por arraste, K, Shift+Z, agrupamento, exclusão e histórico. A coleta do dell2 foi feita com os aplicativos fechados. Os testes interativos foram executados no Blender 5.3.0.
