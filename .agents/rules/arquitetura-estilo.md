# Arquitetura e estilo do BlenderSKP

## Arquitetura

- Consultar `docs/ARQUITETURA.md` e a especificação da peça antes de alterar comportamento. Reutilizar os módulos existentes e reproduzir a divergência antes de substituir um motor.
- Separar estado transitório de prévia da gravação da malha. Preservar cancelamento, restauração de preferências e isolamento por janela.
- Distinguir seleção de malha, seleção interna e objetos nativos. Validar contexto de edição e hierarquia ao alterar operações geométricas.
- Integrar uma mudança de comportamento por vez, com teste direcionado, dentro de um lote de tarefas relacionadas. Revisar o conjunto ao final do lote, conforme `docs/PLANO_DIRETOR.md`. As obrigações de versão, empacotamento e publicação permanecem em `AGENTS.md`.

## Estilo e verificação

- Seguir as convenções do módulo editado: nomes, indentação, imports e organização. Evitar reformatação de arquivos fora do escopo.
- Preferir funções com responsabilidade clara e reutilizar utilitários existentes antes de criar abstrações.
- Escrever comentários para explicar restrições ou decisões que o código não evidencia. Não duplicar o funcionamento linha a linha.
- Verificar o comportamento alterado com casos positivo, negativo e de cancelamento quando aplicáveis. Executar a regressão pertinente e registrar limitações de validação, especialmente quando um teste exigir a interface do Blender.
- Validar no Blender 5.3, selecionando testes pelo impacto da alteração. Funções estáveis sem dependência afetada seguem a cadência periódica de `docs/AUTOMACAO_LOTES.md`; funções afetadas voltam imediatamente à validação direcionada, mesmo que tenham sido aprovadas antes.
- Manter evidências e estado nos documentos próprios; não incorporar logs ou andamento da tarefa a estas regras estáveis.
