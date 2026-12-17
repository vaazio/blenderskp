# Análise ao Vivo do SketchUp 2021 (via MCP / agente `IA` em `dell2`) & Plano de Melhorias BlenderSKP

> Dados extraídos ao vivo do **SketchUp 2021.1.332** via MCP (`eval_ruby`, `RenderingOptions`, `UnitsOptions`, `SharedPreferences.json` e testes topológicos em 3D/2D/1D com `abort_operation` limpa) pelo agente `IA` (`dell2/t4`), cruzados com a API real do **Blender 5.3.0** e o código atual do BlenderSKP.

---

## 1. Tradução `Object Mode` ↔ `Edit Mode` do Blender para o Modelo Mental do SketchUp

### Como o SketchUp 2021 funciona (validado ao vivo na Ruby API)
- **Geometria Solta (`model.entities`) = "Sticky Geometry" sem troca de modo:**
  - Uma aresta desenhada sobre uma face `2×2 m` na raiz quebra automaticamente as 2 arestas cruzadas e divide a face (`2 faces`, `7 arestas`, `crossing_edge.faces.length == 2`), sem precisar entrar em modo de edição.
  - **1 clique** = 1 entidade (face ou aresta); **2 cliques** = face + contorno (ou aresta + faces adjacentes); **3 cliques** = toda a ilha conectada (`all_connected`).
  - `Move` / `Scale` em sub-geometria deformam a malha conectada; `Push/Pull` atua direto em qualquer face solta.
- **Grupos e Componentes (`model.active_path`, `active_entities`, `edit_transform`) = Isolamento total:**
  - Desenhar uma linha sobre um Grupo fechado cria aresta solta fora dele sem cortar a face do grupo (`0` faces ligadas).
  - **1 clique** = seleciona contêiner (caixa azul `#0001FF`); **2 cliques** = entra no contexto de edição (`active_path` empilha o grupo); **`Esc` ou clique/2x fora** = sai do contexto.
  - `Push/Pull` **não atua** em Grupo fechado (exige entrar no contexto).
  - **Feedback visual ao editar um Grupo/Componente (`RenderingOptions` exatos do SketchUp 2021):**
    - `InactiveFade = 0.25` (esmaecimento do resto do modelo)
    - `InactiveHidden = false` (*Hide Rest of Model*)
    - `InstanceFade = 0.50` / `InstanceHidden = false` (*Hide Similar Components*)
    - Bounding Box **pontilhada cinza** envolvendo o contexto em edição.
    - Paleta de faces/seleção: frente `#FFFFFF`, verso `#A2B7C6`, seleção `#0001FF`, travado `#FF0000`, arestas `#000000`, `DrawSilhouettes = true` (`2 px`).

### Gaps atuais no BlenderSKP & Melhorias Planejadas

