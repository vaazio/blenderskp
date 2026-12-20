# Cadência de testes

Alvo: Blender 5.3. Política iniciada em 18/12/2026, após a validação do perfil ui-core na 0.2.10. Contar somente lotes de plugin concluídos; rodadas documentais ou de automação não incrementam.

- Lotes concluídos desde a adoção: 3. Último lote: 0.2.13, empacotado e validado.
- Próxima regressão periódica N3: ao completar 5 lotes (previsão 0.2.15 se a sequência permanecer contínua).
- Próxima revisão de necessidade/redundância dos testes: ao completar 10 lotes (previsão 0.2.20). Não remover cobertura só porque nunca falhou; preservar o cenário e a justificativa quando consolidar testes.
- Função alterada ou dependente afetado: testar imediatamente, sem esperar a cadência. Mudança de API, registro, contexto ou Undo compartilhado antecipa a regressão correspondente.

## Seleção do lote 0.2.13

UI-05 (ordem da toolbar e excedentes em 100%/150% com saída preservada), UI-06 (ordem da bandeja, expandir/recolher, scroll, recorte estrito de hits e bloqueio de clique) e UI-07 (preferências locais isoladas em `preferences.json`, páginas Accessibility/Shortcuts/Workspace, cancelamento, reabertura e restauração). N1/N2: `ui-core` (6/6, incluindo `test_ui05_toolbar.py`, `test_ui06_tray.py`, `test_ui07_preferences.py`), `ui-gui` (2/2) e `paste-gui` (1/1) aprovados no Blender 5.3.0; `test_batch_runner.py` (11/11) aprovado. N3 geral não está vencido (3/5 lotes). [Evidências](validacoes/0.2.13/README.md).

## Seleção do lote 0.2.12

UI-04 (clipboard em snapshot Python puro, paridade 3D do Paste e edição interna, Cut `skp.cut` e Hide → Undo sem seleção). N1/N2: `ui-core` (3/3), `paste-core` (1/1), `paste-gui` (1/1) e `ui-gui` (2/2) aprovados no Blender 5.3.0. N3 geral não está vencido (2/5 lotes). [Evidências](validacoes/0.2.12/README.md).

## Seleção do lote 0.2.11

Paste (materialização, colocação/cancelamento e integração na UI). N1: geometria Paste e interação gráfica Paste. N2: Copy, estado de comandos, busca/atalhos e isolamento/ciclo de registro, afetados pelo buffer, catálogo e operadores novos. Os seis testes passaram em Blender 5.3.0. Hide adiado: sua implementação e regra de seleção não foram alteradas. N3 geral não está vencido. [Evidências](validacoes/0.2.11/README.md).

Evidências anteriores: [automação 0.2.10](validacoes/automacao-lotes/README.md) e [UI-04](validacoes/UI-04.md). Um teste adiado mantém sua última evidência com a versão original; não recebe aprovação artificial na revisão atual.
