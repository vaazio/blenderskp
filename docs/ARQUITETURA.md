# Auditoria técnica e estratégia de reaproveitamento

[Mapa de módulos e testes](pesquisas/codigo.md) · [análise anterior](../COLLAB_REVIEW_CODEX.md) · [revisão da interface](../REVISAO_INTERFACE.md)

A extensão registra operadores e sobreposições em uma vista dedicada. A ordem abaixo protege os módulos compartilhados. Evitar substituir motores existentes antes de reproduzir uma diferença. Não há alteração de API ou formato .blend nesta entrega.

Sistema | Reutilizar | Risco e decisão
---|---|---
INF, UI, HUD | mode_manager, theme_manager, ui, cursors e template | Isolar preferências por janela e testar restauração ao sair de uma prévia
EVT, UND, SEL | keymap_manager, operadores modais e tool_select | Distinguir seleção de malha, seleção interna e objetos nativos. Investigar [INF-01](especificacoes/INF-01.md)
CTX, GRP | sinalizadores de grupo e componente, contexto de edição | Testar matriz mundial e hierarquia antes de generalizar instâncias
NAV, SNP | tool_navigation, inference.infer_point e projeção na tela | Cruzar oclusão com escala e densidade. Repetir casos com mais de 4 mil arestas citados pela revisão anterior
GEO, FAC | cad_geometry, add_line_segment e get_virtual_face_world_loops | Manter arestas internas de ligação fora de seleção, pintura e contagens lógicas. Conferir incidência e áreas, inclusive em [W3](experimentos/W3.md)
VCB, LIN, RET, CUR | parser de vcb e operadores de desenho | Separar estado transitório de gravação da malha. Confirmar quando a medida substitui o valor anterior
PPL, OFF | tool_pushpull, tool_offset e offset_face | A prévia de Offset usa raio ao centro. Comparar deslocamento perpendicular em trapézio. Registrar W3 antes de mudar topologia
MOV, ROT, SCL, FOL | tool_move_rot_scale, tool_scale e tool_followme | Cobrir seleção parcial, cancelamento, caminhos fechados e pivô local
MAT, STY, LUZ | materials, tool_paint, theme_manager e testes de sombras | Verificar herança, reversão do material e restauração do motor
Demais grupos | Avaliar recursos nativos antes de criar operadores | A presença de menu não comprova uma operação. Levantar lacunas por comando no início do grupo

## Evidência de execução

Blender 5.3.0 Flatpak, configuração temporária de fábrica e opção de saída por erro Python. As cinco execuções em segundo plano atingiram marcadores positivos. A parte gráfica da suíte de inferências ficou fora da execução em segundo plano.

- [Geometria solta e linhas](validacoes/test_loose_and_line_parity.log)
- [Robustez CAD](validacoes/test_cad_robustness.log)
- [Faces com furos](validacoes/test_virtual_faces_holes_skp2021.log)
- [Push/Pull](validacoes/test_pushpull_sketchup2021.log) passou segundo os critérios atuais, com divergência W3
- [Exclusão e extrusão](validacoes/test_inference_pushpull_delete_2027.log), trilhas 1 e 3
- [Atalhos em segundo plano](validacoes/test_shortcuts.log) terminou sem executar o temporizador. A [execução gráfica](validacoes/atalhos-gui.log) falhou na linha 92. Após a falha houve avisos de memória gráfica e o Blender anunciou gravação de relatório de falha. Causa não confirmada.

Para reproduzir as cinco suítes a partir da raiz

```bash
for f in tests/test_{loose_and_line_parity,cad_robustness,virtual_faces_holes_skp2021,pushpull_sketchup2021,inference_pushpull_delete_2027}.py; do
  flatpak run --env=BLENDER_USER_CONFIG=/tmp/blskp-plan --filesystem="$PWD:ro" org.blender.Blender -b --factory-startup --python-exit-code 1 --python "$PWD/$f" || break
done
```

## Pontos de controle após a revisão do MOSAICO

A lógica de sombras em theme_manager condiciona alterações globais à existência de uma única janela. Verificar se a diferença visual em duas janelas decorre do isolamento intencional antes de propor mudanças. Os operadores de transformação usam selected_objects em Object e o objeto em edição em Edit. Validar seleção parcial antes de reutilizar a transformação do objeto inteiro. Na geometria, começar pelo motor de faces lógicas, pelas operações planares _union_polygons_2d e _subtract_polygon_2d e por auto_heal_bridge_edges. Evitar reescrever o motor ao resolver uma divergência de prévia.
