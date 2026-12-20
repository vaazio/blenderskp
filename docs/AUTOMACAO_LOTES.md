# Testes Blender por lote

Cada lote de revisão da extensão reúne inicialmente 3 a 5 tarefas ou subtarefas relacionadas e segue o fluxo de versão, empacotamento e evidência em [AGENTS.md](../AGENTS.md).

## Seleção por impacto

| Nível | Quando executar | Cobertura |
| --- | --- | --- |
| N1 | Durante cada alteração | Teste da função alterada e cenário que reproduz a falha que motivou a mudança, quando houver |
| N2 | No fechamento do lote | Integração dos fluxos dependentes afetados pelas mudanças do lote |
| N3 | A cada cinco lotes de revisão do plugin ou imediatamente se mudar API, registro, contexto ou Undo compartilhado | Regressão de funções já validadas e sem impacto direto no lote |

O nível depende do impacto da mudança. Selecione os scripts de cada rodada conforme o escopo e registre a seleção na evidência do lote. Repita testes antigos quando o impacto ou a cadência acima justificar. A cada dez lotes, revise a necessidade dos testes e a duplicação de cobertura. Preserve os relatórios anteriores.

## Perfis disponíveis

| Perfil | Modo | Testes |
| --- | --- | --- |
| `ui-core` | Segundo plano | Estado dos comandos, clipboard de geometria e ocultação da seleção |
| `ui-gui` | Sessão gráfica ativa | Busca de comandos e isolamento de workspace, janelas e recarga |
| `paste-core` | Segundo plano | Materialização, transformações, instâncias, repetição, reversão e vértice isolado |
| `paste-gui` | Sessão gráfica ativa | Paste por menu, busca e Ctrl+V, prévia, cancelamento, confirmação e Undo |

Os scripts e seus marcadores finais estão em [scripts/test_profiles.json](../scripts/test_profiles.json). Cada teste precisa terminar com código zero e imprimir uma linha com seu marcador final completo. Alguns testes gráficos capturam exceções e podem encerrar o Blender normalmente antes de produzir o marcador.

## Executar

Requer Python 3.11 ou superior, um sistema POSIX e Blender 5.3. O comando padrão é `flatpak run org.blender.Blender`. O perfil gráfico precisa de um display funcional para o Blender e suporte à simulação de eventos. Falhas de abertura da janela aparecem nos logs e fazem o lote falhar.

```sh
python3 scripts/run_batch.py --list
python3 scripts/run_batch.py --profile ui-core --test test_geometry_clipboard --dry-run
python3 scripts/run_batch.py --profile ui-core \
  --test test_command_state.py --test test_geometry_clipboard \
  --output /tmp/blenderskp-validacao
python3 scripts/run_batch.py --profile ui-core \
  --blender-json '["/caminho/para/blender"]' --timeout 180
python3 scripts/run_batch.py --profile ui-gui --timeout 180
```

Use `--test` uma vez por script selecionado, com o nome do arquivo ou sem a extensão `.py`. Nomes desconhecidos no perfil causam erro. O runner executa cada script selecionado uma vez, na ordem do perfil. Sem filtro, executa o perfil inteiro.

`--blender-json` recebe o executável e seus argumentos em um vetor JSON, com um elemento por argumento. Para Flatpak, coloque as opções antes do ID do aplicativo e deixe o ID por último. O runner acrescenta as opções de acesso à árvore temporária e de encerramento junto ao processo pai. `--dry-run` mostra os comandos previstos com caminhos temporários simbólicos.

## Ler a evidência

Cada execução cria um diretório exclusivo sob `--output`, cujo padrão é `blenderskp-batches` dentro do diretório temporário do sistema. Abra `resumo.md` para ver o resultado por teste e acessar os logs completos de stdout e stderr. O `summary.json` registra os scripts selecionados, a sondagem de versão, a versão do manifesto, os argumentos efetivos, o tempo por teste e por lote, os códigos de saída e os SHA-256 dos arquivos de entrada.

O runner copia a extensão, o template e os scripts selecionados para uma área descartável em `~/.cache/blenderskp-batch`. Antes de rodar os scripts, consulta a versão com `--version` e exige major e minor 5.3. Se a consulta falhar ou indicar outra versão, o relatório registra a causa, a execução termina com código 1 e nenhum script roda.

Cada teste usa outro processo Blender, preferências de fábrica e um diretório próprio para os dados de usuário do Blender. O limite de `--timeout` vale separadamente para a sondagem de versão e para cada teste. O padrão é 120 segundos. Quando um teste excede o limite, o runner encerra o grupo do processo e continua com os testes seguintes. Qualquer teste com falha produz código de saída 1 para a execução.

A execução examina o código-fonte da revisão e cobre os cenários dos testes selecionados. Usar o perfil gráfico e as etapas manuais pertinentes da especificação para validar o resultado visual e a paridade de cada tarefa com o SketchUp. Os testes do runner usam um executável simulado e podem rodar em qualquer sessão POSIX com Python.

```sh
python3 -m unittest discover -s tests -p test_batch_runner.py
```
