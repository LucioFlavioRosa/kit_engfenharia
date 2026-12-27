# Etapa 9 — auditoria do kit e nova comparação com o uReview

**Parecer de 26/12/2026** · Recomendo um piloto com Claude Code e Codex em modo
de observação. Os gates continuam independentes e podem bloquear conforme a política
de cada projeto. Um achado da IA orienta a revisão humana. Ainda falta medir quantos
comentários ajudam de fato, quantos defeitos ficam de fora e quanto custa cada revisão.

A análise do [código inicial](https://github.com/LucioFlavioRosa/kit_engfenharia/tree/8c132438)
partiu de um kit com prevenção antes da escrita, gates incrementais e instruções
para revisores. Agora há uma cadeia testável entre candidato, decisão, comentário,
feedback e reprodução. A maior lacuna passou a ser a evidência de uso em projetos reais.
O piloto técnico verificou o transporte dos relatórios. Não houve avaliação de qualidade
por desenvolvedores nesse PR.

## Escopo e versão

- A linha publicada `v0` e a tag `v0.7.14` apontavam para
  [55cd0013](https://github.com/LucioFlavioRosa/kit_engfenharia/tree/55cd0013f7856ff11c726d11905cb1535b730aa7).
  A [main após a etapa 8](https://github.com/LucioFlavioRosa/kit_engfenharia/tree/4f67315103525e1e7a4293f3577eddd28c6829fb)
  ainda declarava o mesmo número, apesar dos novos comandos.
- A candidata tem [pacote e Action em 7b455e1](https://github.com/LucioFlavioRosa/kit_engfenharia/tree/7b455e1cd517c92f6ed371b8c1733a67aa1a2af4/gates)
  e [workflow em b6edad4](https://github.com/LucioFlavioRosa/kit_engfenharia/blob/b6edad4d3e650d214b9d2df1564eabe519792882/.github/workflows/quality-gates.yml).
  O CI confere se a referência aponta para o mesmo código. A etapa não publica v1
  nem muda a referência de consumidores em v0.
- A revisão abrange contrato JSON, CLIs, testes, filtros, workflows, documentação,
  distribuição e comportamento em dois consumidores. Os ensaios usam cópias locais,
  um PR público e capturas já gravadas. Não houve envio de código dos consumidores
  a modelos, implantação, auditoria de infraestrutura ou pesquisa de vulnerabilidades.

## O que mudou desde o diagnóstico inicial

| Etapas | Evidência no kit | Limite observado |
|---|---|---|
| 1 e 2 · CI e contrato | [Matriz de testes](testado.md) e [relatório v1](achados-ia.md) com decisões e evidência separadas dos gates | Ausência de revisão e revisão sem achados são estados distintos. O SHA e a árvore limpa importam para publicar. |
| 3 e 3.1 · Lógica e revisão cruzada | [Lógica local](revisao-logica.md) e [roteamento](revisao-cruzada.md) por risco, com outro CLI e Judge seletivo em sessão nova | O Judge pode usar a mesma família do autor. A simulação de resultado é uma previsão. Claude autenticado segue pendente. |
| 4 e 5 · Medição e filtros | [Casos reservados](benchmark.md), [triagem local](../gates/quality_gates/review_filters.py) e [regressão dos filtros](../gates/tests/test_review_filters.py) | Exemplos sintéticos, poucos críticos e deduplicação por coincidência exata. |
| 6 · Comentários | [GitHub real no PR 47](https://github.com/LucioFlavioRosa/kit_engfenharia/pull/47#discussion_r5060353113), repetição sem duplicação e [resposta simulada](https://github.com/LucioFlavioRosa/kit_engfenharia/pull/47#discussion_r5060354165) | Publicação e [coleta](comentarios-pr.md) explícitas. Azure simulado. Um voto de teste não mede utilidade. |
| 7 · Calibração | [Histórico local](historico.md) por versão, revisor, linguagem e categoria, com amostra e consumo | Cada clone conserva suas próprias observações. Custos precisam de tarifas e telemetria suficientes. |
| 8 · Reprodução | [Testes de regressão](regressao.md) com três execuções por commit em Docker | Funções isoladas de Python, JS ou TS, com entrada e saída JSON. Não inclui banco, serviços ou dependências da aplicação. |
| 9 · Estabilização | Instalação, reversão, dois consumidores, falhas de provedor e três artefatos externos conferidos | Os resultados valem para os commits, os ambientes e os comandos abaixo. |

## Achados corrigidos na candidata

1. **Prioridade alta — instalação ambígua.** Com o wheel da tag instalado, o pip
   ignorou o wheel da antiga main por igualdade de versão. O novo wheel
   `1.0.0rc1` instalou normalmente. O CI exercita também a ajuda dos comandos
   instalados fora do checkout. Veja [como testar e reverter](adocao.md#piloto-e-reversão).
2. **Prioridade alta — commit avaliado no GitHub.** O [checkout padrão](https://github.com/actions/checkout#checkout-pull-request-head-commit-instead-of-merge-commit)
   pode apontar para o merge temporário. O [publicador](../gates/quality_gates/pr_comments.py)
   exige o SHA da branch do PR. A candidata seleciona esse SHA e desativa a persistência
   das credenciais do checkout. O CI próprio do consumidor continua responsável por
   testar a integração com a base.
3. **Prioridade média — histórico de versões.** Ao revisar um JSON de uma versão
   anterior, o histórico atribuía a revisão à versão dos gates. Agora registra a
   versão do revisor em `cross_review.kit_version` e mantém a leitura de JSONs anteriores.
4. **Prioridade média — isolamento e falhas.** O [adaptador](../gates/quality_gates/review_cli.py)
   remove variáveis conhecidas de publicação e do provedor oposto antes de iniciar
   o CLI. Respostas com JSON excessivamente aninhado entram no caminho de resposta
   inválida. Permanecem necessários ambiente de acesso mínimo, autorização para
   enviar contexto e revisão dos dados antes da publicação.

## Validação em consumidores

### Atualização e reversão locais

Usei Python 3.12 em um ambiente virtual descartável. A comparação inicial usou
Node 23.1.0 e o ensaio com arquitetura usou Node 22.22.0, compatível com a
[faixa do analisador](modulo-front.md#arquitetura).
Construí wheels da tag e da candidata. Rodei `quality-gates --base HEAD^ --report-json <arquivo>`
com o relatório fora do clone e a mesma configuração temporária em três momentos.
O `pip check` passou em cada versão. Os dois projetos ainda não tinham política do kit.

| Projeto e recorte | 0.7.14 | 1.0.0rc1 | Volta a 0.7.14 |
|---|---|---|---|
| [Back c04ab87](https://github.com/LucioFlavioRosa/back-reputacional/commit/c04ab87c8db61185395aa270424178350fe3e6c9) · perfil Python, `tests/test_dominio_dos_riscos.py` | 1 · arquitetura | 1 · arquitetura | 1 · arquitetura |
| [Front e0a2bd8](https://github.com/LucioFlavioRosa/front-reputacional/commit/e0a2bd81ba7850c37fcf20da1b1a5593920e1ce1) · perfil TypeScript, Vitest em `src/dominio` com LCOV | 1 · testes e arquitetura | 1 · testes e arquitetura | 1 · testes e arquitetura |

Em ambos os projetos, **só o campo `kit_version` mudou** durante a atualização.
A reversão restaurou os JSONs originais byte a byte e retirou o comando novo
`quality-history`. Os status vermelhos registram problemas de adoção presentes em
ambas as versões. Os perfis exigem contratos de importação em `[tool.importlinter]`
e regras em `.dependency-cruiser.cjs`, respectivamente.

- Os 11 testes de risco do back passaram. O diff-cover não encontrou linhas
  mensuráveis nessa mudança de apresentação. Esse resultado não demonstra cobertura
  do comportamento alterado nem exercita o banco.
- No front, o recorte de domínio deixou o gráfico fora do relatório. O kit contou
  oito linhas em função sem cobertura. Em seguida rodei toda a suíte Vitest com
  `@vitest/coverage-v8@4.1.11`, LCOV e a pasta gerada fora do diff. Foram 2.064
  testes aprovados e 15 pulados em 150 arquivos. A única linha mensurável do diff
  teve cobertura. O perfil completo então bloqueou só em arquitetura. Os dois cálculos
  usam denominadores diferentes. O front permaneceu restrito à cópia local.

### Ensaio adicional com arquitetura

Repeti os perfis com a candidata e Node 22 em cópias descartáveis. Defini uma
regra por projeto para verificar se o perfil funciona quando há contrato. As regras
servem apenas a este ensaio e precisam de revisão pelos responsáveis antes da adoção.

| Perfil | Contrato temporário | Resultado |
|---|---|---|
| Python | `.importlinter` proíbe dependência de `app.dominio` para `app.api` | Um contrato respeitado. Saída 0 com a mesma suíte de 11 testes, docstrings opcionais desligadas e o limite de cobertura já descrito |
| TypeScript | `.dependency-cruiser.cjs` proíbe dependências de `src/dominio` para `src/graficos` ou `src/componentes`, considerando os aliases de `tsconfig.app.json` | 396 módulos e 1.873 dependências analisados. Saída 0 com a suíte Vitest completa |

A validação local da suíte do kit também identificou uma dependência indevida
da configuração global do Git ao montar o teste de Git LFS. O cenário passou a
isolar essa configuração para testar o atributo do ponteiro sintético. O ensaio
não faz transferência de arquivos para um servidor LFS.

### GitHub de ponta a ponta

O [PR 178 do back](https://github.com/LucioFlavioRosa/back-reputacional/pull/178)
é um rascunho de teste sem merge. Ele acrescenta configuração e workflow de piloto,
preservando o CI original. A [execução 52035860110](https://github.com/LucioFlavioRosa/back-reputacional/actions/runs/52035860110)
passou nos três jobs. Baixei e conferi os três arquivos `quality-gates.json`.
Todos tinham esquema 1, versão `1.0.0rc1`, HEAD `08c6c64d50c6e29b0373a391a250e34cd83f2ea4`
e nenhum bloco de IA.

| Job | Caminho | Resultado conferido |
|---|---|---|
| `piloto / gates` | Workflow reutilizável, núcleo sem perfil, suíte de riscos | 0, base `c04ab87`, árvore limpa, testes, duplicação, complexidade e dependências aprovados |
| `controles (violation)` | Mesma Action, teste com falha proposital adicionado apenas no runner | 1, base `c04ab87`, árvore alterada, falha em testes identificada pelo nome |
| `controles (configuration)` | Mesma Action, TOML inválido somente no runner | 2, árvore alterada, erro de configuração antes do cálculo da base, nenhum gate executado |

Os controles aprovam quando ocorre a falha esperada. O teste positivo valida
integração e entrega do artefato, sem alteração de código de negócio. Ele não atesta
que o perfil completo está pronto para virar bloqueio obrigatório.

### Sem IA e sem provedor

A partir do relatório limpo do piloto, rodei o comando estruturado com `--sample`
e um PATH só com Git. Para cada autor, `claude` e `codex`, os riscos leve e normal
sem agravante produziram `skipped` e zero chamadas. O crítico registrou o outro CLI
como `unavailable`, retornou 2 e gravou `incomplete`. Em todos os casos o arquivo de
origem ficou intacto, sem falso parecer de aprovação nem gravação no histórico.
Os [testes do adaptador e do Judge](../gates/tests/test_cross_review.py) também
cobrem indisponibilidade, tempo excedido e respostas inválidas. Encaminhe riscos
graves a uma pessoa quando a revisão estiver incompleta.

## Comparação revisitada com a Uber

O [artigo técnico do uReview](https://www.uber.com/us/en/blog/ureview/) descreve um
sistema em seis monorepositórios. A Uber informa cobertura acima de 90% das alterações,
cerca de 75% de utilidade entre quem interage, aproximadamente 65% de comentários
atendidos e mediana de quatro minutos. O texto usa períodos diferentes para o mesmo
volume de alterações. Evitei projetar volume, horas economizadas e custo para o kit.

| Dimensão | uReview, segundo a Uber | Kit na candidata | Decisão para o piloto |
|---|---|---|---|
| Seleção e contexto | Exclui alvos de baixo sinal e traz contexto estrutural próximo | Gates incrementais e revisão por risco, diff com oito linhas de contexto, especificação e diagnósticos | Manter o recorte de risco e investigar omissões por falta de contexto antes de ampliá-lo |
| Especialização | Assistentes para lógica, práticas internas e segurança de aplicação | [Skills de entrega](../skills/kit/README.md), regras e especificação, auditoria sob demanda e revisão de lógica | A categoria de segurança de um achado não equivale a um especialista continuamente avaliado |
| Validação | Segundo modelo atribui confiança com limites por assistente, linguagem e categoria | Judge seletivo, simulação sem a hipótese e motivo por decisão | Preservar as decisões originais e exigir análise humana de divergências graves. Confiança ainda sem calibração empírica |
| Ruído | Similaridade semântica e supressão de categorias com baixa utilidade histórica | Agrupa arquivo, linha, categoria e evidência iguais. Compara com o diagnóstico do gate e preserva severidade | Medir paráfrases duplicadas antes de adicionar outro modelo ou ocultar uma categoria |
| Entrega e aprendizado | Comentário inline, voto e telemetria centralizada | Plano, publicação e respostas por achado, SQLite no clone | Manter a publicação explícita e registrar taxa de resposta junto da utilidade |
| Resolução | Cinco novas análises no commit final estimam se o apontamento desapareceu | Campo explícito `resolvido` e reprodução opcional de um defeito em dois commits | Informar quantos responderam. Ausência de resposta fica desconhecida. Reprodução não confirma a correção no commit final |
| Validação empírica | Casos anotados, medição em produção e seleção periódica de modelos | Capturas versionadas e comparador de regressões, concentrados em casos sintéticos | Avaliar as duas direções Claude/Codex nos mesmos casos antes de preferir um revisor |

A combinação de modelos vencedora na avaliação interna da Uber vale para aquele
conjunto. A arquitetura do kit permite preservar o fluxo diário com as duas ferramentas
já escolhidas. A prevenção com [CodeGraph e jscpd](antes-da-escrita.md) e os testes
executáveis de regressão complementam a revisão. O artigo não mede essas capacidades
em condições comparáveis.

Duas referências ajudam a interpretar os dados. O [Google, no capítulo de análise
estática](https://abseil.io/resources/swe-book/html/ch20.html), discute o custo de
alertas tecnicamente válidos que não geram ação útil. Por isso, utilidade, falso positivo
e resolução são perguntas separadas. A [Meta, em JiTTesting](https://engineering.fb.com/2026/10/29/security/catching-bugs-before-they-land-jittestings-human-on-the-loop-approach-at-full-scale/),
descreve testes direcionados à mudança e triagem dos resultados. Para o kit, vale
exigir um exemplo reproduzível nos casos elegíveis e revisar a regra esperada.

## Qualidade medida e o que falta medir

O [conjunto principal](../benchmarks/cases.json) tem 30 casos sintéticos, sendo
8 de desenvolvimento, 10 de regressão e 12 reservados. Os 12 incluem 8 exemplos
Python e 4 TypeScript em cálculo, estado, contrato e coleções. Há 8 defeitos,
4 deles críticos, e 4 mudanças corretas. Os [4 casos adicionais](../benchmarks/filter_cases.json)
são um conjunto separado. A proposta inicial de 100 casos ainda está em aberto.

| Experimento | Acertos, falsos positivos e omissões | Leitura |
|---|---|---|
| Reprodução da [captura original](../benchmarks/reference.json) | 7, 0 e 1, com 4/4 críticos | Precisão 100%, recall 87,5%, F1 93,3%. Havia 8 acertos antes da decisão final |
| [Reprocessamento das mesmas respostas](../gates/tests/test_review_filters.py) | 8, 0 e 0 | Recuperou o caso 28. A variação com ruído artificial também retirou 24 candidatos adicionados no teste. Não houve nova consulta a modelo |
| [Comparação de duas capturas](historico.md#calibração-mensal) em quatro casos | 2, 0 e 0 em cada uma | Dois críticos e duas mudanças corretas, sem regressão observada |

As capturas usam Codex nos dois papéis. Na etapa 9 executei a reprodução offline,
os testes de filtros e a comparação. Os dados são pequenos, já conhecidos e medidos
contra marcações por localização e termos esperados. **100% de precisão entre sete
achados confirmados não pode ser comparado aos 75% de utilidade da Uber.** Tampouco
é possível estimar sensibilidade em produção com quatro críticos conhecidos.

Para reproduzir os resultados na raiz do kit com o pacote instalado, execute

```bash
quality-benchmark run
python -m pytest -q gates/tests/test_review_filters.py
quality-history compare benchmarks/filter_cases.json benchmarks/filter_reference.json benchmarks/calibration_check.json
```

## Operação recomendada e decisão de lançamento

1. **Em cada entrega**, rode os gates. Se autorizado, ative [revisão cruzada](revisao-cruzada.md)
   no risco crítico ou no normal com achado grave ou divergência. O outro CLI revisa.
   O Judge só recebe candidatos selecionados. Inspecione o plano antes de publicar.
2. **Na semana**, consulte `quality-history report --days 7` no clone em que as
   revisões são feitas. Verifique falhas, volume, comentários e respostas. O piloto
   técnico com `--sample` produziu zero registros de uso real, como esperado.
3. **No mês**, rode `quality-history report --days 30`. Confira as taxas por campo
   com seus denominadores. O histórico não conhece os PRs em que ninguém chamou o
   kit. Para medir alcance, conte também os PRs elegíveis e os revisados na plataforma.
   O tempo local de revisão não inclui fila de CI, aprovação ou publicação.
4. **Ao mudar modelo, prompt, regra ou filtro**, ou diante de aumento de erros,
   compare uma variável por vez em casos ainda inéditos. O benchmark ao vivo usa
   cota dos provedores. Ele não roda automaticamente nas revisões.

Como referência exploratória, acompanhar precisão e recall crítico de pelo menos
80%, utilidade de 70% entre votantes, resolução de 50% entre respostas ao campo,
duplicação de até 5% e mediana de até oito minutos. Informar a taxa de resposta e
os casos perdidos ao lado desses números. Os resultados offline permitem iniciar
o piloto. Ainda não há amostra operacional para declarar essas metas atingidas.

**Antes de recomendar adoção ampla**, validar Claude autenticado nos dois sentidos,
incluir defeitos reais anonimizados e negativos difíceis, medir omissões também em
PRs sem comentário e colher feedback de pessoas. Nos ambientes que usarem Azure ou
repositórios privados, repetir a validação real de permissões, relatórios e comentários.
Para cada consumidor, declarar os contratos de arquitetura e testar o CI completo
antes de tornar o check obrigatório. A publicação de v1 é uma decisão separada.
