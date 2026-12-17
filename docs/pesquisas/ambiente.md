# Verificação da VM · 17/12/2026

Instalação local do [REA](https://github.com/morluto/rea/blob/main/docs/getting-started/installation.md) 7.2.0, Node 26.13.1, somente no cliente Codex de vd. O plano prévio mostrou duas ações, configuração do MCP e instalação da skill. Apliquei após repetir a prévia no prefixo permanente. O registro aponta para o pacote em `$HOME\.local\rea-7.2.0`. Skill em `$HOME\.agents\skills\reverse-engineer-anything`. Backup confirmado em `$HOME\.codex\config.toml.rea.backup`.

Verificação repetível no PowerShell da VM

```powershell
$rea = "$HOME\.local\rea-7.2.0\node_modules\rea-agents\scripts\rea.mjs"
node $rea doctor --client codex --skill --json
codex mcp list | ForEach-Object { ($_ -split "\s+")[0] }
```

Resultado do instalador `ready`, diagnóstico `healthy=true`, skill `aligned`. npm informou aviso de dependência legada e de script de instalação do Frida. Nenhuma análise dinâmica com Frida foi necessária ou validada. Sem instalação de motores de descompilação.

Servidor | Inicialização independente pelas entradas do Codex | Evidência
---|---|---
rea 7.2.0 | 288 ferramentas | [inspect_artifact](../evidencias/rea.json) do diretório en-US/helpcontent/tool, 120 arquivos e 114 diretórios na árvore, incluindo subdiretórios
SketchUp 0.5.0 | 20 ferramentas | eval_ruby retornou versão 27.0.300, 119 entidades na raiz, 18 selecionadas, SelectionTool 21022, LengthUnit 0, ToolsObserver disponível e caminho de edição vazio
zwcad 1.0.0 | 3 ferramentas | Inicialização e listagem, sem comandos de desenho

O REA recusou o JSON como formato binário. O catálogo [skp27.json](../evidencias/skp27.json) foi lido por PowerShell com ConvertFrom-Json e limitado a chave, ID, título e menu. As 57 pastas imediatas foram relacionadas por ID, incluindo cinco casos sem correspondência. O inventário estático não comprova comportamento.

Os servidores responderam em novos processos. A sessão preexistente win11/t15 ficou preservada. Ao retomá-la, verificar a lista de MCPs em uma nova sessão Codex ou após recarga. O cliente antigo ainda não confirmou a descoberta do REA. Não registrar tokens no repositório.

Consulta diagnóstica usada no MCP

```ruby
m = Sketchup.active_model
[Sketchup.version, m.entities.length, m.selection.length,
 m.tools.active_tool_id, m.tools.active_tool_name,
 m.options["UnitsOptions"]["LengthUnit"], Sketchup::ToolsObserver.name,
 m.active_path.nil?].inspect
```

A cena difere do registro antigo de 101 entidades. Não usá-la como fixture. Criar um modelo descartável separado. Em experimentos Ruby que possam ser revertidos numa operação própria, usar ensure para abortá-la e restaurar câmera e seleção. Gestos da interface que criam operações independentes exigem modelo descartável e restauração verificada.

## Conferência do MOSAICO-VM

O [retorno de win11/t15](../evidencias/A02.txt) confirmou 33 faces e 86 arestas na raiz. Das 18 entidades selecionadas, seis são faces e 12 são arestas. Cliente e extensão 0.5.0 responderam. O agente observou medidas em mm pelo MCP. Não inferir unidade exclusivamente pelo enum Ruby. Verificar a conversão em uma dimensão conhecida em cada ensaio.

O Codex não interativo consultou o modelo. A chamada eval_ruby nesse cliente exigiu aprovação. O agente confirmou a introspecção por leitura no Agy. Os alvos de observação de aplicação, modelo, entidades, seleção, ferramentas e vista aceitam add_observer. Não houve registro nem simulação de gestos. A VM permanece sem permissão de envio ao terminal de origem no Fedora, que recuperou o retorno por leitura.
