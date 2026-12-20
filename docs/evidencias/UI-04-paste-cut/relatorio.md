# UI-04 — Paste, Cut e Hide → Undo no SketchUp 27.0.300

Ensaio em 20/12/2026, Windows. Criei a aba temporária **Untitled 2** com grupo G1 (30 × 30), componente C1 (20 × 20), face solta com 4 arestas (25 × 25) e grupo G2 (15 × 15). Fechei a aba pelo **No** no pedido de salvamento; a aba original **Untitled** voltou a ficar ativa. Os números de coordenadas abaixo são da API Ruby do SketchUp, em **polegadas internas**; servem para comparar posições, não para definir unidades de interface.

Método: atalhos e menus pela UI com mouse/teclado; busca nativa pelo botão da toolbar, texto digitado no popup e Enter no primeiro resultado. Consultei Ruby apenas para conferir IDs persistentes, seleção, ferramenta, contexto de edição, caixas delimitadoras e contagem de entidades. Capturas PNG nesta pasta.

## Paste

| Seleção copiada | Resultado após Ctrl+V e clique em (1600, 900) | Evidência |
|---|---|---|
| 1 componente C1 | Novo `ComponentInstance`; seleção do novo exemplar; ferramenta `MoveTool`. Caixa mínima `(-15.386, 327.820, 0)`. | [componente](component-confirmed.png) |
| 1 grupo G1 | Novo `Group`; seleção do novo grupo; `MoveTool`. Caixa mínima idêntica. | [grupo](group-confirmed.png) |
| Face solta + 4 arestas | Nova face + 4 arestas soltas (não agrupadas); todos os cinco elementos novos selecionados; `MoveTool`. Caixa mínima idêntica. A contagem na raiz passou de 1 face/4 arestas para 2 faces/8 arestas. | [solta](loose-confirmed.png) |
| G1 + C1 + G2 | Três novos objetos selecionados; `MoveTool`. Mínimos `(-15.386,327.820)`, `(54.614,327.820)` e `(54.614,397.820)`: os deslocamentos originais de 70 em X/Y foram preservados. | [mista](mixed-confirmed.png) |

**Âncora observada:** no mesmo ponto de confirmação, todos os casos colocaram o mínimo X/Y da caixa delimitadora do objeto/conjunto no mesmo lugar. Fiz um controle com componente cuja origem da instância era `(160,0)`, mas cuja geometria começava em `(170,0)`. Após colar, o mínimo da geometria ficou em `(-15.386,327.820)` e a origem em `(-25.386,327.820)`: a âncora segue a caixa delimitadora da geometria, não a origem interna do componente. [Controle com origem deslocada](offset-component.png).

**Estado e histórico:** Ctrl+V entrou em `PasteTool` com a cópia presa ao cursor e seleção temporária dos novos elementos; antes do clique, a contagem de geometria na raiz não cresceu. O clique confirmou a geometria, conservou os novos elementos selecionados e ativou `MoveTool`. Undo removeu a colagem e limpou a seleção, mantendo `MoveTool`; Redo recriou a colagem, sem selecionar novamente. Outro Ctrl+V depois de Undo/Redo entrou em `PasteTool`: o clipboard sobreviveu. Uma segunda colagem confirmada do mesmo conteúdo também criou outro grupo, selecionado com `MoveTool`. [Colagem repetida](repeat-paste.png).

**Caminhos de comando:** Ctrl+V foi executado para as quatro seleções. **Edit > Paste** foi acionado diretamente e entrou em `PasteTool`. A busca por “Paste” mostrou o comando habilitado; Enter entrou em `PasteTool` e um clique confirmou o grupo selecionado com `MoveTool`. [Busca](search-paste.png) · [resultado](search-paste-confirmed.png). Edit também oferece **Paste In Place**, comando distinto: no ensaio ele colocou um grupo nas coordenadas originais e deixou `SelectionTool` ativa; não confundir com Paste.

**Contexto de edição:** copiei C1 na raiz, abri G1, colei e confirmei. O novo componente apareceu em `G1.entities`; a edição de G1 permaneceu aberta, o novo componente ficou selecionado e `MoveTool` ativa. Depois copiei G2 na raiz, abri C1 e confirmei Paste: o novo grupo apareceu em `C1.definition.entities`, com a edição de C1 ainda aberta e `MoveTool` ativa. A definição C1 tinha quatro instâncias naquele momento, portanto a alteração na definição é compartilhada por elas. [Dentro do grupo](paste-inside-group.png) · [dentro do componente](paste-inside-component.png).

## Cut

| Contexto/seleção | Disponibilidade |
|---|---|
| Raiz, seleção vazia | Cut desabilitado em Edit e na busca. [Edit sem seleção](edit-menu-no-selection.png) · [busca](search-cut-no-selection.png) |
| Raiz, face + arestas; grupo; componente | Cut habilitado (matriz anterior em [UI-04.md](../UI-04.md), com capturas de cada contexto); grupo conferido novamente em [Edit](edit-menu.png) e [busca](search-cut-selected.png). |
| Grupo aberto, seleção vazia | Cut desabilitado na matriz anterior em [UI-04.md](../UI-04.md). |
| Grupo aberto, face + arestas selecionadas | Cut habilitado e executado pela busca neste ensaio. [Busca no grupo](search-cut-inside-group.png). |

**Efeito:** Ctrl+X em G2 removeu o grupo da raiz, limpou a seleção e manteve `SelectionTool`. Undo restaurou o grupo e deixou a seleção vazia. Paste após esse Undo continuou disponível, criou um novo grupo no ponto escolhido e ativou `MoveTool`: o clipboard de Cut sobreviveu ao Undo. [Depois de Cut](cut-after.png).

**Vias alternativas:** Edit > Cut removeu G2 e limpou a seleção, com `SelectionTool` ativa. [Depois de Edit > Cut](edit-cut-after.png). A busca por “Cut” habilitada e Enter removeram G1, também limpando a seleção. Em face + 4 arestas soltas, Ctrl+X reduziu as contagens da raiz de 2 faces/8 arestas para 1 face/4 arestas; Undo as restaurou, mas a seleção continuou vazia. Dentro de um grupo aberto, Cut pela busca esvaziou o conteúdo (1 face + 4 arestas); Undo o restaurou no mesmo contexto de edição, com seleção vazia.

## Hide → Undo

Com G2 selecionado, **Edit > Hide** tornou `hidden?` verdadeiro, limpou a seleção e manteve `SelectionTool`. Undo tornou `hidden?` falso e **não** restaurou a seleção; a geometria não foi apagada. [Após Hide](hide-after.png) · [após Undo](hide-undo.png).

## Limite da medição

A posição em tela foi repetida para comparar a âncora entre tipos, e a caixa delimitadora foi conferida por Ruby. Não medi uma coordenada 3D independente para o clique nem variei plano de inferência/altura Z; a conclusão da âncora é sobre este cenário coplanar em Z=0.
