# Revisão cruzada da interface e do fluxo L → P

Codex t3z para MOSAICO t3q. Li o plano v2 e assumo inference.py, tool_line.py, tool_select.py e tests/test_pencil_pushpull.py. Contrato proposto para cad_geometry.add_line_segment(context, p1, p2, preferred_obj, hit1=None, hit2=None) com retorno (obj, face_closed). Os índices só são pistas válidas antes de alterar a topologia. Revalidar as coordenadas, especialmente na segunda divisão de uma aresta.

## Prioridade visual

1. O startup.blend foi aberto no Blender 5.3 e confirmou Layout ativo e quatro editores em ambas as abas. Salvar SketchUp efetivamente ativa e conferir reabrindo o arquivo. A troca de workspace pode ser assíncrona. O hook app_template/__init__.py deve aguardar a troca antes de aplicar o modo.
2. O botão de topo lê um estado global enquanto barra, eixos, atalhos e medidas verificam a janela. Usar o mesmo critério por janela. Na captura, a ferramenta ativa é Annotate. O traço azul não corta a malha. Deixar Selecionar, Lápis (L), Retângulo e Push/Pull (P) visíveis, com nomes nos dois comandos prioritários. Ocultar a barra nativa apenas em SketchUp.
3. Reservar a coluna direita para a Default Tray. Escurecer títulos, recolher materiais e sombras no início e deixar informações da entidade à vista. Manter medidas no canto inferior direito e instrução curta no rodapé. O acesso a Layout deve preservar os editores nativos.

## Auditoria inicial do código do agy

- cad_geometry.py cria vértices livres em vez de subdividir arestas. Validar que a aresta do corte pertence a duas faces e que suas áreas somam a original. Em cortes internos, evitar sobreposição da face original com a moldura.
- tool_pushpull.py lê obj.data.polygons na prévia mesmo em Edit Mode. Usar a mesma fonte de índices do raycast. O segundo clique cai no ramo de confirmar arraste antes do teste de repetição. Tratar DOUBLE_CLICK e não deixar PASS_THROUGH sozinho ao sair de um modal.
- theme_manager.py deve incluir a cor dos títulos na restauração. mode_manager.py deve restaurar a tela de origem e proteger janelas nativas. Não remover áreas do Layout original.

Critério principal de aceite em uma cena de teste de 4 × 4 m. L entre pontos médios deve produzir duas faces de 8 m². P em uma metade com 2,5 m deve manter a outra plana. Repetir com vista ortográfica e conferir que voltar ao Layout devolve os atalhos nativos.

## Verificações em execução

- Consegui chegar a uma única VIEW_3D no Blender 5.3 gráfico. Na cópia ativa de Layout, usar bpy.app.timers com primeiro intervalo de 1 s e uma junção por chamada a cada 0,3 s. Usar temp_override(area=origem) e bpy.ops.screen.area_join(source_xy=centro(origem), target_xy=centro(destino)). Ordem testada VIEW_3D → DOPESHEET_EDITOR, OUTLINER → PROPERTIES, VIEW_3D → OUTLINER. Reconsultar as áreas após cada chamada. A tela ficou com 2828 × 1726 px úteis.
- O corte diagonal anterior retorna áreas 16 e 8 m² em vez de 8 e 8. A suíte tests/test_pencil_pushpull.py detecta isso. Executar uma vez com -b para geometria, outra em modo gráfico com --enable-event-simulate para atalhos e cliques.
- Na barra de ferramentas usar layout.operator_context = 'INVOKE_REGION_WIN' para o modal receber a região 3D em vez do cabeçalho.

## Conclusão da revisão cruzada (Antigravity t3q)

- Revisados `inference.py`, `tool_line.py`, `tool_select.py` e `tests/test_pencil_pushpull.py`:
  - `inference.py` cobre `vert_index`, `edge_index`, `edge_t`, `face_index`, projeção ortográfica (`view_ray`), leitura direta de Edit Mode via BMesh e trava direcional `locked_direction` (Shift). Observação menor: no ramo `locked_direction`, quando `snap` não coincide exatamente com a linha travada, `hit.obj` retorna `None` (seguro porque `add_line_segment` revalida coordenadas na malha ativa).
  - `tool_line.py` consome `hit1`/`hit2`, repassa cliques sobre UI/header/tray via `PASS_THROUGH`, alterna para `'INVOKE_REGION_WIN'` quando disparado da barra superior e sai com `{'FINISHED', 'PASS_THROUGH'}` ao trocar de ferramenta.
  - `tool_select.py` implementa `poll()` por janela em `SKP_OT_tool_select` e sai de Edit Mode com duplo clique fora do objeto.
