# Histórico do BlenderSKP

## [0.2.13](dist/blenderskp-0.2.13.zip) · 20/12/2026

Lote UI-05, UI-06 e UI-07: barra principal com `skp.preferences` em Help/busca e controle adaptativo de `exit`/`more` preservando acesso aos excedentes e saída para o Blender em 100% e 150% mesmo em janelas estreitas; bandeja `Default Tray` com recorte estrito de hit-test (`clip = 19` e limites da região), limpeza de hits obsoletos ao rolar/alternar e bloqueio de cliques sobre geometria atrás dela; preferências locais isoladas em `preferences.json` (`skp.preferences`) com páginas `Accessibility`, `Shortcuts` e `Workspace`, motivo explícito para itens não implementados, cancelamento preservando estado anterior, persistência ao reabrir e restauração sem alterar preferências ou atalhos nativos do Blender. Perfis `ui-core` (6/6), `ui-gui` (2/2), `paste-gui` (1/1) e `test_batch_runner.py` (11/11) aprovados; manifesto do ZIP validado no Blender 5.3.0 ([evidências](docs/validacoes/0.2.13/README.md)). Não instalado.

SHA-256 `4543730ee37de191bbd7966227baf56c68694b0a1b6876a660064515cff79ef6`

## [0.2.12](dist/blenderskp-0.2.12.zip) · 20/12/2026

Clipboard em snapshot Python puro (sobrevive a Undo/Redo); paridade 3D do Paste com âncora `(min_x, min_y, min_z)` mundial combinada, ativação de `Move` ao confirmar (`Select` ao cancelar) e colagem de geometria solta em contexto aberto preservando instâncias; `Cut` (`skp.cut`) em Edit > Cut, busca e `Ctrl+X` com remoção parcial de face (`FACES_ONLY`) ou face+arestas; Undo de Cut, Hide e Paste restaura estado sem seleção e preserva clipboard. Todos os perfis (`ui-core`, `ui-gui`, `paste-core`, `paste-gui`) passaram no Blender 5.3.0 e o manifesto do ZIP foi validado. [Evidências e limite arquitetural de grupo/componente em contexto aberto](docs/validacoes/0.2.12/README.md). Não instalado.

SHA-256 `bddc57eea9a21bc6362316465addc0faa5af5e9860b46f684747f26014a427ae`

## [0.2.11](dist/blenderskp-0.2.11.zip) · 20/12/2026

Paste por Edit, busca e Ctrl+V, com prévia sem alterar a cena, confirmação, cancelamento e preservação de hierarquia e vínculos internos. Copy de vértice isolado corrigido. Seis testes selecionados por impacto passaram no Blender 5.3.0, incluindo interação gráfica e Undo; manifesto do ZIP validado no mesmo Blender. [Evidências e limites](docs/validacoes/0.2.11/README.md). Paste limitado à raiz em Object Mode; Undo/Redo limpam o buffer; âncora de conjuntos provisória, comparação SketchUp pendente. Cut ainda ausente. Não instalado. A rotina de testes passa a usar apenas Blender 5.3, conforme orientação do VD.

SHA-256 `c65d0fa188f0ffae07454ff6e0e02d8ee3c000e98ff13f7c3400376eaedcd443`

## [0.2.10](dist/blenderskp-0.2.10.zip) · 18/12/2026

Copy em Edit, busca e Ctrl+C guarda a seleção em buffer interno. Inclui malhas base, hierarquia mesh, transformações e vínculos entre instâncias copiadas. Testes de geometria, Ctrl+C, busca e recarga passaram em Blender 5.2.6 e 5.3.0. Pacote validado nos dois. [Limites em UI-04](docs/validacoes/UI-04.md). Paste/Cut ainda ausentes, buffer limpo ao carregar arquivo. Não instalado.

SHA-256 `4a792ac27923d3ce6eca3e49444433ae760c871490c5c9280f39710ce564859f`

## [0.2.9](dist/blenderskp-0.2.9.zip) · 18/12/2026

Hide na busca e no menu Edit para contêineres, malhas inteiras e elementos em edição. Limpa seleção e preserva geometria. Seleção parcial de malha solta na raiz fica desabilitada. [UI-04](docs/validacoes/UI-04.md) registra limites. Testes de Hide e busca passaram em Blender 5.2.6 e 5.3.0. Pacote validado nos dois. Não instalado, conforme instrução do VD.

SHA-256 `4d398fdfbc2f904bd1bff31dcd399f49d6722c059f170582d5fef18a76703912`

## [0.2.8](dist/blenderskp-0.2.8.zip) · 18/12/2026

Busca apresenta comandos indisponíveis em cinza, descrição e atalho conhecido. Enter e clique preservam a busca ao escolher item desabilitado. Disponibilidade de seleção/contexto compartilhada com menus. [UI-04](docs/validacoes/UI-04.md) detalha limites de Copy/Cut/Hide/Paste, ainda sem implementação no catálogo. Matriz, busca por eventos e isolamento de janelas passaram em Blender 5.2.6 e 5.3.0. Manifesto validado nos dois. Instalação e publicação ficam com o coordenador.

SHA-256 `32620f5a32502c82175890e1df3a0b523c674bc26c2d0b9a2eafa6e18b024ade`

## [0.2.7](dist/blenderskp-0.2.7.zip) · 17/12/2026

