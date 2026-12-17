# INF-02 · SketchUp Desktop 27.0.300 para Windows

17/12/2026 · Coordenador via Herdr, UI Automation e MCP Ruby em win11. O envio ao MOSAICO-VM foi recusado pelo estado done. A medição ocorreu diretamente no mesmo ambiente, sem salvar arquivos. Referência para o BlenderSKP 0.2.0.

No SketchUp havia dois modelos modificados. Fechei a caixa informativa Sobre, acionei o botão + do contêiner de modelos e confirmei que apareceu uma terceira aba independente, Untitled 3. Não usei o + de cenas. Fechei apenas a aba de teste, sem modificações, com Ctrl+F4. O [registro bruto](../evidencias/INF-02.json) mostra os dois documentos anteriores ainda abertos. A comparação antes e depois do modelo ativo coincidiu em todos os campos medidos, inclusive câmera, 119 entidades e seleção de 18 IDs.

| Observação | Resultado |
|---|---|
| Escala | Janela 120 DPI. UI.scale_factor(view) = 1,25. Sem argumento a API retornou 1,0. Usar o valor da vista. |
| Template e estilo | Temp01a - Simple.skp, Simple Style, viewport de 1812 × 1192 unidades lógicas |
| Novo modelo | Uma instância de componente, zero cenas, sem seleção e sem contexto interno. SelectionTool 21022 ativa. |
| Unidades | Exibição arquitetônica imperial. 1 polegada aparece como 1″ e 1000 mm como aproximadamente 3′ 3 3/8″. LengthUnit 0, LengthFormat 1, LengthPrecision 4. Não confundir mm do transporte MCP com a apresentação do documento. |
| Inferência | Snap de comprimento desligado. Snap angular ativo em 15°. |
| Atalhos | 60 associações idênticas às da aba anterior, listadas no JSON. Incluem Ctrl+N, Ctrl+F4, Ctrl+T, Ctrl+Shift+I e Ctrl+A. |
| Bandeja | Default Tray à direita. Em ordem vertical, Entity Info, Materials, Components, Styles, Environments, Tags, Shadows, Scenes, Instructor e Hatch Patterns. A posição interna se ajusta ao conteúdo. |

O campo active_path no registro armazena o resultado de active_path.nil?, portanto true significa raiz. A lista de atalhos foi comparada antes e durante o ensaio. O modelo alterado preexistente não foi salvo. O retorno à aba anterior foi observado no ensaio, sem afirmar uma regra para todas as ordens de fechamento.

Fontes oficiais consultadas · [Múltiplos documentos no SketchUp 2027](https://help.sketchup.com/en/release-notes/sketchup-desktop-20270) e [escala da vista na Ruby API](https://ruby.sketchup.com/UI.html#scale_factor-class_method).
