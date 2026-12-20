# Cadência de testes

Alvo: Blender 5.3. Política iniciada em 18/12/2026, após a validação do perfil ui-core na 0.2.10. Contar somente lotes de plugin concluídos; rodadas documentais ou de automação não incrementam.

- Lotes concluídos desde a adoção: 1. Último lote: 0.2.11, empacotado e validado; publicação encaminhada separadamente.
- Próxima regressão periódica N3: ao completar 5 lotes (previsão 0.2.15 se a sequência permanecer contínua).
- Próxima revisão de necessidade/redundância dos testes: ao completar 10 lotes (previsão 0.2.20). Não remover cobertura só porque nunca falhou; preservar o cenário e a justificativa quando consolidar testes.
- Função alterada ou dependente afetado: testar imediatamente, sem esperar a cadência. Mudança de API, registro, contexto ou Undo compartilhado antecipa a regressão correspondente.

## Seleção do lote 0.2.11

Paste (materialização, colocação/cancelamento e integração na UI). N1: geometria Paste e interação gráfica Paste. N2: Copy, estado de comandos, busca/atalhos e isolamento/ciclo de registro, afetados pelo buffer, catálogo e operadores novos. Os seis testes passaram em Blender 5.3.0. Hide adiado: sua implementação e regra de seleção não foram alteradas. N3 geral não está vencido. [Evidências](validacoes/0.2.11/README.md).

Evidências anteriores: [automação 0.2.10](validacoes/automacao-lotes/README.md) e [UI-04](validacoes/UI-04.md). Um teste adiado mantém sua última evidência com a versão original; não recebe aprovação artificial na revisão atual.
