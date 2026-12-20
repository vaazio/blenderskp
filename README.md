# BlenderSKP — Interface SketchUp + Ferramentas CAD para Blender 5.2+ / 5.3

[Baixar 0.2.10](dist/blenderskp-0.2.10.zip) · [Histórico](CHANGELOG.md) · [Plano diretor](docs/PLANO_DIRETOR.md) · [Cronograma](docs/CRONOGRAMA.md) · [Painel local](docs/painel.html) · [Próxima tarefa](docs/STATUS.md)

**BlenderSKP** transforma o Blender 5.2 LTS / 5.3 em um ambiente visual e funcional familiar para quem vem do **SketchUp**, sem abrir mão de nenhum recurso nativo do Blender (**Cycles, EEVEE, Modifiers, Shading, Geometry Nodes, Animação**).

## Modo imersivo

Com a extensão habilitada, clique em **Modo SketchUp** no topo do Blender. O template BlenderSKP abre diretamente na área de modelagem. A extensão usa uma vista 3D dedicada e desenha os menus, a barra de ícones, a bandeja e as medidas sobre ela. Se o Blender recusar a maximização, as barras globais poderão continuar visíveis.

- Para voltar à área anterior, use **Blender Nativo** ou **Ctrl+Alt+B** sobre a vista. A saída cancela prévias das ferramentas do BlenderSKP e mantém as operações já confirmadas.
- Passe o ponteiro sobre os ícones para ver instruções e atalhos. Use as setas para encontrar Círculo, Siga-me e Zoom por janela. Em larguras menores, o botão **»** reúne as ferramentas excedentes.
- Digite as medidas com a ferramenta ativa e confirme com **Enter**. O rodapé acompanha a entrada.
- Veja a [comparação com o SketchUp 2021 do dell2](dist/Comparativo-SketchUp-2021.png) e as [capturas por resolução e escala](dist/validation/).

---

## Instalação Rápida (Local — Blender 5.3 Flatpak ou Nativo)

```bash
# 1. Gerar o startup.blend do Application Template no Blender 5.3 (modo gráfico gera workspace SketchUp limpa em 1 viewport)
flatpak run --env=BLENDER_USER_CONFIG=/tmp/skp-build-cfg --filesystem="$PWD" org.blender.Blender --factory-startup --python-exit-code 1 --python "$PWD/app_template/build_startup_blend.py"

# 2. Instalar a Extension + Application Template no seu Blender local
python3 scripts/install_local.py

# 3. Abrir o Blender já no modo SketchUp!
flatpak run org.blender.Blender --app-template BlenderSKP
```

### Empacotar Extension (.zip) para distribuir ou instalar pela interface

Usar Python 3.11 ou superior. Cada revisão distribuída recebe uma nova versão em `blenderskp/blender_manifest.toml`. O empacotador preserva ZIPs já publicados e recusa conteúdo diferente sob a mesma versão.
```bash
python3 scripts/package_extension.py
```
O arquivo gerado em `dist/blenderskp-0.2.10.zip` pode ser arrastado diretamente para dentro da janela do Blender 5.2+/5.3 (ou instalado em *Edit > Preferences > Get Extensions > Install from Disk*).

O ZIP inclui o template opcional. Após habilitar a extensão, entre no **Modo SketchUp** e escolha **Ajuda → Instalar template inicial**. Volte ao **Blender Nativo** e abra **File > New > BlenderSKP** para iniciar uma cena com o template.

---

## Atalhos do modo SketchUp

Use as teclas com o ponteiro sobre a vista 3D em modo Objeto ou Edição de malha. Com O, H ou Z, arraste com o botão esquerdo. Espaço volta à seleção. Durante uma operação, Esc pode cancelar primeiro a etapa atual.

