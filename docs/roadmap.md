# Roadmap do kit de engenharia até a v2.0

A [auditoria da v1](auditoria-ureview.md) é o ponto de partida. A candidata
`2.0.0rc1` inclui as etapas 10 a 19. Veja a [auditoria da candidata](auditoria-v2.md).
A [continuação do roadmap](roadmap-adocao.md) cobre as etapas 20 a 25 na `2.0.0rc2`.
A [versão estável 2.0.0](inicio-rapido.md) reúne as etapas 10 a 25 e preserva as linhas v0 e v1.

## Objetivo e critérios comuns

Melhorar a qualidade da revisão com Claude Code e Codex, mantendo a operação por projeto, sem frontend, backend central, serviço vetorial ou banco adicional. Reaproveitar o histórico local. Cada nova capacidade deve ser modular, opcional, auditável e avaliada com casos positivos e negativos. Medir custo, duração, omissões e falsos positivos. Não executar o benchmark automaticamente em PRs de consumidores. O parecer da IA continua consultivo.

As versões representam objetivos de planejamento. A publicação de tags é uma decisão separada. A sequência pode antecipar a etapa 18 quando os revisores especializados já estiverem em uso.

| Feito | Etapa | Versão sugerida | Entrega | Evidência esperada |
|---|---|---|---|---|
| [x] | 10 | v1.1.0 | [Deduplicação semântica](deduplicacao-semantica.md) na candidata 1.1.0rc1 | Paráfrases consolidadas, evidências preservadas, maior gravidade mantida, problemas distintos separados e chamadas medidas |
| [x] | 11 | v1.2.0 | [Arquitetura de revisores especializados](revisores.md) na candidata 1.2.0rc1 | Registro modular com responsabilidades, entradas, critérios de ativação, saídas e testes próprios |
| [x] | 12 | v1.3.0 | [Especialistas (9 de 9)](especialistas.md) | Entregas 12.1 a 12.9 com casos por domínio e medição do ganho adicional |
| [x] | 13 | v1.4.0 | [Seleção por risco](selecao-por-risco.md) | Seleção local por arquivos, linhas alteradas, política e risco. Prévia, motivos e consumo por modo |
| [x] | 14 | v1.5.0 | Benchmark de 100 casos | Separar desenvolvimento, regressão e avaliação inédita. Reservar exemplos específicos para os especialistas |
| [x] | 15 | v1.6.0 | Calibração por especialista | Comparar precisão, recall, falsos positivos, custo, latência e defeitos exclusivos em amostras equivalentes |
| [x] | 16 | v1.7.0 | Contexto entre arquivos | Usar CodeGraph para localizar chamadores, contratos e testes impactados, limitando volume de contexto |
| [x] | 17 | v1.8.0 | Verificação de correções | Reavaliar achados em novo commit, priorizar testes reproduzíveis e distinguir resolvido, pendente e inconclusivo |
| [x] | 18 | v1.9.0 | Relatório consolidado no PR | Mostrar risco, autor e revisor, gates, cobertura, achados por especialista, duplicatas, correções verificadas, pendências, tempo e consumo |
| [x] | 19 | v2.0.0 | Estabilização e auditoria | Revalidar consumidores, reversão, compatibilidade, custos, indisponibilidade, regressões e comparação com o uReview. Reavaliar maturidade |

## Etapa 10 — critérios de aceitação

1. Manter o filtro exato da v1. Selecionar candidatos próximos no código e avaliar o significado das evidências com os provedores existentes.
2. Distinguir causa, efeito e correção. Dois alertas sobre cobrança duplicada podem ter a mesma causa. Cobrança duplicada e notificação duplicada podem exigir correções diferentes.
3. Testar em observação antes de habilitar a consolidação em um projeto. Preservar todos os IDs e evidências originais, a gravidade mais alta e os vínculos com o achado mantido.
4. Evitar agrupamentos por semelhança superficial, transitividade ou mascaramento de segredos. Na dúvida ou indisponibilidade, manter avaliações individuais.
5. Medir o custo da comparação e as avaliações evitadas. A vantagem depende dos achados do PR. Usar dados sintéticos no piloto e não enviar código de clientes em testes.

## Etapa 11 — arquitetura entregue

