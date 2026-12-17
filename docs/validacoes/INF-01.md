# INF-01 · Seleção invertida na 0.2.0

**Concluído em 17/12/2026.** Execução e conferência pelo coordenador no Blender 5.3.0 Flatpak. O diagnóstico confirma a divergência com a expectativa do teste em Object. A paridade com SketchUp continua a cargo de SEL-08.

Cada célula de resultado contém a contagem após Ctrl+T → Ctrl+Shift+I → Ctrl+T → Ctrl+A. São objetos selecionados em Object e vértices em Edit.

Modo e cena | Rodada 1 | Rodada 2 | Rodada 3 | Primeira divergência com a asserção original
---|---|---|---|---
[Objeto, fábrica](0.2.0/OBJECT-factory.log)|0 → 1 → 0 → 1|0 → 1 → 0 → 1|0 → 1 → 0 → 1|Inversão, esperado 3 e observado 1
[Objeto, cubo](0.2.0/OBJECT-cube.log)|0 → 1 → 0 → 1|0 → 1 → 0 → 1|0 → 1 → 0 → 1|O controle também seleciona só o cubo
[Edição, fábrica](0.2.0/EDIT-factory.log)|0 → 8 → 0 → 8|0 → 8 → 0 → 8|0 → 8 → 0 → 8|Nenhuma
[Edição, cubo](0.2.0/EDIT-cube.log)|0 → 8 → 0 → 8|0 → 8 → 0 → 8|0 → 8 → 0 → 8|Nenhuma

Foram 60 registros, incluindo o estado inicial. Select permaneceu ativo. A inversão do conjunto vazio recuperou integralmente os IDs dos oito vértices, 12 arestas e seis faces. O cubo não possui camada de pontes internas. A câmera e a luz estavam visíveis apenas na cena de fábrica. Nenhuma preferência foi alterada, conforme SHA-256 do arquivo userpref.blend antes e depois.

Em Object, o despachante de [atalhos](../../blenderskp/keymap_manager.py) usa [set_all_loose_subselection](../../blenderskp/tools/tool_select.py), que limita o conjunto elegível às malhas visíveis e selecionáveis. Os atalhos entregaram exatamente esse conjunto nas seis sequências. Em Edit, o despachante chama a seleção nativa da malha. Não houve divergência entre o conjunto elegível e o observado que exigisse isolar a chamada direta.

**Encaminhamento para SEL-08.** O teste original pressupõe que os três objetos de fábrica são elegíveis. Comparar com o comportamento de referência e estabelecer o tratamento de objetos auxiliares nativos. Se o escopo continuar restrito a malhas, testar explicitamente duas malhas elegíveis, uma bloqueada, câmera e luz, além da inversão a partir de seleção parcial. Evitar substituir a constante 3 por outra constante. O teste original e o operador permanecem intactos.

## Reprodução

O [diagnóstico externo](0.2.0/inf01.py) conserva a sequência de ativação original e registra o estado a cada gesto em quatro instâncias isoladas. Para coletar novas evidências, executar na raiz com os fontes correspondentes à 0.2.0 e usar um diretório temporário para as saídas. O [verificador](0.2.0/verificar.py) confere os registros arquivados.

```bash
out=$(mktemp -d)
for mode in OBJECT EDIT; do
  for scene in factory cube; do
    flatpak run --env=BLENDER_USER_CONFIG=/tmp/blskp-inf01-v020 --filesystem="$PWD:ro" org.blender.Blender --factory-startup --enable-event-simulate --python-exit-code 1 --python "$PWD/docs/validacoes/0.2.0/inf01.py" -- "$mode" "$scene" > "$out/$mode-$scene.log" 2>&1
  done
done
python3 docs/validacoes/0.2.0/verificar.py
```
