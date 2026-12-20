# UI-04 (complemento) — Paste 3D (Z/plano elevado) e Cut/Paste parcial no SketchUp 27.0.300

Ensaio em 20/12/2026, Windows, **SketchUp 27.0.300**, complementando [relatorio.md](../UI-04-paste-cut/relatorio.md).

**Nota sobre aba temporária:** `Ctrl+N` exibiu o aviso *"You are not licensed. You can continue to use SketchUp, but you will not be allowed to start a new file or open an existing file."* Por isso, o ensaio foi executado no modelo `Untitled` inicial (que tinha apenas a figura de escala padrão `persistent_id=45059`), e todas as entidades criadas foram removidas ao final para devolver o modelo limpo, sem salvar.

**Método:** geometria de referência e leitura de `bounds`, `persistent_id`, `active_path`, `selection` e `active_tool_name` via API Ruby (em **polegadas internas**). Comandos `Ctrl+C`, `Ctrl+V`, `Ctrl+X`, `Ctrl+Z` e cliques de confirmação executados pela UI real do Windows (`ui3d.ps1`), com calibração 1:1 entre `view.screen_coords` e cursor (`screen_x = vx + 2`, `screen_y = vy + 146`, escala `1.000`).

## 1. Paste 3D — altura Z e plano elevado

Cenário de referência criado na raiz:
- Bloco `REF_Z50`: X=`100..160`, Y=`100..160`, Z=`0..50` (vértice superior conhecido `V50 = (100, 100, 50)`; centro da face superior `F50 ≈ (130, 130, 50)`).
- Face plana `REF_Z0`: X=`200..260`, Y=`100..160`, Z=`0` (vértice conhecido `V0 = (200, 100, 0)`).
- Origens copiadas:
  - **(a)** `GA_Z0_30`: grupo 20×20×30 em `(0..20, 0..20, 0..30)` (`bounds.min = [0, 0, 0]`).
  - **(b)** `GB_Z15_45`: grupo 20×20×30 elevado em `(40..60, 0..20, 15..45)` (`bounds.min = [40, 0, 15]`).
  - **(c)** Conjunto `GC1_Z0_20` + `GC2_Z10_40`: `GC1` em `(0..20, 40..60, 0..20)` e `GC2` em `(35..55, 40..60, 10..40)` (`bounds.min` combinado `[0, 40, 0]`, delta de `GC2` = `(+35, 0, +10)`).

| Origem copiada | Alvo clicado | `bounds.min` resultante | `bounds.max` resultante | Tool / Sel | Captura |
|---|---|---|---|---|---|
| (a) `GA_Z0_30` (Z=0..30) | `V0 (200, 100, 0)` | `(200.0, 100.0, 0.0)` | `(220.0, 120.0, 30.0)` | `MoveTool` / 1 grupo | [paste-a-v0.png](paste-a-v0.png) |
| (a) `GA_Z0_30` (Z=0..30) | `V50 (100, 100, 50)` | `(100.0, 100.0, 50.0)` | `(120.0, 120.0, 80.0)` | `MoveTool` / 1 grupo | [paste-a-v50.png](paste-a-v50.png) |
| (a) `GA_Z0_30` (Z=0..30) | Face `F50` (Z=50) | `(130.000, 130.048, 50.0)` | `(150.000, 150.048, 80.0)` | `MoveTool` / 1 grupo | — |
| (b) `GB_Z15_45` (Z=15..45) | `V0 (200, 100, 0)` | `(200.0, 100.0, 0.0)` | `(220.0, 120.0, 30.0)` | `MoveTool` / 1 grupo | — |
| (b) `GB_Z15_45` (Z=15..45) | `V50 (100, 100, 50)` | `(100.0, 100.0, 50.0)` | `(120.0, 120.0, 80.0)` | `MoveTool` / 1 grupo | [paste-b-v50.png](paste-b-v50.png) |
| (c) `GC1` (Z=0..20) + `GC2` (Z=10..40) | `V0 (200, 100, 0)` | `GC1: (200.0, 100.0, 0.0)`<br>`GC2: (235.0, 100.0, 10.0)` | `GC1: (220.0, 120.0, 20.0)`<br>`GC2: (255.0, 120.0, 40.0)` | `MoveTool` / 2 grupos | [paste-c-v0.png](paste-c-v0.png) |
| (c) `GC1` (Z=0..20) + `GC2` (Z=10..40) | `V50 (100, 100, 50)` | `GC1: (100.0, 100.0, 50.0)`<br>`GC2: (135.0, 100.0, 60.0)` | `GC1: (120.0, 120.0, 70.0)`<br>`GC2: (155.0, 120.0, 90.0)` | `MoveTool` / 2 grupos | [paste-c-v50.png](paste-c-v50.png) |