| Aspecto | Estado atual no BlenderSKP | Melhoria proposta para Blender 5.3 |
|---|---|---|
| **Isolamento Grupo vs Solto** | `add_line_segment` já evita grupos (`not skp_is_group`), mas `tool_pushpull` ainda extruda faces de grupos fechados sem exigir entrada no contexto | Respeitar estritamente o contexto ativo: **geometria solta** (`SketchUp_Model` / malhas sem `skp_is_group` nem `skp_is_component`) é editável diretamente em Object Mode; **Grupo/Componente fechado** bloqueia Push/Pull/Lápis interno (exibindo tooltip `"Double-click group to edit"`), e só aceita edição interna quando `obj.mode == 'EDIT'`! |
| **Visual de Edição de Contexto (Edit Mode)** | Nenhuma caixa pontilhada e nenhum esmaecimento do resto da cena | Ao entrar em `EDIT_MESH` (via 2x clique em Grupo/Componente): 1) ativar nativamente no Blender 5.3 `v3d.overlay.show_fade_inactive = True` + `v3d.overlay.fade_inactive_alpha = 0.25` (com snapshot/restore no `theme_manager.py`!); 2) desenhar no GPU overlay (`vcb.py`) a **bounding box pontilhada cinza 3D** do objeto em edição; 3) adicionar toggle **Hide Rest of Model** (`InactiveHidden`) na Default Tray! |
| **Sair do contexto com `Esc` / 2x fora** | `tool_select.py` já sai com 2x clique no vazio, mas `Esc` sozinho em Select não sai do Edit Mode | Vincular `Esc` (quando nenhuma ferramenta modal estiver rodando em `EDIT_MESH` no modo SketchUp) para sair limpo do contexto (`OBJECT`), mantendo 2x clique fora e `Tab`. |
| **1x / 2x / 3x clique em Geometria Solta vs Grupo** | 2x clique entra em Edit Mode em qualquer malha, mas `Move` e `Scale` forçam saída para `OBJECT` (`if context.mode == 'EDIT_MESH': mode_set('OBJECT')`!) | 1) Diferenciar 1x/2x/3x clique em Grupo fechado (1x seleciona objeto, 2x abre contexto) vs Geometria Solta (1x seleciona face/aresta ou objeto, 2x face+bordas, 3x ilha conectada). 2) Permitir que **Move (`M`)**, **Rotate (`Q`)** e **Scale (`S`)** operem tanto em **Objetos/Grupos (`OBJECT`)** quanto em **sub-geometria selecionada (`EDIT_MESH`)** deformando vértices conectados (sticky)! |
| **Auto-Merge + Split Edges & Faces** | Não ativado em `tool_settings` | Ativar `use_mesh_automerge = True` e `use_mesh_automerge_and_split = True` (confirmados no Blender 5.3.0) no modo SketchUp (com snapshot/restore). |
| **Cor de Face Frente/Verso & Seleção** | `face_select` azul suave; verso só aparece no preset `MONOCHROME` | Ajustar `HighlightColor` `#0001FF` na seleção de arestas/objetos e disponibilizar modo visual de verso `#A2B7C6` (shader default com nó `Geometry -> Backfacing` no material `SKP_Default`, dando leitura instantânea de frente branca / verso azul-acinzentado igual ao SketchUp!). |

---

## 2. Referências Gráficas de Pontos e Sistema de Inferência

### Especificação exata extraída do SketchUp 2021

Prioridade de captura (maior → menor):
`Endpoint / Origin / Intersection > Midpoint / Center / Guide Point > On Edge / On Guide Line > On Face > Axis / Parallel / Perpendicular / From Point > Espaço livre`

| Tipo de Inferência | Forma Gráfica (2D nítida na tela) | Cor Exata (SketchUp 2021) | Tooltip |
|---|---|---|---|
| **Endpoint** | Círculo preenchido (+ contorno escuro) | Verde `#00A600` `(0.0, 0.65, 0.0)` | `Endpoint` |
| **Midpoint** | Círculo preenchido (+ contorno escuro) | Ciano `#00D8D8` `(0.0, 0.85, 0.85)` | `Midpoint` |
| **Origin** | Círculo preenchido | Amarelo `#FFD000` `(1.0, 0.82, 0.0)` | `Origin` |
| **Center** (arco/círculo) | Círculo preenchido (hover ~0.5s na borda) | Verde `#00A600` / Ciano | `Center` |
| **On Edge** | **Quadrado** preenchido | Vermelho `#FF0000` `(1.0, 0.0, 0.0)` | `On Edge` |
| **On Face** | **Losango (diamante)** preenchido | Azul `#0000FF` `(0.0, 0.0, 1.0)` | `On Face` |
| **Intersection** | **`X` vermelho** | Vermelho `#FF0000` `(1.0, 0.0, 0.0)` | `Intersection` |
| **Guide Point / On Line** | Quadrado / `X` preto | Preto `#000000` | `Guide Point` / `On Line` |
| **Eixos X / Y / Z** | Linha fina (livre) → **grossa (travada)** | `#FF0000` / `#00A600` / `#0000FF` | `On Red/Green/Blue Axis` |
| **From Point** | Linha **pontilhada** R/G/B a partir do ponto de hover | Cor do eixo (R/G/B) | `From Point` |
| **Parallel / Perpendicular / Tangent** | Linha contínua (fina → grossa travada) | **Magenta `#FF00FF`** | `Parallel / Perpendicular to Edge` |

