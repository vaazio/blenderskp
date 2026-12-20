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

- Manifesto e último ZIP local: **0.2.11** (`dist/blenderskp-0.2.11.zip`, SHA-256 `c65d0fa188f0ffae07454ff6e0e02d8ee3c000e98ff13f7c3400376eaedcd443`), preservando `dist/blenderskp-0.2.10.zip`.
- Git local ainda em `v0.2.9` (`42abb7e`): árvore atual contém `0.2.10` + `0.2.11` + evidências/especificações de `UI-04`. **Publicação `v0.2.11` bloqueada em `t3q`** (conflito de conversa espelhada + status `done`).
- Cadência de testes (`docs/TESTES_ESTADO.md`): Blender 5.3 exclusivo; 1/5 lotes concluídos (`0.2.11`).
- **Especificação de `UI-04` (Paste, Cut e Hide → Undo) 100% fechada no SketchUp 27.0.300**:
  - Relatório base + 19 capturas: `docs/evidencias/UI-04-paste-cut/relatorio.md`.
  - Complemento 3D + seleção parcial (`win11/t15`) + 9 capturas: `docs/evidencias/UI-04-paste-3d/relatorio.md`.
  - Contrato consolidado: `docs/especificacoes/UI-04-Paste.md`.

## Próxima etapa — Lote `0.2.12` (fechamento de `UI-04`, reservado por `t4k`)

Pré-condição imediata: concluir commit/tag `v0.2.11`/push antes de alterar `blenderskp/` para não misturar a árvore da `0.2.11` com a `0.2.12`.

Escopo do lote `0.2.12` (4 subtarefas integradas, delegadas a agente novo com modelo intermediário):
1. **Clipboard em snapshot Python puro** (sem depender de `bpy.data.meshes`) → sobrevive a Undo/Redo.
2. **Paridade do Paste**: âncora 3D `(min_x, min_y, min_z)` da caixa mundial combinada, ativar `Move` ao confirmar (`Select` ao cancelar) e suportar colagem dentro de grupo/componente aberto preservando instâncias.
3. **Cut (`skp.cut`)**: Edit > Cut, busca e `Ctrl+X`; remove somente face se só face estiver selecionada (preservando arestas de sustentação no clipboard) ou face+arestas selecionadas; limpa seleção; mantém `Select`; Undo restaura geometria sem seleção preservando clipboard.
4. **Hide → Undo (teste gráfico)** + revisão final das entradas de menu/busca para encerrar `UI-04` no Blender 5.3 (N1/N2 via `scripts/run_batch.py`, `backlog.json`, `planejar.py`, empacotamento `0.2.12` e publicação).

Entrada sugerida para a próxima sessão (contexto novo): “Leia AGENTS.md e docs/CONTINUIDADE.md. Confirme que v0.2.11 foi publicada e execute o lote 0.2.12 conforme docs/especificacoes/UI-04-Paste.md usando terminal/agente novo com modelo compatível, validando apenas no Blender 5.3. Não instale a extensão.”
