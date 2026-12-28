# Revisão cruzada com Claude Code e Codex

A versão `2.0.0` oferece [contexto opcional, verificação de correções e resumo de PR](fluxo-v2.md).

A [entrega](../skills/kit/entrega/revisao-cruzada.md) usa o modo estruturado em projetos
que adotaram a tabela abaixo. Atualize o pacote Python e a cópia instalada da skill juntos.
O comando também funciona manualmente. Os gates normais, o CI e o
[piloto local via Ollama](revisao-logica.md) continuam independentes.

## Preparar o projeto

Nas linhas v1 e v2, o adaptador dos CLIs retira do subprocesso `GH_TOKEN`, `GITHUB_TOKEN`,
`AZURE_DEVOPS_EXT_PAT` e as variáveis conhecidas de autenticação do outro provedor
([lista](../gates/quality_gates/review_cli.py)). Outras variáveis e arquivos de
credenciais locais podem continuar acessíveis. Use um ambiente com acesso mínimo.

Use os dois CLIs instalados e autenticados, com suporte às opções de isolamento descritas
abaixo. Verifique se a política do projeto permite compartilhar o diff, as regras e os
diagnósticos com os provedores. A sanitização do kit cobre credenciais conhecidas, mas
não remove todos os dados sensíveis. Só adote a configuração de uma origem confiável.

Em `quality-gates.toml`, use esta configuração mínima. Os modelos seguem os padrões dos
CLIs. Para fixá-los, acrescente `claude_model` e `codex_model` com nomes aceitos por cada conta.

```toml
[cross_review]
judge = true
timeout = 180
```

O tempo limite por chamada vai de 1 a 1800 segundos. Com `judge = false` o kit guarda os
candidatos e registra a dispensa do avaliador. Sem a tabela a skill segue o processo anterior.
O comando manual aplica os padrões acima mesmo sem a tabela.

A partir da candidata `1.1.0rc1`, a chave opcional `semantic_dedup` aceita `off`
(padrão), `observe` e `apply`. Veja [quando comparar paráfrases e como medir o custo](deduplicacao-semantica.md).
Em versões anteriores, omita a chave.

Consulte `python -m quality_gates.reviewers` para ver o [catálogo local](revisores.md).
O kit oferece [nove especialistas opcionais](especialistas.md).
Por exemplo, `specialists = ["logic", "data_integrity"]` pede revisão das regras
de negócio e das gravações. Cada especialista exige especificação e usa uma
chamada adicional quando elegível. A partir da candidata `1.4.0rc1`, a chave
`auto_specialists` permite [seleção por risco](selecao-por-risco.md) dentro
da lista aprovada pelo projeto. Sem as duas listas, permanece apenas `general`.
Para prever as chamadas localmente, substitua o arquivo de saída por `--plan`.

## Executar

Na raiz do projeto, depois de fazer commit das alterações, use uma pasta nova e um arquivo
com o plano, regras e padrões aprovados. Confira os SHAs e a versão do relatório original.

```bash
pasta=$(mktemp -d)
quality-gates --base origin/main --report-json "$pasta/gates.json"
python -m quality_gates.cross_review "$pasta/gates.json" "$pasta/revisao.json" \
  --author claude --risk critical --spec docs/regra.md
```

Com `--author claude`, Codex revisa e Claude avalia. Com `--author codex`, Claude revisa e
Codex avalia. Cada consulta começa em uma pasta temporária, sem reutilizar a conversa.
O Codex usa sessão efêmera em modo de leitura, sem shell, pesquisa ou subagentes.
Claude usa modo restrito sem ferramentas e sem persistir a sessão. O pacote segue pela
entrada padrão. As chamadas usam esforço alto e podem consumir as cotas da conta.
As versões de CLI usadas na validação foram Codex 0.180.0-alpha.5.1 e Claude Code 2.1.358.
O caminho autenticado do Claude aguarda validação. Os testes automatizados simulam o protocolo.

| Risco | Quando chama o outro CLI |
|---|---|
| `light` | Nunca |
| `normal` | Com `--grave` ou divergência explícita |
| `critical` | Sempre que a entrada for válida |

A revisão usa os commits do relatório, com oito linhas de contexto, e localiza candidatos em
linhas adicionadas. Relatórios com alterações locais pendentes ou erro de execução e diffs
sem linhas adicionadas exigem outra verificação. Use nomes de saída novos.

## Escolha do avaliador

1. Sem candidatos, nenhuma chamada adicional. Uma divergência explícita em
   `--dispute src/cart.py:42` tem prioridade na linha correspondente. A opção é repetível.
   Posições sem candidato ficam em `unmatched_disputes` para revisão humana.
2. O kit agrupa ocorrências com mesmo arquivo, linha, categoria e evidência, ignorando
   apenas espaços nas extremidades do texto. A comparação precede o mascaramento de dados.
   Mantém a maior gravidade e, em empate, a primeira ocorrência. Nesse filtro exato, paráfrases,
   categorias distintas e diferenças internas permanecem separadas.