### Gaps atuais em `vcb.py` e `inference.py` & Melhorias Planejadas
1. **Marcadores vetoriais 2D por forma + cor (`blenderskp/vcb.py`):**
   - Hoje `OVERLAY_STATE.points` desenha apenas um `GL_POINTS` 3D genérico (todos os snaps têm a mesma aparência!).
   - Evoluir para `OVERLAY_STATE.markers: list[tuple[Vector, str, tuple, float]]` renderizados em `POST_PIXEL` (via `location_3d_to_region_2d`): tamanho constante em pixels independente do zoom, com contorno preto `1.2 px` + preenchimento nítido na **forma exata** (`CIRCLE` para Endpoint/Midpoint/Origin/Center, `SQUARE` para On Edge, `DIAMOND` para On Face, `CROSS_X` para Intersection/Guide).
2. **Inferência `From Point` por hover (`blenderskp/tools/inference.py`):**
   - Registrar um `InferenceMemory` leve: se o cursor permanecer `≥ 0.40 s` sobre um `Endpoint` ou `Midpoint`, esse ponto vira referência `From Point`; ao mover o cursor, alinha automaticamente nos eixos X/Y/Z a partir dele desenhando a **linha pontilhada colorida** até o ponto de referência (e combina dois `From Point` para achar a interseção ortogonal!).
3. **Seta para Baixo (`↓`) = Trava Magenta (`Parallel` / `Perpendicular`):**
   - Completar `axis_lock_from_event` com `DOWN_ARROW`: ao pairar sobre uma aresta (ou usar a última aresta de referência), `↓` alterna entre **Paralelo** e **Perpendicular** em **Magenta `#FF00FF`** (linha grossa), completando a memória muscular das 4 setas do SketchUp (`→ X`, `← Y`, `↑ Z`, `↓ Magenta`).
4. **Snap de Interseção (`Intersection` X vermelho) & Detecção de `Center` de Círculo/Arco:**
   - Adicionar detecção de interseção entre guias/arestas coplanares sob o cursor (`X` vermelho) e cálculo do centro ao pairar sobre bordas de círculo/arco (`Center`).

---

## 3. Interface 3D/2D e Comportamento Completo da Ferramenta Scale (`S`)

### Especificação exata extraída do SketchUp 2021 (validado em 3D, 2D inclinado e 1D)
- **Caixa Delimitadora (OBB local vs AABB global):**
  - **1 objeto/Grupo/Componente selecionado:** usa **OBB local** (`local_bounds` transformado pela `matrix_world`), de modo que:
    - Sólido 3D (3 dimensões > 0) → **26 grips** (8 cantos + 12 meios de aresta + 6 centros de face)
    - Plano 2D inclinado (2 dimensões > 0) → **8 grips** (4 cantos + 4 meios de aresta)
    - Aresta 1D rotacionada (1 dimensão > 0) → **2 grips** (2 extremidades)
  - **Múltiplos objetos ou sub-geometria selecionada (Edit Mode):** usa **AABB nos eixos do modelo**.
- **Visual GPU:**
  - Wireframe da caixa em **Amarelo `#FFD000`**.
  - Grips normais em **Verde `#00C800`** (desenhados como cubinhos 3D ou quadrados 2D projetados com contorno escuro para fácil clique).
  - **Hover / Arraste:** grip ativo + **ponto âncora** (oposto por padrão, centro com `Ctrl`) ficam **Vermelhos `#FF0000`**, ligados por **linha pontilhada vermelha**, com tooltip exato (`"Uniform Scale about Opposite Point"`, `"Red, Green Scale about Opposite Point"`, `"Blue Scale about Center"`, etc.).
- **Regras exatas dos modificadores:**
  - **Canto (8 em 3D / 4 em 2D):** padrão = **Uniforme**; segurar `Shift` = **Não-uniforme (3D/2D livre)**.
  - **Meio de aresta (12 em 3D):** padrão = **2 eixos** (3º fixo); segurar `Shift` = **Uniforme (3 eixos)**.
  - **Centro de face / extremidade (6 em 3D / 4 em 2D / 2 em 1D):** padrão = **1 eixo**; segurar `Shift` = **Uniforme (3 eixos)**.
  - **`Ctrl` (toggle ou segurar):** alterna pivô **Ponto Oposto ↔ Centro**.
