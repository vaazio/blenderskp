# BlenderSKP · Plano diretor

**Comece pelo [cronograma](CRONOGRAMA.md) ou abra o [painel local](painel.html) no navegador.** O [estado](STATUS.md) indica a primeira tarefa liberada pelas dependências. Execução iniciada pelo VD na [versão 0.2.0](../CHANGELOG.md). Registrar uma nova versão para cada revisão de código do plugin conforme as [instruções do projeto](../AGENTS.md).

A meta é permitir que quem modela no SketchUp continue usando os mesmos gestos ao entrar no Blender. A unidade de entrega é um comportamento que se consegue repetir e comparar. Exemplo em LIN-06, mover o mouse modifica apenas a prévia do Lápis. A criação da aresta é verificada em LIN-11.

## Como executar uma peça

1. Ler a tarefa, a [base técnica](ARQUITETURA.md) e o [inventário](INVENTARIO.md). Partir da primeira tarefa elegível e organizar um lote de 3 a 5 tarefas ou subtarefas relacionadas, respeitando dependências. Integrar uma mudança de comportamento por vez e revisar o conjunto no fechamento do lote.
2. MOSAICO-VM registra cenário, gestos, estados e resultados do grupo no Windows. O coordenador confronta o relato com a [ajuda](pesquisas/ajuda.md), reproduz conflitos e escreve a especificação com o [modelo](especificacoes/MODELO.md). Pesquisa independente pode ser antecipada se os pré-requisitos já estiverem completos.
3. MOSAICO parte do código já existente. Para cada peça, executar o caso positivo, o negativo e o cancelamento. Se já atender, guardar o teste e evitar reimplementação. Se divergir, primeiro reproduzir a falha, depois corrigir e rodar a regressão.
4. O coordenador compara os resultados por dimensão na [matriz](MATRIZ_PARIDADE.md). Uma diferença relevante reabre a peça. Uma limitação aceita exige justificativa, evidência e registro do VD em [decisões](DECISOES.md).
5. Atualizar apenas os registros correspondentes no [backlog](backlog.json). Definir estado, caminho de evidência relativo a docs e, ao encerrar, horas reais em `horas_reais`. Executar na raiz `python3 docs/planejar.py` e depois `python3 docs/planejar.py --check`. Os arquivos gerados substituem as vistas anteriores. Para testar as regras em cópias temporárias, executar `python3 docs/validacoes/verificar_plano.py`.

Por orientação do VD em 18/12/2026, consolidar revisão, regressão compartilhada e empacotamento por lote. Cada peça conserva seus critérios e testes direcionados. Usar a [automação de lotes](AUTOMACAO_LOTES.md) para executar perfis e produzir evidências resumidas. A revisão é a entrega integrada do lote, não cada alteração intermediária; pacotes existentes continuam imutáveis.

Executar testes somente no Blender 5.3. Selecionar regressões pelo impacto: funções estáveis sem dependência afetada entram a cada cinco lotes; revisar necessidade dos testes a cada dez. O [estado dos testes](TESTES_ESTADO.md) registra a contagem e os motivos de antecipação.

Estados das tarefas em ordem usual: Pendente → Em investigação → Especificado → Pronto → Em desenvolvimento → Em validação → Concluído. Bloqueado exige motivo na evidência. Uma tarefa documental pode saltar estados intermediários. Concluir exige pré-requisitos fechados e arquivo de evidência. Para a matriz, usar seis posições A/I/G/P/L/B com ? pendente, D divergente, P parcial, V validado ou N inaplicável e campo `prova` no grupo.

## Como ler o prazo

A estimativa inicial de **1.617 horas de esforço** equivale a 41 semanas iniciadas com uma capacidade agregada de 40 h semanais. É uma hipótese de planejamento sem data de início. Cada peça inclui seu teste. A pesquisa, a especificação e a revisão do grupo têm linhas próprias. A ordem da tabela é a sequência recomendada. O [grafo](DEPENDENCIAS.md) mostra as restrições para antecipar trabalho.

- 2 h para ajustes isolados com base pronta. 3–4 h para experimentos e mudanças limitadas a um fluxo.
- 6 h para integração entre sistemas, cálculos ou persistência. 8 h para topologia, operações especializadas ou alta incerteza. Se uma peça ultrapassar essa faixa, subdividir antes de iniciar.
- Maior incerteza em sólidos, terreno, formatos e recursos dependentes de serviços. A estimativa desses itens cobre ensaio de viabilidade e integração disponível. Um novo tradutor de formato ou serviço requer estimativa adicional após confirmação de suporte.
- Ao terminar INF, LIN e PPL, comparar horas reais e estimadas por tipo de tarefa. Aplicar a razão total real/estimada de cada tipo às tarefas futuras equivalentes, arredondar para cima e registrar a revisão. Manter a referência inicial no histórico de decisões.

## Controle da preparação

ID | Entrega | Responsável previsto | Após | Resultado desta rodada
---|---|---|---|---
A01|REA|VM|—|[Instalação e teste MCP](pesquisas/ambiente.md) pelo coordenador. Recarga do terminal anterior pendente
A02|MCP SketchUp|VM|—|Leitura pelo coordenador e [conferência da VM](evidencias/A02.txt)
A03|Relatórios|C|—|[Relato](evidencias/relato-vm.txt), [placa](evidencias/placa.txt) e [Offset](pesquisas/offset.md) preservados
A04|Código e testes|M|—|[Inventário estático](pesquisas/codigo.md) e seis execuções úteis pelo coordenador
A05|Ajuda|C|—|196 links indexados, leitura dirigida dos fundamentos
A06|Recursos locais|VM|A01 A02|201 comandos e 57 pastas reconciliadas pelo coordenador
A07|Modelo do SketchUp|C|A05 A06|[Fundamentos e fontes](pesquisas/fundamentos.md)
A08|Blender|M|A04 A07|[Auditoria local](ARQUITETURA.md) conferida pelo MOSAICO
A09|Inventário|C|A03–A08|100% das chaves da instalação classificadas. Gestos e itens externos seguem abertos à descoberta
A10|Decomposição|C|A09|51 grupos e 386 tarefas
A11|Sequência|C|A10|Grafo validado até o piloto
A12|Reaproveitamento|M|A11|[Revisão do MOSAICO](evidencias/revisao-mosaico.txt) incorporada
A13|Esforço|Todos|A12|Estimativa inicial revista quanto aos riscos. Recalibrar após medir INF, LIN e PPL
A14|Cronograma|C|A13|Versão inicial publicada localmente
A15|Revisão|Todos|A14|Grafo validado e revisado pelo MOSAICO. VM confirmou o ambiente de ensaio
A16|Entrega|C|A15|VD autorizou o início do plano diretor na versão 0.2.0

C = coordenador, M = MOSAICO, VM = MOSAICO-VM. O terminal Fedora foi liberado após a rejeição do plano anterior de Offset. O agente do Windows concluiu A02 e o coordenador recuperou a resposta pelo Herdr.
