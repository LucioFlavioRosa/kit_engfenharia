# Histórico e calibração da revisão cruzada

O histórico começa com a primeira [revisão cruzada](revisao-cruzada.md) feita com
esta versão do kit. Claude Code e Codex podem continuar se alternando. O registro
e os relatórios são locais e dispensam chamadas adicionais de IA.

O campo `kit_version` do relatório identifica quem rodou os gates. A partir de
`1.0.0rc1`, `cross_review.kit_version` identifica a versão usada na revisão e
prevalece no histórico. Ao importar relatórios antigos, vale a versão dos gates.

## Rotina recomendada

1. Instale a versão do checkout com `python -m pip install ./gates` na raiz do kit.
   No clone do projeto, use a revisão cruzada habitual. Ela registra a execução
   automaticamente, inclusive se houver dispensa ou falha.
2. Se publicar achados com [quality-comments](comentarios-pr.md), o histórico associa
   cada comentário ao seu achado. Enquanto o PR estiver aberto, rode a coleta de
   feedback com o relatório correspondente. Para guardar as respostas do GitHub,
   por exemplo, use `quality-comments feedback revisao.json --provider github --repo dono/projeto --pr 42 --output respostas.json`.
   A coleta remota é explícita. O kit não monitora o PR em segundo plano.
3. No mesmo clone, confira os últimos sete dias e, mensalmente, revise os últimos
   30 dias. Os comandos abaixo funcionam sem credenciais. Escolha saídas novas.

```bash
quality-history report --days 7
quality-history report --days 30 --output mensal.md
quality-history report --days 30 --json --output mensal.json
```

A janela móvel considera o início de cada revisão em UTC. Sem argumentos, `report`
usa 30 dias. Gerar relatórios, comparar capturas e importar JSON não consulta modelos.
Nenhum agendamento é criado. Para registrar simulações use `--sample` na revisão
cruzada. O JSON fica disponível para inspeção e não entra no banco, nem por importação.

## Como interpretar

- A amostra separa execuções completas, incompletas e dispensadas. O tempo mediano
  da revisão considera as completas. Chamadas com erro entram na contagem de uso.
  No JSON, `roles` separa o revisor, o Judge e a simulação por provedor e modelo.
- Uma conversa publicada conta uma vez na janela, mesmo após edições. A conversa
  fica no grupo da última revisão associada e usa a leitura de feedback mais recente
  entre as revisões selecionadas. Rodar a revisão novamente gera outra execução e
  consome recursos. Reimportar seu JSON não duplica a execução.
- A taxa de resposta divide conversas com algum voto por conversas publicadas.
  Até coletar as respostas, o registro reflete apenas o que foi observado localmente.
  Cada indicador usa somente votos explícitos naquele campo. Ausência de voto aparece
  como traço ou `null`. `resolvido` é uma declaração de quem respondeu.
- Categoria e linguagem usam os candidatos das revisões concluídas, inclusive
  dispensados pelo filtro. Revisões sem candidatos aparecem no total. Uma revisão
  com Python e TypeScript entra nos dois grupos com o tempo e custo da revisão
  inteira. Não some grupos sobrepostos. O JSON também cruza revisor, categoria,
  linguagem e risco em `segment`.
- A versão combina kit, filtro e identificadores dos prompts do revisor, Judge e
  simulação. O modelo é o observado pelo CLI ou o solicitado, quando disponível.
  Compare tarefas semelhantes e considere o autor da alteração. A utilidade entre
  respondentes não mede defeitos ignorados. Use o benchmark para medir recall.

## Módulos de revisão

A partir da candidata `1.2.0rc1`, consulte `quality-history report --days 30`
ou o campo `review_modules` da saída JSON. A seção agrupa por ID do
[módulo](revisores.md). O campo `reviewer` continua agrupando por provedor.

- Os estados indicam quantas vezes o módulo concluiu, falhou, foi dispensado
  ou ficou sem executar. O generalista pode concluir mesmo quando outro módulo
  falha. Candidatos, confirmações e cópias contam apenas revisões concluídas.
- Cada ocorrência pertence a um módulo. Se o filtro agrupar relatos, a cópia conta
  no módulo de origem e a confirmação conta no módulo do representante. Essa
  atribuição não mede sozinha a qualidade de um especialista.
- Chamadas, tokens e custo por módulo cobrem apenas a geração dos candidatos.
  O comparador, o Judge e a verificação cega continuam em `roles`. Não some
  esses subtotais ao total da revisão.
- `version` separa os conjuntos e versões de módulos selecionados. O histórico
  local guarda identificadores e estados, sem texto dos pareceres ou IDs dos
  achados. Registros antigos continuam nos totais sem atribuição retroativa.

## Seleção por risco

