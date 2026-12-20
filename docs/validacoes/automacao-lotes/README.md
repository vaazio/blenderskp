# Automação de lotes · 18/12/2026

Versão do plugin examinada: 0.2.10. Scripts externos à extensão; nenhum pacote gerado ou instalado.

Executor final aprovado no perfil `ui-core`:

- [Blender 5.2.6 LTS: 3/3](20261218T183712Z-ui-core-re9m9p16/resumo.md).
- [Blender 5.3.0 Flatpak: 3/3](20261218T183712Z-ui-core-gr_revlj/resumo.md).

Os respectivos `summary.json` registram versão, argumentos, duração e SHA-256 das fontes, testes, executor e perfis. Os diretórios anteriores de 18:35 UTC preservam o primeiro ensaio, anterior à inclusão dos hashes do executor e dos perfis.

`python3 -m unittest discover -s tests -p test_batch_runner.py`: sete testes aprovados. Cobrem sucesso e evidência, isolamento entre processos/execuções, saída zero sem marcador, exceção, saída não zero com marcador, timeout com encerramento de subprocesso, simulação de execução e argumentos Flatpak.

`python3 docs/planejar.py --check`, `python3 docs/validacoes/verificar_plano.py` e `git diff --check`: aprovados. Nenhum estado de tarefa do backlog alterado.

Perfil gráfico configurado e testado com processo simulado, sem execução gráfica real nesta rodada. A aprovação de `ui-core` não conclui UI-04 nem substitui comparação com SketchUp ou validação de pacote.
