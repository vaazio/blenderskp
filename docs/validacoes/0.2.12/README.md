# Lote 0.2.12 · UI-04 (Clipboard puro Python, Paste 3D, Cut e Hide → Undo)

Quatro frentes integradas segundo o contrato [UI-04-Paste](../../especificacoes/UI-04-Paste.md) e os ensaios no SketchUp 27.0.300 ([base](../../evidencias/UI-04-paste-cut/relatorio.md) e [complemento 3D](../../evidencias/UI-04-paste-3d/relatorio.md)). Nenhuma instalação.

## Mudanças

- **Clipboard em snapshot Python puro** (`blenderskp/ui/geometry_clipboard.py`): `MeshSnapshot` imutável com vértices, arestas, faces, materiais, `skp_bridge_edge`, matrizes e chave de malha compartilhada. Removida limpeza em `undo_pre`/`redo_pre` (mantida em `load_pre`, `exit_pre` e `unregister`), preservando o clipboard em Undo e Redo.
- **Paridade 3D do Paste** (`blenderskp/ui/geometry_paste.py`): âncora sempre no canto mínimo 3D `(min_x, min_y, min_z)` da caixa delimitadora mundial combinada; confirmação seleciona os novos elementos e ativa `skp.tool_move` (`MOVE`), enquanto cancelamento (`Esc`/`RMB`/toolbar) retorna a `SELECT` preservando cena e seleção; colagem de geometria solta dentro de grupo/componente aberto (`EDIT_MESH`) em espaço local, mantendo contexto aberto, apenas novos elementos selecionados e compartilhamento entre instâncias de componente.
- **Cut (`skp.cut`)** (`blenderskp/ui/geometry_clipboard.py`, `command_state.py`, `toolbar.py`, `keymap_manager.py`): Edit > Cut, busca e `Ctrl+X`. Reutiliza `copy_selection`; em Object Mode remove objetos/descendentes selecionados; em Edit Mode remove apenas as faces (`FACES_ONLY`) quando só faces estão selecionadas (preservando arestas exclusivas e copiando face + arestas de sustentação) ou remove face+arestas/vértices selecionados (incluindo faces adjacentes dependentes). Limpa seleção e mantém `SELECT` ativa.
- **Undo sem seleção** (`blenderskp/properties.py`, `blenderskp/ui/__init__.py`, `hide_selection.py`): Undo de `Cut`, `Hide` e `Paste` restaura o estado preservando a seleção vazia e o clipboard.

## Validação selecionada · Blender 5.3.0

- N1/N2 (`ui-core`, 3/3 PASS): [estado de comandos, clipboard/Cut e Hide](20261220T161327Z-ui-core-3cdcp82n/resumo.md).
- N1 (`paste-core`, 1/1 PASS): [âncora 3D, materialização, edição interna em componente compartilhado, rollback e vértice isolado](20261220T161117Z-paste-core-frf6od7h/resumo.md).
- N1 (`paste-gui`, 1/1 PASS): [Paste menu/busca/Ctrl+V/Move/Undo/Redo, Hide → Undo sem seleção, Cut Ctrl+X/Edit/Undo + Paste pós-Undo](20261220T161332Z-paste-gui-eu4knxv2/resumo.md).
- N2 (`ui-gui`, 2/2 PASS): [busca de comandos e isolamento/recarga](20261220T161303Z-ui-gui-p9jw8qxi/resumo.md).

## Pacote

[ZIP 0.2.12](../../../dist/blenderskp-0.2.12.zip), gerado por `python3 scripts/package_extension.py`. [Validação do manifesto no Blender 5.3](pacote-53.log). SHA-256: `bddc57eea9a21bc6362316465addc0faa5af5e9860b46f684747f26014a427ae`.

## Limitações arquiteturais documentadas

- **Colagem de grupo/componente dentro de contexto aberto (`EDIT_MESH`)**: recusada explicitamente em `SKP_OT_paste.poll()`. No Blender, um grupo/componente aberto é uma sessão `EDIT_MESH` sobre `ctx.edit_object`, enquanto grupos/componentes filhos são `bpy.types.Object` separados; não é possível selecionar/mover objetos filhos mantendo `ctx.edit_object` em `EDIT_MESH` nem propagar objetos filhos por um único datablock `Mesh` compartilhado entre instâncias de componente.
- Buffer local à sessão (malhas base; sem clipboard do sistema).
