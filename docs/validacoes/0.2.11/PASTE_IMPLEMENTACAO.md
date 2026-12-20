# Paste no BlenderSKP 0.2.11

Paste ficou disponível no menu Edit, na busca de comandos e em Ctrl+V para geometria do buffer da sessão. Com o buffer vazio, a busca e o menu sinalizam a indisponibilidade. O atalho usa o mesmo comando e consome Ctrl+V no viewport do BlenderSKP.

A prévia é desenhada no viewport que iniciou a colocação e acompanha a inferência do cursor. Um clique confirma a posição, cria objetos com malhas independentes do buffer e seleciona as raízes coladas. As instâncias da mesma colagem conservam os vínculos internos de malha. Esc encerra a prévia e retorna a Select preservando cena e seleção. Trocar de ferramenta pelo toolbar também encerra a colocação. O buffer permite colagens sucessivas. Undo e Redo limpam o buffer antes que o Blender troque os dados da cena.

Paste requer Object Mode, viewport fora de Local View e coleção ativa visível e editável. É possível copiar uma seleção em Edit Mode e colá-la na raiz após sair da edição. A captura foi corrigida para preservar um vértice selecionado quando o descarte das arestas vizinhas o deixa isolado. Se uma transformação de origem depender de cisalhamento em uma raiz sem pai e não puder ser representada pelo novo objeto, a confirmação cancela e remove os objetos e malhas criados pela tentativa.

A âncora de uma raiz componente única é a origem do componente. Para geometria solta e conjuntos, a convenção provisória usa o centro XY e o menor Z dos vértices em coordenadas mundiais. A confirmação e a âncora dos conjuntos ainda aguardam comparação no SketchUp. [Contrato parcial](../../especificacoes/UI-04-Paste.md)

## Blender 5.3.0 Flatpak

- `test_geometry_paste.py` verifica independência do buffer, hierarquia aninhada com transformação mundial, instâncias compartilhadas, colagens repetidas, vértice isolado e reversão de erro, com o marcador `PASS Paste materialization, transforms, shared instances, repetition, rollback and isolated vertex`. [Resultado](20261218T184315Z-paste-core-uezv4m4m/resumo.md)
- `test_command_state.py` e `test_geometry_clipboard.py` verificam as regras de disponibilidade e a regressão do Copy. [Resultado](20261218T184328Z-ui-core-7fka6ann/resumo.md)
- `test_geometry_paste_ui.py` simula eventos no viewport para verificar buffer vazio, indisponibilidade em edição, menu, busca, Ctrl+V, cancelamento com Esc e Select, confirmação e Undo, com o marcador `PASS Paste menu, search, Ctrl+V, Escape, placement and Undo`. [Resultado](20261218T184402Z-paste-gui-9ty76jur/resumo.md)