A tabela descreve o BlenderSKP. A [referência do SketchUp 2021 para Windows](https://download.sketchup.com/HC-QRC2021-SU-v01-windows.pdf) ajuda a comparar os comandos. Consulte o [levantamento das instalações do dell2](ATALHOS_SKETCHUP.md) para comparar os padrões de 2021 e 2025. A extensão usa 2021 como referência. Não inclui Image Igloo (I), Laço (Shift+Espaço) nem a busca do SketchUp 2025 (Shift+S).

| Tecla | Ferramenta | Recursos CAD & VCB |
|---|---|---|
| `Space` | **Select** | Geometria solta: 1x face/aresta, 2x contorno, 3x ilha conectada; Grupo/Componente: 1x objeto, **2x entra em edição** (com `InactiveFade 0.25` + caixa pontilhada cinza); **`Esc`** ou 2x fora sai |
| `L` | **Line** | Desenho contínuo, marcadores vetoriais 2D autênticos, **From Point** (hover 0,4s), setas (`→` X, `←` Y, `↑` Z, **`↓` Magenta** paralelo/perpendicular), `Shift` trava direção, **divide e fecha faces coplanares** (inclusive diagonal não-coplanar em 2 triângulos e cura ao retraçar borda), VCB `[x,y,z]` / `<x,y,z>`, **Divide Edge**, bordas abertas em 2px |
| `R` | **Rectangle** | 2 cliques ou digitar `largura, comprimento` (ex: `4, 2.5` ou `400cm;250cm`) + `Enter`; geometria desconectada cria ilha solta independente (`SKP_Loose_Geometry`) |
| `C` | **Circle** | Centro + raio; digite o raio ou `32s` para mudar o número de lados |
| `A` | **2-Point Arc** | Início → fim → curvatura (Bulge) via mouse ou VCB |
| `P` | **Push / Pull** | Passe o mouse sobre qualquer face, arraste ou digite a distância + `Enter`; **Offset Limit** automático na face oposta; furos passantes de janelas/portas, fusão de paredes em L/T, `Ctrl` nova face inicial, **duplo clique repete** |
| Barra / Menu | **Follow Me** | Varre um perfil ao longo de caminho pré-selecionado ou arraste manual (`Alt` segue perímetro da face, `U` alterna RMF / Keep Upright Z-Up); meia-esquadria exata, loop fechado manifold e torneamento/esfera suaves |
| `F` | **Offset** | Offset interno/externo de faces (ideal para paredes) + distância no VCB |
| `M` | **Move** | Ponto base → destino; **`Ctrl`** ativa cópia; após copiar, digite `3x` ou `/4` + `Enter` para **Array**! |
| `Q` | **Rotate** | Pivô → braço de referência → ângulo (ou digite graus como `45` + `Enter`) |
| `S` | **Scale** | **Caixa amarela OBB/AABB com 26 alças verdes (3D), 8 (2D) ou 2 (1D)**; `Shift` alterna Uniforme/Livre; `Ctrl` alterna pivô Oposto/Centro; VCB aceita fator (`1.5`, `2;0.5`, `-1`) e **medida absoluta** (`3m`, `250cm`) |
| `T` | **Tape Measure** | Medição em tempo real + cria **Linhas Guia** tracejadas (`Ctrl` alterna modo guia) |
| `B` | **Paint Bucket** | Pinta faces com 1 clique; `Shift+Clique` pinta a malha inteira; `Alt+Clique` usa conta-gotas (Eyedropper) |
| `E` | **Eraser** | Clique ou arraste sobre arestas e guias para apagar (com **Auto-Heal** de vértices colineares e separação automática de ilhas desconectadas); segure `Ctrl` para suavizar arestas (Soften) |
| `O` / `MMB` | **Orbit** | Botão do meio do mouse ou tecla `O` |
| `H` / `Shift+MMB` | **Pan** | Shift + Botão do meio ou tecla `H` |
| `Z` / Scroll | **Zoom** | Scroll do mouse ou tecla `Z` |
| `Shift+Z` | **Zoom Extents** | Enquadra todo o modelo |
| `Ctrl+G` / `G` | **Group / Component** | Cria Grupo ou Componente. Ctrl+G é um extra do BlenderSKP |
| `K` | **Back Edges** | Mostra arestas ocultas tracejadas. O botão X-Ray continua independente. |
| `Ctrl+A` / `Ctrl+T` / `Ctrl+Shift+I` | **Seleção** | Seleciona tudo, limpa ou inverte a seleção |
| `Ctrl+Shift+E` / `Ctrl+Shift+W` | **Câmera** | Enquadra o modelo ou aproxima uma região |
| `Alt+Backspace` / `Ctrl+Y` | **Histórico** | Desfaz ou refaz uma operação |
| `Delete` / `Backspace` | **Excluir** | Remove a seleção. Backspace corrige medidas quando há texto digitado. |

---

## Default Tray (Bandeja Lateral Direita)
Arraste a borda esquerda para ajustar a largura. Clique no **×** do topo para fechar a bandeja e em **Visualizar → Default Tray** para reabri-la. Use a roda do mouse sobre a bandeja para rolar.

**Entity Info** e **Materials** começam abertos. Clique no nome da entidade para ver os detalhes. Escolha uma amostra de material ou use **Editar…** para acessar as propriedades. As amostras representam as cores dos materiais arquitetônicos do projeto.

**Components**, **Styles**, **Tags**, **Shadows**, **Scenes** e **Instructor** começam recolhidos. Clique no título de cada painel para alternar a exibição.

---

## Testes Automatizados no Blender 5.3

O teste gráfico usa o template do repositório, simula cliques, testa a reversão de um deslocamento e grava as quatro escalas em `dist/validation`. Os nomes dos arquivos indicam a escala efetiva arredondada pelo Blender. A resolução real depende do gerenciador de janelas.

```bash
flatpak run --filesystem="$PWD" --env=BLENDER_USER_CONFIG=/tmp/blenderskp-ui org.blender.Blender --factory-startup -p 0 0 1920 1080 --python-exit-code 1 --enable-event-simulate "$PWD/app_template/startup.blend" --python "$PWD/tests/test_immersive.py"
```

```bash
# 1. Suíte integrada (registro, ícones, VCB, modo/tema/atalhos, CAD, Default Tray)
flatpak run org.blender.Blender -b --factory-startup --python-exit-code 1 --python "$PWD/scripts/test_in_blender.py"

# 2. Integridade de restauração (SUN, viewport, tema multi-ciclo, Push/Pull)
flatpak run --filesystem="$PWD:ro" org.blender.Blender -b --factory-startup --python-exit-code 1 --python "$PWD/tests/review_blender.py"

# 3. Robustez CAD (escala não-uniforme + rotação, Offset +/-, ciclos coplanares/não-coplanares, Select 2x/3x)
flatpak run --filesystem="$PWD:ro" org.blender.Blender -b --factory-startup --python-exit-code 1 --python "$PWD/tests/test_cad_robustness.py"

# 4. Isolamento multi-janela (2 janelas: SketchUp + Blender Nativo), cliques simulados, inferência com oclusão e ciclo de vida
flatpak run --env=BLENDER_USER_CONFIG=/tmp/skp-test-config --filesystem="$PWD:ro" org.blender.Blender --factory-startup --python-exit-code 1 --enable-event-simulate --python "$PWD/tests/test_workspace_isolation.py"

# 5. Lápis (divisão de polígonos: aresta→aresta, diagonal, corte em L, cruzamento X, loop interno) + Push/Pull (2,5 m, Ctrl, vão passante) em modo headless e GUI (Ortográfica)
flatpak run --filesystem="$PWD:ro" org.blender.Blender -b --factory-startup --python-exit-code 1 --python "$PWD/tests/test_pencil_pushpull.py"
flatpak run --env=BLENDER_USER_CONFIG=/tmp/skp-test-config2 --filesystem="$PWD:ro" org.blender.Blender --factory-startup --python-exit-code 1 --enable-event-simulate --python "$PWD/tests/test_pencil_pushpull.py"

# 6. Paridade SketchUp 2021 (Contexto Edit/Fade/Esc/Isolamento, Marcadores 2D + From Point + ↓ Magenta + Center + Intersection, Scale 26/8/2 grips + Shift/Ctrl + -1 + 250cm)
flatpak run --filesystem="$PWD:ro" org.blender.Blender -b --factory-startup --python-exit-code 1 --python "$PWD/tests/test_sketchup_parity.py"
flatpak run --env=BLENDER_USER_CONFIG=/tmp/skp-test-config3 --filesystem="$PWD:ro" org.blender.Blender --factory-startup --python-exit-code 1 --enable-event-simulate --python "$PWD/tests/test_sketchup_parity.py"

# 7. Push/Pull v3 — 14 benchmarks exatos do SketchUp 2021.1.332 (A1, A2, E, B1, B2, I, C1, C2, G1, G2, L, D1, H, D2, J1, L2 + Offset Limit)
flatpak run --env=BLENDER_USER_CONFIG=/tmp/skp-pp21 --filesystem="$PWD:ro" org.blender.Blender -b --factory-startup --python-exit-code 1 --python "$PWD/tests/test_pushpull_sketchup2021.py"

# 8. Geometria Solta independente (ilhas LOOSE, sticky/merge/split, isolamento de Grupos, AABB vs OBB) + Lápis/Eraser L1a-L4, Auto-Heal, Divide e VCB [x,y,z]/<x,y,z>
flatpak run --env=BLENDER_USER_CONFIG=/tmp/skp-loose --filesystem="$PWD:ro" org.blender.Blender -b --factory-startup --python-exit-code 1 --python "$PWD/tests/test_loose_and_line_parity.py"

# 9. Follow Me (FM1-FM7: L 90°, loop fechado manifold, Lathe/Esfera, cos 30°, RMF vs Z-Up, Alt perímetro, Ctrl+Z)
flatpak run --env=BLENDER_USER_CONFIG=/tmp/skp-fm --filesystem="$PWD:ro" org.blender.Blender -b --factory-startup --python-exit-code 1 --python "$PWD/tests/test_followme.py"
flatpak run --env=BLENDER_USER_CONFIG=/tmp/skp-fm-gui --filesystem="$PWD:ro" org.blender.Blender --factory-startup --python-exit-code 1 --enable-event-simulate --python "$PWD/tests/test_followme.py"
```


---

## Contribuidores

Este projeto é desenvolvido em colaboração entre direção humana e agentes de IA (*AI-assisted / vibe coded*), com testes automatizados e validação de paridade no Blender e no SketchUp.

- **vaazio (VD)** — mantenedor e direção do projeto
- **Antigravity (Agy)** *(Google DeepMind)* — agente co-autor
- **Codex** *(OpenAI)* — agente co-autor

Veja detalhes e a convenção de `Co-authored-by:` em [CONTRIBUTORS.md](CONTRIBUTORS.md).
