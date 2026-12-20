# Retomada do BlenderSKP

Atualizado em 20/12/2026.

## Coordenação e economia de recursos

- Coordenador único ativo: **Antigravity (`fedora/t4k`)** — seguindo sem `t4d` por ordem do VD.
- Agente da VM (SketchUp 27.0.300): **MOSAICO-VM AGY em `win11/t15`** (`Gemini Helium · medium`, Pay-as-you-go).
- Publicação/GitHub: **MOSAICO agy em `fedora/t3q`** (pendente de destravamento para commit/tag `v0.2.11`/push; não instalar extensão sem pedido explícito).
- Delegação por terminais novos (`hc run`) com contexto limpo e modelo ajustado à complexidade (`agy models` verificado em 20/12/2026):
  - Econômico (`gemini-3.8-flash-medium` / `gpt-6-luna-medium`): testes com critérios definidos, conferências mecânicas, boilerplate, buscas assistidas.
  - Intermediário (`gemini-4-hydrogen-medium` / `gemini-helium-medium` / `gpt-6.2-sol-medium`): implementação cotidiana e tarefas delimitadas com julgamento.
  - Complexo (`gemini-4-neon-medium`/`high`): arquitetura, planejamento complexo e diagnóstico difícil.
- Reiniciar contexto entre lotes independentes; manter contexto apenas durante um lote coerente (3 a 5 tarefas/subtarefas relacionadas).

## Estado confirmado nos arquivos

- Manifesto e último ZIP local: **0.2.13** (`dist/blenderskp-0.2.13.zip`, SHA-256 `4543730ee37de191bbd7966227baf56c68694b0a1b6876a660064515cff79ef6`), preservando `dist/blenderskp-0.2.10.zip`, `dist/blenderskp-0.2.11.zip` e `dist/blenderskp-0.2.12.zip`.
- Cadência de testes (`docs/TESTES_ESTADO.md`): Blender 5.3 exclusivo; 3/5 lotes concluídos (`0.2.13`).
- Lote `0.2.13` (`UI-05`, `UI-06`, `UI-07`) implementado, validado (`ui-core` 6/6, `ui-gui` 2/2, `paste-gui` 1/1 no Blender 5.3.0; `test_batch_runner.py` 11/11) e empacotado (`docs/validacoes/0.2.13/README.md`). Não instalado.

## Próxima etapa

Publicação/tag `v0.2.13` via `fedora/t3q` (sem instalar a extensão). Próximo lote planejado (`UI-08` / sequência definida no backlog) deve iniciar em nova sessão.
