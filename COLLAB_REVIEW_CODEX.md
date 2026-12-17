# BlenderSKP — integração do Codex concluída

As oito diferenças da primeira revisão foram corrigidas no código-fonte e passaram no Blender 5.3.0. Em segundo plano, o Blender ainda pode emitir avisos de enum de `studio_light` no teste de restauração.

- `tools/inference.py` calcula o ponto da aresta em perspectiva, usa marcador vermelho e verifica oclusão. Prioriza extremos e pontos médios. Descarta objetos fora da região do cursor. Acima de 4 mil vértices ou arestas, amostra cinco raios e examina as faces atingidas. A busca pode perder arestas soltas ou faces muito estreitas nessa faixa.
- `tools/tool_select.py` preserva a seleção simples e o arrasto nativos. Dois cliques entram na edição da face com bordas. Três selecionam a geometria conectada.
- `blenderskp/__init__.py` corrige a reativação e a recarga com SketchUp na segunda janela. Antes de carregar outro arquivo, restaura o estado da sessão anterior.

## Testes executados na raiz do projeto

```bash
flatpak run --filesystem="$PWD:ro" org.blender.Blender -b --factory-startup --python-exit-code 1 --python "$PWD/tests/review_blender.py"
flatpak run --filesystem="$PWD:ro" org.blender.Blender -b --factory-startup --python-exit-code 1 --python "$PWD/tests/test_cad_robustness.py"
flatpak run --env=BLENDER_USER_CONFIG=/tmp/skp-test-config --filesystem="$PWD:ro" org.blender.Blender --factory-startup --python-exit-code 1 --enable-event-simulate --python "$PWD/tests/test_workspace_isolation.py"
```

A terceira suíte exige interface gráfica. Passaram os cliques simulados, a seleção isolada por janela, o operador de linha, a inferência com perspectiva, oclusão e malha densa, o ciclo de registro e a reabertura de um arquivo temporário. Os métodos draw da Default Tray foram exercitados com layout simulado, cena vazia, material e edição. Isso não valida a aparência dos painéis. Testes feitos no código-fonte, antes da integração do ZIP pelo MOSAICO.

## Histórico anterior às correções

O teste em `tests/review_blender.py` encontrou oito diferenças. Priorizar integridade da malha e precisão antes de distribuir.

- Em `tools/cad_geometry.py:267`, o Push/Pull soldou dois vértices coincidentes de triângulos desconectados longe da face extrudada. Restaram cinco dos seis vértices desses triângulos. Remover a solda global ou limitar a operação aos vértices envolvidos na extrusão.
- Em `tools/cad_geometry.py:251`, uma face no plano local z=x, com escala (2,1,1), ganhou apenas 0,80 m de altura perpendicular para uma entrada de 1 m. Transformar a normal pela inversa transposta da parte linear da matriz e normalizar antes de calcular o deslocamento.
- No primeiro ciclo de modo, mudaram a rotação da luz SUN, a direção da iluminação do viewport, a visibilidade do eixo Z e do piso e o sombreamento de WIREFRAME para SOLID. No segundo ciclo, perdeu-se a personalização da cor do eixo X.

