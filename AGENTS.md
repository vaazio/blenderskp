# BlenderSKP

Em sessão Herdr, ler `~/.config/herdr-app/AGENTS.md` e as instruções locais. Para delegar uma tarefa autorizada, localizar o espaço com `herdr-app ls`, conferir o destinatário com `hc get <terminal>` e usar `hc send --if idle <terminal> "<mensagem>"`. Informar remetente, tarefa e retorno esperado. Evitar duplicação e confirmações em cadeia.

## Revisões da extensão

- A 0.2.0 preserva o estado funcional do plugin ao iniciar o plano diretor. Cada revisão que altera código ou recursos distribuídos precisa de uma versão nova. Manter intactos os pacotes publicados em dist.
- Antes de editar o plugin ou o template, conferir o manifesto e as versões já publicadas. Incrementar o último número por revisão, a partir da versão publicada mais recente, salvo numeração indicada pelo VD. Reservar uma revisão por vez entre os agentes. Análises, relatórios e testes externos que não alteram o pacote registram a versão examinada.
- Gerar o ZIP com `python3 scripts/package_extension.py`, validar no Blender, registrar mudanças, testes e SHA-256 em `CHANGELOG.md`. Se o pacote já existe e diverge, incrementar a versão. Não apagar o ZIP anterior para contornar essa proteção.
- Consultar `docs/STATUS.md` e `docs/PLANO_DIRETOR.md` antes de iniciar a próxima peça. Registrar evidência com a versão avaliada. Editar `docs/backlog.json`, regenerar com `python3 docs/planejar.py` e verificar com `python3 docs/validacoes/verificar_plano.py`.
- Repositório GitHub: `https://github.com/vaazio/blenderskp` (versionado por tags `vX.Y.Z` desde `v0.1.0`). A cada nova versão empacotada e validada, avisar o MOSAICO agy no terminal `fedora/t3q` (com `hc send --if idle t3q`) para realizar o commit, tag e push atualizando o repositório. Incluir trailers `Co-authored-by:` dos agentes participantes (ver `CONTRIBUTORS.md`).

## Retorno de tarefas entre terminais

- Ao delegar, informar o terminal de retorno confirmado por herdr-app ls e hc get. O endereço automático do envelope pode apontar para terminal antigo.
- Ao concluir, gravar o relatório e enviar o retorno com hc send --if idle ao destinatário confirmado. Escrever o nome do agente na resposta local não entrega a mensagem. Se o envio não iniciar ou o destinatário estiver ocupado, registrar a pendência e o resultado do comando. O coordenador acompanha o relatório e o terminal até receber o resultado.

## Instalação e publicação

- Por instrução do VD, instalar a extensão somente mediante solicitação direta e explícita. Empacotar, validar e publicar não autoriza instalar.
- A publicação e os retornos de versão são tratados diretamente com MOSAICO agy em fedora/t3q. Não reportar a fedora/t4f.
