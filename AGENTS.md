# BlenderSKP

Em sessão Herdr, ler `~/.config/herdr-app/AGENTS.md` e as instruções locais. Para delegar uma tarefa autorizada, localizar o espaço com `herdr-app ls`, conferir o destinatário com `hc get <terminal>` e usar `hc send --if idle <terminal> "<mensagem>"`. Informar remetente, tarefa e retorno esperado. Evitar duplicação e confirmações em cadeia.

## Revisões da extensão

- A 0.2.0 preserva o estado funcional do plugin ao iniciar o plano diretor. Cada revisão que altera código ou recursos distribuídos precisa de uma versão nova. Manter intactos os pacotes publicados em dist.
- Antes de editar o plugin ou o template, conferir o manifesto e as versões já publicadas. Incrementar o último número por revisão, a partir da versão publicada mais recente, salvo numeração indicada pelo VD. Reservar uma revisão por vez entre os agentes. Análises, relatórios e testes externos que não alteram o pacote registram a versão examinada.
- Gerar o ZIP com `python3 scripts/package_extension.py`, validar no Blender, registrar mudanças, testes e SHA-256 em `CHANGELOG.md`. Se o pacote já existe e diverge, incrementar a versão. Não apagar o ZIP anterior para contornar essa proteção.
- Consultar `docs/STATUS.md` e `docs/PLANO_DIRETOR.md` antes de iniciar a próxima peça. Registrar evidência com a versão avaliada. Editar `docs/backlog.json`, regenerar com `python3 docs/planejar.py` e verificar com `python3 docs/validacoes/verificar_plano.py`.