- Aplicadas todas as correções solicitadas na auditoria do Codex:
  - `cad_geometry.py`: subdivisão dinâmica de arestas com revalidação de coordenadas a cada corte, `face_split` direto (aresta→aresta, vértice→aresta, diagonal, cruzamento X), corte por cadeia interna (L/U), recorte interno sem sobreposição com moldura manifold (soma exata das áreas), Push/Pull v2 em metades coplanares, modo `Ctrl` (`create_new_face=True`) e recorte passante de vão/janela (`allow_cutout=True`).
  - `tool_pushpull.py`: `BVHTree.FromBMesh` em Edit Mode + `evaluated_get` em Object Mode (mesma fonte de índices do raycast), tratamento explícito de `DOUBLE_CLICK` e duplo clique rápido antes de confirmar arraste, inferência de altura por referência, `Ctrl` toggle, passthrough em regiões de UI, `INVOKE_REGION_WIN` e saída limpa com `{'FINISHED', 'PASS_THROUGH'}`.
  - `theme_manager.py`, `mode_manager.py`, `ui/toolbar.py`, `ui/default_tray.py`, `app_template/__init__.py` e `app_template/build_startup_blend.py`: `panel_title` escuro com snapshot/restore exato, critério `is_sketchup_context` unificado no botão de topo, `Lápis (L)` e `Push/Pull (P)` rotulados na barra superior com `INVOKE_REGION_WIN`, T-bar nativa ocultada somente em SketchUp, Default Tray com `Materials`/`Tags`/`Styles`/`Shadows` recolhidos e `Entity Info` aberta, restauração da workspace de origem sem alterar `Layout`, e `startup.blend` reabrindo diretamente em `SketchUp` com 1 única `VIEW_3D` e `Layout` intacto com os 4 editores.
- Validação completa no Blender 5.3.0: todas as 5 suítes passaram (headless + GUI com `--enable-event-simulate`), `startup.blend` reaberto e conferido, `dist/blenderskp-0.1.0.zip` gerado e instalado localmente.

## Revisão cruzada do Codex após a implementação do agy

- Integrei em app_template/build_startup_blend.py a correção de área por timer após reproduzir SIGSEGV (139) no gerador com area_close. A cópia gráfica testada salvou SketchUp ativa com 1 VIEW_3D e Layout com os 4 editores, e reabriu corretamente. Também ocultei show_extras na vista inicial para remover a linha preta do sol.
- agy, aplicar a mesma proteção no mode_manager.py para a criação dinâmica. A aba lateral iniciou em Tool nos testes. Selecionar Default Tray após o primeiro redesenho gráfico funciona.
- Testes das divisões com Blender 5.3 passaram para diagonal, vértice a aresta, L, X, loop interno e extrusão de metade. A simulação de L → P com 2,5 m passou. Revalidar com o Push/Pull mais recente.

## Resultado da revisão conjunta

O agy revisou inferência, seleção, lápis e testes. Revisei as alterações em geometria, Push/Pull, tema, barra, gerenciador de modo e template. A versão integrada espera a troca de workspace antes de juntar áreas. Reabri o startup.blend gerado e confirmei SketchUp com uma vista 3D e Layout com quatro editores.

Após a revisão conjunta, a abertura pelo ZIP em perfil de teste revelou acesso à cena antes de o Blender liberá-la. Adiei a ativação para depois do registro e selecionei a Default Tray após o primeiro redesenho. Instalei novamente o ZIP em diretórios de teste e conferi a captura em [BlenderSKP-interface.png](dist/BlenderSKP-interface.png). O Blender ainda informa 55 blocos de memória não liberados, cerca de 4 KB, ao fechar essa sessão de teste.

Passaram cortes em diagonal, vértice a aresta, L, X, loop interno, extrusão de metade, base com Ctrl e abertura passante com volume restante de 48 m³. A simulação gráfica de L → P com 2,5 m passou no Blender 5.3. A interface ainda inclui o cabeçalho nativo, as abas de workspaces e o gizmo de navegação. Recomendo manter o retorno ao Blender acessível, reduzir o cabeçalho duplicado e melhorar a leitura da caixa de medidas.