**Regra da âncora em 3D (fechada):**
No SketchUp 27.0.300, o `Paste` (`Ctrl+V`) ancora **sempre o canto mínimo 3D `(min_x, min_y, min_z)` da caixa delimitadora combinada da seleção copiada** diretamente no **ponto 3D do cursor/inferência** clicado:
- Não preserva a elevação Z absoluta da origem (`GB_Z15_45` colado em Z=0 caiu para Z=`0..30`, e colado em Z=50 foi para Z=`50..80`).
- Em seleção múltipla com alturas diferentes (`GC1` + `GC2`), o mínimo global (`min_z = 0`, de `GC1`) coincide com o ponto clicado e os deslocamentos relativos 3D (`ΔX=+35, ΔY=0, ΔZ=+10`) são preservados integralmente.

## 2. Cut e Paste em seleção parcial / edição interna

Cenário:
- `G_SRC_PARTIAL`: grupo com 2 faces coplanares conectadas por 1 aresta compartilhada em `X=20` (`2 faces, 7 arestas`: 3 exclusivas de `f1`, 3 exclusivas de `f2`, 1 compartilhada).
- `G_DST_OPEN`: grupo separado com 1 face plana (`1 face, 4 arestas`).

### 2(a) Copiar face + 4 arestas dentro de `G_SRC_PARTIAL` aberto
- **Colar na raiz (`V0`):** criou **1 face + 4 arestas soltas** (não agrupadas) na raiz; os 5 elementos novos ficaram selecionados; `MoveTool` ativa; `bounds.min = (200.0, 100.0, 0.0)`. Captura: [paste-partial-root.png](paste-partial-root.png).
- **Colar dentro de `G_DST_OPEN` aberto (`V0`):** `G_DST_OPEN` permaneceu aberto (`active_path=["G_DST_OPEN"]`); contagem subiu de `1 face / 4 arestas` para **`2 faces / 8 arestas`**; apenas a nova face e suas 4 arestas ficaram selecionadas; `MoveTool` ativa; `bounds.min = (200.0, 100.0, 0.0)`. Captura: [paste-partial-inside-group.png](paste-partial-inside-group.png).

### 2(b) Cut de face conectada dentro de `G_SRC_PARTIAL` aberto

| Seleção cortada (`Ctrl+X`) | Antes (`faces / arestas`) | Depois (`faces / arestas`) | Seleção / ferramenta | Observação | Captura |
|---|---|---|---|---|---|
| Somente face `f1` (0 arestas selecionadas) | `2 / 7` | **`1 / 7`** | vazia / `SelectionTool` | Removeu **só a face**; manteve todas as 7 arestas (inclusive as 3 exclusivas de `f1`). Ao colar esse clipboard na raiz, gerou **`1 face + 4 arestas`** soltas e selecionadas (`MoveTool`). | [cut-connected-face.png](cut-connected-face.png) |
| Face `f1` + 4 arestas (incluindo aresta compartilhada `X=20`) | `2 / 7` | **`0 / 2`** | vazia / `SelectionTool` | A remoção da aresta compartilhada destruiu também a face adjacente `f2` e restaram apenas 2 arestas (`[40,80]–[40,100]` e `[40,100]–[20,100]`). Reproduzido duas vezes (em `MoveTool` e em `SelectionTool`). | [cut-face-and-edges.png](cut-face-and-edges.png) |

## Capturas nesta pasta
- [paste-a-v0.png](paste-a-v0.png) · [paste-a-v50.png](paste-a-v50.png) · [paste-b-v50.png](paste-b-v50.png) · [paste-c-v0.png](paste-c-v0.png) · [paste-c-v50.png](paste-c-v50.png)
- [paste-partial-root.png](paste-partial-root.png) · [paste-partial-inside-group.png](paste-partial-inside-group.png)
- [cut-connected-face.png](cut-connected-face.png) · [cut-face-and-edges.png](cut-face-and-edges.png)
