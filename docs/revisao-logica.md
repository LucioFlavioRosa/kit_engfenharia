# Revisão de lógica em modo de observação

Este guia descreve o piloto local com Ollama. Para usar o módulo opcional
`logic` na revisão cruzada com os CLIs, consulte o [especialista de lógica](especialista-logica.md).

O revisor procura erros funcionais nas linhas adicionadas ou modificadas. Para cada hipótese,
o avaliador recebe a especificação, os trechos anterior e novo, a localização e a evidência.
Cada consulta começa sem histórico. O avaliador não recebe a gravidade proposta, a análise geral
do revisor nem os demais achados. Pode usar o mesmo modelo ou um segundo modelo.
Se o avaliador confirmar a hipótese, outra consulta independente simula o resultado do código
sem receber a hipótese. Essa simulação é uma previsão do modelo. Nenhum código do diff é executado.

## Executar no projeto consumidor

Use a versão do kit que contém este módulo e um servidor Ollama em `127.0.0.1:11434`
com os modelos escolhidos já instalados. Escolha modelos locais e confira a política de dados
antes de fornecer código. O kit envia os trechos e a especificação ao servidor local.
A sanitização de credenciais conhecidas é parcial. Evite incluir dados pessoais ou segredos.

Na raiz do projeto, depois de fazer commit das mudanças e com a árvore limpa, grave o relatório
fora da árvore de trabalho. Neste exemplo, a especificação está em `docs/regra.md`.

```bash
pasta=$(mktemp -d)
quality-gates --base origin/main --report-json "$pasta/gates.json"
python -m quality_gates.logic_review "$pasta/gates.json" "$pasta/revisao.json" \
  --spec docs/regra.md --reviewer llama3:latest --judge llama3:latest
```

O comando lê do Git o diff entre os SHAs registrados no JSON. Use mudanças pequenas.
A revisão cobre os trechos dos hunks com oito linhas de contexto e exige ao menos uma
linha adicionada. Cada chamada admite até 6.000 bytes de dados em JSON, incluindo localização e
contexto, e até 1.024 tokens de resposta. Uma remoção pura ou mudança binária exige revisão manual.

## Interpretar o resultado

- O original fica intacto. Escolha um arquivo novo para cada execução.
- `logic_audit.original` guarda todos os candidatos sanitizados no [contrato v1](achados-ia.md).
  O identificador deriva dos campos do achado e muda se a redação mudar.
  `logic_audit.check` registra o exemplo analisado pelo revisor.
  `logic_audit.decisions` associa a cada `finding_id` uma decisão e sua justificativa.
- Uma repetição tem decisão `skipped` e aponta em `duplicate_of` para a ocorrência
  mantida. O agrupamento e a comparação de resultados JSON seguem as mesmas
  [regras da revisão cruzada](revisao-cruzada.md#escolha-do-avaliador).
- `confirmed` indica uma regressão apontada pelos dois revisores. `rejected` indica que o avaliador
  contestou o achado. `inconclusive` sinaliza que falta evidência para decidir.
- `judge_decision` e `judge_reason` preservam o parecer sanitizado. A decisão final passa
  a inconclusiva se faltar a especificação, se uma confirmação não demonstrar diferença
  entre `expected` e `actual` ou se a simulação independente (`probe_actual`, `probe_reason`)
  divergir do resultado observado pelo avaliador. Compare sempre a mesma entrada.
- `ai_review.findings` contém apenas os confirmados. Consulte a auditoria para distinguir
  ausência de candidatos de descarte ou revisão inconclusiva.
- A saída 0 do comando de revisão indica processamento concluído. O campo `exit_code` continua
  sendo o resultado dos gates. Saída 2 significa revisão incompleta, inclusive em caso de
  modelo indisponível, resposta inválida ou localização fora do diff.

Este piloto não altera a aprovação do PR. Confira os achados no código e mantenha as revisões
de padrões, especificação e risco. Os modelos podem errar juntos, sobretudo se forem iguais.

## Reproduzir os testes de prompts

No clone do kit com Python 3.11+, Promptfoo 0.128.0 e Ollama disponíveis, execute
`promptfoo eval -c evals/logic/promptfooconfig.yaml -j 1 --no-cache`.
A variável `LOGIC_MODEL` seleciona o modelo, com padrão `llama3:latest`. Os casos são sintéticos.
O CI usa respostas controladas e dispensa instalação de modelos.
