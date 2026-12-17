# CTX-02 · Caminho de edição

SketchUp 27.0.300 para Windows. Contêineres deste ciclo são malhas BlenderSKP marcadas como grupo ou componente e ligadas por parent. A criação de estruturas aninhadas, conversão de coleções e gestão completa de instâncias cabem ao grupo GRP.

| Contexto | Ação | Resultado a conferir |
|---|---|---|
| Raiz | Clicar numa face de componente dentro de grupo | Selecionar o grupo externo, sem abrir o filho |
| Raiz | Duplo clique no grupo | Entrar no nível do grupo |
| Grupo | Duplo clique no filho | Ativar a malha do filho sem alterar a transformação |
| Filho | Esc com Select, clique no vazio ou Edit → Close Group/Component | Voltar um nível e liberar a visibilidade exclusiva do filho |
| Grupo | Fechar contexto | Voltar à raiz e restaurar a visibilidade anterior |
| Em edição | View → Hide Rest of Model | Exibir o contexto ativo e descendentes, preservando os ocultos anteriores |
| Componente | View → Hide Similar Components | Suprimir outras instâncias da mesma malha durante edição, sem afetar objetos independentes |

A tecla Esc cancela primeiro a prévia quando outra ferramenta a consome. A saída com Select não desfaz geometria confirmada. O controle negativo é uma relação pai e filho nativa sem nenhuma marca de contêiner. Não converter uma hierarquia arbitrária em grupo.

## Casos de aceitação

- CTX-03. Grupo com translação (10,20,3), rotação Z de 90° e escala (2,3,1). Componente filho com translação local (4,1,2), rotação Z de −90° e escala (0,5 em X, 2 em Y e 1 em Z). O segmento local entre (0,1,0) e (2,1,0) deve ligar (7,32,5) a (10,32,5) no mundo. Conferir os dois sentidos com tolerância de 0,00001 unidade Blender, coerente com o corte mínimo de segmento do motor.
- CTX-04. A mesma linha na raiz gera uma aresta independente. A face interna conserva quatro arestas. Ao editar o filho a linha cria duas faces e sete arestas sem alterar o pai. Repetir a proteção com malha interna sem marca própria. Bloquear Push/Pull em alvo fechado.
- CTX-05. Usar eventos de mouse e Esc em janela de fábrica. Comparar o objeto ativo, o nível, a visibilidade do pai, da instância vinculada e de objeto oculto de controle. Sair da área dedicada sem deixar objetos ocultos no Blender.
- CTX-06. Executar os testes de contexto nas duas versões e repetir seleção por cliques, isolamento de janelas e geometria solta. Guardar uma captura do contexto e separar fatos medidos por API de gestos efetivamente testados.

## Fontes

A [ajuda de grupos](https://help.sketchup.com/en/sketchup/grouping-geometry) descreve duplo clique, clique fora e fechamento pelo menu. A [API do modelo](https://ruby.sketchup.com/Sketchup/Model.html#edit_transform-instance_method) expõe a transformação em edição. A [API de representação](https://ruby.sketchup.com/Sketchup/RenderingOptions.html) lista os controles de visibilidade. Ver também os [comandos locais](../INVENTARIO.md#ctx).

## Revisão após CTX-01 · 17/12/2026

A [medição no SketchUp](../validacoes/CTX-01.md) exige seleção vazia ao sair. Em edição no Blender o objeto ativo representa o caminho, enquanto a seleção de elementos representa a seleção interna. Ao entrar por um descendente, descartar seleções de malha antigas. Ao voltar ao pai, limpar a seleção interna. Na raiz, nenhum contêiner deve ficar selecionado automaticamente.

Com Linha dentro de grupo ou componente, Esc cancela a cadeia sem encerrar a ferramenta nem o nível. Espaço ativa Select. O próximo Esc fecha um nível. O teste com prévia não confirmada verifica o cancelamento e o teste de geometria cobre o segmento confirmado separadamente.

Na referência adicional com escala e rotação, enviar os extremos mundiais à API de edição. Comparar duas faces de 50 unidades quadradas locais com as duas de 150 mundiais da VM. Conferir a segunda instância e o controle negativo com o traço fora da face. Ver [resultados do Blender](../validacoes/CTX.md).