- **Snap durante arraste:** motor de inferência ativo — passar o mouse sobre `Endpoint`/`Midpoint`/`On Edge`/`On Face` de outra peça projeta o ponto sobre o eixo/plano do grip ativo para igualar dimensões exatas.
- **VCB completo (durante arraste ou logo após confirmar):**
  - Fator único: `2`, `0.5`, `1.25`
  - Espelhamento limpo: `-1` (invertendo sem corromper normais/shading!)
  - Múltiplos fatores: `2, 1.5` ou `2;1;0.5` ou `;2` (mantém eixos omitidos)
  - **Dimensão absoluta com unidade:** `3m`, `250cm`, `1200mm`, `4m;2m` → calcula o fator exato `medida_desejada / dimensão_atual_da_caixa_no_eixo`!

### Gap atual em `tool_move_rot_scale.py` & Implementação Planejada
- O atual `SKP_OT_tool_scale` (~100 linhas) não desenha caixa amarela nem grips, só arrasta `mouse_x`, sempre força saída para `OBJECT` mode e só aceita 1 float sem unidade no VCB.
- **Novo `blenderskp/tools/tool_scale.py` (módulo dedicado):**
  1. Calcula OBB local (objeto único) ou AABB global (multi-objeto / sub-geometria em Edit Mode via BMesh), gerando dinamicamente **26, 8 ou 2 grips** conforme dimensões não-nulas (`> 1e-4`).
  2. Desenha via `OVERLAY_STATE` a caixa amarela `#FFD000`, os grips verdes `#00C800` (ordenados por profundidade para clique preciso!), o grip sob o cursor + âncora em vermelho `#FF0000`, e a linha pontilhada vermelha do pivô ao grip.
  3. Aplica a matriz de escala relativa ao pivô escolhido (`T(pivot) @ R_obb @ S(sx, sy, sz) @ R_obb^-1 @ T(-pivot)`) em objetos (Object Mode) ou vértices selecionados (Edit Mode), tratando `-1` (espelhamento) sem inverter normais em malhas editadas.
  4. Integra snap de inferência durante o arraste e parser VCB completo (`parse_scale_vcb`) suportando fatores simples/múltiplos, `-1` e medidas absolutas com unidade (`m`, `cm`, `mm`, `in`, `ft`).

---

## 4. Proposta de Divisão de Implementação (Zero Conflito, pronta para executar)

Se o VD aprovar, podemos dividir imediatamente entre **Antigravity (`t3q`)** e **Codex (`t3z`)** (com validação cruzada no Blender 5.3 + conferência visual no SketchUp 2021 via `IA` em `dell2/t4`):

- **Frente A — Contexto Edit/Object + Visual SketchUp 2021 + Scale Tool (`S`) completo (Antigravity `t3q`):**
  - `blenderskp/theme_manager.py` (snapshot/restore de `show_fade_inactive`, `fade_inactive_alpha = 0.25`, `use_mesh_automerge`, `use_mesh_automerge_and_split`, paleta exata `#0001FF` / `#A2B7C6`).
  - `blenderskp/vcb.py` (marcadores 2D vetoriais por forma `CIRCLE`/`SQUARE`/`DIAMOND`/`CROSS_X`, caixa pontilhada cinza automática em Edit Mode, parser `parse_scale_vcb` com fator + unidade absoluta).
  - `blenderskp/tools/tool_scale.py` (nova ferramenta Scale completa com OBB/AABB, 26/8/2 grips, `Shift`/`Ctrl`, snap e VCB).
  - `blenderskp/tools/tool_pushpull.py` + `blenderskp/ui/default_tray.py` (bloqueio de Push/Pull em Grupo fechado com aviso + toggle *Hide Rest of Model*).
- **Frente B — Motor de Inferência v2 (`From Point`, `↓` Magenta, `Intersection`, `Center`) + Select/Esc + Testes (Codex `t3z`):**
  - `blenderskp/tools/inference.py` (`From Point` com hover 0.45s, trava `↓` Magenta paralelo/perpendicular, `Intersection` X, `Center` de arco/círculo, `marker_shape` no `InferenceHit`).
  - `blenderskp/tools/tool_select.py` + `blenderskp/keymap_manager.py` (1x/2x/3x diferenciado solto vs grupo, `Esc` sai do Edit Mode).
  - `tests/test_sketchup_parity.py` (testes automatizados headless + GUI para contexto Edit/Fade, marcadores de inferência + From Point + Magenta, e Scale 26/8/2 grips + `-1` + `250cm`).
