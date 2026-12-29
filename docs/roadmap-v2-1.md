# Roadmap de validação e seleção para a v2.1

A [preparação da 2.1.0](versao-2.1.0.md) reúne as melhorias das candidatas e mantém o protocolo 3 como padrão.
A [homologação da rc7](resultado-rc7.md) encerrou a etapa 28.18 com a validação nativa do Windows e as 11 verificações do PR.
A medição de 30 dias e a avaliação do [piloto de ambientes](roadmap-ambientes.md) dependem de uso autorizado.
O [roadmap de adoção](roadmap-adocao.md) documenta o ponto de partida na 2.0.0.

| Etapa | Situação | Entrega e critério |
|---|---|---|
| 26 | Implementada na candidata | O Judge e a leitura independente usam a mesma definição do resultado. Preservar incerteza, reproduzir a v2 e medir defeitos e controles novos. |
| 27 | Implementada na candidata | Selecionar especialistas por mudanças locais, respeitar risco e permissões, evitar verificações repetidas e medir a contribuição efetiva por perfil. |
| 27.1 | Implementada e medida | Reproduzir 112 casos em três modos e medir cinco modos nos 13 casos novos, incluindo segunda revisão geral e deduplicação. |
| 27.2 | Implementada e medida | Medir contribuição exclusiva de cada um dos nove especialistas, alertas extras, omissões, repetições, chamadas, tokens e tempo por papel. |
| 27.3 | Implementada, opcional | Ouvir o generalista primeiro e decidir por evidência. Preservar risco, contestações, perfis fixos e permissões. |
| 27.4 | Implementada e medida | Evitar repetir o voto para a mesma ocorrência na mesma revisão. Registrar a dispensa do especialista e conservar as evidências. |
| 27.5 | Executada na rc3 | Windows, cinco modos, duas direções reais. O generalista detectou 9/9 em ambas e confirmou 5/9 com Claude julgando e 9/9 com Codex julgando. |
| 27.6 | Auditoria executada, padrão preservado | Comparar qualidade e consumo caso a caso com a seleção automática. Metas de chamadas e repetições ainda não atingidas nos dois bancos mais recentes. |
| 27.7 a 27.9 | Implementadas na rc4 | Avaliador por defeito, 12 casos adicionais, comparação por rodada e orçamento. Ver [medições posteriores](resultado-rc6.md). |
| 28 | Validada no escopo da rc7 | [Resultados dos dois sentidos](resultado-rc6.md) e [compatibilidade](resultado-rc7.md). O [ensaio original do Windows](#28-ensaio-no-windows-e-próximos-testes) permanece como referência. |
| 28.5 a 28.9 | Implementadas na rc4 | Prontidão, plano de testes TypeScript, contrato tipado opcional, recuperação limitada e validação integrada. Ver [critérios](roadmap-refinamento.md). |
| 28.10 a 28.11 | Implementadas | [Detecção do Claude Code no Mac e revalidação dos pacotes](roadmap-rc5.md). |
| 28.12 a 28.18 | Homologadas na rc7 | [Roteiro, resultados e limites do ensaio](roadmap-rc7.md). |
| 29 | Instrumentação disponível | Durante 30 dias, medir uso e utilidade nos projetos autorizados. Separar PRs elegíveis, revisados e sem alertas. Registrar taxa de resposta, utilidade entre os avaliados, falsos positivos, resolução, tempo e consumo. Amostrar PRs silenciosos para procurar omissões. |

## Como usar no dia a dia

Os gates continuam independentes de IA. A revisão cruzada continua opcional.
A prévia de `quality-gates review` só lê os dados locais. Para o uso inicial,
mantenha o generalista e autorize perfis conforme o risco do projeto. No ensaio
abaixo, o generalista da candidata confirmou os mesmos defeitos que o conjunto
automático, com menos chamadas. Os especialistas podem trazer outra evidência
para a decisão. O ensaio ainda não demonstrou ganho exclusivo de cobertura
para a candidata.

### Reprodução histórica da rc2 e da rc3

Para testar a rc3 local, instale o checkout completo em um ambiente virtual isolado com `python -m pip install ./gates`. A instalação abaixo fixa a **rc2** publicada e não contém o experimento.

```bash
python -m pip install "quality-gates @ git+https://github.com/LucioFlavioRosa/kit_engfenharia@b7fd918097363081ef89a52b497ac9c1b9ebf9e1#subdirectory=gates"
python -m pip check
quality-gates doctor
```

Execute o diagnóstico no consumidor. O commit acima identifica o pacote e a
Action da rc2. Para uso estável siga o [primeiro uso](inicio-rapido.md).
Publicar `v2.1.0` e mover `v2` requer uma decisão de lançamento separada.

## 26. Julgamento e leitura independente

O [Judge](../gates/quality_gates/logic_review.py) confronta a hipótese com
a especificação e o código novo. A segunda leitura recebe `NEW`, especificação,
localização e eventual contexto relacionado. Ela não recebe a hipótese, o voto,
o valor esperado do primeiro parecer nem o código antigo. As instruções definem
como representar objetos inteiros, propriedades, caminhos de import e testes.

A [comparação](../gates/quality_gates/review_filters.py) reconhece objetos e
listas com diferenças de formatação e coleções simples com aspas simples.
Mantém tipos, ordem de listas e grafia numérica. Não executa expressões.
Uma confirmação sem diferença demonstrada, uma resposta `?`, dados
mascarados ou leituras divergentes deixam a decisão inconclusiva.
Uma simulação do modelo continua sujeita a erro.

## 27. Seleção e custo

A [seleção versão 2](selecao-por-risco.md) detecta trocas de origem de import,
guardas de acesso, limites, ordem de sobreposição de dados e outras alterações
locais. Preserva lista aprovada, seleção manual e dispensas por risco. O
[reaproveitamento da leitura independente](revisao-cruzada.md) ocorre só para
hipóteses elegíveis e equivalentes nos campos auditados, dentro da mesma
revisão. Cada hipótese elegível continua tendo voto próprio do Judge.

### Etapas 27.1 a 27.6 · Decisão de 28/12/2026

O [relatório do experimento](revisao-progressiva.md) compara as mesmas
entradas com cada estratégia. Nos 12 casos que motivaram a mudança, o modo
progressivo preservou 8/8 acertos e um alerta extra, com 53 → 44 chamadas,
7 → 3 confirmações repetidas e mediana de 30,7 → 19,9 s. Nos 13 novos
casos com Codex, preservou 9/9 acertos e nenhum alerta extra, com 57 → 49
chamadas, 9 → 5 repetições e mediana de 34,7 → 23,0 s.

Mantemos `progressive = false`. Para reconsiderar a decisão exigimos
outra amostra, o [ensaio cruzado real](revisao-progressiva.md#validar-com-claude-e-codex)
e o atendimento conjunto dos critérios de precisão, detecção, tempo,
chamadas e repetições. Nenhum benchmark entra no fluxo diário.

O pacote e a Action da rc3 têm como referência histórica
`133ab7f53e9aaef35d6b99cd77664d4a1b0c7fa3`. O workflow desta branch
depende de publicar esse commit antes de usá-lo no GitHub. As tags existentes
permanecem intactas.

## Resultado pareado com Codex na rc1

O ensaio usa risco crítico. `Auto` inclui o generalista e os perfis escolhidos
entre os nove autorizados. Uma confirmação válida conta uma vez por defeito.
A coluna `Extras` conta alertas fora do gabarito. `Cópias` conta confirmações
adicionais do mesmo defeito. `Mediana` soma os tempos gravados de chamadas
por caso e toma a mediana. Não é latência garantida para PRs reais.

| Banco | Modo | Detectados | Extras | Cópias | Precisão | Cobertura | Chamadas | Mediana |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 27 conhecidos | Geral 2.0 | 16/23 | 2 | 0 | 88,9% | 69,6% | 77 | 18,3 s |
| 27 conhecidos | Geral 2.1 | 23/23 | 2 | 0 | 92,0% | 100% | 77 | 16,9 s |
| 27 conhecidos | Auto 2.0 | 17/23 | 4 | 11 | 81,0% | 73,9% | 143 | 36,2 s |
| 27 conhecidos | Auto 2.1 | 23/23 | 4 | 21 | 85,2% | 100% | 140 | 34,4 s |
| 12 novos | Geral 2.0 | 4/8 | 0 | 0 | 100% | 50% | 30 | 18,8 s |
| 12 novos | Geral 2.1 | 8/8 | 1 | 0 | 88,9% | 100% | 30 | 17,4 s |
| 12 novos | Auto 2.0 | 4/8 | 0 | 1 | 100% | 50% | 45 | 20,4 s |
| 12 novos | Auto 2.1 | 8/8 | 1 | 7 | 88,9% | 100% | 53 | 30,7 s |

- **Cobertura e risco.** Os dois modos da candidata recuperaram as duas
  omissões críticas da amostra nova. O seletor deixou de pular o perfil
  previsto em seis defeitos conhecidos e cinco novos. A categoria do gabarito
  só entra na pontuação. Com o mesmo revisor geral, a mudança do Judge já
  recuperou as sete omissões conhecidas e as quatro novas.
- **Custo.** A seleção automática reaproveitou 15 leituras nos casos conhecidos
  e 5 nos novos. Nas duas amostras somadas, passou de 188 para 193 chamadas.
  A entrada e a saída de tokens passaram de 1.353.552 e 15.028 para 1.339.151 e
  12.664 nos conhecidos. Nos novos, passaram de 425.348 e 4.455 para 505.324 e
  4.922. Faltam tarifas e identificação do modelo efetivo para estimar dólares.
- **Qualidade dos alertas.** Nos conhecidos, os quatro extras de Auto recaem
  em `v2-049` e `v2-062`, que têm efeitos além do defeito rotulado. A pontuação
  mantém esses extras como falsos positivos. A quantidade de relatos repetidos
  aumentou. O reaproveitamento economiza chamadas, sem ocultar ocorrências.
- **Controle ambíguo.** Em `new-09`, o gabarito tratou `x <= 20` e `x < 21`
  como equivalentes para inteiros. A especificação podia ser lida como
  exigência de rejeitar frações. O revisor citou `20.5`, aceito pelo código
  novo. Mantivemos o alerta no placar. A [contraprova](../evals/v21/clarify.py)
  explicitou que o chamador só fornece inteiros. As quatro condições ficaram
  sem achados. Essa contraprova não integra os 12 casos.

### Contribuição por especialista em Auto 2.1

Cada coluna mostra chamadas de geração do perfil e defeitos que ele confirmou.
Um acerto pode aparecer em mais de um perfil. Os números não são aditivos.

| Perfil | Conhecidos, chamadas / acertos | Novos, chamadas / acertos |
|---|---:|---:|
| Lógica | 1 / 0 | 2 / 1 |
| Integridade dos dados | 7 / 4 | 1 / 0 |
| Segurança | 8 / 7 | 3 / 1 |
| Contratos | 3 / 0 | 1 / 1 |
| Testes | 6 / 4 | 2 / 1 |
| Arquitetura | 4 / 4 | 2 / 1 |
| Desempenho | 1 / 0 | 1 / 1 |
| Observabilidade | 1 / 1 | 1 / 1 |
| Engenharia de IA | 1 / 1 | 1 / 0 |

## Como reproduzir

Na raiz do kit, com as dependências de teste instaladas, estes comandos rodam
offline. O primeiro exibe métricas, pares ganhos e perdidos, chamadas por
papel, tokens, tempo, rotas omitidas e contribuição de cada perfil.
`quality-gates calibrate` continua reproduzindo o banco histórico da v2.

```bash
python evals/v21/compare.py
python evals/v21/clarify.py
python -m pytest gates/tests/test_judge21.py gates/tests/test_routing21.py gates/tests/test_benchmark21.py -q
promptfoo eval -c evals/v21/promptfooconfig.yaml --no-cache --no-write
```

O [comparador](../evals/v21/compare.py) preserva a [reserva v2](../benchmarks/v2/holdout.json),
usa [12 casos sintéticos pré-rotulados](../benchmarks/v21/fresh_cases.json) e
guarda [respostas adicionais](../benchmarks/v21/paired.json) por caso, instrução,
entrada, esquema e ocorrência. Requisições idênticas compartilham a captura entre
condições. Os totais da tabela simulam cada condição isolada. A coleta registrou
161 respostas adicionais, mais duas na contraprova. O CLI Codex usou o modelo
padrão, sem informar seu identificador. As medições históricas e novas ocorreram
em momentos distintos. A amostra pequena e dirigida não estima qualidade em produção.

No Promptfoo, a rodada original teve quatro acertos em cinco. O controle original
permanece em [ambiguous.yaml](../evals/v21/ambiguous.yaml) e falha com a
captura preservada. A suíte com a pré-condição explícita passou nos cinco casos.
Para uma coleta nova, use `python evals/v21/compare.py --live codex --work PASTA --save NOVO.json`.
Isso consome a cota da conta nas chamadas ausentes. Use uma pasta vazia ou
retome a mesma medição. Guarde a referência histórica intacta.

## 28. Ensaio no Windows e próximos testes

**Resultado de 27/12/2026.** O relatório final do piloto com Claude Code comparou
as tags 0.7.14 e 2.0.0 em ambientes isolados no Windows 11 com Python 3.13.
O piloto terminou, mas a validação da candidata continua aberta.
O exemplo de revisão foi sintético. Nenhum código de cliente foi enviado aos
revisores e não houve publicação de branches ou comentários.

| Cenário | 0.7.14 | 2.0.0 | Leitura |
|---|---:|---:|---|
| Instalação | 12 s | 37 s | Uma instalação por versão. |
| Gates do backend | 934 s | 844 s | Mesmos controles ativos aprovados. O tempo da 2.0.0 é da segunda execução. A primeira parou à espera do banco. |
| Gates do frontend | 397 s | 369 s | Inconclusivo em ambas. Node 25 impediu os testes e a verificação de arquitetura. Repetir com Node 22. |

Na 2.0.0, as prévias e o diagnóstico levaram de 2 a 6 s por comando.
Uma reversão manual removeu os 47 arquivos criados pelo instalador na cópia
de teste. Os hashes dos 484 originais permaneceram iguais.

A revisão cruzada precisou de ajuste **apenas na cópia de teste** para localizar
`codex.cmd` e de atualização do Codex de 0.167.0 para 0.180.0.
O resultado vale para essa combinação. Uma execução por sentido não permite
estabelecer versão mínima, ganho de desempenho ou superioridade de um agente.

| Autor e Judge | Revisor | Chamadas | Tempo | Defeito sintético |
|---|---|---:|---:|---|
| Codex | Claude Code | 9 | 90 s | Detectado, com voto inicial favorável e decisão final inconclusiva. |
| Claude Code | Codex | 8 | 72 s | Detectado e confirmado. |

### Achados corrigidos na rc2

O reteste no Windows da rc2 intacta confirmou o defeito e o controle nos dois sentidos. Ficou pendente observar duas entradas na mesma resposta real. Os critérios abaixo documentam o roteiro original. O [refinamento](roadmap-refinamento.md) registra os novos critérios.

| Item | Evidência | Critério de reteste |
|---|---|---|
| 28.1 | O diagnóstico encontra o Codex, mas a revisão não localiza `codex.cmd`. | Verificar o mesmo executável no diagnóstico e na revisão. Testar `.cmd` e `.exe` em caminhos com espaços e acentos. |
| 28.2 | A segunda leitura devolveu `14.0 e 18.0`. A comparação esperava apenas `14.0`. | Associar cada resultado à entrada correspondente. Testar entradas trocadas e ambíguas sem revelar a hipótese à segunda leitura. |
| 28.3 | Uma refatoração de uma linha acionou `full` por sensibilidade. O backend usou `full` por falta de índice. | Explicar a decisão de `quick --plan` e testar mudanças inofensivas e críticas com índice atualizado e ausente. Investigar a classificação sem enfraquecer os controles. |
| 28.4 | O `doctor` não alertou que o Codex 0.167.0 recusava `--no-read-memories`. | Conferir as opções necessárias antes da revisão e distinguir ferramenta ausente, versão incompatível e login pendente. |

Repetir o [roteiro de validação](validacao-claude.md) nas duas direções com
um defeito e um controle sem defeito em pacote oficial corrigido, sem ajustes
locais. Registrar versão, decisões, tempo e chamadas por papel. Separar o
reteste do frontend e a investigação da espera pelo banco da avaliação dos
agentes. A [instrumentação da etapa 29](roadmap-ambientes.md#medição-de-qualidade-em-30-dias) está disponível no piloto local. A medição depende de 30 dias de uso autorizado.

### Evidências da candidata 2.1.0rc2

- **28.1 e 28.4.** O diagnóstico consulta a ajuda local do mesmo executável que a revisão usa. O teste distingue ausência, opção incompatível e falha na consulta, sem assumir login nem uma versão mínima. A matriz de compatibilidade inclui um shim real em diretório com espaço e acento no Windows.
- **28.2.** O protocolo 3 associa cada resultado à lista de argumentos da chamada. A leitura independente não recebe o voto, o exemplo escolhido pelo avaliador ou a hipótese. A comparação conserva tipos e ordem e recusa entradas duplicadas ou trocadas. As capturas das gerações 1 e 2 continuam com os próprios contratos. A comparação de 39 casos acima pertence à rc1.
- **28.3.** O plano indica a categoria da regra e sua origem sem imprimir o código. Com o wheel instalado isoladamente no macOS, Node 22.24.0, Vitest e CodeGraph 1.6.7, uma refatoração sintética de uma linha ao lado de um comentário sobre o autor acionou apenas o teste relacionado. Os sete gates do frontend passaram com 100% de cobertura da alteração após configurar LCOV. A ausência de LCOV bloqueou a primeira execução como previsto.
- **Teste do modelo.** Somente dados sintéticos. Para as quantidades 7 e 9 com preço unitário 3, a implementação incorreta multiplicava por 2. O Codex autenticado confirmou 14 para a primeira entrada e rejeitou a hipótese no controle com a regra correta. Como revisor encontrou um candidato e nenhum no controle. A entrada do avaliador foi simulada. Sem sessão autenticada do Claude, estes resultados não representam uma revisão cruzada real.
- **Regressão offline.** Executar `pytest gates/tests/test_windows28.py` e `promptfoo eval -c evals/v21/promptfoo28.yaml`. Três casos novos e cinco da configuração de referência passaram localmente. Testar com o ambiente real autorizado antes de concluir a etapa. Os exemplos acima não substituem a repetição no projeto original.
