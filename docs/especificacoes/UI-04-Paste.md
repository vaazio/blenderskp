# UI-04 · Paste · contrato parcial da 0.2.11

Lote: materialização do buffer, colocação interativa/cancelamento e integração a menus/busca/Ctrl+V. Referência anterior: [ensaio SketchUp 27.0.300](../validacoes/0.2.7/sketchup/UI-04-sketchup.md). Implementação local parcial; não encerra a paridade de UI-04.

## Comportamento e aceite

- Sem buffer: Paste indisponível. Menus e busca devem usar o mesmo estado do operador.
- Com buffer: invocar Paste na raiz em Object Mode inicia a colocação. Confirmar materializa cópias com transformações relativas, hierarquia mesh e compartilhamento interno das instâncias preservados. Não reutilizar a malha de snapshot como malha editável da cena.
- Cancelar com Esc descarta a colocação, preserva cena e seleção anteriores e retorna a Select. Falhas de preparação devem limpar recursos temporários.
- Colar repetidamente não consome o buffer. A nova seleção deve permitir trabalhar nos objetos recém-colados.
- Contextos ainda não suportados (edição interna, dados não mesh, clipboard do sistema) permanecem fora do contrato e devem ser recusados explicitamente, sem mudar de contexto ou alterar dados por aproximação.
- Testes N1: materialização, independência do buffer, transformações/hierarquia, buffer vazio, repetição e cancelamento. N2: Copy e integração real de atalhos/busca/registro quando afetada. Validar apenas Blender 5.3.

## Âncora e comparação pendente

A [ajuda oficial sobre ponto de inserção](https://help.sketchup.com/en/sketchup/adjusting-components-insertion-point) informa que a origem dos eixos de um componente determina seu ponto de inserção. Adotar a origem do componente quando há uma única raiz componente. Para conjuntos e geometria solta, usar provisoriamente centro XY e mínimo Z do limite mundial, com cálculo isolado para futura correção. Esta escolha não constitui medição de paridade.

Pedido de nova observação enviado ao MOSAICO-VM em win11/t6 em 18/12/2026, retorno confirmado fedora/t4d. `hc send --if idle` iniciou o envio, mas a tela do agente informou limite de quota Google AI Pro; nenhuma nova medição foi recebida. A confirmação, a âncora de seleções mistas e Undo precisam de confronto no SketchUp. Não encerrar UI-04 nem registrar esta limitação como aceita pelo VD.

Cut permanece pendente; os três itens deste lote dão utilidade ao buffer já entregue sem exigir uma revisão por microtarefa.

## Referência recebida · 20/12/2026 · contrato para a próxima revisão

O [relatório da VM](../evidencias/UI-04-paste-cut/relatorio.md), recuperado com 19 capturas, substitui as hipóteses de âncora e o bloqueio descritos acima. Comparação com o comportamento entregue na 0.2.11:

- No cenário coplanar Z=0, Paste usa o mínimo X/Y da caixa mundial do conjunto, inclusive para componente com origem deslocada. A origem do componente descrita na ajuda não correspondeu à âncora observada neste comando Paste. A altura Z e outros planos de inferência ainda não foram medidos; não extrapolar para mínimo Z universal.
- Confirmar seleciona os novos elementos e ativa MoveTool. A 0.2.11 retorna a Select: divergência a corrigir.
- Undo remove a colagem, Redo a recria sem seleção, e ambos preservam o clipboard. A limpeza do buffer pela 0.2.11 é uma divergência funcional, não uma limitação aceita de paridade.
- Paste dentro de grupo/componente aberto mantém o contexto e insere nele. A 0.2.11 só atende raiz; extensão desse suporte exige preservar vínculos entre instâncias.
- Cut remove a seleção e a limpa; Undo restaura a geometria sem seleção e conserva o clipboard. Hide → Undo restaura visibilidade sem restaurar seleção.

Implementação e testes por impacto pertencem ao lote seguinte sob coordenação de t4k. Esta incorporação documental não altera o ZIP 0.2.11, não reserva uma versão e não conclui UI-04.

## Complemento 3D e seleção parcial · 20/12/2026 (`win11/t15`)

O [relatório complementar da VM](../evidencias/UI-04-paste-3d/relatorio.md) (9 capturas PNG) fecha as lacunas pendentes para o lote `0.2.12`:

- **Âncora 3D fechada**: `Paste` sempre ancora o canto mínimo 3D `(min_x, min_y, min_z)` da caixa delimitadora mundial combinada da seleção copiada diretamente no ponto 3D inferido/clicado. Não preserva elevação Z absoluta da origem (`Z=15..45` colado em `Z=0` vai para `Z=0..30`, e em `Z=50` vai para `Z=50..80`); em conjuntos com alturas distintas, o mínimo Z global casa com o ponto clicado preservando todos os deslocamentos relativos `(ΔX, ΔY, ΔZ)`.
- **Paste de geometria parcial e edição interna**: copiar face + arestas dentro de grupo aberto e colar na raiz cria geometria solta selecionada com `MoveTool`; colar dentro de outro grupo aberto insere nas entidades dele, mantendo o contexto aberto, com os elementos novos selecionados e `MoveTool` ativa.
- **Cut de face conectada em edição**: cortar apenas uma face (sem arestas selecionadas) copia face + 4 arestas de sustentação e remove **apenas a face**, mantendo as arestas exclusivas, limpando seleção e mantendo `SelectionTool`. Cortar face + arestas (incluindo aresta compartilhada) remove face e arestas selecionadas (o que também elimina face adjacente dependente da aresta removida), limpando seleção e mantendo `SelectionTool`.