A partir da candidata `1.4.0rc1`, o relatório agrupa o consumo integral por
[modo de seleção](selecao-por-risco.md#auditoria) em `selection`. Cada modo
inclui também a comparação semântica, o Judge e a verificação cega, quando usados.
`review_modules` detalha `signals`, `skip_reasons` e `generation_ms` por módulo.
Um sinal pode aparecer em vários módulos, inclusive em dispensas por risco
crítico exigido ou falta de especificação. Os registros anteriores continuam
nos totais sem atribuição retroativa. A prévia `--plan` não cria entradas.

## Agrupamento de achados

Na candidata `1.1.0rc1`, a [deduplicação semântica](deduplicacao-semantica.md) ativa
acrescenta o modo e o identificador do prompt de comparação à versão do relatório.
O JSON inclui `semantic_proposed` e `semantic_applied` por grupo e no total.
Esses campos contam cópias propostas e dispensadas em revisões concluídas.
Excluem as duplicatas exatas. Registros antigos contribuem com zero. Em `roles`,
as chamadas `semantic` mostram o consumo da comparação. Os textos e as
justificativas ficam fora do histórico.

## Custo opcional

Sem tarifas, acompanhe tokens, chamadas e latência. Para estimar USD informe
`quality-history report --rates tarifas.json`. As chaves são provedor/modelo como
aparecem no JSON. Os valores abaixo são fictícios, por milhão de tokens.

```json
{
  "codex/modelo-a": {"input_tokens": 2, "cached_input_tokens": 1, "output_tokens": 4},
  "claude/modelo-b": {"input_tokens": 2, "cache_read_input_tokens": 1, "cache_creation_input_tokens": 3, "output_tokens": 4}
}
```

O cálculo do Codex subtrai os tokens em cache da entrada antes de precificá-los.
Para Claude, as parcelas de cache são separadas. Se faltar consumo ou tarifa para
uma chamada, o custo total do grupo fica indisponível. `unpriced` indica quantas
chamadas ficaram sem estimativa. Uma tabela é aplicada à janela inteira. Os valores
estimados não representam a fatura de planos de assinatura.

## Calibração mensal

Os critérios iniciais servem para triagem humana. Em uma categoria com pelo menos
10 respostas sobre falsos positivos ou duplicação, 30% ou mais de votos positivos
nesse campo geram uma sugestão de investigação. Com pelo menos 10 conversas e menos
de 20% de respostas, o relatório recomenda coletar mais feedback. Esses limites são
heurísticas. O comando não modifica prompts, políticas, filtros ou modelos.

Para avaliar uma hipótese, separe casos inéditos em `holdout` antes de ajustar a
regra. Use o [benchmark](benchmark.md) para capturar uma referência e a candidata
nos mesmos casos, mudando uma variável por vez. Compare as duas capturas offline.
Este exemplo reproduz a verificação de regressão feita na etapa 7 na raiz do kit.

```bash
quality-history compare benchmarks/filter_cases.json benchmarks/filter_reference.json benchmarks/calibration_check.json
```

As duas execuções usaram Codex nos dois papéis em quatro exemplos sintéticos. Ambas
detectaram dois defeitos críticos e deixaram duas alterações corretas sem alerta.
A repetição valida o comparador em casos já conhecidos. Reserve outros exemplos
para avaliar uma nova hipótese. A saída 1 sinaliza aumento de falsos positivos ou
omissões, ou perda de um crítico antes detectado, identificado por caso e linha.
A saída 0 significa que esses critérios não detectaram piora. Examine também
`critical_missed` nas duas capturas. A saída 2 indica erro, como amostras diferentes
ou incompletas. O resultado nunca autoriza uma alteração automática.

## Armazenamento e recuperação

O banco SQLite fica em `$(git rev-parse --git-common-dir)/quality-history.sqlite3`,
compartilhado pelos worktrees do clone. Armazena IDs de execução, hashes de
conversas e prompts, datas, versões, modelos, decisões, grupos, durações, tokens e
votos. Não copia o diff, o texto dos prompts, a evidência, caminhos ou respostas
livres. Proteja os relatórios originais, que têm conteúdo mais amplo.

Use `QUALITY_HISTORY=off` para desligar a gravação automática. Se o banco estiver
indisponível, o comando avisa e preserva o fluxo de revisão. Para recuperar uma
execução ou reunir resultados em outro clone do mesmo projeto, importe cópias
confiáveis com `quality-history import revisao.json respostas.json`. Use `--output`
também em `quality-comments publish` se precisar transportar publicações sem votos.
Relatórios antigos sem identificação da etapa 7, o teste do PR 47 e capturas de
benchmark não são aceitos como revisões. Cada clone independente mantém seu
próprio histórico. Em CI efêmero, preserve os JSONs para importar depois.
