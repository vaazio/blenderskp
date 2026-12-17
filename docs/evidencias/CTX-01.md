# CTX-01 — contexto de edição no SketchUp

**Executado em 17/12/2026**, SketchUp 2027 (`27.0.300`, Windows), em uma nova aba `Untitled 2` sem caminho de arquivo. A aba anterior `Untitled` foi preservada. Usei o modelo temporário iniciado por `Sketchup.file_new` e os scripts `ctx01_setup.rb`, `ctx01_context.rb` e `ctx01_line.rb` sem modificar seus arquivos. Os dois últimos contêm IDs persistentes fixos (`82709`, `82710`, `82711`, `82713`); nesta execução eles coincidiram com os IDs gerados pelo setup, mas devem ser substituídos pelos IDs retornados pelo setup em outra sessão.

## Fixture e transformações

O setup criou `CTX01_outer` (grupo), `CTX01_nested` e `CTX01_similar` (duas instâncias da mesma definição, dentro do grupo), e `CTX01_sibling` (grupo na raiz). O modelo ficou com **3 entidades na raiz**: componente padrão Colin, grupo externo e grupo irmão. A definição compartilhada começou com **1 face e 4 arestas**.

| Entidade | ID persistente Ruby | ID da ferramenta MCP | Caixa mundial em mm (mínimo → máximo) |
|---|---:|---:|---|
| `CTX01_outer` | 82709 | 25628 | `[2857.5, 762, 0]` → `[4445, 1345.9557, 0]` |
| `CTX01_nested` | 82710 | 25631 | `[2857.5, 762, 0]` → `[3487.9409, 1345.9557, 0]` |
| `CTX01_similar` | 82711 | 25636 | `[4191, 762, 0]` → `[4445, 1016, 0]` |
| `CTX01_sibling` | 82713 | 25644 | `[0, 1778, 0]` → `[203.2, 1981.2, 0]` |

`outer.transformation` translada **100 pol.** no X. A transformação local de `nested` translada `[20,30,0]` pol., gira **30°** no Z e escala `[2,1.5,1]`. O `edit_transform` de `[outer,nested]` coincidiu com `outer.transformation * nested.transformation` (diferença numérica de arredondamento inferior a `1e-12`); sua translação mundial é `[120,30,0]` pol. = `[3048,762,0]` mm. O MCP informa caixas mundiais em mm e usa IDs de entidade diferentes dos `persistent_id` Ruby.

## API Ruby/MCP

| Passo por API | `active_path` | Seleção após o passo | `active_entities` |
|---|---|---|---:|
| raiz limpa; selecionar `outer` | `nil` | grupo externo | 3 |
| `active_path = [outer]` | grupo externo | vazia | 2 |
| selecionar `nested` | grupo externo | componente aninhado | 2 |
| `active_path = [outer,nested]` | grupo → componente | vazia | 5 |
| selecionar a face | grupo → componente | face `82707` | 5 |
| `active_path = [outer]` | grupo externo | vazia | 2 |
| `active_path = nil` | `nil` | vazia | 3 |

Os quatro objetos da fixture mantiveram `visible? == true` durante esses passos. A seleção se esvaziou ao mudar `active_path`; não há seleção automática do contêiner ao sair.

`ctx01_line.rb` criou, dentro de operações abortadas, a mesma linha entre pontos locais `[0,5,0]` e `[10,5,0]` pol. **Com o componente fechado**, `m.entities.add_line` produziu aresta com pai `Sketchup::Model`: raiz **3 → 4**, definição **4 arestas**, 1 face. **Com `[outer,nested]` aberto**, `m.active_entities.add_line` produziu aresta com pai `Sketchup::ComponentDefinition`: raiz **3**, definição **4 → 5 arestas**, 1 face. Como `similar` usa a mesma definição, a alteração interna aparece nas duas instâncias. Cada `abort_operation` devolveu as contagens iniciais.

## Gestos na interface

Com a ferramenta Selecionar ativa (`active_tool_id 21022`), dois cliques em `nested` abriram primeiro o grupo e outros dois abriram o componente. O caminho observado foi `nil → [82709] → [82709,82710]`. Um **Esc** fechou um nível e outro Esc voltou à raiz, com seleção vazia. Um **clique em área vazia** fechou um nível; outro clique em área vazia voltou à raiz. Com uma face selecionada, tanto Esc quanto clique fora fecharam um nível e limparam a seleção. Um clique adicional na face após a abertura selecionou a face e suas quatro arestas; o fechamento também limpou essa seleção múltipla.

Com a ferramenta Linha (`active_tool_id 21020`), desenhei uma linha na área vazia da raiz: entidades na raiz **3 → 4**, arestas da definição **4**. Depois, com o componente aberto, desenhei uma linha sobre a face interna: raiz **4**, arestas da definição **4 → 5**, e a instância `similar` também passou a mostrar **5 arestas**. Após terminar o segmento, **Esc manteve a ferramenta Linha e o `active_path` aberto**; um segundo Esc fez o mesmo. Pressionar Espaço ativou Selecionar, e então Esc fechou um nível. Portanto, o efeito de Esc depende da ferramenta ativa.

## Comandos numéricos e opções

`Sketchup.send_action` é assíncrono: li o estado em chamada MCP subsequente. Os efeitos abaixo foram medidos nesta versão, não inferidos do retorno `true`.

| ID | Estado antes → depois |
|---:|---|
| `21202` | `[outer,nested] → [outer]`, inclusive com face selecionada; seleção ficou vazia. Depois `[outer] → nil`. Na raiz, permaneceu `nil`. |
| `21586` | `rendering_options['InactiveHidden']`: `true → false → true`; `InactiveFade` permaneceu `0.25`. |
| `21587` | `rendering_options['InstanceHidden']`: `true → false → true`; `InstanceFade` permaneceu `0.5`. |

As opções de ocultação são estado de renderização; `Entity#visible?` continuou `true` e não mede o efeito visual de ocultar o resto do modelo ou componentes similares. A [documentação de `send_action`](https://ruby.sketchup.com/Sketchup.html#send_action-class_method) classifica os números de Windows como não suportados e o método como obsoleto; os resultados acima valem para SketchUp 2027 testado.

## Limites e encerramento

As mudanças de `active_path`, seleção e as duas linhas de `ctx01_line.rb` foram testes de **API**; duplo clique, Esc, clique fora e as duas linhas posteriores foram **gestos reais**. A atribuição direta de `active_path` não reproduz todos os estados transitórios da ferramenta Linha. Os testes de linha por API foram revertidos com `abort_operation`; as linhas por gesto permaneceram apenas na aba temporária, que foi fechada sem salvar. Nenhum arquivo de plugin nem documento de usuário foi alterado.
