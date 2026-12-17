# INF-03 · Isolamento do ambiente BlenderSKP

Referência [INF-02](../validacoes/INF-02.md). O SketchUp mantém atalhos e bandeja ao criar um documento e separa câmera, seleção e geometria por documento. No Blender, duas janelas podem compartilhar a mesma cena. A equivalência proposta é manter as preferências nativas e o estado da vista de origem de cada janela. Não redefinir o sistema de unidades da cena para igualar o template da VM.

Estado inicial | Gesto | Efeito permitido | Invariante
---|---|---|---
Blender nativo | Registrar a extensão | Disponibilizar comando de entrada | Atalhos de modelagem inativos e tema preservado
Janela nativa | Ativar Modo SketchUp | Área dedicada e atalhos condicionados à vista | Registrar origem por janela, sem alterar outra vista nativa
Uma janela dedicada | Ativar sombras | Luz e mundo temporários da extensão | Na saída restaurar mundo, luzes, EEVEE e visibilidade originais
Duas janelas compartilhando cena | Alternar sombras na dedicada | Apenas estilo local | Manter sol, mundo, sombras e atalhos da janela nativa
Prévia de Push/Pull em andamento | Voltar ao Blender nativo | Descartar a prévia e restaurar a área | Nenhuma geometria parcial, operação anterior intacta
Última saída | Desregistrar e repetir | Remover atalhos e callbacks da extensão | Dois ciclos sem duplicação ou perda de atalhos e tema

## Critérios

- INF-04. Comparar atalhos por evento, operador e modificadores, paleta e preferências de entrada antes e após cada ciclo. Usar um atalho e uma cor personalizados como controles. Validar também uma vista nativa com ferramenta indisponível.
- INF-05. Verificar a janela de origem, sua área, câmera, overlays e regiões, além dos dados de cena. Usar luz do usuário como controle negativo e comparar uma e duas janelas. Registrar mudança real de malha na prévia e igualdade após retorno. Não usar contagem de objetos isolada como prova.
- INF-06 e INF-07. Executar em 5.2 LTS e 5.3 em processos de fábrica descartáveis e comparar. Identidade, flags, atalhos, vértices e contagens devem coincidir. Aceitar até 0,000001 em componentes de direção sujeitos à normalização. O histórico do usuário e preferências em disco não devem ser gravados pelo ensaio.

Módulos envolvidos · mode_manager, theme_manager, keymap_manager e tool_pushpull. Registrar falhas antes de corrigir. O ajuste de seleção de SEL-08 segue independente desta etapa.
