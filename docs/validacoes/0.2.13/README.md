# Validação BlenderSKP 0.2.13

Escopo do lote: **UI-05** (ordenar barras e excedentes em 100%/150%), **UI-06** (ordenar bandeja, recorte estrito de hits e bloqueio de clique) e **UI-07** (preferências locais isoladas, páginas Accessibility/Shortcuts/Workspace, cancelamento, persistência e restauração).

## Resultados no Blender 5.3.0

- `python3 -m unittest discover -s tests -p test_batch_runner.py`: **OK (11/11)**.
- `ui-core` (N1 + regressão core): **PASS 6/6** — [resumo](20261220T202635Z-ui-core-bu2pqkzq/resumo.md).
- `ui-gui` (N2 integração UI/workspace): **PASS 2/2** — [resumo](20261220T202555Z-ui-gui-sjal74id/resumo.md).
- `paste-gui` (N2 integração toolbar/keymap): **PASS 1/1** — [resumo](20261220T202616Z-paste-gui-u_tasynl/resumo.md).
- Validação do pacote `dist/blenderskp-0.2.13.zip` no Blender 5.3.0: **Success parsing TOML** — [pacote-53.log](pacote-53.log).
- SHA-256 (`dist/blenderskp-0.2.13.zip`): `4543730ee37de191bbd7966227baf56c68694b0a1b6876a660064515cff79ef6`.
