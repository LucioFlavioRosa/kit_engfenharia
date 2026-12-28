# Benchmark de 100 casos e calibração por especialista

As capturas originais usam a seleção e o Judge da v2.0, inclusive quando
reproduzidas com o pacote da v2.1. Capturas novas identificam o fluxo por
`pipeline`. Consulte a [comparação pareada da candidata 2.1.0rc1](roadmap-v2-1.md).

Na primeira avaliação da candidata `2.0.0rc1`, a escolha manual confirmou
18 dos 23 defeitos da reserva, a automática 17 e o generalista 16. A automática
quase dobrou o consumo frente ao generalista. Mantemos o generalista como
padrão. Vale experimentar o perfil de testes quando uma alteração reduz a
qualidade das asserções e selecionar arquitetura manualmente quando o risco
vem de uma regra de dependência que o caminho do arquivo não revela.

## Como reproduzir

Use Python 3.12 na raiz do kit. A execução padrão reproduz respostas gravadas.
Ela não chama provedores, não precisa de credenciais e não roda no CI de cada
PR consumidor. Para o uso diário, veja o [fluxo de revisão](fluxo-v2.md).

```bash
python evals/v2/compare.py --split regression > regressao.json
python evals/v2/compare.py --split development > desenvolvimento.json
python evals/v2/compare.py --split holdout > reserva.json
```

Use a regressão para conferir compatibilidade e o desenvolvimento para experimentar
mudanças em prompts ou políticas. A reserva foi usada uma vez depois de fixar
os casos e a lógica. **Ela agora é conhecida.** Para outra estimativa independente,
separe uma nova reserva sem consultar suas respostas para ajustar o sistema.
Os conjuntos do [benchmark inicial](benchmark.md) e das etapas 12 e 13 continuam disponíveis.

Quando mudar um modelo ou política, ou durante uma revisão periódica, faça uma
coleta opcional em pasta nova. O exemplo envia os casos sintéticos ao Codex e
pode consumir a cota da conta. Para Claude Code, troque o provedor por `claude`.

```bash
pasta=$(mktemp -d)
python evals/v2/compare.py --split development --live codex --jobs 1 \
  --directory "$pasta/execucao" --save "$pasta/referencia.json" > "$pasta/resultado.json"
python evals/v2/compare.py --split development --reference "$pasta/referencia.json"
```

Prefira fixar `--model` para acompanhar mudanças ao longo do tempo. O limite de
paralelismo é quatro casos. Se houver interrupção, retome com a mesma pasta e
configuração. A coleta valida as respostas completas antes de buscar as faltantes
e recusa sobrescrever a referência final. Use `--rates` com as
[tarifas locais](historico.md) quando o modelo estiver identificado.

## Composição e método

A [base](../benchmarks/v2_cases.json) contém 20 defeitos funcionais, 15 de
permissões e segurança, 15 de integridade, 10 de arquitetura e 10 de testes.
Os 30 controles incluem 20 alterações corretas e 10 casos históricos. Destes,
um é o controle anterior `sample-24` e nove são adaptações sintéticas de situações
documentadas nos commits do kit, identificados em `origin`. Não há dez votos
coletados em clientes. Seis casos incluem mais de um arquivo.

| Partição | Casos | Defeitos | Controles | Referência |
|---|---:|---:|---:|---|
| Regressão | 46 | 24 | 22 | [37 capturas anteriores e 9 adaptações](../benchmarks/v2/regression.json) |
| Desenvolvimento | 27 | 23 | 4 | [Casos de trabalho](../benchmarks/v2/development.json) |
| Reserva | 27 | 23 | 4 | [Primeira avaliação independente](../benchmarks/v2/holdout.json) |

O [comparador](../evals/v2/compare.py) rejeita pares antes/depois idênticos
entre arquivos ou partições e mudanças dos bancos anteriores fora da regressão.
Isso não elimina semelhança conceitual. A categoria é o domínio de revisão
esperado, que pode ser diferente do grupo do defeito. Cada partição inclui os
nove domínios, com tamanhos desiguais.

Comparamos o generalista isolado, o generalista mais um especialista escolhido
pelo domínio conhecido e o generalista com seleção automática entre os nove perfis.
A escolha manual é favorecida pelo conhecimento da categoria. Os três modos usam
risco crítico e filtro exato, sem deduplicação semântica nem contexto CodeGraph.
Codex fez revisão, julgamento e verificação quando aplicável. Isso não mede a
independência entre fornecedores. As 63 novas capturas registraram 335 respostas.
Entradas iguais por instrução, dados, esquema e ocorrência compartilham resposta.
As chamadas por modo representam o custo de executar cada fluxo isoladamente.
Somá-las contaria chamadas compartilhadas mais de uma vez.

## Resultados após a validação

VP conta defeitos previstos confirmados uma vez. FP conta relatos sem
correspondência. FN conta omissões e Crít. indica quantas delas eram críticas.
Rep. conta correspondências repetidas. A mediana em segundos é a soma de tempos
das chamadas por caso, sem a espera na fila. Entrada e saída estão em tokens.

