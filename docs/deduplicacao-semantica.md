# Deduplicação semântica de achados

Dois relatos podem descrever o mesmo erro com palavras diferentes. “Retentar o pedido
debita duas vezes” e “Falta idempotência na cobrança repetida” podem exigir a mesma
correção. Se o segundo relato for sobre o envio duplicado do recibo, a operação e a
correção mudam. Nesse caso os dois precisam de avaliação.

A candidata `1.1.0rc1` oferece esta segunda comparação na
[revisão cruzada estruturada](revisao-cruzada.md). Ela vem **desligada**. Os gates,
a busca de código duplicado, o benchmark normal e as referências estáveis seguem
independentes. A comparação acontece dentro de uma única revisão.

## Começar em observação

Instale a candidata com `python -m pip install ./gates` na raiz do checkout correspondente.
Confira a versão com `python -c "from quality_gates import VERSION; print(VERSION)"`.
No projeto, acrescente a opção à tabela existente de `quality-gates.toml` ou crie a tabela
uma única vez. Siga as [condições de acesso e execução](revisao-cruzada.md#preparar-o-projeto).

```toml
[cross_review]
judge = true
semantic_dedup = "observe"
```

| Valor | Efeito |
|---|---|
| `off` ou ausente | Usa o filtro exato da v1. Nenhuma consulta semântica. |
| `observe` | Registra propostas. Cada candidato elegível continua com seu julgamento individual. |
| `apply` | Avalia primeiro o representante de maior gravidade. Só dispensa uma cópia após confirmação do representante, incluindo a verificação cega. |

Comece com `observe` e examine as propostas no JSON da revisão. Verifique se uma
correção resolveria integralmente cada par e se algum alerta distinto desapareceria.
Compare o custo e a duração em revisões semelhantes. Use `apply` apenas após essa
checagem. Volte para `off` a qualquer momento. Para retornar à v1.0.0, retire a nova
chave antes de reinstalar o pacote anterior.

## Quando o kit pode agrupar

1. O filtro exato roda primeiro. Somente linhas adicionadas que seguiriam para o
   Judge participam. Ficam de fora os candidatos críticos, de segurança, de contrato,
   em disputa ou com máscara de segredo no caminho, linha de código ou evidência.
2. Os candidatos precisam estar no mesmo arquivo e trecho do diff, a até oito linhas
   de distância. Declarações visíveis de classe e função reconhecidas pelo filtro,
   inclusive em linhas de contexto, separam blocos. Essa heurística não resolve
   escopo sintático completo.
3. O CLI do Judge recebe em uma chamada a especificação e os pares com caminho,
   linhas, código, categoria e evidências, após sanitização. Com Claude como autor,
   Claude compara. Com Codex como autor, Codex compara. A sanitização tem limites.
   Confira as regras de compartilhamento do projeto antes de habilitar.
4. Causa, impacto e correção precisam coincidir explicitamente. Incerteza impede
   a união do par. Para reunir três ou mais relatos, todos os pares do grupo precisam
   concordar. A equivalência de A com B e de B com C sozinha é insuficiente.
5. Em empate de gravidade prevalece a primeira ocorrência. Se o representante for
   rejeitado ou inconclusivo, os demais passam por julgamento individual. Uma falha
   no próprio Judge continua resultando em revisão incompleta.

## Conferir o resultado e o custo

Em `cross_review.semantic_dedup`, consulte `mode`, o identificador do prompt e
`status`. O campo `pairs` traz os IDs, causa, impacto, correção e justificativa.
Os mapas `proposed` e `applied` ligam cada cópia ao representante. Em `observe`,
`applied` fica vazio. Os relatos e IDs continuam em `cross_review.original`.
Em `decisions`, uma dispensa semântica tem `route=duplicate`,
`reason=semantic_duplicate` e `duplicate_of`. Os confirmados seguem em `ai_review`.

| Estado | O que aconteceu |
|---|---|
| `not_run` | A revisão foi dispensada ou parou antes da comparação. |
| `disabled` | Judge desligado ou especificação ausente. |
| `no_pairs` | Nenhum par elegível. |
| `limit` | Mais de 12 pares ou mais de 16.000 bytes de dados JSON em UTF-8, incluindo a especificação. Todo o lote segue sem comparação. |
| `fallback` | Falha do CLI, timeout ou resposta inválida. O kit descarta o lote e segue com avaliações individuais. |
| `completed` | Lote completo e validado, possivelmente sem agrupamentos. |

Há **no máximo uma consulta extra por revisão**. `cross_review.calls` identifica
essa consulta por `role=semantic`. O [histórico](historico.md) separa versões e modos.
No relatório JSON, compare `semantic_proposed`, `semantic_applied`, chamadas, tokens
e duração. Cada cópia dispensada economiza um julgamento. O número de simulações
evitadas depende de como o Judge teria votado.

Por exemplo, dois achados que seriam confirmados individualmente exigem cinco
chamadas com o recurso desligado, seis em observação e quatro se forem agrupados
e confirmados em aplicação. Se não houver agrupamento, a comparação pode aumentar
o consumo. Os números descrevem esse cenário de teste. O custo real depende do
contexto e do provedor.

## Reproduzir a validação

A [amostra sintética](../benchmarks/semantic_pairs.json) contém oito paráfrases e
oito pares a manter separados, incluindo um com informação insuficiente. O comparador
recebe somente os exemplos, sem rótulos. Na [execução de referência](../benchmarks/semantic_reference.json)
com Codex CLI, os quatro lotes de quatro pares passaram. Foram oito acertos positivos,
oito negativos, zero uniões indevidas e zero paráfrases perdidas. As quatro chamadas
somaram 34,3 segundos, 39.481 tokens de entrada e 934 de saída. O CLI não informou
o modelo. O resultado mede apenas a comparação nessa amostra. A validação com
Claude autenticado e a medição em PRs reais ficam pendentes.

Para reproduzir a lógica local com as respostas gravadas, rode na raiz do kit
com o pacote instalado.

```bash
python -m pytest -q gates/tests/test_semantic_dedup.py gates/tests/test_semantic_reference.py
```

Para obter respostas novas, use o provedor autenticado em um ambiente autorizado.
A execução manual abaixo consome cota. A referência usou Promptfoo 0.128.0.
O CI usa apenas a reprodução local.

```bash
REVIEW_CLI=codex promptfoo eval -c evals/semantic/promptfooconfig.yaml -j 1 --no-cache
```
