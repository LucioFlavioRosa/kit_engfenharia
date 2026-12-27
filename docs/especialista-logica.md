# Especialista de lógica de negócio

A etapa 12.1 da candidata `1.3.0rc1` acrescenta o módulo opcional `logic` à
[revisão cruzada](revisao-cruzada.md). Ele procura regressões em cálculos,
limites, regras com exceções e transições de estado. O revisor geral continua
sendo o único ativo por padrão.

**Recomendação para o piloto** — mantenha a configuração atual no dia a dia.
Experimente o módulo em mudanças com regras complexas e exemplos verificáveis.
Na [comparação inicial](#comparação-inicial), o generalista encontrou todos os
defeitos da amostra. Habilitar o especialista aumentou o consumo sem ampliar
a detecção nesses casos.

## Como experimentar

Com a candidata instalada, confira o catálogo usando `python -m quality_gates.reviewers`.
Na tabela já existente de `quality-gates.toml`, acrescente apenas a linha
`specialists = ["logic"]`. Se o projeto ainda não adotou a revisão estruturada,
confira primeiro os [requisitos e as permissões dos CLIs](revisao-cruzada.md#preparar-o-projeto).

```toml
[cross_review]
judge = true
specialists = ["logic"]
```

Mantenha o comando habitual. Na especificação, indique a regra vigente, os
limites, as unidades e pelo menos um exemplo de entrada e resultado esperado.
Por exemplo, “A entrega é gratuita a partir de 7.500 centavos, inclusive.
Para 7.500, a função deve retornar verdadeiro”. A troca de `>=` por `>` viola
essa regra no valor exato. Se a regra mudou para “acima de 7.500”, a mesma
alteração pode estar correta.

- A política de risco continua valendo. A opção não força revisão de uma mudança
  dispensada. Sem especificação ou com texto em branco, o especialista é dispensado
  com `missing_spec`. A qualidade de um texto preenchido exige conferência humana.
- Quando ativo, o módulo faz uma chamada adicional ao CLI do revisor, em sessão
  separada. Recebe a especificação, as versões anterior e nova do trecho e a lista
  de linhas adicionadas. A resposta do generalista e os diagnósticos dos gates
  ficam fora dessa chamada.
- O [prompt](../gates/quality_gates/reviewers/logic.py) pede um contraexemplo
  com entrada, comportamento esperado, resultado observado e impacto. O kit
  valida o formato, a localização e a categoria `functional`. O modelo simula
  o comportamento. A confirmação de uma hipótese ainda precisa ser verificada
  antes de alterar o código.
- As ocorrências passam pelos filtros compartilhados. Um alerta novo pode acionar
  o Judge e uma verificação cega. Com `judge = false`, ficam apenas os candidatos
  na auditoria. Uma falha de módulo torna a revisão incompleta e impede um
  parecer parcial. O resultado dos gates é preservado.

Para desativar o especialista, retire a chave ou use `specialists = []`. Antes de
voltar ao pacote da etapa 11, remova `logic` da lista. Antes da etapa 11, remova
a chave inteira. O [piloto independente via Ollama](revisao-logica.md) continua
disponível, sem mudança de configuração.

## Como saber se vale a pena

Use `cross_review.reviewers` no JSON da revisão para relacionar os IDs dos
achados de cada módulo a `cross_review.original` e `decisions`. Confira se uma
correção resolve cada par de relatos e se o generalista havia identificado o
mesmo problema. Um ID próprio ou uma confirmação do Judge, por si só, não
demonstra contribuição exclusiva.

`quality-history report --days 30 --json` mostra em `review_modules.logic` as
chamadas de geração, os candidatos e as cópias identificadas pelo filtro. Verifique
também os totais e o consumo de Judge, verificação cega e comparador em `roles`.
O [histórico local](historico.md#módulos-de-revisão) não conhece os defeitos que
passaram despercebidos. Use casos rotulados para medir omissões.

## Comparação inicial

Os [16 casos sintéticos](../benchmarks/logic_specialist_cases.json) incluem oito
regressões e oito controles em Python e TypeScript. Há dois exemplos positivos
e dois controles por tema. Os controles incluem uma regra alterada de propósito
e uma falha que já existia. A entrada de cada exemplo foi conferida nas versões
anterior e nova com Python 3.12 e Node 22.

| Configuração | Defeitos únicos confirmados | Falsos positivos | Omissões | Cópias confirmadas | Chamadas | Mediana por caso |
|---|---:|---:|---:|---:|---:|---:|
| Geral | 8/8 | 0 | 0 | 0 | 32 | 10,83 s |
| Geral + lógica | 8/8 | 0 | 0 | 8 | 64 | 21,33 s |
| Geral + lógica com `apply` | 8/8 | 0 | 0 | 0 | 56 | 18,99 s |

O especialista identificou as oito regressões e ficou em silêncio nos oito
controles. **Nenhum achado foi exclusivo.** As redações diferentes passaram
pelo filtro exato. Com a [deduplicação semântica](deduplicacao-semantica.md),
oito comparações evitaram oito julgamentos repetidos e oito verificações cegas.
O saldo foi de oito chamadas a menos em relação à dupla sem `apply`, ainda 24
a mais que o generalista. Em um projeto novo, comece com `observe` antes de
decidir pela consolidação.

| Configuração | Entrada em tokens | Saída em tokens | Soma das durações das chamadas |
|---|---:|---:|---:|
| Geral | 302.694 | 3.144 | 181,97 s |
| Geral + lógica | 607.288 | 5.961 | 367,32 s |
| Geral + lógica com `apply` | 533.737 | 5.683 | 321,46 s |

### Método e limites

- A [referência](../benchmarks/logic_specialist_reference.json) foi capturada com
  Codex CLI 0.180.0-alpha.5.1 em sessões independentes de revisão, julgamento,
  verificação e comparação. Os dois sentidos com Claude foram simulados nos
  testes de integração. O CLI não informou o modelo nessa captura. Não há
  estimativa de custo em moeda.
- O piloto foi feito em duas passagens. O Promptfoo avaliou o generalista e a
  dupla nos 16 casos. A terceira configuração reutilizou as respostas e consultou
  o comparador somente nos oito pares elegíveis. Ao todo foram 72 chamadas
  reais. A versão atual do adaptador executa as três condições no mesmo fluxo.
- Cada condição usa a mesma resposta para uma requisição idêntica na mesma
  posição de repetição dentro do caso. Repetições na própria condição continuam
  contando. As tabelas reconstituem cada fluxo com durações e tokens registrados.
  Os totais se sobrepõem. As medianas usam a soma da duração das chamadas por
  caso, sem incluir o tempo de preparação do projeto.
- O gabarito fica fora das chamadas. O avaliador confere arquivo, linha e termos
  da evidência. Há até um defeito por caso. Menções adicionais ao mesmo defeito
  contam como cópias. Um relato sem correspondência conta como falso positivo.
  A pontuação de cada condição separa candidatos e confirmações.
- A amostra é pequena e contém exemplos explícitos. Como o generalista já acertou
  todos os casos, ela não permite demonstrar melhora de cobertura. A eficácia em
  PRs reais, o desempenho com Claude autenticado e o ganho em casos mais difíceis
  permanecem em aberto. O conjunto principal do [benchmark](benchmark.md) fica
  separado.

## Reproduzir

Na raiz do kit com o pacote instalado, os comandos abaixo usam a referência
local e dispensam credenciais.

```bash
python evals/logic_specialist/compare.py
python -m pytest -q gates/tests/test_logic_specialist.py gates/tests/test_logic_comparison.py
```

No JSON, compare `general`, `with_logic` e `with_logic_apply`. O bloco
`logic_candidates` mede apenas a geração do especialista. Em `delta`, os campos
`gained`, `lost` e `shared` comparam a dupla sem agrupamento semântico com o
generalista. A reprodução exige todos os casos e respostas compatíveis.

Para uma coleta nova, use um ambiente autorizado com Promptfoo e CLI autenticado.
A execução consome cota. A versão usada foi Promptfoo 0.128.0. O teste do
Promptfoo verifica os candidatos de lógica. Use o relatório comparativo para
avaliar o ganho e as confirmações. Nenhuma coleta roda automaticamente no CI.

```bash
pasta=$(mktemp -d)
REVIEW_CLI=codex promptfoo eval -c evals/logic_specialist/promptfooconfig.yaml \
  -j 2 --no-cache --output "$pasta/execucao.json"
python evals/logic_specialist/compare.py --capture "$pasta/execucao.json" \
  --save "$pasta/referencia.json"
```

Opcionalmente defina `REVIEW_MODEL` para fixar o modelo. Mantenha o arquivo bruto
do Promptfoo fora do Git. Antes de substituir uma referência, confira os exemplos,
as respostas e o consumo.
