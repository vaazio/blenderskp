# Eficiência de contexto e seleção de modelos

Política solicitada pelo VD, adaptada ao OpenAI/Codex em 2026-12-18.

## Regras no repositório

- Manter padrões de arquitetura e estilo em `.agents/rules/`, versionados junto ao projeto. `AGENTS.md` contém a referência estável para sua leitura; não presumir carregamento automático dessa pasta pelo Codex.
- Consultar somente os documentos pertinentes à tarefa. Não copiar planos, logs, estado de execução ou histórico de conversa para instruções permanentes.
- Alterar regras quando uma convenção mudar, não a cada turno. Registrar informações variáveis em documentos de estado ou evidência.
- O cache depende da igualdade do prefixo efetivamente enviado. Guardar regras em arquivos não garante acertos nem elimina os tokens usados ao lê-las. Preservar a ordem e o conteúdo das instruções estáveis; acrescentar contexto variável depois delas quando a integração permitir. Trocar de modelo pode impedir o reaproveitamento do cache.

## Equivalência por função

Esta tabela traduz os papéis propostos pelo VD; não pressupõe equivalência exata de capacidade ou preço entre fornecedores.

| Papel original | Opção OpenAI/Codex | Uso no projeto |
| --- | --- | --- |
| Gemini 4 Neon | GPT-6.3 Astra (`gpt-6.3-astra`) | Planejamento complexo, decisões de arquitetura e bugs difíceis. |
| Gemini 4 Hydrogen | GPT-6.2 Sol (`gpt-6.2-sol`) | Implementação cotidiana e tarefas delimitadas que exigem julgamento. |
| Gemini 3.8 Flash | GPT-6 Luna (`gpt-6-luna`) | Testes com critérios definidos, boilerplate, transformações repetitivas e buscas assistidas no código. |

- Começar tarefas mecânicas com Luna quando disponível. Usar `rg` para buscas literais. Escalar para Sol quando houver ambiguidade ou falhas que exijam análise; reservar Astra para planejamento complexo ou diagnóstico difícil. Retornar ao modelo econômico após resolver a incerteza.
- Escolher apenas modelos oferecidos pelo cliente e pela conta. No Codex CLI, usar `/model` ou iniciar uma sessão com `codex -m <modelo>`. Se a troca não estiver disponível ao agente, registrar a recomendação; não afirmar que ocorreu uma troca.
- Ajustar o esforço ao problema e às opções do modelo. Não selecionar esforço máximo por padrão.
- Não transportar os preços Gemini para a OpenAI nem prometer economia de 50%. Consultar a tabela vigente antes de estimar custos; tarifas da API e consumo do plano Codex são modalidades distintas.

## Nova sessão ao mudar de assunto

- Por orientação do VD, encerrar cada interação com um resumo curto em `docs/CONTINUIDADE.md`, apontando para as evidências existentes. Usar esse documento como entrada da próxima sessão, sem copiar o histórico inteiro.
- O coordenador delega tarefas delimitadas a agentes novos, com contexto mínimo e modelo selecionado pela função acima. Não reutilizar o histórico de um agente para uma tarefa independente. Conferir a disponibilidade real do modelo antes de criá-lo.
- Manter o contexto durante um lote coerente de tarefas relacionadas. Ao concluir o lote, iniciar o próximo lote independente em uma nova conversa/sessão do cliente em uso (Codex ou AGY); não recriar agentes e reler regras a cada microtarefa do mesmo lote.
- Antes de encerrar, salvar um resumo curto no documento pertinente: resultado, arquivos alterados, versão examinada quando aplicável, testes e pendências. Usar os registros existentes do projeto para continuidade.
- Abrir a nova sessão com o objetivo e os caminhos necessários, sem colar a conversa anterior. Não reiniciar durante uma tarefa ainda em andamento apenas para reduzir contexto.
- Se não houver controle para abrir outra sessão, entregar o resumo e indicar ao VD que a próxima tarefa deve começar em nova conversa. Não alegar ter apagado o histórico ou zerado tokens.

## Lotes e automação

- Planejar inicialmente 3 a 5 tarefas ou subtarefas relacionadas por revisão, respeitando dependências e critérios de aceitação. O número é um alvo operacional, não uma obrigação de incluir trabalho bloqueado.
- Executar testes direcionados após cada mudança e a regressão pertinente ao integrar o lote. Empacotar e reportar uma vez por lote validado. Não repetir uma suíte aprovada sem alteração relevante, falha ou nova dúvida que justifique.
- Usar `scripts/run_batch.py` e perfis declarativos para testes repetitivos; consultar `docs/AUTOMACAO_LOTES.md`. Ler primeiro o resumo; abrir logs completos apenas dos testes falhos ou de evidências que precisem de inspeção.
- Não considerar saída zero prova suficiente: testes precisam atingir o marcador de sucesso. Registrar versão, comandos e hashes das fontes para distinguir resultados de estados diferentes do mesmo lote. Testes gráficos e comparação com SketchUp continuam explícitos.
- Atualizar backlog, regenerar vistas do plano e consolidar evidências ao integrar o lote; não declarar uma tarefa concluída sem seus critérios individuais.
- Executar apenas no Blender 5.3. Hierarquia: N1 testa a função alterada; N2 testa dependentes afetados ao integrar o lote; N3 verifica funções estáveis sem impacto a cada cinco lotes de plugin, antecipando quando mudar API, registro, contexto ou Undo compartilhado. Revisar necessidade, redundância e custo dos testes a cada dez lotes. Registrar contagem em `docs/TESTES_ESTADO.md`; rodadas somente documentais não contam.

## Fontes

- [Modelos e seleção no Codex](https://learn.chatgpt.com/docs/models).
- [Descoberta de AGENTS.md](https://learn.chatgpt.com/docs/agent-configuration/agents-md).
- [Prompt caching](https://developers.openai.com/api/docs/guides/prompt-caching).
- [Preços da API](https://openai.com/api/pricing/).

Revalidar nomes, disponibilidade e tarifas quando a seleção de modelos mudar.
