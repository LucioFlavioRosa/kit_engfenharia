# Benchmark dos revisores

Para comparar o generalista, a escolha manual e a automática, use o [benchmark de 100 casos](benchmark-v2.md). Este guia preserva a avaliação original.

O benchmark usa o mesmo revisor, a mesma triagem seletiva e o mesmo avaliador da
[revisão cruzada](revisao-cruzada.md). O comando é independente do fluxo diário.
Nenhum PR de projeto consumidor dispara a avaliação. A suíte do kit testa a leitura
dos dados gravados sem abrir sessões de IA.

A referência principal mantém o filtro exato. A partir de `1.1.0rc1`, os
[pares para deduplicação semântica](deduplicacao-semantica.md#reproduzir-a-validação)
têm avaliação separada. Seus acertos ficam fora do cálculo de detecção de defeitos.

O [piloto do especialista de lógica](especialista-logica.md#comparação-inicial)
usa 16 cenários próprios. A avaliação compara o generalista e a dupla com e
sem agrupamento semântico, mantendo a referência principal intacta.
Reproduza com `python evals/logic_specialist/compare.py` na raiz do kit.

O [piloto dos outros oito especialistas](especialistas.md#comparação-por-domínio)
acrescenta 32 casos em uma base independente. Execute `python evals/specialists/compare.py`
para ver a contribuição de cada módulo. Os dois pilotos usam a mesma rotina de
comparação e podem ser reproduzidos sem login.

A [seleção por risco](selecao-por-risco.md#comparação-com-a-etapa-12) usa
os mesmos 48 casos para comparar políticas com `python evals/selection/compare.py`.
As respostas são reutilizadas. Essa comparação não acrescenta casos inéditos.

## Reproduzir a referência sem gastar tokens

Instale o pacote do checkout com `python -m pip install ./gates`. Na raiz do clone, execute:

```bash
quality-benchmark run
```

O comando lê [os casos](../benchmarks/cases.json) e a [captura de referência](../benchmarks/reference.json),
confere a identidade do conjunto e recalcula a pontuação. As durações e os tokens são os
da execução gravada. Use `--output /tmp/resultado.json` para salvar uma cópia com métricas
por categoria, linguagem e caso. Escolha sempre um caminho novo.

## Medir uma versão candidata

Uma execução ao vivo envia código sintético e especificações aos CLIs autenticados.
Os identificadores, a categoria de avaliação e o gabarito ficam fora do prompt.
Os modelos precisam estar disponíveis nas contas usadas. O Judge pode ser de outro
provedor. A confirmação pode exigir uma simulação adicional sem a hipótese.

```bash
quality-benchmark run --live --split holdout \
  --reviewer codex --reviewer-model gpt-6.3-astra \
  --judge codex --judge-model gpt-6.3-astra \
  --baseline benchmarks/reference.json --output /tmp/candidata.json
```

Para testar a dupla de trabalho, use `--reviewer claude --reviewer-model "$CLAUDE_MODEL"`
com Judge Codex, ou troque os dois papéis e seus modelos. Informe o modelo do CLI
em cada papel. A seleção explícita permite comparar os mesmos casos entre configurações.
Os hashes identificam as instruções e os modelos de resposta. Uma nova execução pode
variar mesmo com parâmetros idênticos.

Para recalcular uma captura anterior sem consultar provedores:

```bash
quality-benchmark run --replay /tmp/candidata.json --baseline benchmarks/reference.json
```

A diferença é o resultado corrente menos o anterior. Por exemplo, 0,05 de ganho em recall
equivale a cinco pontos percentuais. Verifique também o número de omissões críticas.
A comparação exige conjunto, gabarito e cobertura de execução idênticos. O código de saída
0 significa que a medição terminou. A decisão de adotar uma mudança cabe à equipe.
Falhas de entrada ou execução devolvem 2. Em caso de CLI indisponível ou resposta inválida,
os casos incompletos aparecem em `summary.failed` e não entram na pontuação. Consumo
observado em chamadas que falharam continua contado. Falta de uso informado aparece em
`missing_usage`. O kit não estima preços a partir dos tokens.

Para repetir apenas os casos incompletos de uma captura, repita o comando ao vivo com
`--resume /tmp/candidata.json` e outro caminho em `--output`. A retomada exige a mesma
versão declarada do kit e dos filtros, os mesmos modelos, prompts e gabarito. Ela mantém as tentativas
anteriores em `attempts`. O uso agregado inclui essas tentativas. A mediana considera
apenas a última tentativa de cada caso concluído.

## Primeira medição

A referência foi obtida com o Codex CLI 0.180.0-alpha.5.1 e o modelo solicitado
`gpt-6.3-astra` em sessões independentes para todos os papéis. O Claude autenticado
continua pendente. Os 12 casos reservados têm oito defeitos, quatro deles críticos,
e quatro mudanças corretas. A coleta repetiu apenas o caso 28 após um timeout de 180 s.

| Etapa | Acertos | Alertas indevidos | Omissões | Precisão | Recall | F1 |
|---|---:|---:|---:|---:|---:|---:|
| Revisor | 8 | 0 | 0 | 100% | 100% | 100% |
| Encaminhados | 8 | 0 | 0 | 100% | 100% | 100% |
| Parecer do Judge | 8 | 0 | 0 | 100% | 100% | 100% |
| Confirmados após a simulação | 7 | 0 | 1 | 100% | 87,5% | 93,3% |

No caso 28 a lista esperada era `[2,3,4]`. O Judge identificou o retorno incorreto
`[3,4]` e a simulação produziu `[3, 4]`. A comparação textual da etapa 3 considerou os
espaços uma divergência. O resultado final foi inconclusivo e o defeito ficou de fora.
A captura mantém esse resultado. O teste de regressão abaixo aplica a nova comparação
sem modificar a captura original.

A amostra pequena, sintética e com um único modelo serve de referência de regressão.
Todos os candidatos foram encaminhados. O efeito da seleção sobre casos de baixo valor
precisa de uma amostra mais diversa. Para a próxima avaliação inédita, reserve novos casos
antes de ajustar prompts ou regras usando os resultados publicados.

## Validação dos filtros da etapa 5

Na raiz do kit com os gates instalados, execute os testes de regressão e consulte
a captura independente dos quatro casos novos.

```bash
python -m pytest -q gates/tests/test_review_filters.py
quality-benchmark run --cases benchmarks/filter_cases.json --replay benchmarks/filter_reference.json
```

| Avaliação | Acertos finais | Alertas indevidos finais | Críticos detectados |
|---|---:|---:|---:|
| Captura original da etapa 4 | 7/8 | 0 | 4/4 |
| Mesmas respostas reprocessadas pelos filtros | 8/8 | 0 | 4/4 |
| Reprocessamento com 24 alertas artificiais adicionais | 8/8 | 0 | 4/4 |
| Nova execução do Codex em quatro casos independentes | 2/2 | 0 | 2/2 |

O teste reconstrói as respostas do revisor, Judge e simulação a partir dos 12 casos
originais. O caso 28 passa a ser confirmado. A precisão se mantém em 100%, o recall
passa de 87,5% para 100% e o F1 de 93,3% para 100% nessa amostra já conhecida.
O comando padrão continua reproduzindo a medição histórica de 7 acertos.

No ensaio com ruído, dos 32 candidatos, a deduplicação removeu oito cópias e a
triagem já existente dispensou oito sugestões médias e oito convenções baixas.
Restaram oito avaliações. As rotas ficam em `summary.routes`. Esse ensaio mede
o comportamento dos filtros sob condições controladas. A frequência de duplicatas
em PRs reais e a economia de tokens permanecem desconhecidas.

A nova captura usa Codex em sessões independentes nos dois papéis com o modelo
solicitado `gpt-6.3-astra`. Inclui dois defeitos críticos pelo gabarito e duas mudanças
corretas, sem reutilizar o caso 28. Mantenha essa amostra separada da anterior.
As capturas anteriores à versão dos filtros continuam legíveis, mas não podem
ser retomadas com outra política.

## Casos e gabarito

| Conjunto | Casos | Uso |
|---|---:|---|
| `development` | 8 | Ajustar hipóteses e testar o comando |
| `regression` | 10 | Preservar casos de fronteira e mudanças intencionais, incluindo os pilotos anteriores |
| `holdout` | 12 | Comparar versões com exemplos separados do desenvolvimento |

A referência mede apenas o último conjunto. Os casos foram escritos para o kit em Python e
TypeScript. Incluem trechos corretos e incorretos. As categorias representam a competência
avaliada pelo caso, independentemente da classificação que o modelo atribuir ao comentário.
Depois que um caso orientar um ajuste de prompt, transfira-o para regressão e crie outro caso
reservado. Congele uma nova referência quando alterar o gabarito.

Para acrescentar uma base de projeto, use `--cases caminho.json` com uma lista no mesmo
formato e selecione `--split`. O kit valida a lista inteira antes de enviar qualquer caso.
Use alterações anonimizadas. Cada registro precisa de um ID único, conjunto, categoria,
arquivo, especificação, versão anterior e nova, e lista `expected`. Para código correto
use uma lista vazia. Cada defeito precisa de uma linha adicionada, uma lista de termos
alternativos que identifiquem o problema e a marca booleana `critical`. Separe defeitos
na mesma linha em casos distintos. A validação detecta pares de código repetidos entre
conjuntos após remover espaços nas extremidades. Confira variantes equivalentes manualmente.

## Interpretar o resultado

- `candidates` mede os achados originais, antes da triagem.
- `forwarded` mede o que chegou ao Judge, excluindo os dispensados.
- `judged` mede os pareceres positivos do Judge antes das verificações adicionais.
- `confirmed` mede o que restou depois do Judge e da simulação. Rejeitados e inconclusivos
  deixam de contar como detecções. A distribuição das decisões fica em `summary.decisions`.

Um acerto (TP) exige arquivo e linha exatos e pelo menos um termo do gabarito contido na
evidência, sem distinção entre maiúsculas e minúsculas. Um defeito recebe no máximo um acerto.
Alertas extras contam como FP. Cada defeito sem correspondência conta como FN.
O método pode aceitar uma coincidência de palavras ou recusar uma paráfrase correta.
Inspecione a evidência de cada divergência antes de modificar a política.

Somam-se as contagens antes de calcular precisão `TP/(TP+FP)`, recall `TP/(TP+FN)`
e F1 `2TP/(2TP+FP+FN)`. Um denominador zero aparece como traço ou `null`. As listas
por caso seguem a ordem `[TP, FP, FN, omissões críticas]`. O tempo mediano considera a
soma das durações das chamadas por caso concluído.