Busca dos comandos existentes pela barra, Help e Shift+S. Filtro por palavras, seleção por setas, Enter para executar e Esc em duas etapas. A busca geral do Blender permanece em Help. [UI-04](docs/validacoes/UI-04.md) registra limites. Testes gráficos de busca, isolamento e recarga passaram no Blender 5.2.6 e 5.3.0. Manifesto validado nos dois. Instalada no Flatpak 5.3, 55 arquivos conferidos, preferências preservadas.

SHA-256 `d14c8d487a477ec1fa4b41fe0bcedf5922ad35db46b6fdf2db9125aaae27ec52`

## [0.2.6](dist/blenderskp-0.2.6.zip) · 17/12/2026

Menus informam quando uma ação está indisponível na seleção ou contexto de edição. [Teste de UI-04](docs/validacoes/UI-04.md) passou no Blender 5.2.6 e 5.3.0, com regressão gráfica no 5.3. Manifesto validado nos dois. Instalada no Flatpak com 54 arquivos conferidos e preferências preservadas. Busca própria permanece pendente.

SHA-256 `3588ae5f239d71753b2dc4b5d71f8633478ab682b7586dc36b67090fb22f11a3`

## [0.2.5](dist/blenderskp-0.2.5.zip) · 17/12/2026

Ao editar grupos e componentes, a seleção interna anterior é limpa. Ao voltar à raiz por Esc, clique no vazio ou menu, o contêiner deixa de ficar selecionado. Dentro do contexto, Esc cancela a cadeia de Linha e mantém a ferramenta. Espaço volta a Select. [Comparação com o SketchUp 27.0.300](docs/validacoes/CTX-01.md) e [oito suítes](docs/validacoes/CTX.md) nos dois Blenders. [Validação do pacote](docs/validacoes/0.2.5/pacote.log) no Blender 5.2.6 LTS e 5.3.0. Instalada no Flatpak 5.3 com preferências preservadas.

SHA-256 `dac35f164a95e5d1811690a94cbc4cb1460bf926af94262d94fef276ecbe0203`

## [0.2.4](dist/blenderskp-0.2.4.zip) · 17/12/2026

Seleção e edição de grupos e componentes aninhados por nível. Esc, clique no vazio e Close Group/Component com Select retornam ao pai. Novos controles de visibilidade para o restante do modelo e instâncias vinculadas. [Seis suítes locais](docs/validacoes/CTX.md) passaram no Blender 5.2.6 LTS e 5.3.0. Manifesto validado nos dois. Instalada no Flatpak 5.3. Comparação com o SketchUp pendente.

SHA-256 `4cc774bfe046e50b21d1354535648e89c0d808d0325f36314a721cf233e4b8cd`

## [0.2.3](dist/blenderskp-0.2.3.zip) · 17/12/2026

Proteção de malhas dentro de contêineres fechados pelo caminho dos ancestrais. [Geometria de contexto, linhas e Push/Pull](docs/validacoes/0.2.3/) passaram em Blender 5.2.6 LTS e 5.3.0. Manifesto validado no 5.3.0. Revisão intermediária.

SHA-256 `032b4ff13c6a1cce95284a0d0049ef2276338028bd998c088a8e40854c25eabb`

## [0.2.2](dist/blenderskp-0.2.2.zip) · 17/12/2026

O sol auxiliar deixa a cena ao desligar sombras ou sair do BlenderSKP. A extensão preserva as propriedades das luzes gerenciadas anteriores e evita reutilizar o mundo do usuário por coincidência de nome. [Isolamento validado](docs/validacoes/INF-07.md) em Blender 5.2.6 LTS e 5.3.0. Instalada no Blender 5.3 Flatpak.

SHA-256 `b2a7b675ab4f4dacaaf02e8667123864033b018988114727ee890daeef4e91ea`

## [0.2.1](dist/blenderskp-0.2.1.zip) · 17/12/2026

Registro dos atalhos de seleção e menu de contexto limitado ao modo SketchUp. [Dois ciclos de registro e saída](docs/validacoes/INF-04.md) passaram no Blender 5.3.0. Esta revisão intermediária ainda deixava o sol temporário na cena. Usar a 0.2.2.

SHA-256 `c5be56bb8f78ac388005a49ed4432cfa3d0be5a82c18597c46d0a4744a5b93e7`

## [0.2.0](dist/blenderskp-0.2.0.zip) · 17/12/2026

Primeira referência do plano diretor. Preserva a interface, as ferramentas e o template disponíveis no início da investigação. Dos 53 arquivos do ZIP, apenas a versão no manifesto mudou em relação à 0.1.0. As diferenças de seleção e do [Push/Pull W3](docs/experimentos/W3.md) continuam sob investigação.

- Blender 5.3.0 Flatpak validou o manifesto e registrou a extensão. Os 53 arquivos instalados coincidem com o pacote. Preferências preservadas. A compatibilidade declarada com 5.2 ainda precisa de verificação.
- O empacotador lê a versão do manifesto. Um ZIP publicado com conteúdo diferente bloqueia o reempacotamento sob o mesmo número. O instalador local usa o ZIP verificado e inclui o template.
- SHA-256 `d220c7be825d4d23398e9c8987fe494f72194e4bac19e7cb84446ab17a16ae8c`

## [0.1.0](dist/blenderskp-0.1.0.zip) · referência anterior

Preservada para comparação e retorno à versão anterior.

SHA-256 `328083f9635a06c6d960b584755e2d6431b62041efa27e83be776872119b979a`
