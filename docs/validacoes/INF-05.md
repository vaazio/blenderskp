# INF-05 · Retorno à vista nativa

## Reprodução na 0.2.1

O [ensaio de isolamento](0.2.1/isolamento.log) mostrou que sair durante o Push/Pull restaurava a malha, a área, o mundo e as opções EEVEE, mas deixava o sol auxiliar ligado à cena. A janela seguinte herdava essa luz. Um [controle adicional](0.2.1/luzes.log) mostrou que o mundo existente do usuário era reutilizado quando se chamava SKP_ShadowWorld.

## Revisão 0.2.2

O módulo theme_manager acompanha as luzes por identificador de sessão. Ao desligar sombras ou sair, restaura rotação, potência, ângulo e uso de sombra das luzes gerenciadas preexistentes. Desvincula da cena o sol que criou, removendo os dados temporários apenas quando ficam sem usuários. O mundo temporário é separado de qualquer mundo homônimo preexistente.

No [teste gráfico](../../tests/test_inf_isolation.py) a prévia alterou os vértices do cubo antes da saída. Na volta, os vértices e as faces coincidiram com o original. Área, câmera, regiões, overlays, opções EEVEE, luzes, mundo e unidades passaram nas verificações em uma e duas janelas. Com duas janelas, a cena compartilhada manteve a luz nativa durante o modo dedicado e a janela nativa rejeitou a ferramenta de desenho. A inspeção se limita aos campos registrados. Não se simulou fechamento forçado do processo.

O [teste de luzes](../../tests/test_inf_lights.py) cobre mundo e sol com nomes coincidentes, luz já gerenciada e alternância ligada → desligada → ligada → saída. Conferir também as [execuções por versão](INF-06.md).
