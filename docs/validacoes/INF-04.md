# INF-04 · Preferências e atalhos

Na [0.2.0](0.2.0/isolamento.log), os dois ciclos deixavam skp.select_click e skp.context_menu registrados no mapa de complementos ao sair, até desregistrar a extensão. Os operadores já limitavam a execução ao modo dedicado. Não foi observada perda de atalhos pessoais. A revisão 0.2.1 moveu o registro dos dois itens para keymap_manager, mantendo prioridade da interface sobre os cliques na cena.

Na [0.2.1](0.2.1/isolamento.log), os dois ciclos passaram no Blender 5.3.0 com o atalho de controle Ctrl+F8, cor de vértice personalizada, cores de seleção, zoom no ponteiro e mapa de complementos intactos. O experimento [workspace](0.2.1/workspace.log) também passou em seleção por cliques, separação de janelas e recarga. A parte seguinte do ensaio de isolamento falhou por causa de SKP_Sun. Essa falha pertence à INF-05.
