# INF-06 · Compatibilidade do BlenderSKP 0.2.2

17/12/2026 · Linux x86-64. Blender 5.3.0 Flatpak e Blender 5.2.6 LTS portátil obtido do [diretório oficial da série 5.2](https://download.blender.org/release/Blender5.2/), com SHA-256 do arquivo compactado verificado antes da extração.

| Ensaio aprovado | Blender 5.2.6 LTS | Blender 5.3.0 |
|---|---|---|
| Dois ciclos e prévia em uma e duas janelas | [log](0.2.2/isolamento-52.log) | [log](0.2.2/isolamento-53.log) |
| Seleção por cliques, bandeja, inferência e recarga | [log](0.2.2/workspace-52.log) | [log](0.2.2/workspace-53.log) |
| Mundo e luzes homônimos e preexistentes | [log](0.2.2/test_inf_lights-52.log) | [log](0.2.2/test_inf_lights-53.log) |
| Contraste, horário, sombras e restauração | [log](0.2.2/test_shadows_eevee_fix-52.log) | [log](0.2.2/test_shadows_eevee_fix-53.log) |
| Validação do manifesto do ZIP | [log](0.2.2/manifesto-52.log) | [log](0.2.2/manifesto-53.log) |

O [primeiro ensaio no 5.2](0.2.2/primeiro-ensaio-52.log) não produziu prévia na segunda janela com deslocamento fixo em pixels. O teste final fixa a orientação da vista, confirma a face atingida e projeta a normal da face para definir o arraste. O critério de alteração real da malha foi mantido. Os testes gráficos usam a extensão a partir dos fontes. O pacote foi [instalado e registrado](0.2.2/instalacao.log) no 5.3, com os 53 arquivos conferidos. O 5.2 foi usado apenas para ensaio.

## Repetição

Na raiz, com o executável de cada versão no lugar de blender e preferências de fábrica descartáveis, exigir os marcadores PASS de cada teste e ausência de Traceback.

```bash
for t in test_inf_isolation test_workspace_isolation; do
  blender --factory-startup --enable-event-simulate --python-exit-code 1 --python "$PWD/tests/$t.py"
done
for t in test_inf_lights test_shadows_eevee_fix; do
  blender -b --factory-startup --python-exit-code 1 --python "$PWD/tests/$t.py"
done
blender -b --factory-startup --command extension validate "$PWD/dist/blenderskp-0.2.2.zip"
```
