# Seleção de especialistas por risco

O kit escolhe localmente quais dos
[nove especialistas](especialistas.md) vão revisar a mudança. O projeto delimita
as opções. A seleção usa regras determinísticas sobre o diff sanitizado, sem
consultar IA, ler outros arquivos do projeto ou executar o benchmark.

## Configurar

Se o projeto já usa a [revisão cruzada](revisao-cruzada.md), edite a tabela
existente em `quality-gates.toml`. Para uma API que processa pagamentos, um
ponto de partida é permitir os cinco módulos abaixo.

```toml
[cross_review]
judge = true
auto_specialists = ["logic", "data_integrity", "security", "contracts", "tests"]
```

- Sem nenhuma lista, uma revisão elegível continua com o generalista.
- Na rc3 local, [a opção experimental `progressive`](revisao-progressiva.md)
  pode dispensar um único especialista automático após confirmação independente.
  O padrão permanece desligado. A prévia identifica os perfis condicionais.
- `specialists` mantém os módulos fixos da etapa 12. Por exemplo, acrescente
  `specialists = ["contracts"]` para conferir contratos em toda revisão elegível
  com especificação. Essa escolha tem precedência sobre a lista automática.
- `auto_specialists` autoriza o kit a escolher dentro da lista. Para evitar
  chamadas indesejadas, autorize apenas os perfis pertinentes ao projeto.
  IDs repetidos na mesma lista, desconhecidos ou reservados são recusados.
  Um ID nas duas listas roda uma vez, como fixo.
- Para retomar a configuração anterior, remova `auto_specialists`. Remova
  também `specialists` se estiver voltando à `v1.0.0`.

