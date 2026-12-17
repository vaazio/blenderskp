# CTX-01 · Observação no SketchUp 27.0.300

17/12/2026 · O Herdr na VM reconheceu o Fedora e consultou fedora/t3q e fedora/t45. O comando abaixo, iniciado no Fedora e executado via Windows, devolveu o mesmo SHA-256 do pacote [0.2.2](../../CHANGELOG.md).

```
hc exec --on win11 hc exec --on fedora sha256sum /home/vd/IA/CODE/BLENDERSKP/dist/blenderskp-0.2.2.zip
b2a7b675ab4f4dacaaf02e8667123864033b018988114727ee890daeef4e91ea
```

Após a interrupção, o Windows voltou a consultar fedora/t3q com sucesso. O MOSAICO-VM retomou o ensaio via MCP em win11/t15 com uma nova aba independente. O coordenador lê diretamente o terminal e os arquivos da VM. O envio automático de mensagens do Windows ao t3q continua sem ensaio.

## Escopo

O [inventário](../INVENTARIO.md#ctx) lista 21202 para fechar o contexto, 21586 para ocultar o restante e 21587 para ocultar semelhantes. A [ajuda do SketchUp](https://help.sketchup.com/en/sketchup/grouping-geometry) descreve duplo clique com Select para abrir, clique no vazio ou fechamento pelo menu para sair. A [edição de componentes](https://help.sketchup.com/en/sketchup/editing-components) abrange alterações da definição compartilhada.

Os [ensaios do Blender](CTX.md) registram as versões e as diferenças em relação ao modelo de referência.

## Resultado do MOSAICO-VM

O [relatório integral da VM](../evidencias/CTX-01.md) chegou ao Fedora com SHA-256 idêntico ao original em Windows, `c1b20dc8ed1f6e35b919c21452dd1d0139ec6d5691926557a99910fb92bee4d5`. O agente confirmou o fechamento da aba de teste sem salvar. A retomada de CTX-01 durou 6 min 41 s no terminal. A execução anterior interrompida não teve duração aferida.

Com Select, duplo clique abriu um nível e Esc, clique fora ou 21202 fecharam um nível, limpando a seleção. Com Linha ativa, Esc manteve a edição. As opções 21586 e 21587 alteraram InactiveHidden e InstanceHidden e retornaram aos valores iniciais. O ensaio confirma as opções, sem medir por imagem o esmaecimento.

## Contraprova CTX-04 pelo coordenador

O primeiro ensaio Ruby interno gerou 1 face e 5 arestas. Repeti o caso em nova aba pelo MCP, conservando a transformação e variando só o par de coordenadas enviado a active_entities.add_line. Ver [código do ensaio](../experimentos/CTX-04.rb). As áreas em polegadas quadradas abaixo são mundiais. A escala do componente multiplica a área local por três.

Entrada no contexto aberto | Áreas observadas | Arestas | Faces da outra instância
---|---|---|---
(0,5,0) a (10,5,0) | 299,9999999999999 | 5 | 1
(116.25,36.49519052838329,0) a (133.57050807568876,46.49519052838329,0) | 149,99999999999994 cada | 7 | 2

O primeiro par ficou fora da face transformada. Só o segundo liga bordas opostas. Assim se explica a diferença do ensaio Ruby original. O gesto de Linha da VM não registrou os extremos em coordenadas e não permite afirmar que cruzou toda a face. Após abortar os dois cortes, a definição recuperou as cinco entidades. Fechei sem salvar apenas a aba temporária 472. O modelo 328 retornou sem modificações, com uma entidade, caminho de edição nulo e seleção vazia, como antes.
