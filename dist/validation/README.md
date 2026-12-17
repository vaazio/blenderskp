# Validação da interface imersiva

Blender 5.3.0 Flatpak, perfil temporário, janela Xwayland. A [comparação lado a lado](../Comparativo-SketchUp-2021.png) usa à esquerda a janela do SketchUp Pro 2021 do dell2 e à direita o template BlenderSKP.

| Resolução | 100% | 125% | 150% | 200% |
| --- | --- | --- | --- | --- |
| 1366 × 768 | [PNG](1366x768-100.png) | [PNG](1366x768-125.png) | [PNG](1366x768-151.png) | [PNG](1366x768-201.png) |
| 1920 × 1080 | [PNG](1920x1080-100.png) | [PNG](1920x1080-125.png) | [PNG](1920x1080-151.png) | [PNG](1920x1080-201.png) |
| 2880 × 1800 | [PNG](2880x1800-100.png) | [PNG](2880x1800-125.png) | [PNG](2880x1800-151.png) | [PNG](2880x1800-201.png) |

As escalas efetivas informadas pelo Blender foram 1,00, 1,25, 1,5139 e 2,0139. Na escala de referência, a barra ocupa 38 px, a bandeja 280 px e o rodapé 27 px. O botão Selecionar tem área de clique de 34 × 34 px. Sua borda externa cobre 36 × 36 px nas três capturas, dentro da tolerância de 2 px.

O teste gráfico verificou os limites dos menus e a abertura e o fechamento da bandeja em todas as combinações. Também acionou Zoom pelo menu de excedentes em 1366 × 768 a 200%. Em cada resolução a 100%, simulou cliques durante o uso do Lápis, troca para Círculo, saída pelo botão, reentrada e cancelamento de uma prévia de deslocamento com Ctrl+Alt+B. Verificou geometria, posição, Layout com quatro editores e remoção dos atalhos.

Passaram oito execuções em segundo plano e cinco com interface gráfica, incluindo Lápis → Push/Pull de 2,5 m, Follow Me, atalhos, navegação, isolamento de janelas, restauração e recarga. Ao fechar o teste gráfico de Follow Me o Blender apontou cinco blocos de memória não liberados, cerca de 480 bytes. A causa não foi isolada.

O ZIP passou na validação do manifesto e na comparação dos arquivos com as fontes. O template extraído abriu em tela cheia com a extensão ativa num perfil descartável, sem gravar userpref.blend.

A bandeja usa amostras de cores dos materiais do projeto e a figura de escala é original. Instructor inicia recolhido conforme o plano. Se a maximização for recusada pelo Blender, a vista mantém a ocultação individual dos controles locais.
