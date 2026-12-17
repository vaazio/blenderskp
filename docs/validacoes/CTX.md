# CTX · Resultados locais de 17/12/2026

A [observação no Windows](CTX-01.md) e a [especificação](../especificacoes/CTX-02.md) orientam os testes. O escopo é a edição de malhas marcadas com skp_is_group ou skp_is_component e relacionadas por parent. A criação de hierarquias pela interface fica para GRP.

## CTX-03 e CTX-04 · Caminho e proteção

Na 0.2.2 a [linha externa](0.2.2/ctx-base.log) atingiu a malha sem marca dentro de um grupo. A 0.2.3 passa a verificar os ancestrais. O [teste de geometria](../../tests/test_context_geometry.py) mediu os extremos mundiais (7,32,5) e (10,32,5). Fora do grupo a face conservou quatro arestas e a nova linha ficou separada. Dentro do componente surgiram duas faces e sete arestas. O pai permaneceu intacto. A hierarquia de controle sem marcas continuou editável. Ver [5.2.6](0.2.3/test_context_geometry-52.log) e [5.3.0](0.2.3/test_context_geometry-53.log).

## CTX-05 · Seleção e visibilidade

O [primeiro clique na 0.2.2](0.2.2/ctx-ui.log) selecionava o filho diretamente. Na 0.2.4 o [ensaio gráfico](../../tests/test_context_ui.py) usa cliques e Esc simulados na janela real. Os comandos de menu são chamados pelo despachante da barra. O primeiro clique seleciona o grupo externo. O duplo clique abre um nível por vez. Esc, clique no vazio e Close Group/Component voltam um nível com Select. Um filho selecionado sem abrir perde a seleção ao fechar o grupo.

Hide Similar Components usa a malha compartilhada como referência. Hide Rest of Model mantém o ramo em edição. O teste verifica um objeto previamente oculto e a saída para o Blender durante o isolamento. A extensão preserva uma visão local já criada pelo usuário e nesse caso não aplica o filtro adicional.

## CTX-06 · Regressão local da 0.2.4

Ensaio | Blender 5.2.6 LTS | Blender 5.3.0
---|---|---
Contexto | [log](0.2.4/ctx-52.log) · [captura](0.2.4/ctx-52.png) | [log](0.2.4/ctx-53.log) · [captura](0.2.4/ctx-53.png)
Geometria | [log](0.2.4/test_context_geometry-52.log) | [log](0.2.4/test_context_geometry-53.log)
Linhas | [log](0.2.4/test_loose_and_line_parity-52.log) | [log](0.2.4/test_loose_and_line_parity-53.log)
Push/Pull | [log](0.2.4/test_pushpull_sketchup2021-52.log) | [log](0.2.4/test_pushpull_sketchup2021-53.log)
Cliques e recarga | [log](0.2.4/test_workspace_isolation-52.log) | [log](0.2.4/test_workspace_isolation-53.log)
Duas janelas | [log](0.2.4/test_inf_isolation-52.log) | [log](0.2.4/test_inf_isolation-53.log)

As seis suítes passaram nas duas versões. A divergência conhecida de [W3](../experimentos/W3.md) permanece fora deste ciclo. Ambos os Blenders validaram o manifesto. No Flatpak 5.3 os 54 arquivos instalados coincidiram com o ZIP e o registro funcionou. O SHA-256 de userpref.blend permaneceu 323d98f4198ae7d43224a4ec0877a9c558d732f509c5beba62d729af3c0421b3.

## Repetição com as dimensões da VM · 0.2.4

O [teste de referência](../../tests/test_context_reference.py) usa uma unidade Blender por polegada da API Ruby para comparar os números sem conversão. O grupo desloca 100 em X e o componente desloca (20,30,0), gira 30° e aplica escala de 2 em X, 1,5 em Y e 1 em Z. O traço liga (0,5,0) a (10,5,0) no quadrado local de lado 10.

Em [5.2.6](0.2.4/ctx-reference-52.log) e [5.3.0](0.2.4/ctx-reference-53.log) os pontos mundiais coincidiram com o cálculo analítico dentro de 0,00002 unidade, margem para arredondamento em ponto flutuante na coordenada 133. O traço externo ficou na raiz. O interno gerou duas faces de área local 50 e sete arestas, inclusive na segunda instância. O pai permaneceu sem arestas.

## Seleção e regressão · 0.2.5

Ao entrar pelo filho, o Blender podia recuperar seleções antigas da malha. O [registro da 0.2.4](0.2.4/ctx-states-53.log) mostra seis faces selecionadas no grupo, no componente e ao voltar ao grupo. A 0.2.5 limpa a seleção de malha na entrada de cada nível. A regressão inclui os contêineres atingidos diretamente pelo mouse e a troca de janela durante uma prévia.

Ensaio | Blender 5.2.6 LTS | Blender 5.3.0
---|---|---
Eventos e visibilidade | [log](0.2.5/ctx-52.log) · [captura](0.2.5/ctx-52.png) | [log](0.2.5/ctx-53.log) · [captura](0.2.5/ctx-53.png)
Cenário da VM | [log](0.2.5/test_context_reference-52.log) | [log](0.2.5/test_context_reference-53.log)
Geometria | [log](0.2.5/test_context_geometry-52.log) | [log](0.2.5/test_context_geometry-53.log)
Linhas | [log](0.2.5/test_loose_and_line_parity-52.log) | [log](0.2.5/test_loose_and_line_parity-53.log)
Push/Pull | [log](0.2.5/test_pushpull_sketchup2021-52.log) | [log](0.2.5/test_pushpull_sketchup2021-53.log)
Cliques e recarga | [log](0.2.5/test_workspace_isolation-52.log) | [log](0.2.5/test_workspace_isolation-53.log)
Duas janelas | [log](0.2.5/test_inf_isolation-52.log) | [log](0.2.5/test_inf_isolation-53.log)
Regiões da interface | [log](0.2.5/test_viewport_regions-52.log) | [log](0.2.5/test_viewport_regions-53.log)

### Decisão do coordenador

Os casos mínimos CTX passaram no Blender 5.2 e 5.3. Com Select, o grupo e o componente abrem por nível. Uma face selecionada é descartada ao sair. O grupo permanece ativo apenas enquanto representa o caminho aberto. Ao voltar à raiz, a seleção fica vazia. Com Linha em contexto, o primeiro Esc cancela a prévia e o segundo mantém a ferramenta. Espaço devolve Select. O caso de dois cortes com coordenadas diferentes está documentado na [contraprova da VM](CTX-01.md).

A comparação cobre geometria, transformação, proteção do grupo, comandos de ocultação e restauração de seleção. A aparência do contorno de edição, a intensidade do esmaecimento, o clique adicional após abertura e o encadeamento completo da ferramenta Linha ainda exigem comparação própria. Permanecem em aberto nas dimensões de aparência, interação e limites. O grupo GRP trata a criação e gestão das instâncias.