O [registro](revisores.md) inclui o revisor geral, contratos de entrada e saída,
requisitos de ativação, rastreamento de origem e consumo por módulo. A revisão
continua usando apenas o generalista por padrão. Os testes combinam módulos sintéticos nos
dois sentidos de revisão e nos três modos de deduplicação. A etapa 12 mediu o ganho e o custo incremental de cada especialista frente ao generalista.

## Etapas 12 e 13 — papéis e ativação

Os nove módulos têm instruções, contexto, categorias, testes e métricas por domínio. O projeto define quais perfis ficam fixos e quais podem ser escolhidos pelo kit. Os especialistas exigem especificação.

| Subetapa | Especialista | Foco |
|---|---|---|
| 12.1 | [Lógica](especialista-logica.md) · entregue na 1.3.0rc1 | Regras de negócio, condições de contorno e estados |
| 12.2 | [Integridade de dados](especialistas.md#integridade-de-dados) · entregue na 1.3.0rc2 | Transações, concorrência e idempotência |
| 12.3 | [Segurança](especialistas.md#segurança) · entregue na 1.3.0rc2 | Autorização, permissões e proteção de dados |
| 12.4 | [Contratos](especialistas.md#contratos) · entregue na 1.3.0rc2 | Compatibilidade de APIs e integrações |
| 12.5 | [Testes](especialistas.md#testes) · entregue na 1.3.0rc2 | Comportamentos sem cobertura e qualidade das asserções |
| 12.6 | [Arquitetura](especialistas.md#arquitetura) · entregue na 1.3.0rc2 | Responsabilidades, dependências e ADRs |
| 12.7 | [Performance](especialistas.md#performance) · entregue na 1.3.0rc2 | Consultas e consumo de recursos |
| 12.8 | [Observabilidade](especialistas.md#observabilidade) · entregue na 1.3.0rc2 | Logs, métricas e rastreabilidade |
| 12.9 | [Engenharia de IA](especialistas.md#engenharia-de-ia) · entregue na 1.3.0rc2 | Prompts, avaliações e comportamento dos agentes |

Na [comparação da etapa 12.1](especialista-logica.md#comparação-inicial), o generalista encontrou as oito regressões da amostra de 16 casos. O especialista não acrescentou defeitos exclusivos. O agrupamento semântico eliminou oito relatos repetidos e reduziu o total de chamadas da dupla de 64 para 56, acima das 32 do generalista. Manter a ativação opcional e buscar casos mais difíceis antes de recomendar o uso recorrente.

A [comparação das etapas 12.2 a 12.9](especialistas.md#comparação-por-domínio) cobre 32 casos sintéticos. As métricas mostram a contribuição e o consumo de cada dupla em relação ao generalista.

A [etapa 13](selecao-por-risco.md) preserva o generalista por padrão e a lista manual. A seleção automática é opcional. No [ensaio de regressão](selecao-por-risco.md#comparação-com-a-etapa-12) de 48 casos, manteve 20 confirmações distintas com 169 chamadas frente a 192 da escolha manual de um especialista por caso. Em 13 mudanças não identificou o domínio. A [etapa 14](benchmark-v2.md) acrescentou uma reserva e alterações em múltiplos arquivos.

## Etapas 14 a 19 — entregas

- **14 e 15** — [Base de 100 casos e calibração](benchmark-v2.md). Três partições e três modos comparáveis. Na reserva, 16 confirmações no generalista, 18 na escolha manual e 17 na automática, de 23 defeitos previstos. A seleção por risco permanece opcional.
- **16** — [Contexto local](fluxo-v2.md#1-incluir-contexto-de-outros-arquivos). Diretórios e volume definidos pelo projeto. O diff continua disponível quando falta o índice.
- **17** — [Verificação de correções](fluxo-v2.md#2-verificar-se-uma-correção-funciona). O mesmo teste é repetido na base, na mudança e na correção. Sem prova suficiente o resultado é inconclusivo.
- **18** — [Resumo de PR](fluxo-v2.md#3-conferir-o-resumo-antes-de-publicar). Prévia local e publicação explícita. Separa achados originais, duplicatas, confirmações, declarações de resolução e evidência reproduzível.
- **19** — [Estabilização e auditoria](auditoria-v2.md). Compatibilidade, reversão, limitações dos testes e comparação com o uReview.

A adoção em cada projeto e a publicação de uma tag estável são decisões independentes.