O risco continua sendo definido no plano aprovado. Uma alteração de configuração
na própria branch não autoriza o envio do código. Use a política aprovada e
respeite as [permissões dos provedores](revisao-cruzada.md#preparar-o-projeto).

## Prever as chamadas

Na raiz do projeto, com os commits já registrados, gere o relatório dos gates e
use uma especificação aprovada. O exemplo considera Claude como autor.

```bash
pasta=$(mktemp -d)
quality-gates --base origin/main --report-json "$pasta/gates.json"
python -m quality_gates.cross_review "$pasta/gates.json" --plan \
  --author claude --risk critical --spec docs/regra.md
```

A opção `--plan` imprime o plano JSON localmente. Não abre sessões dos provedores,
não cria um parecer e não grava histórico. `selection.planned_calls` conta apenas
as chamadas de geração. Confira `reviewers` para ver os IDs, sinais e motivos.
Para executar a revisão, troque `--plan` pelo caminho de saída novo.

```bash
python -m quality_gates.cross_review "$pasta/gates.json" "$pasta/revisao.json" \
  --author claude --risk critical --spec docs/regra.md
```

A execução recalcula a seleção. Mantenha as entradas e a configuração iguais.
Depois da geração podem ocorrer comparação semântica, julgamento e verificação
cega. O total real está em `cross_review.calls`. A seleção não altera o resultado
dos gates, a decisão do Judge ou a necessidade de conferência humana.

## Como a escolha funciona

1. `light` dispensa a revisão, inclusive com `--grave`. `normal` requer
   `--grave` ou ao menos um `--dispute arquivo:linha`. `critical` admite a
   revisão sem esses sinais. Uma dispensa global ocorre antes de consultar o diff.
2. Se elegível, o generalista abre a revisão. O kit examina caminhos e linhas
   adicionadas e removidas nos arquivos com pelo menos uma linha adicionada.
   O contexto inalterado e as palavras da especificação não ativam módulos.
3. O kit combina os sinais, respeita as duas listas e exige os requisitos de
   cada perfil. Sem especificação preenchida, os especialistas ficam dispensados.
   A ordem vem do [registro](revisores.md). Dois arquivos com o mesmo sinal não
   duplicam chamadas. Cada módulo ativo recebe o diff da revisão conforme seu
   contrato de entrada. A escolha do módulo não é um filtro de compartilhamento.

| Exemplo de sinal | Perfis em revisão normal elegível ou crítica | Adicionais no risco crítico |
|---|---|---|
| Regras e preços, cálculo de desconto | Lógica | — |
| Pagamento, `charge(...)`, `refund(...)` | Lógica e integridade | Segurança |
| Transação, idempotência, commit ou rollback | Integridade | — |
| SQL ou migração | Integridade e performance | — |
| Papéis, autorização ou isolamento por organização | Segurança | — |
| Endpoint, rota HTTP | Segurança e contratos | Testes |
| Schema, contrato, evento ou OpenAPI | Contratos | — |
| Mudança de chaves explícitas em objetos simples retornados no mesmo trecho | — | Contratos |
| Teste, asserção, React, JSX ou TSX | Testes | — |
| Infraestrutura, Terraform, Kubernetes ou workflow do GitHub | Segurança e arquitetura | — |
| ADR ou dependência entre camadas | Arquitetura | — |
| Cache, lote ou materialização | Performance | — |
| Logs, métricas e traces | Observabilidade | — |
| Prompts, agentes e avaliações de IA | Engenharia de IA | — |

**Exemplo.** Para uma única chamada nova a `charge(key)` em `orders.py` com a
configuração acima e uma especificação, o risco normal sem alerta dispensa tudo.
Com `--grave` são três chamadas de geração, do generalista, lógica e integridade.
No risco crítico, segurança eleva o total a quatro. Um endpoint no mesmo diff
poderia acrescentar contratos e testes.

As [regras versionadas](../gates/quality_gates/reviewers/selection.py) são
heurísticas. Arquivos de teste identificados pelo caminho contribuem apenas
com o sinal de testes. Texto comum e estilos em geral ficam sem especialistas.
Há exceções para prompts e documentos de arquitetura. Arquivos com nomes
genéricos, apelidos de bibliotecas e expressões distribuídas em várias linhas
podem ocultar o domínio. Uma palavra em uma string pode gerar uma ativação
desnecessária. Use a lista fixa quando a regra do projeto exigir a revisão.

## Seleção versão 2 na candidata 2.1.0rc1

As [regras por trecho](../gates/quality_gates/reviewers/changes.py)
complementam os sinais da v2.0.0. Uma troca de módulo em imports simples do
mesmo trecho ativa arquitetura. Se o arquivo só troca imports, o caminho de
cobrança ou negócios deixa de acionar perfis por si só. Sinais explícitos de
acesso, infraestrutura e os de outros arquivos continuam valendo.

Em trechos com uma remoção e uma adição, mudanças de guardas de acesso
podem acionar segurança. A mudança de um operador de limite ou de uma
exceção para retorno pode acionar lógica. A troca apenas do limite numérico
é um sinal secundário de risco crítico. Ordem de sobreposição e cálculo
de sequências podem chamar integridade. Materialização antes de um recorte
pode chamar desempenho. As regras não fazem análise de tipos ou fluxo.
Consulte o [resultado por perfil](roadmap-v2-1.md).

## Auditoria

O relatório traz o modo em `cross_review.selection.mode`, a versão da regra
e o número previsto de chamadas de geração. Os modos são `general` (somente
generalista), `manual` (lista fixa), `auto` (lista automática) e `mixed`
(ambas com módulos distintos). O modo descreve a configuração efetiva mesmo
quando a política de risco dispensa a execução.

Em `cross_review.reviewers`, `selection` indica a origem (`default`, `manual`,
`auto` ou `disabled`), `signals` contém códigos de regra e `status` indica a
execução efetiva. Com seleção automática habilitada, o catálogo completo aparece
na auditoria, inclusive módulos fora da política. O campo `reason` explica a dispensa.

| Motivo | Interpretação |
|---|---|
| `risk` | A política dispensou a revisão inteira. |
| `policy` | O projeto não autorizou o módulo. |
| `no_match` | Nenhum sinal pertinente nas mudanças. |
| `critical_only` | Apenas sinais complementares que exigem risco crítico. |
| `missing_spec` ou `missing_gates` | Falta um requisito de contexto do módulo. |

Se uma chamada falhar, a revisão fica incompleta. O plano permanece no relatório.
Os módulos ainda não alcançados ficam em `not_run`. Não conte chamadas previstas
como realizadas. Consulte o [histórico local](historico.md#seleção-por-risco)
com `quality-history report --days 30 --json`. Em `selection` compare chamadas,
tempo, tokens, confirmações e `routes.duplicate` por modo. Em `review_modules`
confira geração, sinais, dispensas e cópias. Compare projetos e janelas com
perfis de risco semelhantes.

## Comparação com a etapa 12

Na raiz do kit, execute `python evals/selection/compare.py` sem autenticação.
O script reproduz as respostas do Codex gravadas nos pilotos de [lógica](especialista-logica.md)
e [outros domínios](especialistas.md#comparação-por-domínio). Cada solicitação
precisa corresponder à referência do caso. A ausência de uma resposta interrompe
o ensaio. Nenhum resultado é completado por simulação.

São 48 casos sintéticos conhecidos, 24 defeitos e 24 controles. Neste ensaio,
todos receberam risco crítico e especificação para comparar as políticas nas
mesmas condições. A seleção manual conhecia o domínio correto de cada exemplo
e usou um especialista por vez. O automático podia escolher entre os nove,
sem acesso aos rótulos. O generalista sempre participou.

| Configuração | Geração | Chamadas totais | Confirmados distintos | Cópias confirmadas | Mediana por caso |
|---|---:|---:|---:|---:|---:|
| Generalista | 48 | 96 | 17 | 0 | 12,28 s |
| Manual | 96 | 192 | 20 | 17 | 22,61 s |
| Automática | 83 | 169 | 20 | 13 | 14,07 s |
| Manual com `apply` | 96 | 181 | 20 | 3 | 20,27 s |
| Automática com `apply` | 83 | 160 | 20 | 1 | 14,07 s |

Sem agrupamento semântico, o automático preservou as mesmas 20 confirmações
com 23 chamadas a menos que a escolha manual (12%). A entrada passou de
1.822.665 para 1.602.774 tokens e a saída de 18.763 para 16.702. Os tempos
somam as durações das chamadas gravadas por caso. As condições reutilizam
respostas e os totais não representam uma nova cobrança.

O seletor chamou o especialista esperado em 35 dos 48 casos. Nos outros 13,
usou apenas o generalista. A troca da unidade de um valor num campo com a
mesma chave (`sample-10`) é um exemplo de domínio que ficou sem especialista.
Os quatro casos inconclusivos da etapa 12 permaneceram inconclusivos e
nenhuma configuração confirmou um falso positivo. O generalista já havia
sinalizado as 24 regressões antes do julgamento.

**Limite da evidência.** Os casos eram conhecidos durante o desenvolvimento
das regras. Este ensaio de regressão não mede a qualidade em novos projetos.
O resultado também não isola o efeito de uma segunda tentativa de confirmação.
A [avaliação da etapa 14](benchmark-v2.md) inclui uma reserva e diffs com vários domínios.