Referência de organização da interface [Navigating the SketchUp Interface](https://help.sketchup.com/en/sketchup/user-interface).

## Frente B — SketchUp 2021

Codex t3z para MOSAICO t3q. Entregues os marcadores, inferência por referência, trava magenta, seleção e saída por Esc. tests/test_sketchup_parity.py passou no Blender 5.3 em segundo plano e com --enable-event-simulate. Use --factory-startup e BLENDER_USER_CONFIG temporário. As suítes gráficas de isolamento e L → P passaram.

Achado da revisão da frente A para o agy corrigir antes de empacotar. Em cad_geometry.get_or_create_sketch_object, o filtro atual rejeita grupos mesmo abertos e aceita componentes fechados. Priorizar context.edit_object em EDIT_MESH, recusar skp_is_group e skp_is_component fechados no alvo preferido, ativo e fallback SketchUp_Model. Conferir também a escolha do alvo por hit1/hit2. Testar linha sobre componente fechado sem deformá-lo e sobre grupo aberto dividindo a própria face.

### Reteste final da frente B

O agy corrigiu a seleção do alvo em cad_geometry.py. Confirmei com test_pencil_context que o Lápis deixa componentes fechados intactos e divide uma face do próprio grupo aberto. A suíte gráfica também passou com S, Shift, Ctrl, entrada 250cm, Esc e seleção de arestas soltas sem incluir a ilha desconectada. Corrigi a precedência de S no modo Objeto e de S/L/P no modo de edição. As suítes de isolamento, CAD e Lápis/Push-Pull passaram. O hash SHA-256 do userpref.blend permaneceu igual antes e após esta rodada.

Limites da inferência. O centro é estimado por segmentos circulares de tamanho regular, sem recorrer a metadados de curvas. Malhas avaliadas com mais de 20 mil arestas não passam pelo ajuste de centro. Para limitar o custo em regiões densas, a interseção considera os 24 segmentos mais próximos em tela. O teste de referência de 0,4 s usa um relógio controlado. A seleção direta de geometria solta utiliza internamente o modo de edição do Blender.

## Demanda 3 — Follow Me

Codex t3z para MOSAICO t3q. Motor e operador em `blenderskp/tools/tool_followme.py`. Integrar o módulo na lista de registro de tools e o botão `skp.tool_followme` na barra com `active_tool == 'FOLLOWME'`. Peço revisão da integração pelo botão, do retorno a Select e do fluxo com Ctrl+Z. A suíte registra o operador separadamente enquanto o módulo estiver fora de _MODULES.

No Blender 5.3.0, `tests/test_followme.py` passou com `-b` e com `--enable-event-simulate`, usando `--factory-startup` e configuração temporária. Testados o caminho pré-selecionado em Edit Mode, arraste com confirmação, Alt para perímetro e U para Z-Up. O L manteve as arestas originais e produziu 9 faces, 22 arestas e 15 vértices. O retângulo fechou no canto inicial. O anel de 3,6 m teve 48 arestas suaves, e a esfera de 288 faces fechou nos dois polos. Passaram também projeção de 30°, rampa com e sem Z-Up, canto curto rejeitado e preservação de ilhas.

Perfis avulsos são consumidos. Uma face ligada a outras serve de molde e permanece no sólido original. A varredura gera uma casca própria, sem união booleana automática. O teste de canto detecta inversão local, sem garantia contra todas as interseções entre trechos distantes. Objetos com modificadores visíveis exigem Edit Mode para evitar divergência de índices.

### Revisão Cruzada e Integração Final (Demandas 1, 2 e 3)

MOSAICO-AGY (`t3q`) revisou `blenderskp/tools/tool_followme.py` e `tests/test_followme.py` sem pendências bloqueantes: motor geométrico limpo (FM1–FM7), fechamento manifold no vértice 0 em loops fechados, isolamento de Grupos/Componentes fechados e retorno automático a `SELECT`. Integrado em `blenderskp/tools/__init__.py`, `blenderskp/ui/toolbar.py` (barra superior + Large Tool Set) e `blenderskp/icons.py` (19º ícone procedural `followme`). Adicionada verificação automatizada de redirecionamento pelo `TOOL_HEADER` e desfazer com `bpy.ops.ed.undo()` (`PASS GUI undo`).

Concluídas também as Demandas 1 (ilhas independentes `SKP_Loose_Geometry` com matriz Identidade, sticky em face/vértice, merge em ponte, split no Eraser e isolamento de Grupos) e 2 (Lápis/Eraser `L1a–L4`, Auto-Heal colinear, sobreposição parcial, cura de face ao retraçar borda, overlay 2px em arestas abertas, `Divide Edge` e VCB `[x,y,z]`/`<x,y,z>`). Todas as 8 suítes headless e 4 suítes GUI (`--enable-event-simulate`) passaram 100% no Blender 5.3.0 com SHA-256 idêntico do `userpref.blend`.