| Amostra | Modo | VP | FP | FN | Crít. | Rep. | Precisão | Recall | F1 | Chamadas | Entrada | Saída | Mediana (s) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Regressão | Geral | 17 | 0 | 7 | 0 | 0 | 100,0% | 70,8% | 82,9% | 96 | 906966 | 10084 | 15,3 |
| Regressão | Manual | 20 | 0 | 4 | 0 | 17 | 100,0% | 83,3% | 90,9% | 190 | 1802785 | 19051 | 31,3 |
| Regressão | Automática | 20 | 0 | 4 | 0 | 13 | 100,0% | 83,3% | 90,9% | 167 | 1583065 | 16873 | 18,0 |
| Desenvolvimento | Geral | 17 | 1 | 6 | 3 | 0 | 94,4% | 73,9% | 82,9% | 73 | 687191 | 7556 | 19,1 |
| Desenvolvimento | Manual | 18 | 1 | 5 | 2 | 12 | 94,7% | 78,3% | 85,7% | 142 | 1341944 | 14747 | 43,6 |
| Desenvolvimento | Automática | 18 | 1 | 5 | 2 | 12 | 94,7% | 78,3% | 85,7% | 136 | 1286190 | 13791 | 36,5 |
| Reserva | Geral | 16 | 2 | 7 | 0 | 0 | 88,9% | 69,6% | 78,0% | 77 | 725033 | 8227 | 18,3 |
| Reserva | Manual | 18 | 3 | 5 | 0 | 12 | 85,7% | 78,3% | 81,8% | 148 | 1398803 | 15249 | 39,0 |
| Reserva | Automática | 17 | 4 | 6 | 0 | 11 | 81,0% | 73,9% | 77,3% | 143 | 1353552 | 15028 | 36,2 |

O CLI não forneceu identificação suficiente para atribuir tarifas confiáveis.
O valor em dólares fica indisponível. O JSON registra chamadas sem preço em
`unpriced`, consumo por papel em `by_role` e tempo acumulado em `usage`.

## Contribuição na reserva

G, M e A representam geral, manual e automática. Cada linha agrupa os cenários
do domínio esperado. A seleção automática pode chamar outro perfil ou vários.
Os números medem o fluxo completo naquele grupo.

| Domínio | Casos | Defeitos | VP G | VP M | VP A | Chamadas G | Chamadas M | Chamadas A |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `logic` | 1 | 0 | 0 | 0 | 0 | 1 | 2 | 2 |
| `data_integrity` | 7 | 6 | 6 | 6 | 6 | 19 | 34 | 36 |
| `security` | 7 | 7 | 7 | 7 | 7 | 23 | 44 | 39 |
| `contracts` | 1 | 0 | 0 | 0 | 0 | 1 | 2 | 2 |
| `tests` | 4 | 4 | 2 | 3 | 3 | 12 | 24 | 24 |
| `architecture` | 4 | 4 | 0 | 1 | 0 | 12 | 24 | 19 |
| `performance` | 1 | 0 | 0 | 0 | 0 | 1 | 2 | 2 |
| `observability` | 1 | 1 | 0 | 0 | 0 | 3 | 6 | 6 |
| `ai_engineering` | 1 | 1 | 1 | 1 | 1 | 5 | 10 | 13 |

- O generalista levantou os 23 candidatos esperados. Nenhum especialista originou
  um defeito exclusivo na reserva. A diferença surgiu nas confirmações. A dupla
  de testes acrescentou `v2-090` e a de arquitetura acrescentou `v2-082`.
- A seleção automática omitiu o perfil esperado em seis casos e ativou perfis
  adicionais em cinco. Perdeu `v2-082` frente à manual. Consulte `routing`,
  `without_target`, `additional_modules` e `auto_vs_manual` para inspecionar os casos.
- Em `modules`, use `specialist_candidates` e `exclusive_candidates` para geração.
  Use `manual_delta` e `auto_delta` para ganhos e perdas antes e depois da validação.
  Cada modo registra separadamente precisão, recall, F1, omissões críticas,
  duplicatas, tempo e consumo. Sem positivos, o recall é indefinido.
- O generalista já cobriu todos os defeitos previstos de integridade e segurança
  da reserva. Lógica, contratos e performance só tiveram controles nela. Um
  único exemplo de observabilidade ou IA não sustenta uma conclusão por perfil.

## Onde o gabarito falha

A pontuação exige arquivo, linha e um termo previsto. Em desenvolvimento, a
evidência geral de `v2-056` descreveu a falha de permissão com outras palavras.
Na reserva, `v2-049` também enfraqueceu um teste e `v2-062` aceitou um escopo
indevido por prefixo. Esses alertas ficaram fora da única resposta esperada
por caso. Todos os FP da reserva concentram-se nesses dois exemplos. Repetições
de um alerta fora do gabarito também entram em FP.

Preservamos a pontuação original. Antes de aumentar a ativação automática,
convém revisar esses casos com uma segunda pessoa, aceitar múltiplos defeitos
rotulados por mudança em um conjunto futuro e ampliar os exemplos de arquitetura
e observabilidade. Precisão no benchmark e utilidade percebida no PR são
medidas distintas. Para o segundo indicador, use [feedback local](comentarios-pr.md).