3. Críticos e categorias de segurança e contrato seguem para o Judge mesmo com indicação
   de gate. Nos demais casos, a dispensa por gate exige coincidência de arquivo, linha e
   regra. Achados baixos e sugestões ou convenções médias também dispensam o Judge.
   Se uma ocorrência requer avaliação, o grupo inteiro recebe um único parecer.
   Com o Judge desativado, a seleção fica registrada e nenhum parecer é solicitado.
4. Com o [comparador semântico](deduplicacao-semantica.md) habilitado, o CLI do
   Judge pode receber uma consulta adicional em lote sobre candidatos elegíveis.
   Em `observe` os pareceres continuam individuais. Em `apply` um parecer confirmado
   pode dispensar as paráfrases do mesmo grupo.
5. Uma confirmação com resultado diferente do esperado dispara uma simulação adicional
   sem a hipótese. Divergência nessa etapa gera decisão inconclusiva. Para resultados JSON
   válidos sem chaves repetidas, o kit ignora formatação e ordem de chaves de objetos.
   Preserva a ordem de listas, espaços em strings, tipos e grafia numérica. Outros textos
   continuam sujeitos à comparação literal após limpeza. A simulação é uma previsão
   do modelo. Confira a evidência antes de corrigir.

### Leitura independente na candidata 2.1.0rc1

As duas leituras usam `NEW`. A segunda recebe o exemplo da especificação,
sem o voto anterior. Coleções simples também aceitam aspas simples quando
a conversão é inequívoca. Cada hipótese encaminhada ao Judge recebe seu voto.
Na mesma revisão, um módulo automático e o generalista, ou dois automáticos,
podem reutilizar uma leitura cega já confirmada para o mesmo arquivo,
linha, valor esperado e resultado literal. `probe_reused_from` identifica
a ocorrência de origem. Apenas as consultas reais aparecem em `calls`.

Achados críticos, de segurança, contrato, contestados e de módulos fixos ficam
fora do reaproveitamento. A deduplicação semântica em `observe` ou `apply`
também desativa essa otimização. Veja a [comparação com a v2.0](roadmap-v2-1.md).

## Ler a cópia

O relatório original, os resultados dos gates e o `exit_code` dos gates são preservados.
A seção `cross_review` contém a política aplicada, os candidatos originais e as decisões.
`calls` registra papel, provedor, modelo informado ou observado, duração em ms, status e uso
de tokens por chamada quando disponível. Valor nulo significa informação indisponível.
`counts` resume os candidatos, as dispensas e os resultados. Cada ocorrência tem ID próprio.
A decisão `skipped` com rota `duplicate` aponta para o ID mantido em `duplicate_of`.
A lista `reviewers` informa os módulos executados ou dispensados, as versões e a
origem de cada ocorrência. Veja [como ler os estados](revisores.md#como-auditar).
A versão da política fica em `filter_version`. Não há benchmark nesse fluxo.

| Status | Saída do comando | Interpretação |
|---|---|---|
| `completed` | 0 | A cópia inclui os confirmados em `ai_review`. Confira também a auditoria. |
| `skipped` | 0 | O nível de risco dispensou a revisão cruzada. |
| `incomplete` | 2 | Uma etapa falhou. Candidatos e decisões já validados ficam na auditoria, sem publicar uma lista parcial em `ai_review`. |

Uma entrada ilegível ou saída já existente encerra o comando sem gravar uma nova cópia.
CLI ausente, sessão inválida ou tempo esgotado não disparam troca de provedor nem aprovação.
A revisão é consultiva. A decisão de bloqueio segue a política do projeto.

Para testar o prompt com dados sintéticos no clone do kit, execute
`promptfoo eval -c evals/cross/promptfooconfig.yaml -j 1 --no-cache`. O revisor padrão é
Codex. Para testar o Claude autenticado, defina `REVIEW_CLI=claude`. A suíte Pytest dispensa
modelos e autenticação.

## Histórico local

A revisão cruzada, a publicação e a coleta de feedback alimentam o
[histórico do projeto](historico.md). Use `--sample` na revisão cruzada para
excluir ensaios ou `QUALITY_HISTORY=off` para desligar a gravação automática.

### Contrato da leitura independente na 2.1.0rc2

O avaliador informa uma única entrada em `case_input`, como lista JSON de argumentos.
A leitura independente devolve uma lista de pares em `observations` para os exemplos
da especificação, sem conhecer a escolha do primeiro avaliador. Para dois exemplos,
o resultado 14 da chamada com 7 não valida a mesma resposta para a chamada com 9.
Texto solto com vários valores não serve como evidência. Quando não há chamada
concreta, as leituras comparam o resultado por inteiro. O cache é separado por entrada.

Antes de autorizar uma revisão, execute `quality-gates doctor`. O teste de capacidade
usa a ajuda dos CLIs, inclusive o executável `codex.cmd` do npm. Se faltar uma opção
de isolamento, atualize o CLI e repita o diagnóstico. A consulta não verifica login.
