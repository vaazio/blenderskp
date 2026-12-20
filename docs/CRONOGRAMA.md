# Cronograma de implementação

Sequência recomendada com uma peça ativa por vez. C = Coordenador, V = MOSAICO-VM, M = MOSAICO. Horas de trabalho, incluindo ensaios e revisão. Semanas relativas ao início, com 40 h de esforço agregado por semana. Faixas que se sobrepõem compartilham uma semana. [Como executar](PLANO_DIRETOR.md) · [Estado](STATUS.md) · [Grafo](DEPENDENCIAS.md).

Etapa|Semanas|Horas|Marco de saída
---|---|---:|---
[00 · Base e diagnóstico](#etapa-00)|1–2|55|Reproduzir o ambiente e separar defeito de teste de divergência de comportamento.
[01 · Interface](#etapa-01)|2–3|44|Abrir o ambiente, encontrar uma ferramenta e voltar ao Blender sem perda de estado.
[02 · Interação](#etapa-02)|3–4|50|Trocar de ferramenta durante uma prévia e recuperar o estado correto.
[03 · Navegação](#etapa-03)|4–5|39|Orbitar, deslocar e aproximar durante desenho sem perder o ponto inicial.
[04 · Geometria](#etapa-04)|5–8|120|Fechar, dividir e recuperar uma face com furo sem costuras visíveis.
[05 · Inferências](#etapa-05)|8–10|68|Capturar e travar pontos em planos inclinados com câmera móvel.
[06 · Medidas](#etapa-06)|10–11|27|Reproduzir a entrada numérica com unidades distintas e corrigir uma operação.
[07 · Seleção](#etapa-07)|11–12|39|Selecionar, inverter, apagar e desfazer preservando contexto e conectividade.
[08 · Desenho](#etapa-08)|12–14|95|Construir e editar contornos planos, inclinados e curvos.
[09 · Modelagem](#etapa-09)|14–22|341|Construir uma parede, abrir um vão e duplicar o conjunto com precisão.
[10 · Organização](#etapa-10)|22–24|77|Editar uma instância aninhada, torná-la única e recuperar a visibilidade.
[11 · Precisão](#etapa-11)|24–26|62|Cotar e conferir uma planta em escala.
[12 · Aparência](#etapa-12)|26–29|104|Aplicar e recuperar materiais e estilos em duas vistas.
[13 · Apresentação](#etapa-13)|29–30|69|Reproduzir passeio entre cenas com corte ativo.
[14 · Especialidades e entrega](#etapa-14)|30–41|427|Concluir piloto, registrar limites e validar volta ao Blender nativo.

**386 tarefas · 1617 h**. O detalhamento abaixo fixa a ordem de referência. As dependências permitem antecipar pesquisas independentes.

<a id="etapa-00"></a>
## 00 · Base e diagnóstico

Reproduzir o ambiente e separar defeito de teste de divergência de comportamento.

<a id="inf"></a>
### INF · isolamento da extensão

[Inventário](INVENTARIO.md#inf) · mode_manager.py · test_workspace_isolation

ID|Peça|Quem|Após|h|Aceite|Estado
---|---|---|---|---:|---|---
INF-01|Capturar o estado da seleção invertida|M|—|4|Registrar antes e depois de Ctrl+Shift+I em Object e Edit, inclusive IDs, modo, seleção e ferramenta. Repetir três vezes sem gravar preferências.|[Concluído](validacoes/INF-01.md)
INF-02|Registrar preferências do ambiente de referência|V|INF-01|3|Listar escala, atalhos, bandejas, template, unidades e estado inicial ao abrir outro modelo na VM. Usar modelo de ensaio separado.|[Concluído](validacoes/INF-02.md)
INF-03|Especificar isolamento da extensão|C|INF-02|2|Relacionar estados, eventos, invariantes e divergências à evidência e ao código. Definir tolerância e teste negativo.|[Concluído](especificacoes/INF-03.md)
INF-04|Isolar preferências|M|INF-03|4|Dois ciclos de registro e saída preservam atalhos e tema|[Concluído](validacoes/INF-04.md)
INF-05|Restaurar a área original|M|INF-04|4|Alternar duas janelas e sair durante uma prévia sem alterar a outra. Conferir mundo, sol e sombras em uma e duas janelas, antes e depois da saída.|[Concluído](validacoes/INF-05.md)
INF-06|Verificar compatibilidade|M|INF-05|4|Repetir registro e saída em 5.2 e 5.3 com versões registradas|[Concluído](validacoes/INF-06.md)
INF-07|Revisar isolamento da extensão|C|INF-06|2|Revisar preferências equivalentes na VM e verificar que a saída do BlenderSKP restaura o estado nativo em cada janela.|[Concluído](validacoes/INF-07.md)

<a id="ctx"></a>
### CTX · contexto mínimo de edição

[Inventário](INVENTARIO.md#ctx) · mode_manager.py · tool_select.py

ID|Peça|Quem|Após|h|Aceite|Estado
---|---|---|---|---:|---|---
CTX-01|Observar contexto mínimo de edição|V|INF-07|6|Registrar cenário inicial, sequência, resultado, cancelamento e limite de contexto mínimo de edição. Indexar todos os comandos do grupo ou justificar indisponibilidade.|[Concluído](validacoes/CTX-01.md)
CTX-02|Especificar contexto mínimo de edição|C|CTX-01|4|Relacionar estados, eventos, invariantes e divergências à evidência e ao código. Definir tolerância e teste negativo.|[Concluído](especificacoes/CTX-02.md)
CTX-03|Resolver caminho ativo|M|CTX-02|6|Localizar matriz mundial de dois níveis com escala e rotação|[Concluído](validacoes/CTX.md)
CTX-04|Proteger contêiner fechado|M|CTX-03|6|Uma linha sobre o grupo não divide suas faces|[Concluído](validacoes/CTX.md)
CTX-05|Isolar edição|M|CTX-04|6|Sair de cada nível restaura visibilidade e seleção|[Concluído](validacoes/CTX.md)
CTX-06|Revisar contexto mínimo de edição|C|CTX-05|4|Repetir os casos do grupo no Blender e comparar com a VM. Anexar teste, captura quando visual e regressão do grupo anterior.|[Concluído](validacoes/CTX.md)

<a id="etapa-01"></a>
## 01 · Interface

Abrir o ambiente, encontrar uma ferramenta e voltar ao Blender sem perda de estado.

<a id="ui"></a>
### UI · janela e barras

[Inventário](INVENTARIO.md#ui) · ui/toolbar.py · ui/tray_overlay.py · test_immersive

ID|Peça|Quem|Após|h|Aceite|Estado
---|---|---|---|---:|---|---
UI-01|Observar janela e barras|V|INF-07|3|Registrar cenário inicial, sequência, resultado, cancelamento e limite de janela e barras. Indexar todos os comandos do grupo ou justificar indisponibilidade.|[Concluído](validacoes/UI-01.md)
UI-02|Especificar janela e barras|C|UI-01|2|Relacionar estados, eventos, invariantes e divergências à evidência e ao código. Definir tolerância e teste negativo.|[Concluído](especificacoes/UI-02.md)
UI-03|Ajustar viewport|M|UI-02|4|Sem região sobreposta em 1366×768 e 1920×1080|[Concluído](validacoes/UI-03.md)
UI-04|Organizar menus e busca|M|UI-03|4|Cada entrada acessível dispara o operador esperado ou informa indisponibilidade|[Concluído](validacoes/UI-04.md)
UI-05|Ordenar barras|M|UI-04|4|Excedentes acessíveis com escala de 100% e 150%|[Concluído](validacoes/UI-05.md)
UI-06|Organizar bandeja|M|UI-05|4|Expandir e recolher preserva área clicável|[Concluído](validacoes/UI-06.md)
UI-07|Restaurar preferências|M|UI-06|4|Reabrir conserva escolhas locais e permite redefinir atalhos|[Concluído](validacoes/UI-07.md)
UI-08|Desenhar eixos e grade|M|UI-07|4|Visibilidade independente da captura de pontos|Pendente
UI-09|Revisar janela e barras|C|UI-08|2|Repetir os casos do grupo no Blender e comparar com a VM. Anexar teste, captura quando visual e regressão do grupo anterior.|Pendente

<a id="hud"></a>
### HUD · retorno durante o gesto

[Inventário](INVENTARIO.md#hud) · cursors.py · vcb.py · ui/statusbar.py

ID|Peça|Quem|Após|h|Aceite|Estado
---|---|---|---|---:|---|---
HUD-01|Observar retorno durante o gesto|V|UI-09|3|Registrar cenário inicial, sequência, resultado, cancelamento e limite de retorno durante o gesto. Indexar todos os comandos do grupo ou justificar indisponibilidade.|Pendente
HUD-02|Especificar retorno durante o gesto|C|HUD-01|2|Relacionar estados, eventos, invariantes e divergências à evidência e ao código. Definir tolerância e teste negativo.|Pendente
HUD-03|Posicionar cursor|M|HUD-02|2|Ponta coincide com o ponto de clique em duas escalas|Pendente
HUD-04|Exibir ajuda|M|HUD-03|2|Tooltip some ao mover e status acompanha etapa|Pendente
HUD-05|Reservar campo de medidas|M|HUD-04|2|Rótulo e valor cabem no rodapé em janela estreita|Pendente
HUD-06|Revisar retorno durante o gesto|C|HUD-05|2|Repetir os casos do grupo no Blender e comparar com a VM. Anexar teste, captura quando visual e regressão do grupo anterior.|Pendente

<a id="etapa-02"></a>
## 02 · Interação

Trocar de ferramenta durante uma prévia e recuperar o estado correto.

<a id="evt"></a>
### EVT · eventos compartilhados

[Inventário](INVENTARIO.md#evt) · keymap_manager.py · test_shortcuts

ID|Peça|Quem|Após|h|Aceite|Estado
---|---|---|---|---:|---|---
EVT-01|Observar eventos compartilhados|V|HUD-06|3|Registrar cenário inicial, sequência, resultado, cancelamento e limite de eventos compartilhados. Indexar todos os comandos do grupo ou justificar indisponibilidade.|Pendente
EVT-02|Especificar eventos compartilhados|C|EVT-01|2|Relacionar estados, eventos, invariantes e divergências à evidência e ao código. Definir tolerância e teste negativo.|Pendente
EVT-03|Separar clique e arraste|M|EVT-02|4|Registrar limiar em pixels e testar imediatamente antes e depois|Pendente
EVT-04|Distinguir clique duplo e triplo|M|EVT-03|4|Sequência não executa operação extra|Pendente
EVT-05|Tratar modificadores|M|EVT-04|4|Pressionar, manter e soltar Ctrl, Alt, Shift e setas segue tabela da VM|Pendente
EVT-06|Roteamento modal|M|EVT-05|4|Atalhos fora da viewport preservam o Blender|Pendente
EVT-07|Cancelar e trocar|M|EVT-06|4|Esc e Espaço descartam só a prévia conforme etapa|Pendente
EVT-08|Repetir comando|M|EVT-07|4|Repetição preserva último valor válido|Pendente
EVT-09|Revisar eventos compartilhados|C|EVT-08|2|Repetir os casos do grupo no Blender e comparar com a VM. Anexar teste, captura quando visual e regressão do grupo anterior.|Pendente

<a id="und"></a>
### UND · histórico

[Inventário](INVENTARIO.md#und) · tool_line.py · tool_pushpull.py

ID|Peça|Quem|Após|h|Aceite|Estado
---|---|---|---|---:|---|---
UND-01|Observar histórico|V|EVT-09|3|Registrar cenário inicial, sequência, resultado, cancelamento e limite de histórico. Indexar todos os comandos do grupo ou justificar indisponibilidade.|Pendente
UND-02|Especificar histórico|C|UND-01|2|Relacionar estados, eventos, invariantes e divergências à evidência e ao código. Definir tolerância e teste negativo.|Pendente
UND-03|Abrir transação|M|UND-02|4|Prévia não cria entrada de histórico|Pendente
UND-04|Reverter e refazer|M|UND-03|4|Um ciclo restaura topologia, materiais e seleção|Pendente
UND-05|Invalidar prévia|M|UND-04|4|Troca de workspace limpa referências temporárias. Trocar workspace durante arraste de Push/Pull deve liberar a cópia BMesh e preservar a cena.|Pendente
UND-06|Revisar histórico|C|UND-05|2|Repetir os casos do grupo no Blender e comparar com a VM. Anexar teste, captura quando visual e regressão do grupo anterior.|Pendente

<a id="etapa-03"></a>
## 03 · Navegação

Orbitar, deslocar e aproximar durante desenho sem perder o ponto inicial.

<a id="nav"></a>
### NAV · câmera

[Inventário](INVENTARIO.md#nav) · tool_navigation.py · test_navigation_and_selection_skp2021

ID|Peça|Quem|Após|h|Aceite|Estado
---|---|---|---|---:|---|---
NAV-01|Observar câmera|V|EVT-09|3|Registrar cenário inicial, sequência, resultado, cancelamento e limite de câmera. Indexar todos os comandos do grupo ou justificar indisponibilidade.|Pendente
NAV-02|Especificar câmera|C|NAV-01|2|Relacionar estados, eventos, invariantes e divergências à evidência e ao código. Definir tolerância e teste negativo.|Pendente
NAV-03|Alternar projeção|M|NAV-02|4|Comparar enquadramento ortogonal, perspectiva e ângulo de visão|Pendente
NAV-04|Orbitar|M|NAV-03|4|Pivô preservado ao girar sobre face|Pendente
NAV-05|Deslocar|M|NAV-04|4|Pan mantém direção da câmera|Pendente
NAV-06|Aproximar|M|NAV-05|4|Zoom retém alvo sob cursor|Pendente
NAV-07|Enquadrar|M|NAV-06|4|Comparar extents, seleção e janela em cena vazia e ocupada|Pendente
NAV-08|Orientar vistas|M|NAV-07|4|Conferir seis vistas, isométrica e alinhamento à face|Pendente
NAV-09|Navegar no histórico|M|NAV-08|4|Próxima e anterior restauram câmera|Pendente
NAV-10|Intercalar navegação|M|NAV-09|4|Retomar traço após botão central sem confirmar segmento|Pendente
NAV-11|Revisar câmera|C|NAV-10|2|Repetir os casos do grupo no Blender e comparar com a VM. Anexar teste, captura quando visual e regressão do grupo anterior.|Pendente

<a id="etapa-04"></a>
## 04 · Geometria

Fechar, dividir e recuperar uma face com furo sem costuras visíveis.

<a id="geo"></a>
### GEO · vértices e segmentos

[Inventário](INVENTARIO.md#geo) · cad_geometry.py · test_loose_and_line_parity

ID|Peça|Quem|Após|h|Aceite|Estado
---|---|---|---|---:|---|---
GEO-01|Observar vértices e segmentos|V|CTX-06, UND-06|6|Registrar cenário inicial, sequência, resultado, cancelamento e limite de vértices e segmentos. Indexar todos os comandos do grupo ou justificar indisponibilidade.|Pendente
GEO-02|Especificar vértices e segmentos|C|GEO-01|4|Relacionar estados, eventos, invariantes e divergências à evidência e ao código. Definir tolerância e teste negativo.|Pendente
GEO-03|Normalizar coordenadas|M|GEO-02|6|Mesmo segmento em m e mm coincide no espaço mundial|Pendente
GEO-04|Determinar tolerância|M|GEO-03|6|Registrar e testar distâncias abaixo, iguais e acima do limite medido|Pendente
GEO-05|Unificar vértices|M|GEO-04|6|Pontos coincidentes não duplicam vértice|Pendente
GEO-06|Inserir aresta|M|GEO-05|6|Comprimento zero não altera modelo|Pendente
GEO-07|Dividir segmento|M|GEO-06|6|Cruzamento e junção T mantêm vértice comum|Pendente
GEO-08|Soldar cadeia|M|GEO-07|6|Conferir ordem e extremos após dividir e soldar|Pendente
GEO-09|Revisar vértices e segmentos|C|GEO-08|4|Repetir os casos do grupo no Blender e comparar com a VM. Anexar teste, captura quando visual e regressão do grupo anterior.|Pendente

<a id="fac"></a>
### FAC · faces lógicas

[Inventário](INVENTARIO.md#fac) · cad_geometry.py · test_virtual_faces_holes_skp2021

ID|Peça|Quem|Após|h|Aceite|Estado
---|---|---|---|---:|---|---
FAC-01|Observar faces lógicas|V|GEO-09|6|Registrar cenário inicial, sequência, resultado, cancelamento e limite de faces lógicas. Indexar todos os comandos do grupo ou justificar indisponibilidade.|Pendente
FAC-02|Especificar faces lógicas|C|FAC-01|4|Relacionar estados, eventos, invariantes e divergências à evidência e ao código. Definir tolerância e teste negativo.|Pendente
FAC-03|Reconhecer ciclos|M|FAC-02|8|Quadrado inclinado fecha e quadrilátero não coplanar permanece aberto|Pendente
FAC-04|Orientar normais|M|FAC-03|8|Inverter uma face e orientar vizinhas preserva contorno|Pendente
FAC-05|Subdividir superfície|M|FAC-04|8|Diagonal gera duas faces com aresta comum|Pendente
FAC-06|Representar furos|M|FAC-05|8|Área lógica desconta furo e ponte interna fica invisível|Pendente
FAC-07|Aninhar ilhas|M|FAC-06|8|Ilha no furo permanece selecionável|Pendente
FAC-08|Recuperar superfície|M|FAC-07|8|Remover divisão recompõe área sem aresta residual|Pendente
FAC-09|Unir e separar ilhas|M|FAC-08|8|Ponte entre objetos soltos une e sua remoção separa sem afetar grupos|Pendente
FAC-10|Revisar faces lógicas|C|FAC-09|4|Repetir os casos do grupo no Blender e comparar com a VM. Anexar teste, captura quando visual e regressão do grupo anterior.|Pendente

<a id="etapa-05"></a>
## 05 · Inferências

Capturar e travar pontos em planos inclinados com câmera móvel.

<a id="snp"></a>
### SNP · inferências

[Inventário](INVENTARIO.md#snp) · inference.py · test_ux_styles_and_internal_snaps

ID|Peça|Quem|Após|h|Aceite|Estado
---|---|---|---|---:|---|---
SNP-01|Observar inferências|V|FAC-10, NAV-11|6|Registrar cenário inicial, sequência, resultado, cancelamento e limite de inferências. Indexar todos os comandos do grupo ou justificar indisponibilidade.|Pendente
SNP-02|Especificar inferências|C|SNP-01|4|Relacionar estados, eventos, invariantes e divergências à evidência e ao código. Definir tolerância e teste negativo.|Pendente
SNP-03|Projetar raio|M|SNP-02|6|Primeira superfície elegível respeita contexto e oclusão|Pendente
SNP-04|Escolher ponto|M|SNP-03|6|Extremo, centro e meio exibem marcador correto|Pendente
SNP-05|Detectar aresta e face|M|SNP-04|6|Projetar sobre segmento finito e excluir interior do furo|Pendente
SNP-06|Calcular interseção|M|SNP-05|6|Distinguir cruzamento real de sobreposição projetada|Pendente
SNP-07|Capturar origem e grade|M|SNP-06|6|Alternar grade sem perder origem|Pendente
SNP-08|Ordenar candidatos|M|SNP-07|6|Testar disputa ponto, eixo e plano com dois níveis de zoom|Pendente
SNP-09|Inferir relações|M|SNP-08|6|Comparar paralelo e perpendicular em face inclinada|Pendente
SNP-10|Reter referência|M|SNP-09|6|From Point persiste pelo intervalo observado|Pendente
SNP-11|Travar direção|M|SNP-10|6|Setas e Shift liberam direção conforme ensaio|Pendente
SNP-12|Revisar inferências|C|SNP-11|4|Repetir os casos do grupo no Blender e comparar com a VM. Anexar teste, captura quando visual e regressão do grupo anterior.|Pendente

<a id="etapa-06"></a>
## 06 · Medidas

Reproduzir a entrada numérica com unidades distintas e corrigir uma operação.

<a id="vcb"></a>
### VCB · campo de medidas

[Inventário](INVENTARIO.md#vcb) · vcb.py · scripts/test_in_blender.py

ID|Peça|Quem|Após|h|Aceite|Estado
---|---|---|---|---:|---|---
VCB-01|Observar campo de medidas|V|GEO-09, HUD-06, UND-06|3|Registrar cenário inicial, sequência, resultado, cancelamento e limite de campo de medidas. Indexar todos os comandos do grupo ou justificar indisponibilidade.|Pendente
VCB-02|Especificar campo de medidas|C|VCB-01|2|Relacionar estados, eventos, invariantes e divergências à evidência e ao código. Definir tolerância e teste negativo.|Pendente
VCB-03|Interpretar distâncias|M|VCB-02|4|Equivalência entre 1m, 100cm e 1000mm e teste imperial|Pendente
VCB-04|Separar coordenadas|M|VCB-03|4|Validar decimal e lista nas localidades disponíveis|Pendente
VCB-05|Interpretar ângulo e sinal|M|VCB-04|4|Valor negativo muda sentido e texto inválido preserva prévia|Pendente
VCB-06|Reeditar valor|M|VCB-05|4|Segunda medida substitui primeira sem duplicar geometria|Pendente
VCB-07|Interpretar matrizes|M|VCB-06|4|Multiplicação e divisão rejeitam contagem zero|Pendente
VCB-08|Revisar campo de medidas|C|VCB-07|2|Repetir os casos do grupo no Blender e comparar com a VM. Anexar teste, captura quando visual e regressão do grupo anterior.|Pendente

<a id="etapa-07"></a>
## 07 · Seleção

Selecionar, inverter, apagar e desfazer preservando contexto e conectividade.

<a id="sel"></a>
### SEL · seleção

[Inventário](INVENTARIO.md#sel) · tool_select.py · test_shortcuts · test_skp2027_ui_select_cursors

ID|Peça|Quem|Após|h|Aceite|Estado
---|---|---|---|---:|---|---
SEL-01|Observar seleção|V|SNP-12, UND-06|3|Registrar cenário inicial, sequência, resultado, cancelamento e limite de seleção. Indexar todos os comandos do grupo ou justificar indisponibilidade.|Pendente
SEL-02|Especificar seleção|C|SEL-01|2|Relacionar estados, eventos, invariantes e divergências à evidência e ao código. Definir tolerância e teste negativo.|Pendente
SEL-03|Selecionar entidade|M|SEL-02|4|Clique distingue face, aresta e contêiner|Pendente
SEL-04|Expandir por cliques|M|SEL-03|4|Comparar contorno e ilha conectada|Pendente
SEL-05|Selecionar por janela|M|SEL-04|4|Janela exige contenção e cruzamento ignora canto vazio de grupo em L|Pendente
SEL-06|Selecionar por laço|M|SEL-05|4|Testar polígono côncavo e interseção|Pendente
SEL-07|Combinar conjuntos|M|SEL-06|4|Adicionar, subtrair e alternar preservam entidades alheias|Pendente
SEL-08|Resolver inversão INF-01|M|SEL-07|4|Verificar Ctrl+T, Ctrl+Shift+I e Ctrl+A nos dois modos e justificar contagens|Pendente
SEL-09|Filtrar e medir|M|SEL-08|4|Remover faces ou arestas da seleção e conferir área|Pendente
SEL-10|Apagar|M|SEL-09|4|Excluir face com furo e desfazer restaura contornos|Pendente
SEL-11|Revisar seleção|C|SEL-10|2|Repetir os casos do grupo no Blender e comparar com a VM. Anexar teste, captura quando visual e regressão do grupo anterior.|Pendente

<a id="etapa-08"></a>
## 08 · Desenho

Construir e editar contornos planos, inclinados e curvos.

<a id="lin"></a>
### LIN · Lápis

[Inventário](INVENTARIO.md#lin) · tool_line.py · test_loose_and_line_parity

ID|Peça|Quem|Após|h|Aceite|Estado
---|---|---|---|---:|---|---
LIN-01|Observar Lápis|V|SEL-11, VCB-08|3|Registrar cenário inicial, sequência, resultado, cancelamento e limite de Lápis. Indexar todos os comandos do grupo ou justificar indisponibilidade.|Pendente
LIN-02|Especificar Lápis|C|LIN-01|2|Relacionar estados, eventos, invariantes e divergências à evidência e ao código. Definir tolerância e teste negativo.|Pendente
LIN-03|Ativar por L e barra|M|LIN-02|2|Mesmo estado inicial|Pendente
LIN-04|Mostrar cursor|M|LIN-03|2|Status solicita primeiro ponto|Pendente
LIN-05|Fixar início|M|LIN-04|2|Clique isolado não gera aresta|Pendente
LIN-06|Exibir prévia|M|LIN-05|2|Movimento altera só o segmento temporário|Pendente
LIN-07|Capturar inferência|M|LIN-06|2|Ponta coincide com meio selecionado|Pendente
LIN-08|Travar eixo|M|LIN-07|2|Movimento transversal não desloca eixo travado|Pendente
LIN-09|Digitar comprimento|M|LIN-08|2|Medida limita extensão na direção escolhida|Pendente
LIN-10|Confirmar segundo ponto|M|LIN-09|2|Clique ou Enter confirma uma vez|Pendente
LIN-11|Criar aresta|M|LIN-10|2|Dois vértices distintos e um segmento|Pendente
LIN-12|Continuar desenho|M|LIN-11|2|Fim vira início sem duplicação|Pendente
LIN-13|Fechar contorno|M|LIN-12|2|Último ponto coincide com origem|Pendente
LIN-14|Formar face|M|LIN-13|2|Quatro lados coplanares geram uma face|Pendente
LIN-15|Cortar face|M|LIN-14|2|Linha transversal divide em duas faces e sete arestas no quadrado de referência|Pendente
LIN-16|Cancelar etapa|M|LIN-15|2|Esc preserva segmentos anteriores|Pendente
LIN-17|Reeditar medida|M|LIN-16|2|Comprimento anterior substituído sem segmento extra|Pendente
LIN-18|Verificar histórico|M|LIN-17|2|Undo e Redo retornam mesmos extremos|Pendente
LIN-19|Tratar degenerações|M|LIN-18|2|Testar comprimento nulo, sobreposição e plano inclinado|Pendente
LIN-20|Revisar Lápis|C|LIN-19|2|Repetir os casos do grupo no Blender e comparar com a VM. Anexar teste, captura quando visual e regressão do grupo anterior.|Pendente

<a id="ret"></a>
### RET · retângulos

[Inventário](INVENTARIO.md#ret) · tool_rectangle.py · test_pencil_pushpull

ID|Peça|Quem|Após|h|Aceite|Estado
---|---|---|---|---:|---|---
RET-01|Observar retângulos|V|LIN-20|3|Registrar cenário inicial, sequência, resultado, cancelamento e limite de retângulos. Indexar todos os comandos do grupo ou justificar indisponibilidade.|Pendente
RET-02|Especificar retângulos|C|RET-01|2|Relacionar estados, eventos, invariantes e divergências à evidência e ao código. Definir tolerância e teste negativo.|Pendente
RET-03|Traçar diagonal|M|RET-02|4|Dois cantos definem quatro arestas e uma face|Pendente
RET-04|Restringir proporção|M|RET-03|4|Conferir quadrado e dimensões digitadas|Pendente
RET-05|Girar plano|M|RET-04|4|Três pontos em plano inclinado mantêm ângulo reto|Pendente
RET-06|Revisar retângulos|C|RET-05|2|Repetir os casos do grupo no Blender e comparar com a VM. Anexar teste, captura quando visual e regressão do grupo anterior.|Pendente

<a id="cur"></a>
### CUR · curvas e polígonos

[Inventário](INVENTARIO.md#cur) · tool_rectangle.py · test_virtual_faces_holes_skp2021

ID|Peça|Quem|Após|h|Aceite|Estado
---|---|---|---|---:|---|---
CUR-01|Observar curvas e polígonos|V|LIN-20|3|Registrar cenário inicial, sequência, resultado, cancelamento e limite de curvas e polígonos. Indexar todos os comandos do grupo ou justificar indisponibilidade.|Pendente
CUR-02|Especificar curvas e polígonos|C|CUR-01|2|Relacionar estados, eventos, invariantes e divergências à evidência e ao código. Definir tolerância e teste negativo.|Pendente
CUR-03|Desenhar círculo|M|CUR-02|4|Raio e segmentos conferem após reedição|Pendente
CUR-04|Inscrever polígono|M|CUR-03|4|Validar seis lados e raio alternativo|Pendente
CUR-05|Traçar arco central|M|CUR-04|4|Centro e extremos preservam raio|Pendente
CUR-06|Traçar arco por dois pontos|M|CUR-05|4|Flecha e tangência coincidem|Pendente
CUR-07|Traçar arco por três pontos|M|CUR-06|4|Terceiro ponto colinear não corrompe malha|Pendente
CUR-08|Fechar setor|M|CUR-07|4|Raios e arco delimitam face|Pendente
CUR-09|Desenhar à mão livre|M|CUR-08|4|Arraste contínuo forma uma cadeia editável|Pendente
CUR-10|Revisar curvas e polígonos|C|CUR-09|2|Repetir os casos do grupo no Blender e comparar com a VM. Anexar teste, captura quando visual e regressão do grupo anterior.|Pendente

<a id="etapa-09"></a>
## 09 · Modelagem

Construir uma parede, abrir um vão e duplicar o conjunto com precisão.

<a id="ers"></a>
### ERS · borracha

[Inventário](INVENTARIO.md#ers) · tool_eraser.py · test_loose_and_line_parity

ID|Peça|Quem|Após|h|Aceite|Estado
---|---|---|---|---:|---|---
ERS-01|Observar borracha|V|SEL-11|3|Registrar cenário inicial, sequência, resultado, cancelamento e limite de borracha. Indexar todos os comandos do grupo ou justificar indisponibilidade.|Pendente
ERS-02|Especificar borracha|C|ERS-01|2|Relacionar estados, eventos, invariantes e divergências à evidência e ao código. Definir tolerância e teste negativo.|Pendente
ERS-03|Varrer arestas|M|ERS-02|4|Arraste apaga uma vez cada aresta elegível|Pendente
ERS-04|Ocultar ou suavizar|M|ERS-03|4|Conferir modificadores e normais antes e após Undo|Pendente
ERS-05|Recuperar junção|M|ERS-04|4|Remover ramo T recompõe segmento|Pendente
ERS-06|Revisar borracha|C|ERS-05|2|Repetir os casos do grupo no Blender e comparar com a VM. Anexar teste, captura quando visual e regressão do grupo anterior.|Pendente

<a id="ppl"></a>
### PPL · Push/Pull

[Inventário](INVENTARIO.md#ppl) · tool_pushpull.py · test_pushpull_sketchup2021 · experimentos/W3.md

ID|Peça|Quem|Após|h|Aceite|Estado
---|---|---|---|---:|---|---
PPL-01|Observar Push/Pull|V|RET-06, CUR-10, ERS-06|6|Repetir W1–W4 na VM em arquivo descartável, gesto e API separados. Anexar prévia, medidas, incidência e cancelamento conforme experimentos/W3.md.|Pendente
PPL-02|Especificar Push/Pull|C|PPL-01|4|Relacionar estados, eventos, invariantes e divergências à evidência e ao código. Definir tolerância e teste negativo.|Pendente
PPL-03|Reconciliar W3|M|PPL-02|8|Comparar W1–W4 do Blender com os registros de PPL-01 por faces lógicas, arestas, áreas e incidência. Isolar a diferença em teste reproduzível.|Pendente
PPL-04|Realçar face|M|PPL-03|8|Hover ignora grupo fechado e superfície curva inelegível|Pendente
PPL-05|Extrudar|M|PPL-04|8|Face isolada e face com furo mantêm orientação e área|Pendente
PPL-06|Alternar Ctrl e Alt|M|PPL-05|8|Conferir divisão interna e extensão de vizinhas|Pendente
PPL-07|Atravessar parede|M|PPL-06|8|Vão passante remove tampas e não ultrapassa limite indevido|Pendente
PPL-08|Resolver borda W3|M|PPL-07|8|Comparar também fundo de 56 m² e trecho externo aberto conforme repetição. Verificar normais e nova extrusão nas arestas com três faces incidentes.|Pendente
PPL-09|Repetir distância|M|PPL-08|8|Duplo clique repete operação na segunda face|Pendente
PPL-10|Cancelar prévia|M|PPL-09|8|Snapshot antes e depois de Esc idêntico|Pendente
PPL-11|Revisar Push/Pull|C|PPL-10|4|Repetir os casos do grupo no Blender e comparar com a VM. Anexar teste, captura quando visual e regressão do grupo anterior.|Pendente

<a id="off"></a>
### OFF · Offset

[Inventário](INVENTARIO.md#off) · tool_offset.py · cad_geometry.py · pesquisas/offset.md

ID|Peça|Quem|Após|h|Aceite|Estado
---|---|---|---|---:|---|---
OFF-01|Observar Offset|V|FAC-10, CUR-10, SEL-11|6|Registrar cenário inicial, sequência, resultado, cancelamento e limite de Offset. Indexar todos os comandos do grupo ou justificar indisponibilidade.|Pendente
OFF-02|Especificar Offset|C|OFF-01|4|Relacionar estados, eventos, invariantes e divergências à evidência e ao código. Definir tolerância e teste negativo.|Pendente
OFF-03|Filtrar seleção|M|OFF-02|8|Face e cadeia coplanar válidas, aresta isolada e bifurcação testadas|Pendente
OFF-04|Calcular paralelas|M|OFF-03|8|Distância perpendicular constante em retângulo 8×3 e trapézio|Pendente
OFF-05|Resolver concavidade|M|OFF-04|8|Comparar colapso de quina e cintura estreita|Pendente
OFF-06|Alternar sobreposição|M|OFF-05|8|Alt reproduz contornos observados|Pendente
OFF-07|Tratar furo|M|OFF-06|8|Conferir contorno atingido e preservação da ilha|Pendente
OFF-08|Sincronizar prévia|M|OFF-07|8|Traço projetado coincide com resultado após valor negativo|Pendente
OFF-09|Repetir medida|M|OFF-08|8|Duplo clique, cancelamento e correção conferidos|Pendente
OFF-10|Revisar Offset|C|OFF-09|4|Repetir os casos do grupo no Blender e comparar com a VM. Anexar teste, captura quando visual e regressão do grupo anterior.|Pendente

<a id="mov"></a>
### MOV · mover e copiar

[Inventário](INVENTARIO.md#mov) · tool_move_rot_scale.py

ID|Peça|Quem|Após|h|Aceite|Estado
---|---|---|---|---:|---|---
MOV-01|Observar mover e copiar|V|SEL-11, VCB-08, FAC-10|6|Registrar cenário inicial, sequência, resultado, cancelamento e limite de mover e copiar. Indexar todos os comandos do grupo ou justificar indisponibilidade.|Pendente
MOV-02|Especificar mover e copiar|C|MOV-01|4|Relacionar estados, eventos, invariantes e divergências à evidência e ao código. Definir tolerância e teste negativo.|Pendente
MOV-03|Transladar|M|MOV-02|6|Ponto de origem atinge destino inferido|Pendente
MOV-04|Deformar|M|MOV-03|6|Subentidade move vizinhas e mantém conectividade. Mover uma aresta de face com furo em Object. Preservar ligações internas e não deslocar a ilha inteira.|Pendente
MOV-05|Dobrar superfície|M|MOV-04|6|Autofold confrontado em face não coplanar|Pendente
MOV-06|Duplicar|M|MOV-05|6|Ctrl preserva original e Esc remove cópia provisória|Pendente
MOV-07|Distribuir|M|MOV-06|6|Conferir extremos e contagens em matrizes|Pendente
MOV-08|Transferir seleção|M|MOV-07|6|Recortar e colar no lugar preserva coordenadas globais|Pendente
MOV-09|Usar alças|M|MOV-08|6|Giro por alça respeita pivô indicado|Pendente
MOV-10|Revisar mover e copiar|C|MOV-09|4|Repetir os casos do grupo no Blender e comparar com a VM. Anexar teste, captura quando visual e regressão do grupo anterior.|Pendente

<a id="rot"></a>
### ROT · rotação

[Inventário](INVENTARIO.md#rot) · tool_move_rot_scale.py

ID|Peça|Quem|Após|h|Aceite|Estado
---|---|---|---|---:|---|---
ROT-01|Observar rotação|V|MOV-10|3|Registrar cenário inicial, sequência, resultado, cancelamento e limite de rotação. Indexar todos os comandos do grupo ou justificar indisponibilidade.|Pendente
ROT-02|Especificar rotação|C|ROT-01|2|Relacionar estados, eventos, invariantes e divergências à evidência e ao código. Definir tolerância e teste negativo.|Pendente
ROT-03|Fixar transferidor|M|ROT-02|4|Eixo normal a face inclinada|Pendente
ROT-04|Aplicar ângulo|M|ROT-03|4|90° e sentido negativo conferidos. Em Object, testar subconjunto da malha e grupo inteiro separadamente.|Pendente
ROT-05|Distribuir cópias|M|ROT-04|4|Matriz angular preserva raio|Pendente
ROT-06|Revisar rotação|C|ROT-05|2|Repetir os casos do grupo no Blender e comparar com a VM. Anexar teste, captura quando visual e regressão do grupo anterior.|Pendente

<a id="scl"></a>
### SCL · escala e espelho

[Inventário](INVENTARIO.md#scl) · tool_scale.py

ID|Peça|Quem|Após|h|Aceite|Estado
---|---|---|---|---:|---|---
SCL-01|Observar escala e espelho|V|ROT-06|3|Registrar cenário inicial, sequência, resultado, cancelamento e limite de escala e espelho. Indexar todos os comandos do grupo ou justificar indisponibilidade.|Pendente
SCL-02|Especificar escala e espelho|C|SCL-01|2|Relacionar estados, eventos, invariantes e divergências à evidência e ao código. Definir tolerância e teste negativo.|Pendente
SCL-03|Posicionar alças|M|SCL-02|4|Comparar caixa local e mundial|Pendente
SCL-04|Escalar por eixo|M|SCL-03|4|Âncora oposta permanece fixa. Em Object, comparar seleção parcial e objeto inteiro.|Pendente
SCL-05|Escalar pelo centro|M|SCL-04|4|Dimensões mudam com centro fixo|Pendente
SCL-06|Espelhar|M|SCL-05|4|Orientação e normais conferidas após inversão|Pendente
SCL-07|Revisar escala e espelho|C|SCL-06|2|Repetir os casos do grupo no Blender e comparar com a VM. Anexar teste, captura quando visual e regressão do grupo anterior.|Pendente

<a id="fol"></a>
### FOL · Siga-me

[Inventário](INVENTARIO.md#fol) · tool_followme.py · test_followme

ID|Peça|Quem|Após|h|Aceite|Estado
---|---|---|---|---:|---|---
FOL-01|Observar Siga-me|V|CUR-10, PPL-11|6|Registrar cenário inicial, sequência, resultado, cancelamento e limite de Siga-me. Indexar todos os comandos do grupo ou justificar indisponibilidade.|Pendente
FOL-02|Especificar Siga-me|C|FOL-01|4|Relacionar estados, eventos, invariantes e divergências à evidência e ao código. Definir tolerância e teste negativo.|Pendente
FOL-03|Selecionar caminho|M|FOL-02|6|Ordem de percurso contínua em cadeia pré-selecionada|Pendente
FOL-04|Varrer perfil|M|FOL-03|6|Comparar curva aberta e cantos retos|Pendente
FOL-05|Fechar percurso|M|FOL-04|6|Sem duplicar costura ou perder material|Pendente
FOL-06|Tratar caminho inválido|M|FOL-05|6|Bifurcação não deixa geometria parcial|Pendente
FOL-07|Revisar Siga-me|C|FOL-06|4|Repetir os casos do grupo no Blender e comparar com a VM. Anexar teste, captura quando visual e regressão do grupo anterior.|Pendente

<a id="int"></a>
### INT · interseções

[Inventário](INVENTARIO.md#int) · cad_geometry.py

ID|Peça|Quem|Após|h|Aceite|Estado
---|---|---|---|---:|---|---
INT-01|Observar interseções|V|PPL-11, MOV-10|6|Registrar cenário inicial, sequência, resultado, cancelamento e limite de interseções. Indexar todos os comandos do grupo ou justificar indisponibilidade.|Pendente
INT-02|Especificar interseções|C|INT-01|4|Relacionar estados, eventos, invariantes e divergências à evidência e ao código. Definir tolerância e teste negativo. Antes de fechar prazo, ensaiar faces inclinadas e coplanares em contextos distintos.|Pendente
INT-03|Interseção na seleção|M|INT-02|8|Entidade externa intacta|Pendente
INT-04|Interseção no contexto|M|INT-03|8|Respeitar transformação do grupo|Pendente
INT-05|Interseção com modelo|M|INT-04|8|Conferir destino das novas arestas nos dois contextos|Pendente
INT-06|Revisar interseções|C|INT-05|4|Repetir os casos do grupo no Blender e comparar com a VM. Anexar teste, captura quando visual e regressão do grupo anterior.|Pendente

<a id="etapa-10"></a>
## 10 · Organização

Editar uma instância aninhada, torná-la única e recuperar a visibilidade.

<a id="grp"></a>
### GRP · grupos e componentes

[Inventário](INVENTARIO.md#grp) · tool_select.py · cad_geometry.py

ID|Peça|Quem|Após|h|Aceite|Estado
---|---|---|---|---:|---|---
GRP-01|Observar grupos e componentes|V|CTX-06, SCL-07|6|Registrar cenário inicial, sequência, resultado, cancelamento e limite de grupos e componentes. Indexar todos os comandos do grupo ou justificar indisponibilidade. Separar instâncias simples e componentes dinâmicos, atributos, fórmulas, alças e eventos. Abrir peças próprias para lacunas confirmadas.|Pendente
GRP-02|Especificar grupos e componentes|C|GRP-01|4|Relacionar estados, eventos, invariantes e divergências à evidência e ao código. Definir tolerância e teste negativo.|Pendente
GRP-03|Agrupar|M|GRP-02|6|Transformação mundial preservada|Pendente
GRP-04|Instanciar|M|GRP-03|6|Edição reflete na segunda instância|Pendente
GRP-05|Tornar único|M|GRP-04|6|Nova alteração afeta só a instância escolhida|Pendente
GRP-06|Editar níveis|M|GRP-05|6|Duplo clique e saída recuperam caminho anterior|Pendente
GRP-07|Bloquear|M|GRP-06|6|Mover contêiner bloqueado não altera cena|Pendente
GRP-08|Explodir|M|GRP-07|6|Preservar posição, materiais e ligação com geometria solta|Pendente
GRP-09|Revisar grupos e componentes|C|GRP-08|4|Repetir os casos do grupo no Blender e comparar com a VM. Anexar teste, captura quando visual e regressão do grupo anterior.|Pendente

<a id="tag"></a>
### TAG · organização

[Inventário](INVENTARIO.md#tag) · ui/default_tray.py · properties.py

ID|Peça|Quem|Após|h|Aceite|Estado
---|---|---|---|---:|---|---
TAG-01|Observar organização|V|GRP-09|3|Registrar cenário inicial, sequência, resultado, cancelamento e limite de organização. Indexar todos os comandos do grupo ou justificar indisponibilidade.|Pendente
TAG-02|Especificar organização|C|TAG-01|2|Relacionar estados, eventos, invariantes e divergências à evidência e ao código. Definir tolerância e teste negativo.|Pendente
TAG-03|Atribuir tags|M|TAG-02|4|Tag em grupo não altera faces internas|Pendente
TAG-04|Controlar cor e visibilidade|M|TAG-03|4|Conferir estados em duas cenas|Pendente
TAG-05|Ocultar e revelar|M|TAG-04|4|Último, seleção e todos atingem conjuntos distintos|Pendente
TAG-06|Inspecionar hierarquia|M|TAG-05|4|Outliner seleciona nível correto|Pendente
TAG-07|Editar informações|M|TAG-06|4|Nome, material e dimensões persistem após reabrir|Pendente
TAG-08|Revisar organização|C|TAG-07|2|Repetir os casos do grupo no Blender e comparar com a VM. Anexar teste, captura quando visual e regressão do grupo anterior.|Pendente

<a id="etapa-11"></a>
## 11 · Precisão

Cotar e conferir uma planta em escala.

<a id="med"></a>
### MED · medição

[Inventário](INVENTARIO.md#med) · tool_tape.py · vcb.py

ID|Peça|Quem|Após|h|Aceite|Estado
---|---|---|---|---:|---|---
MED-01|Observar medição|V|GRP-09, VCB-08|6|Registrar cenário inicial, sequência, resultado, cancelamento e limite de medição. Indexar todos os comandos do grupo ou justificar indisponibilidade.|Pendente
MED-02|Especificar medição|C|MED-01|4|Relacionar estados, eventos, invariantes e divergências à evidência e ao código. Definir tolerância e teste negativo.|Pendente
MED-03|Medir distância|M|MED-02|6|Comprimento confere em grupo escalado|Pendente
MED-04|Criar e apagar guias|M|MED-03|6|Guia infinita e ponto distinguíveis de arestas|Pendente
MED-05|Redimensionar referência|M|MED-04|6|Reescala restrita ao contexto ativo|Pendente
MED-06|Usar transferidor|M|MED-05|6|Guia angular acompanha plano inclinado|Pendente
MED-07|Reposicionar eixos|M|MED-06|6|Reset restaura origem e orientação|Pendente
MED-08|Cotar|M|MED-07|6|Alterar aresta atualiza valor associado|Pendente
MED-09|Anotar|M|MED-08|6|Texto acompanha referência e líder|Pendente
MED-10|Extrudar texto|M|MED-09|6|Letras vazadas conservam furos|Pendente
MED-11|Revisar medição|C|MED-10|4|Repetir os casos do grupo no Blender e comparar com a VM. Anexar teste, captura quando visual e regressão do grupo anterior.|Pendente

<a id="etapa-12"></a>
## 12 · Aparência

Aplicar e recuperar materiais e estilos em duas vistas.

<a id="mat"></a>
### MAT · materiais

[Inventário](INVENTARIO.md#mat) · materials.py · tool_paint.py · test_paint_materials_skp2021

ID|Peça|Quem|Após|h|Aceite|Estado
---|---|---|---|---:|---|---
MAT-01|Observar materiais|V|GRP-09|3|Registrar cenário inicial, sequência, resultado, cancelamento e limite de materiais. Indexar todos os comandos do grupo ou justificar indisponibilidade.|Pendente
MAT-02|Especificar materiais|C|MAT-01|2|Relacionar estados, eventos, invariantes e divergências à evidência e ao código. Definir tolerância e teste negativo.|Pendente
MAT-03|Pintar lado|M|MAT-02|4|Frente e verso independentes|Pendente
MAT-04|Amostrar|M|MAT-03|4|Conta-gotas recupera material aplicado|Pendente
MAT-05|Pintar grupo|M|MAT-04|4|Herança respeita faces com material próprio|Pendente
MAT-06|Posicionar textura|M|MAT-05|4|Escala e rotação persistem|Pendente
MAT-07|Projetar textura|M|MAT-06|4|UV contínua em duas faces|Pendente
MAT-08|Isolar e restaurar|M|MAT-07|4|Cópia de textura e hachura não altera original|Pendente
MAT-09|Revisar materiais|C|MAT-08|2|Repetir os casos do grupo no Blender e comparar com a VM. Anexar teste, captura quando visual e regressão do grupo anterior.|Pendente

<a id="sty"></a>
### STY · estilos

[Inventário](INVENTARIO.md#sty) · theme_manager.py · test_backfaces_skp2021

ID|Peça|Quem|Após|h|Aceite|Estado
---|---|---|---|---:|---|---
STY-01|Observar estilos|V|MAT-09|6|Registrar cenário inicial, sequência, resultado, cancelamento e limite de estilos. Indexar todos os comandos do grupo ou justificar indisponibilidade.|Pendente
STY-02|Especificar estilos|C|STY-01|4|Relacionar estados, eventos, invariantes e divergências à evidência e ao código. Definir tolerância e teste negativo.|Pendente
STY-03|Controlar arestas|M|STY-02|6|Conferir perfil, extensão, profundidade, tracejado, jitter e extremos|Pendente
STY-04|Colorir linhas|M|STY-03|6|Comparar cor uniforme, eixo e material|Pendente
STY-05|Alternar faces|M|STY-04|6|Comparar wireframe, ocultas, monocromáticas, sombreadas e texturizadas|Pendente
STY-06|Alternar transparência|M|STY-05|6|X-Ray e Back Edges independentes|Pendente
STY-07|Compor fundo|M|STY-06|6|Céu, solo, neblina e marca d’água em duas câmeras|Pendente
STY-08|Comparar oclusão|M|STY-07|6|Capturas com oclusão ativada e desativada|Pendente
STY-09|Revisar estilos|C|STY-08|4|Repetir os casos do grupo no Blender e comparar com a VM. Anexar teste, captura quando visual e regressão do grupo anterior.|Pendente

<a id="luz"></a>
### LUZ · luz e ambiente

[Inventário](INVENTARIO.md#luz) · test_shadows_eevee_fix · ui/default_tray.py

ID|Peça|Quem|Após|h|Aceite|Estado
---|---|---|---|---:|---|---
LUZ-01|Observar luz e ambiente|V|STY-09|3|Registrar cenário inicial, sequência, resultado, cancelamento e limite de luz e ambiente. Indexar todos os comandos do grupo ou justificar indisponibilidade.|Pendente
LUZ-02|Especificar luz e ambiente|C|LUZ-01|2|Relacionar estados, eventos, invariantes e divergências à evidência e ao código. Definir tolerância e teste negativo.|Pendente
LUZ-03|Orientar norte|M|LUZ-02|4|Sombra varia com norte, local e hora|Pendente
LUZ-04|Compor ambiente|M|LUZ-03|4|Reflexo e fundo podem ser alternados separadamente|Pendente
LUZ-05|Iluminar|M|LUZ-04|4|Comparar luz pontual e spot em cena fixa|Pendente
LUZ-06|Restaurar render|M|LUZ-05|4|Sair retorna motor e configurações originais|Pendente
LUZ-07|Revisar luz e ambiente|C|LUZ-06|2|Repetir os casos do grupo no Blender e comparar com a VM. Anexar teste, captura quando visual e regressão do grupo anterior.|Pendente

<a id="etapa-13"></a>
## 13 · Apresentação

Reproduzir passeio entre cenas com corte ativo.

<a id="cam"></a>
### CAM · câmera humana

[Inventário](INVENTARIO.md#cam) · tool_navigation.py

ID|Peça|Quem|Após|h|Aceite|Estado
---|---|---|---|---:|---|---
CAM-01|Observar câmera humana|V|NAV-11, GRP-09|3|Registrar cenário inicial, sequência, resultado, cancelamento e limite de câmera humana. Indexar todos os comandos do grupo ou justificar indisponibilidade.|Pendente
CAM-02|Especificar câmera humana|C|CAM-01|2|Relacionar estados, eventos, invariantes e divergências à evidência e ao código. Definir tolerância e teste negativo.|Pendente
CAM-03|Posicionar observador|M|CAM-02|4|Altura digitada respeita piso|Pendente
CAM-04|Olhar ao redor|M|CAM-03|4|Giro conserva posição|Pendente
CAM-05|Caminhar|M|CAM-04|4|Testar obstáculo, desnível e velocidade|Pendente
CAM-06|Corrigir perspectiva|M|CAM-05|4|Verticais paralelas na vista de dois pontos|Pendente
CAM-07|Ajustar fotografia|M|CAM-06|4|Comparar Match Photo e disponibilidade de Image Igloo e Photo Point|Pendente
CAM-08|Revisar câmera humana|C|CAM-07|2|Repetir os casos do grupo no Blender e comparar com a VM. Anexar teste, captura quando visual e regressão do grupo anterior.|Pendente

<a id="sec"></a>
### SEC · planos de seção

[Inventário](INVENTARIO.md#sec) · Sem operador dedicado identificado

ID|Peça|Quem|Após|h|Aceite|Estado
---|---|---|---|---:|---|---
SEC-01|Observar planos de seção|V|CAM-08, STY-09|3|Registrar cenário inicial, sequência, resultado, cancelamento e limite de planos de seção. Indexar todos os comandos do grupo ou justificar indisponibilidade.|Pendente
SEC-02|Especificar planos de seção|C|SEC-01|2|Relacionar estados, eventos, invariantes e divergências à evidência e ao código. Definir tolerância e teste negativo.|Pendente
SEC-03|Posicionar corte|M|SEC-02|4|Plano em grupo afeta contexto correto|Pendente
SEC-04|Inverter corte|M|SEC-03|4|Trocar lado visível sem mudar malha|Pendente
SEC-05|Exibir preenchimento|M|SEC-04|4|Controlar plano, bordas e preenchimento separadamente|Pendente
SEC-06|Revisar planos de seção|C|SEC-05|2|Repetir os casos do grupo no Blender e comparar com a VM. Anexar teste, captura quando visual e regressão do grupo anterior.|Pendente

<a id="cen"></a>
### CEN · cenas

[Inventário](INVENTARIO.md#cen) · properties.py · ui/default_tray.py

ID|Peça|Quem|Após|h|Aceite|Estado
---|---|---|---|---:|---|---
CEN-01|Observar cenas|V|SEC-06, LUZ-07, TAG-08|3|Registrar cenário inicial, sequência, resultado, cancelamento e limite de cenas. Indexar todos os comandos do grupo ou justificar indisponibilidade.|Pendente
CEN-02|Especificar cenas|C|CEN-01|2|Relacionar estados, eventos, invariantes e divergências à evidência e ao código. Definir tolerância e teste negativo.|Pendente
CEN-03|Salvar cena|M|CEN-02|4|Câmera, tags, seção e estilo restaurados|Pendente
CEN-04|Atualizar cena|M|CEN-03|4|Preservar propriedades desmarcadas|Pendente
CEN-05|Navegar|M|CEN-04|4|Ordem anterior e próxima correta|Pendente
CEN-06|Animar|M|CEN-05|4|Tempo, pausa e destino conferidos|Pendente
CEN-07|Revisar cenas|C|CEN-06|2|Repetir os casos do grupo no Blender e comparar com a VM. Anexar teste, captura quando visual e regressão do grupo anterior.|Pendente

<a id="etapa-14"></a>
## 14 · Especialidades e entrega

Concluir piloto, registrar limites e validar volta ao Blender nativo.

<a id="sol"></a>
### SOL · sólidos

[Inventário](INVENTARIO.md#sol) · cad_geometry.py · verificar booleanas nativas

ID|Peça|Quem|Após|h|Aceite|Estado
---|---|---|---|---:|---|---
SOL-01|Observar sólidos|V|INT-06, GRP-09|6|Registrar cenário inicial, sequência, resultado, cancelamento e limite de sólidos. Indexar todos os comandos do grupo ou justificar indisponibilidade.|Pendente
SOL-02|Especificar sólidos|C|SOL-01|4|Relacionar estados, eventos, invariantes e divergências à evidência e ao código. Definir tolerância e teste negativo. Antes de fechar prazo, ensaiar preservação de materiais e pontes internas após booleana.|Pendente
SOL-03|Classificar sólido|M|SOL-02|8|Detectar abertura e aresta com três faces|Pendente
SOL-04|Unir|M|SOL-03|8|Comparar união e casca externa|Pendente
SOL-05|Intersectar|M|SOL-04|8|Volume comum confere em dois cubos|Pendente
SOL-06|Subtrair|M|SOL-05|8|Distinguir retenção do cortador em Trim e Subtract|Pendente
SOL-07|Dividir|M|SOL-06|8|Conferir número e volume dos fragmentos|Pendente
SOL-08|Revisar sólidos|C|SOL-07|4|Repetir os casos do grupo no Blender e comparar com a VM. Anexar teste, captura quando visual e regressão do grupo anterior.|Pendente

<a id="pro"></a>
### PRO · modelagem procedural

[Inventário](INVENTARIO.md#pro) · Avaliar Geometry Nodes

ID|Peça|Quem|Após|h|Aceite|Estado
---|---|---|---|---:|---|---
PRO-01|Observar modelagem procedural|V|SOL-08, FOL-07|6|Registrar cenário inicial, sequência, resultado, cancelamento e limite de modelagem procedural. Indexar todos os comandos do grupo ou justificar indisponibilidade.|Pendente
PRO-02|Especificar modelagem procedural|C|PRO-01|4|Relacionar estados, eventos, invariantes e divergências à evidência e ao código. Definir tolerância e teste negativo.|Pendente
PRO-03|Distribuir cópias|M|PRO-02|8|Comparar percurso inteiro, por segmento e cantos|Pendente
PRO-04|Atualizar varredura|M|PRO-03|8|Editar caminho atualiza perfil|Pendente
PRO-05|Atualizar booleanas|M|PRO-04|8|Mover operando atualiza união, diferença e interseção|Pendente
PRO-06|Revisar modelagem procedural|C|PRO-05|4|Repetir os casos do grupo no Blender e comparar com a VM. Anexar teste, captura quando visual e regressão do grupo anterior.|Pendente

<a id="ter"></a>
### TER · terreno e classificação

[Inventário](INVENTARIO.md#ter) · Sem módulo dedicado identificado

ID|Peça|Quem|Após|h|Aceite|Estado
---|---|---|---|---:|---|---
TER-01|Observar terreno e classificação|V|MED-11, LUZ-07|6|Registrar cenário inicial, sequência, resultado, cancelamento e limite de terreno e classificação. Indexar todos os comandos do grupo ou justificar indisponibilidade. Verificar DEM, contexto do terreno e relatórios de atributos.|Pendente
TER-02|Especificar terreno e classificação|C|TER-01|4|Relacionar estados, eventos, invariantes e divergências à evidência e ao código. Definir tolerância e teste negativo.|Pendente
TER-03|Gerar terreno|M|TER-02|8|Comparar malha de grade e curvas de nível|Pendente
TER-04|Modificar relevo|M|TER-03|8|Elevar, estampar e projetar contorno em malha de ensaio|Pendente
TER-05|Georreferenciar|M|TER-04|8|Registrar escala e norte de referência local|Pendente
TER-06|Classificar entidade|M|TER-05|8|Verificar disponibilidade do Classifier e persistência de atributos|Pendente
TER-07|Revisar terreno e classificação|C|TER-06|4|Repetir os casos do grupo no Blender e comparar com a VM. Anexar teste, captura quando visual e regressão do grupo anterior.|Pendente

<a id="arq"></a>
### ARQ · arquivos

[Inventário](INVENTARIO.md#arq) · app_template · mode_manager.py

ID|Peça|Quem|Após|h|Aceite|Estado
---|---|---|---|---:|---|---
ARQ-01|Observar arquivos|V|CEN-07|3|Registrar cenário inicial, sequência, resultado, cancelamento e limite de arquivos. Indexar todos os comandos do grupo ou justificar indisponibilidade. Incluir viabilidade de SKP, USD, GLTF e LayOut, mesmo sem chave local.|Pendente
ARQ-02|Especificar arquivos|C|ARQ-01|2|Relacionar estados, eventos, invariantes e divergências à evidência e ao código. Definir tolerância e teste negativo.|Pendente
ARQ-03|Abrir e criar|M|ARQ-02|4|Arquivo temporário e template isolados do projeto|Pendente
ARQ-04|Inserir|M|ARQ-03|4|Unidade e transformação preservadas|Pendente
ARQ-05|Salvar cópia|M|ARQ-04|4|Reabrir mantém materiais e componentes|Pendente
ARQ-06|Limpar recursos|M|ARQ-05|4|Somente dados sem uso são listados para remoção|Pendente
ARQ-07|Imprimir|M|ARQ-06|4|Conferir escala em folha de teste|Pendente
ARQ-08|Fechar|M|ARQ-07|4|Cancelamento protege documento modificado|Pendente
ARQ-09|Revisar arquivos|C|ARQ-08|2|Repetir os casos do grupo no Blender e comparar com a VM. Anexar teste, captura quando visual e regressão do grupo anterior.|Pendente

<a id="ext"></a>
### EXT · serviços e extensões

[Inventário](INVENTARIO.md#ext) · Serviços externos sujeitos a disponibilidade

ID|Peça|Quem|Após|h|Aceite|Estado
---|---|---|---|---:|---|---
EXT-01|Observar serviços e extensões|V|ARQ-09|3|Registrar cenário inicial, sequência, resultado, cancelamento e limite de serviços e extensões. Indexar todos os comandos do grupo ou justificar indisponibilidade.|Pendente
EXT-02|Especificar serviços e extensões|C|EXT-01|2|Relacionar estados, eventos, invariantes e divergências à evidência e ao código. Definir tolerância e teste negativo.|Pendente
EXT-03|Classificar integrações|M|EXT-02|4|Matriz individual de licença, acesso e alternativa local para cada serviço|Pendente
EXT-04|Delimitar conectores|M|EXT-03|4|Identificar contratos públicos e anotar indisponíveis sem autenticação ou envio de modelo|Pendente
EXT-05|Verificar degradação|M|EXT-04|4|Sem rede, nenhum controle promete operação indisponível|Pendente
EXT-06|Revisar serviços e extensões|C|EXT-05|2|Repetir os casos do grupo no Blender e comparar com a VM. Anexar teste, captura quando visual e regressão do grupo anterior.|Pendente

<a id="io51"></a>
### IO51 · intercâmbio 3DS

[Inventário](INVENTARIO.md#io51) · Verificar suporte Blender e SketchUp por formato

ID|Peça|Quem|Após|h|Aceite|Estado
---|---|---|---|---:|---|---
IO51-01|Observar intercâmbio 3DS|V|ARQ-09|3|Registrar cenário inicial, sequência, resultado, cancelamento e limite de intercâmbio 3DS. Indexar todos os comandos do grupo ou justificar indisponibilidade.|Pendente
IO51-02|Especificar intercâmbio 3DS|C|IO51-01|2|Relacionar estados, eventos, invariantes e divergências à evidência e ao código. Definir tolerância e teste negativo.|Pendente
IO51-03|Verificar saída 3DS|M|IO51-02|4|Comparar escala, orientação, enquadramento e recursos preservados em arquivo descartável ou registrar ausência de suporte|Pendente
IO51-04|Verificar entrada 3DS|M|IO51-03|4|Ensaiar reabertura se suportada e documentar perdas ou limitação comprovada|Pendente
IO51-05|Revisar intercâmbio 3DS|C|IO51-04|2|Repetir os casos do grupo no Blender e comparar com a VM. Anexar teste, captura quando visual e regressão do grupo anterior.|Pendente

<a id="io52"></a>
### IO52 · intercâmbio DAE

[Inventário](INVENTARIO.md#io52) · Verificar suporte Blender e SketchUp por formato

ID|Peça|Quem|Após|h|Aceite|Estado
---|---|---|---|---:|---|---
IO52-01|Observar intercâmbio DAE|V|ARQ-09|3|Registrar cenário inicial, sequência, resultado, cancelamento e limite de intercâmbio DAE. Indexar todos os comandos do grupo ou justificar indisponibilidade.|Pendente
IO52-02|Especificar intercâmbio DAE|C|IO52-01|2|Relacionar estados, eventos, invariantes e divergências à evidência e ao código. Definir tolerância e teste negativo.|Pendente
IO52-03|Verificar saída DAE|M|IO52-02|4|Comparar escala, orientação, enquadramento e recursos preservados em arquivo descartável ou registrar ausência de suporte|Pendente
IO52-04|Verificar entrada DAE|M|IO52-03|4|Ensaiar reabertura se suportada e documentar perdas ou limitação comprovada|Pendente
IO52-05|Revisar intercâmbio DAE|C|IO52-04|2|Repetir os casos do grupo no Blender e comparar com a VM. Anexar teste, captura quando visual e regressão do grupo anterior.|Pendente

<a id="io53"></a>
### IO53 · intercâmbio DWG (2D)

[Inventário](INVENTARIO.md#io53) · Verificar suporte Blender e SketchUp por formato

ID|Peça|Quem|Após|h|Aceite|Estado
---|---|---|---|---:|---|---
IO53-01|Observar intercâmbio DWG (2D)|V|ARQ-09|3|Registrar cenário inicial, sequência, resultado, cancelamento e limite de intercâmbio DWG (2D). Indexar todos os comandos do grupo ou justificar indisponibilidade.|Pendente
IO53-02|Especificar intercâmbio DWG (2D)|C|IO53-01|2|Relacionar estados, eventos, invariantes e divergências à evidência e ao código. Definir tolerância e teste negativo. Antes de fechar prazo, comprovar disponibilidade de leitor e escritor local com um arquivo mínimo de escala conhecida.|Pendente
IO53-03|Verificar saída DWG (2D)|M|IO53-02|4|Comparar escala, orientação, enquadramento e recursos preservados em arquivo descartável ou registrar ausência de suporte|Pendente
IO53-04|Verificar entrada DWG (2D)|M|IO53-03|4|Ensaiar reabertura se suportada e documentar perdas ou limitação comprovada|Pendente
IO53-05|Revisar intercâmbio DWG (2D)|C|IO53-04|2|Repetir os casos do grupo no Blender e comparar com a VM. Anexar teste, captura quando visual e regressão do grupo anterior.|Pendente

<a id="io54"></a>
### IO54 · intercâmbio DWG (3D)

[Inventário](INVENTARIO.md#io54) · Verificar suporte Blender e SketchUp por formato

ID|Peça|Quem|Após|h|Aceite|Estado
---|---|---|---|---:|---|---
IO54-01|Observar intercâmbio DWG (3D)|V|ARQ-09|3|Registrar cenário inicial, sequência, resultado, cancelamento e limite de intercâmbio DWG (3D). Indexar todos os comandos do grupo ou justificar indisponibilidade.|Pendente
IO54-02|Especificar intercâmbio DWG (3D)|C|IO54-01|2|Relacionar estados, eventos, invariantes e divergências à evidência e ao código. Definir tolerância e teste negativo. Antes de fechar prazo, comprovar disponibilidade de leitor e escritor local com um arquivo mínimo de escala conhecida.|Pendente
IO54-03|Verificar saída DWG (3D)|M|IO54-02|4|Comparar escala, orientação, enquadramento e recursos preservados em arquivo descartável ou registrar ausência de suporte|Pendente
IO54-04|Verificar entrada DWG (3D)|M|IO54-03|4|Ensaiar reabertura se suportada e documentar perdas ou limitação comprovada|Pendente
IO54-05|Revisar intercâmbio DWG (3D)|C|IO54-04|2|Repetir os casos do grupo no Blender e comparar com a VM. Anexar teste, captura quando visual e regressão do grupo anterior.|Pendente

<a id="io55"></a>
### IO55 · intercâmbio DXF (2D)

[Inventário](INVENTARIO.md#io55) · Verificar suporte Blender e SketchUp por formato

ID|Peça|Quem|Após|h|Aceite|Estado
---|---|---|---|---:|---|---
IO55-01|Observar intercâmbio DXF (2D)|V|ARQ-09|3|Registrar cenário inicial, sequência, resultado, cancelamento e limite de intercâmbio DXF (2D). Indexar todos os comandos do grupo ou justificar indisponibilidade.|Pendente
IO55-02|Especificar intercâmbio DXF (2D)|C|IO55-01|2|Relacionar estados, eventos, invariantes e divergências à evidência e ao código. Definir tolerância e teste negativo. Antes de fechar prazo, comprovar disponibilidade de leitor e escritor local com um arquivo mínimo de escala conhecida.|Pendente
IO55-03|Verificar saída DXF (2D)|M|IO55-02|4|Comparar escala, orientação, enquadramento e recursos preservados em arquivo descartável ou registrar ausência de suporte|Pendente
IO55-04|Verificar entrada DXF (2D)|M|IO55-03|4|Ensaiar reabertura se suportada e documentar perdas ou limitação comprovada|Pendente
IO55-05|Revisar intercâmbio DXF (2D)|C|IO55-04|2|Repetir os casos do grupo no Blender e comparar com a VM. Anexar teste, captura quando visual e regressão do grupo anterior.|Pendente

<a id="io56"></a>
### IO56 · intercâmbio DXF (3D)

[Inventário](INVENTARIO.md#io56) · Verificar suporte Blender e SketchUp por formato

ID|Peça|Quem|Após|h|Aceite|Estado
---|---|---|---|---:|---|---
IO56-01|Observar intercâmbio DXF (3D)|V|ARQ-09|3|Registrar cenário inicial, sequência, resultado, cancelamento e limite de intercâmbio DXF (3D). Indexar todos os comandos do grupo ou justificar indisponibilidade.|Pendente
IO56-02|Especificar intercâmbio DXF (3D)|C|IO56-01|2|Relacionar estados, eventos, invariantes e divergências à evidência e ao código. Definir tolerância e teste negativo. Antes de fechar prazo, comprovar disponibilidade de leitor e escritor local com um arquivo mínimo de escala conhecida.|Pendente
IO56-03|Verificar saída DXF (3D)|M|IO56-02|4|Comparar escala, orientação, enquadramento e recursos preservados em arquivo descartável ou registrar ausência de suporte|Pendente
IO56-04|Verificar entrada DXF (3D)|M|IO56-03|4|Ensaiar reabertura se suportada e documentar perdas ou limitação comprovada|Pendente
IO56-05|Revisar intercâmbio DXF (3D)|C|IO56-04|2|Repetir os casos do grupo no Blender e comparar com a VM. Anexar teste, captura quando visual e regressão do grupo anterior.|Pendente

<a id="io57"></a>
### IO57 · intercâmbio FBX

[Inventário](INVENTARIO.md#io57) · Verificar suporte Blender e SketchUp por formato

ID|Peça|Quem|Após|h|Aceite|Estado
---|---|---|---|---:|---|---
IO57-01|Observar intercâmbio FBX|V|ARQ-09|3|Registrar cenário inicial, sequência, resultado, cancelamento e limite de intercâmbio FBX. Indexar todos os comandos do grupo ou justificar indisponibilidade.|Pendente
IO57-02|Especificar intercâmbio FBX|C|IO57-01|2|Relacionar estados, eventos, invariantes e divergências à evidência e ao código. Definir tolerância e teste negativo.|Pendente
IO57-03|Verificar saída FBX|M|IO57-02|4|Comparar escala, orientação, enquadramento e recursos preservados em arquivo descartável ou registrar ausência de suporte|Pendente
IO57-04|Verificar entrada FBX|M|IO57-03|4|Ensaiar reabertura se suportada e documentar perdas ou limitação comprovada|Pendente
IO57-05|Revisar intercâmbio FBX|C|IO57-04|2|Repetir os casos do grupo no Blender e comparar com a VM. Anexar teste, captura quando visual e regressão do grupo anterior.|Pendente

<a id="io58"></a>
### IO58 · intercâmbio KMZ

[Inventário](INVENTARIO.md#io58) · Verificar suporte Blender e SketchUp por formato

ID|Peça|Quem|Após|h|Aceite|Estado
---|---|---|---|---:|---|---
IO58-01|Observar intercâmbio KMZ|V|ARQ-09|3|Registrar cenário inicial, sequência, resultado, cancelamento e limite de intercâmbio KMZ. Indexar todos os comandos do grupo ou justificar indisponibilidade.|Pendente
IO58-02|Especificar intercâmbio KMZ|C|IO58-01|2|Relacionar estados, eventos, invariantes e divergências à evidência e ao código. Definir tolerância e teste negativo.|Pendente
IO58-03|Verificar saída KMZ|M|IO58-02|4|Comparar escala, orientação, enquadramento e recursos preservados em arquivo descartável ou registrar ausência de suporte|Pendente
IO58-04|Verificar entrada KMZ|M|IO58-03|4|Ensaiar reabertura se suportada e documentar perdas ou limitação comprovada|Pendente
IO58-05|Revisar intercâmbio KMZ|C|IO58-04|2|Repetir os casos do grupo no Blender e comparar com a VM. Anexar teste, captura quando visual e regressão do grupo anterior.|Pendente

<a id="io59"></a>
### IO59 · intercâmbio OBJ

[Inventário](INVENTARIO.md#io59) · Verificar suporte Blender e SketchUp por formato

ID|Peça|Quem|Após|h|Aceite|Estado
---|---|---|---|---:|---|---
IO59-01|Observar intercâmbio OBJ|V|ARQ-09|3|Registrar cenário inicial, sequência, resultado, cancelamento e limite de intercâmbio OBJ. Indexar todos os comandos do grupo ou justificar indisponibilidade.|Pendente
IO59-02|Especificar intercâmbio OBJ|C|IO59-01|2|Relacionar estados, eventos, invariantes e divergências à evidência e ao código. Definir tolerância e teste negativo.|Pendente
IO59-03|Verificar saída OBJ|M|IO59-02|4|Comparar escala, orientação, enquadramento e recursos preservados em arquivo descartável ou registrar ausência de suporte|Pendente
IO59-04|Verificar entrada OBJ|M|IO59-03|4|Ensaiar reabertura se suportada e documentar perdas ou limitação comprovada|Pendente
IO59-05|Revisar intercâmbio OBJ|C|IO59-04|2|Repetir os casos do grupo no Blender e comparar com a VM. Anexar teste, captura quando visual e regressão do grupo anterior.|Pendente

<a id="io60"></a>
### IO60 · intercâmbio PNG

[Inventário](INVENTARIO.md#io60) · Verificar suporte Blender e SketchUp por formato

ID|Peça|Quem|Após|h|Aceite|Estado
---|---|---|---|---:|---|---
IO60-01|Observar intercâmbio PNG|V|ARQ-09|3|Registrar cenário inicial, sequência, resultado, cancelamento e limite de intercâmbio PNG. Indexar todos os comandos do grupo ou justificar indisponibilidade.|Pendente
IO60-02|Especificar intercâmbio PNG|C|IO60-01|2|Relacionar estados, eventos, invariantes e divergências à evidência e ao código. Definir tolerância e teste negativo.|Pendente
IO60-03|Verificar saída PNG|M|IO60-02|4|Comparar escala, orientação, enquadramento e recursos preservados em arquivo descartável ou registrar ausência de suporte|Pendente
IO60-04|Verificar entrada PNG|M|IO60-03|4|Ensaiar reabertura se suportada e documentar perdas ou limitação comprovada|Pendente
IO60-05|Revisar intercâmbio PNG|C|IO60-04|2|Repetir os casos do grupo no Blender e comparar com a VM. Anexar teste, captura quando visual e regressão do grupo anterior.|Pendente

<a id="io61"></a>
### IO61 · intercâmbio STL

[Inventário](INVENTARIO.md#io61) · Verificar suporte Blender e SketchUp por formato

ID|Peça|Quem|Após|h|Aceite|Estado
---|---|---|---|---:|---|---
IO61-01|Observar intercâmbio STL|V|ARQ-09|3|Registrar cenário inicial, sequência, resultado, cancelamento e limite de intercâmbio STL. Indexar todos os comandos do grupo ou justificar indisponibilidade.|Pendente
IO61-02|Especificar intercâmbio STL|C|IO61-01|2|Relacionar estados, eventos, invariantes e divergências à evidência e ao código. Definir tolerância e teste negativo.|Pendente
IO61-03|Verificar saída STL|M|IO61-02|4|Comparar escala, orientação, enquadramento e recursos preservados em arquivo descartável ou registrar ausência de suporte|Pendente
IO61-04|Verificar entrada STL|M|IO61-03|4|Ensaiar reabertura se suportada e documentar perdas ou limitação comprovada|Pendente
IO61-05|Revisar intercâmbio STL|C|IO61-04|2|Repetir os casos do grupo no Blender e comparar com a VM. Anexar teste, captura quando visual e regressão do grupo anterior.|Pendente

<a id="io62"></a>
### IO62 · intercâmbio VRML

[Inventário](INVENTARIO.md#io62) · Verificar suporte Blender e SketchUp por formato

ID|Peça|Quem|Após|h|Aceite|Estado
---|---|---|---|---:|---|---
IO62-01|Observar intercâmbio VRML|V|ARQ-09|3|Registrar cenário inicial, sequência, resultado, cancelamento e limite de intercâmbio VRML. Indexar todos os comandos do grupo ou justificar indisponibilidade.|Pendente
IO62-02|Especificar intercâmbio VRML|C|IO62-01|2|Relacionar estados, eventos, invariantes e divergências à evidência e ao código. Definir tolerância e teste negativo.|Pendente
IO62-03|Verificar saída VRML|M|IO62-02|4|Comparar escala, orientação, enquadramento e recursos preservados em arquivo descartável ou registrar ausência de suporte|Pendente
IO62-04|Verificar entrada VRML|M|IO62-03|4|Ensaiar reabertura se suportada e documentar perdas ou limitação comprovada|Pendente
IO62-05|Revisar intercâmbio VRML|C|IO62-04|2|Repetir os casos do grupo no Blender e comparar com a VM. Anexar teste, captura quando visual e regressão do grupo anterior.|Pendente

<a id="io63"></a>
### IO63 · intercâmbio XSI

[Inventário](INVENTARIO.md#io63) · Verificar suporte Blender e SketchUp por formato

ID|Peça|Quem|Após|h|Aceite|Estado
---|---|---|---|---:|---|---
IO63-01|Observar intercâmbio XSI|V|ARQ-09|3|Registrar cenário inicial, sequência, resultado, cancelamento e limite de intercâmbio XSI. Indexar todos os comandos do grupo ou justificar indisponibilidade.|Pendente
IO63-02|Especificar intercâmbio XSI|C|IO63-01|2|Relacionar estados, eventos, invariantes e divergências à evidência e ao código. Definir tolerância e teste negativo.|Pendente
IO63-03|Verificar saída XSI|M|IO63-02|4|Comparar escala, orientação, enquadramento e recursos preservados em arquivo descartável ou registrar ausência de suporte|Pendente
IO63-04|Verificar entrada XSI|M|IO63-03|4|Ensaiar reabertura se suportada e documentar perdas ou limitação comprovada|Pendente
IO63-05|Revisar intercâmbio XSI|C|IO63-04|2|Repetir os casos do grupo no Blender e comparar com a VM. Anexar teste, captura quando visual e regressão do grupo anterior.|Pendente

<a id="pil"></a>
### PIL · piloto arquitetônico

[Inventário](INVENTARIO.md#pil) · experimentos/W3.md · matriz de paridade

ID|Peça|Quem|Após|h|Aceite|Estado
---|---|---|---|---:|---|---
PIL-01|Observar piloto arquitetônico|V|OFF-10, FOL-07, INT-06, MED-11, PRO-06, TER-07, EXT-06, IO51-05, IO52-05, IO53-05, IO54-05, IO55-05, IO56-05, IO57-05, IO58-05, IO59-05, IO60-05, IO61-05, IO62-05, IO63-05|6|Registrar cenário inicial, sequência, resultado, cancelamento e limite de piloto arquitetônico. Indexar todos os comandos do grupo ou justificar indisponibilidade.|Pendente
PIL-02|Especificar piloto arquitetônico|C|PIL-01|4|Relacionar estados, eventos, invariantes e divergências à evidência e ao código. Definir tolerância e teste negativo.|Pendente
PIL-03|Construir planta|M|PIL-02|6|Retângulo 8×6 m, Offset interno 0,15 m e paredes 2,8 m com medidas verificadas|Pendente
PIL-04|Abrir vão|M|PIL-03|6|Abertura 0,90×2,10 m atravessa apenas a parede alvo|Pendente
PIL-05|Editar cópias|M|PIL-04|6|Mover, instanciar, aninhar e pintar sem afetar instância única|Pendente
PIL-06|Revisar entrega|M|PIL-05|6|Percorrer cenas, desfazer, refazer, salvar e voltar ao Blender sem perdas|Pendente
PIL-07|Avaliar com usuários|M|PIL-06|6|Registrar consentimento, tempo, erros e desvios por gesto de usuários de SketchUp|Pendente
PIL-08|Revisar piloto arquitetônico|C|PIL-07|4|Repetir os casos do grupo no Blender e comparar com a VM. Anexar teste, captura quando visual e regressão do grupo anterior.|Pendente
