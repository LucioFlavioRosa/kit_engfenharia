# Especialistas da revisão cruzada

A etapa 12 completou os nove especialistas na candidata `1.3.0rc2`. O generalista
continua ativo por padrão. Cada especialista é uma chamada independente ao
mesmo CLI que está revisando a mudança. Se Claude implementou, Codex executa os
módulos escolhidos. Se Codex implementou, Claude faz essa revisão.

**Para começar**, escolha um domínio com uma regra que sua equipe consiga testar.
Por exemplo, num serviço que recebe eventos de cobrança, use integridade de dados
para conferir reentregas e contratos para preservar o formato do evento.

## Configurar um projeto

Com a candidata instalada, consulte os IDs com `python -m quality_gates.reviewers`.
Edite a tabela existente de `quality-gates.toml` e mantenha o comando habitual
da [revisão cruzada](revisao-cruzada.md#executar).

```toml
[cross_review]
judge = true
specialists = ["data_integrity", "contracts"]
```

Na especificação, descreva resultados verificáveis. Por exemplo, “Ao receber o
mesmo evento duas vezes, gravar uma cobrança. Para 250 centavos, emitir
`amount = 250` como inteiro na versão 2 do evento”. Inclua as exceções e as
garantias da plataforma relevantes para avaliar o trecho.

- O risco decide primeiro se haverá revisão. Se houver, o generalista roda e os
  módulos escolhidos recebem o código anterior, o novo, as linhas adicionadas e
  a especificação. Sem especificação preenchida, o especialista fica com
  `missing_spec`. Testes e arquitetura também recebem os diagnósticos dos gates.
- Com o exemplo acima, uma revisão elegível com especificação usa três chamadas
  de geração. Com os nove especialistas, usa dez. A comparação semântica, o
  Judge e a verificação cega podem exigir chamadas adicionais. Na candidata `1.4.0rc1`,
  use [seleção por risco](selecao-por-risco.md) para o kit decidir entre os perfis autorizados.
- Para voltar ao generalista, remova `specialists` e `auto_specialists`.
  A versão estável `v1.0.0` exige omitir ambas. O benchmark é independente
  da revisão diária. Nenhum especialista altera o resultado dos gates.

## Qual módulo escolher

### Lógica

[`logic`](especialista-logica.md) confere fórmulas, condições de contorno e
transições. Informe a unidade, o limite inclusivo ou exclusivo e os estados
permitidos. O [piloto da etapa 12.1](especialista-logica.md#comparação-inicial)
tem 16 casos próprios.

### Integridade de dados

[`data_integrity`](../gates/quality_gates/reviewers/data_integrity.py) acompanha
gravações, falhas parciais, reentregas e concorrência. Informe o que precisa
permanecer consistente, a chave de idempotência e o isolamento garantido.

### Segurança

[`security`](../gates/quality_gates/reviewers/security.py) confere autorização,
escopo por organização, minimização e proteção de dados conforme a política
declarada. Descreva papéis e campos permitidos usando dados fictícios.

### Contratos

[`contracts`](../gates/quality_gates/reviewers/contracts.py) verifica se uma API,
evento ou integração ainda atende às versões suportadas. Especifique tipos,
campos obrigatórios, unidades e adaptações durante a migração.

### Testes

[`tests`](../gates/quality_gates/reviewers/tests.py) busca asserções enfraquecidas,
erros de preparação e lacunas demonstráveis. Informe qual resultado incorreto o
teste deve detectar. Um arquivo ausente no diff, por si só, não prova falta de cobertura.

### Arquitetura

[`architecture`](../gates/quality_gates/reviewers/architecture.py) confere
dependências e responsabilidades. Inclua a decisão de arquitetura aplicável,
a direção permitida das dependências e as exceções. O módulo trabalha com o
trecho recebido, sem percorrer o restante do repositório.

### Performance

[`performance`](../gates/quality_gates/reviewers/performance.py) compara contagens
de consultas, chamadas, iterações e itens materializados. Descreva tamanho do lote,
paginação e limites. Estimativas por inspeção precisam de medição antes de projetar
latência em produção.

### Observabilidade

[`observability`](../gates/quality_gates/reviewers/observability.py) acompanha
logs, métricas e traces nos caminhos de sucesso e erro. Identifique o sinal
obrigatório, sua unidade e o identificador de correlação esperado.

### Engenharia de IA

[`ai_engineering`](../gates/quality_gates/reviewers/ai_engineering.py) verifica
a montagem de prompts, limites de agentes, critérios de avaliação e separação
entre exemplo e gabarito. Informe o contrato de entrada, as ações permitidas e a
saída exigida. A avaliação do comportamento do modelo requer testes próprios.

## Como interpretar o parecer

Os especialistas precisam apontar uma regressão em linha adicionada, com
evidência, resultado esperado, observado e impacto. A validação do formato
pelo kit não comprova a correção do raciocínio. Confira o exemplo antes de
alterar o código.

As categorias `security` e `contract` seguem o fluxo protegido. O filtro exato
continua valendo. Quando o Judge está ativo, ele avalia os representantes dessas
categorias, que ficam fora da [deduplicação semântica](deduplicacao-semantica.md).
Arquitetura emite `standard` e os outros seis emitem `functional`. Um alerta de
arquitetura de gravidade média pode ficar como orientação sem julgamento,
salvo se houver contestação. Testes e arquitetura só podem atribuir um achado
a um gate quando arquivo, linha e regra coincidirem com o diagnóstico.

Consulte [a auditoria por módulo](revisores.md#como-auditar) e, após registrar
as revisões no [histórico local](historico.md#módulos-de-revisão), use
`quality-history report --days 30 --json`. Confira o estado, as confirmações,
as cópias e o consumo em `review_modules`. Compare também as chamadas em `roles`.
Uma cópia agrupada recebe crédito de confirmação apenas no representante.
Para medir ganho exclusivo, compare os mesmos exemplos com e sem o especialista.

## Comparação por domínio

O [piloto](../benchmarks/specialist_cases.json) usou 32 mudanças sintéticas em
Python e TypeScript. Cada domínio teve duas regressões e duas mudanças corretas.
O domínio era conhecido pelo avaliador, que selecionou **um** especialista por
caso. As sessões receberam os trechos e as regras, sem o gabarito. Codex CLI
`0.180.0-alpha.5.1` executou os papéis em sessões separadas com o modelo padrão
da conta. A captura não identificou a versão do modelo. Claude foi simulado
apenas nos testes de integração.

| Domínio | Confirmados pelo generalista (de 2) | Confirmados pela dupla (de 2) | Cópias confirmadas na dupla | Cópias com `apply` | Chamadas geral / dupla / dupla com `apply` |
|---|---:|---:|---:|---:|---:|
| Integridade de dados | 2 | 2 | 2 | 0 | 8 / 16 / 14 |
| Segurança | 2 | 2 | 2 | 2 | 8 / 16 / 16 |
| Contratos | 0 | 1 | 0 | 0 | 8 / 16 / 16 |
| Testes | 2 | 2 | 2 | 0 | 8 / 16 / 14 |
| Arquitetura | 0 | 1 | 0 | 0 | 8 / 16 / 17 |
| Performance | 1 | 2 | 1 | 0 | 8 / 16 / 16 |
| Observabilidade | 0 | 0 | 0 | 0 | 8 / 16 / 17 |
| Engenharia de IA | 2 | 2 | 2 | 1 | 8 / 16 / 15 |
| **Total de 16 regressões** | **9** | **12** | **9** | **3** | **64 / 128 / 125** |

**Detecção.** O generalista e os especialistas sinalizaram as mesmas 16
regressões. O generalista também sinalizou um controle (`sample-24`) com baixa
gravidade, dispensado na triagem. Os especialistas passaram nos 32 testes do
Promptfoo, que verificam os candidatos por arquivo, linha e termo da evidência.
As cópias do mesmo defeito são contadas separadamente.

**Confirmação.** A dupla passou de 9 para 12 defeitos distintos confirmados
(56,25% para 75%), sem falso positivo confirmado nas três configurações. As
confirmações adicionais foram em contratos (`sample-09`), arquitetura
(`sample-18`) e performance (`sample-22`). Outra formulação do achado gerou
uma nova avaliação. O piloto não separa o efeito da especialização do efeito
de uma segunda tentativa. Cada domínio tem apenas quatro casos.

**Limite observado.** Em `sample-10`, `sample-25` e `sample-26`, o Judge
respondeu com o valor de um campo e a verificação cega devolveu o objeto inteiro.
Em `sample-17`, a segunda leitura não determinou a dependência. O kit preservou
os quatro resultados inconclusivos. Não houve mudança de critério para aceitar
essas respostas. A opção `apply` preservou as 12 confirmações distintas.

| Configuração nos 32 casos | Chamadas | Tokens de entrada | Tokens de saída | Mediana por caso |
|---|---:|---:|---:|---:|
| Generalista | 64 | 604.707 | 6.745 | 12,56 s |
| Generalista e especialista | 128 | 1.215.377 | 12.802 | 22,88 s |
| Dupla com `apply` | 125 | 1.188.974 | 12.518 | 21,07 s |

O tempo de cada caso soma as durações das chamadas. Requisições idênticas
na mesma posição de repetição em condições diferentes do mesmo caso reutilizam
a resposta. Assim, a coleta fez 137 chamadas reais. Os totais por configuração
incluem as chamadas reutilizadas e 26.496 tokens de entrada em cache cada.
Não some as três linhas para estimar a cobrança. A comparação semântica fez
nove chamadas e evitou seis julgamentos e seis verificações cegas.

**Uso recomendado.** Mantenha o generalista como padrão. Experimente um módulo
quando houver uma regra importante para conferir e compare os resultados em
mudanças reais autorizadas. Esta amostra não estabelece um ranking entre os
especialistas nem demonstra ganho em projetos de clientes.

## Reproduzir a medição

Na raiz do kit, reproduza a [referência gravada](../benchmarks/specialist_reference.json)
sem autenticação ou consumo de tokens. O segundo comando cobre a etapa 12.1.

```bash
python evals/specialists/compare.py
python evals/logic_specialist/compare.py
```

O JSON separa `candidates`, `confirmed`, `specialist_candidates`, diferenças em
`delta` e consumo por papel. `totals` cobre os 32 casos e `modules` detalha os
oito domínios. A reprodução falha se a base, os perfis, os contratos ou as
requisições divergirem da referência.

Uma coleta nova exige Promptfoo (piloto com `0.128.0`), Python do kit e um CLI
autenticado. Ela envia os exemplos sintéticos ao provedor, consome cota e pode
gerar resultados diferentes. Use uma pasta temporária e mantenha o arquivo bruto
fora do repositório.

```bash
pasta=$(mktemp -d)
export PROMPTFOO_PYTHON="$(command -v python)" REVIEW_CLI=codex
promptfoo eval -c evals/specialists/promptfooconfig.yaml -j 2 --no-cache --output "$pasta/captura.json"
python evals/specialists/compare.py --capture "$pasta/captura.json" --save "$pasta/referencia.json"
```
