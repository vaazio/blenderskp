# Decisões e premissas · 17/12/2026

## Limitação provisória aceita em UI-04 · 20/12/2026

O VD autorizou registrar como limitação provisória aceita a recusa explícita de colar um grupo ou componente (`bpy.types.Object`) dentro de outro grupo/componente aberto em `EDIT_MESH`, encerrando `UI-04` na versão `0.2.12` para seguir ao próximo lote (`UI-05`–`UI-07`). Justificativa: no Blender, objetos filhos não coexistem em seleção editável dentro de `EDIT_MESH` nem se propagam pelo datablock `Mesh` compartilhado entre instâncias de componente; a solução de contêineres aninhados em edição fica endereçada para a Etapa 10 (Organização/Componentes). Evidências em [0.2.12](validacoes/0.2.12/README.md) e [UI-04](validacoes/UI-04.md).

## Hierarquia de testes e alvo único · 18/12/2026

O VD determinou testar somente no Blender 5.3 e reduzir a frequência de testes de funções já validadas. N1 cobre função alterada e erro reproduzido; N2 cobre integrações afetadas; N3 verifica funções estáveis sem impacto a cada cinco lotes, ou antes quando mudar infraestrutura compartilhada. A cada dez lotes, rever necessidade e redundância dos testes. As frequências são a implementação inicial desta orientação e podem ser recalibradas pelo custo e defeitos encontrados. Contagem em `TESTES_ESTADO.md`. Manter evidências 5.2 históricas e o mínimo declarado no manifesto, sem afirmar que revisões futuras foram ensaiadas nessa versão.

## Revisões por lote · 18/12/2026

O VD solicitou aumentar o número de tarefas entre revisões, automatizar testes e reduzir tokens gastos repetindo processos. Adotar alvo inicial de 3 a 5 tarefas ou subtarefas relacionadas por revisão, com testes direcionados durante a implementação e regressão compartilhada ao final. Uma versão e um pacote por lote que altera recursos distribuídos. Dependências, critérios individuais, comparação com SketchUp e imutabilidade dos ZIPs permanecem. O coordenador reduz o lote se houver bloqueio ou risco que exija revisão isolada. Usar relatórios curtos e agentes com contexto mínimo por lote; a economia de tokens não foi quantificada.

As regras a seguir registram decisões anteriores; a instrução de revisão por lote acima atualiza a granularidade de entrega.

- Referência inicial escolhida pelo coordenador: SketchUp Desktop 27.0.300, Windows, en-US. Inventário em inglês e planejamento em português. [2021](../ANALISE_SKETCHUP_2021.md) e [atalhos](../ATALHOS_SKETCHUP.md) são referências históricas. Quando houver conflito, registrar ambas as versões e repetir no alvo.
- Blender 5.3.0 Flatpak é o ambiente de ensaio. A extensão declara 5.2 como mínimo. Manter a verificação de 5.2 em INF-06.
- Antecipar o contexto mínimo, o histórico e o isolamento para evitar que geometria e seleção precisem ser refeitas ao chegar a grupos. Deixar a interface completa de componentes para a etapa 10.
- Adiar a proposta de Offset até confirmar os fundamentos de faces e furos. O documento de origem é histórico. Passos de instalação ou distribuição ali citados continuam fora desta rodada.
- Estimativa v1 de 1.617 h, distribuídas em 1.148 h para MOSAICO, 201 h para MOSAICO-VM e 268 h para coordenação. Sem calendário contratado. Início autorizado. Recalibração pendente.
- Comparar o que se observa em modelos próprios. Manter desenhos e recursos gráficos do projeto. Não enviar cenas a serviços externos durante a investigação.
- O coordenador Fedora recupera os relatórios do Windows. Antes de delegar, conferir o espaço em `herdr-app ls`, verificar com `hc get` e enviar com `hc send --if idle`. Identificar remetente, código da tarefa e resultado esperado. Evitar reenvio e registrar entregas em arquivos.

## Revisão cruzada

Na [revisão do MOSAICO](evidencias/revisao-mosaico.txt), confirmamos que já há operadores para boa parte do fluxo básico. A estimativa de economia sugerida pelo agente ainda carece de medições. Os percentuais e o número histórico de suítes citados no relato não representam a validação desta rodada. Manter a estimativa bruta até medir o custo real de auditoria e correção.

- OFF pode começar com FAC, CUR e SEL. A tabela conserva a ordem preferencial de modelagem. MAT depende da herança de grupos e pode avançar antes de TAG.
- FAC já era pré-requisito indireto de MOV via SNP e SEL. A ligação direta destaca o teste de preservação de furos e pontes.
- Antes de comprometer prazo para interseções arbitrárias, booleanas e DWG/DXF, exigir a prova de viabilidade descrita na especificação de cada grupo.
- Em INF-01, isolar a contagem de objetos elegíveis no Blender. A seleção integral do cubo de fábrica pode resultar em apenas uma malha selecionada. Só modificar a expectativa de teste depois de medir a sequência completa.

## Início da execução · 17/12/2026

O VD definiu a 0.2.0 como referência do trabalho acumulado e pediu uma nova versão a cada revisão do plugin. Manter os pacotes anteriores, rastrear a versão ensaiada em cada evidência e iniciar a próxima alteração do plugin em 0.2.1. A INF-01 é um diagnóstico externo ao pacote.

## Contexto de edição · 17/12/2026

O Herdr no Windows já consegue consultar terminais e executar comandos no Fedora. [Prova e pendências](validacoes/CTX-01.md). As revisões 0.2.3 e 0.2.4 antecipam testes locais após reproduzir duas falhas na 0.2.2. Manter CTX aberto até recuperar a referência do SketchUp e conferir os resultados.

## Fechamento do contexto mínimo · 17/12/2026

A [contraprova de CTX-04](validacoes/CTX-01.md) mostrou que o corte de borda a borda deve ser comparado no mesmo sistema de coordenadas. O ajuste da seleção e de Esc fica na revisão 0.2.5. Para CTX-01 há tempo parcial da retomada do agente. Nas outras peças não houve cronômetro individual nas duas sessões. Registrar horas_reais nulas onde não há medição, sem substituir por estimativas ou pelo intervalo em que a VM esteve desligada.
