# BlenderSKP

Ler [.agents/rules/eficiencia.md](.agents/rules/eficiencia.md) no início da tarefa. Antes de alterar código, ler também [.agents/rules/arquitetura-estilo.md](.agents/rules/arquitetura-estilo.md). Manter os padrões nesses arquivos; usar este arquivo como entrada estável e para as obrigações operacionais abaixo.

Em sessão Herdr, ler `~/.config/herdr-app/AGENTS.md` e as instruções locais. Para delegar uma tarefa autorizada, localizar o espaço com `herdr-app ls`, conferir o destinatário com `hc get <terminal>` e usar `hc send --if idle <terminal> "<mensagem>"`. Informar remetente, tarefa e retorno esperado. Evitar duplicação e confirmações em cadeia.

## Revisões da extensão

- A 0.2.0 preserva o estado funcional do plugin ao iniciar o plano diretor. Cada revisão que altera código ou recursos distribuídos precisa de uma versão nova. Manter intactos os pacotes publicados em dist.
- Por orientação do VD em 18/12/2026, uma revisão reúne um lote de tarefas relacionadas, com alvo inicial de 3 a 5 tarefas ou subtarefas verificáveis. Testar cada mudança durante o desenvolvimento e fazer uma revisão integrada, um empacotamento e um retorno ao final do lote. Não gerar uma versão por microtarefa. Reduzir o lote diante de falha, dependência bloqueada ou mudança de alto risco. Ver [automação de lotes](docs/AUTOMACAO_LOTES.md).
- Testar somente no Blender 5.3 por orientação posterior do VD. Aplicar a hierarquia por impacto em [automação de lotes](docs/AUTOMACAO_LOTES.md): testes direcionados, integração afetada e regressão periódica das funções estáveis. Registrar cadência em [estado dos testes](docs/TESTES_ESTADO.md); não repetir toda a suíte apenas porque a versão mudou. Evidências históricas de 5.2 permanecem, sem representar validação de revisões novas.
- Antes de editar o plugin ou o template, conferir o manifesto e as versões já publicadas. Incrementar o último número por revisão, a partir da versão publicada mais recente, salvo numeração indicada pelo VD. Reservar uma revisão por vez entre os agentes. Análises, relatórios e testes externos que não alteram o pacote registram a versão examinada.
- Gerar o ZIP com `python3 scripts/package_extension.py`, validar no Blender, registrar mudanças, testes e SHA-256 em `CHANGELOG.md`. Se o pacote já existe e diverge, incrementar a versão. Não apagar o ZIP anterior para contornar essa proteção.
- Consultar `docs/STATUS.md` e `docs/PLANO_DIRETOR.md` antes de iniciar a próxima peça. Registrar evidência com a versão avaliada. Editar `docs/backlog.json`, regenerar com `python3 docs/planejar.py` e verificar com `python3 docs/validacoes/verificar_plano.py`.
- Repositório GitHub: `https://github.com/vaazio/blenderskp` (versionado por tags `vX.Y.Z` desde `v0.1.0`). A cada nova versão empacotada e validada, avisar o MOSAICO agy no terminal `fedora/t3q` (com `hc send --if idle t3q`) para realizar o commit, tag e push atualizando o repositório. Incluir trailers `Co-authored-by:` dos agentes participantes (ver `CONTRIBUTORS.md`).

## Retorno de tarefas entre terminais

- Por orientação do VD comunicada em 20/12/2026, tarefas de VM devem ir ao AGY MOSAICO-VM em `win11/t15`, não a `win11/t6`. Reconfirmar o destinatário antes de delegar; a configuração comunicada é Gemini Helium medium (PAYG).
- Ao delegar, informar o terminal de retorno confirmado por herdr-app ls e hc get. O endereço automático do envelope pode apontar para terminal antigo.
- Ao concluir, gravar o relatório e enviar o retorno com hc send --if idle ao destinatário confirmado. Escrever o nome do agente na resposta local não entrega a mensagem. Se o envio não iniciar ou o destinatário estiver ocupado, registrar a pendência e o resultado do comando. O coordenador acompanha o relatório e o terminal até receber o resultado.

## Instalação e publicação

- Por instrução do VD, instalar a extensão somente mediante solicitação direta e explícita. Empacotar, validar e publicar não autoriza instalar.
- A publicação e os retornos de versão são tratados diretamente com MOSAICO agy em fedora/t3q. Não reportar a fedora/t4f.
