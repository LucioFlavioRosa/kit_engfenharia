# Roadmap do kit de engenharia até a v2.0

A [auditoria da v1](auditoria-ureview.md) é o ponto de partida. A candidata
`1.3.0rc2` inclui as etapas 10, 11 e 12. **Próxima entrega 13 — seleção por risco.**
A linha estável permanece na v1.0.0.

## Objetivo e critérios comuns

Melhorar a qualidade da revisão com Claude Code e Codex, mantendo a operação por projeto, sem frontend, backend central, serviço vetorial ou banco adicional. Reaproveitar o histórico local. Cada nova capacidade deve ser modular, opcional, auditável e avaliada com casos positivos e negativos. Medir custo, duração, omissões e falsos positivos. Não executar o benchmark automaticamente em PRs de consumidores. O parecer da IA continua consultivo.

As versões representam objetivos de planejamento. A publicação de tags é uma decisão separada. A sequência pode antecipar a etapa 18 quando os revisores especializados já estiverem em uso.

| Feito | Etapa | Versão sugerida | Entrega | Evidência esperada |
|---|---|---|---|---|
| [x] | 10 | v1.1.0 | [Deduplicação semântica](deduplicacao-semantica.md) na candidata 1.1.0rc1 | Paráfrases consolidadas, evidências preservadas, maior gravidade mantida, problemas distintos separados e chamadas medidas |
| [x] | 11 | v1.2.0 | [Arquitetura de revisores especializados](revisores.md) na candidata 1.2.0rc1 | Registro modular com responsabilidades, entradas, critérios de ativação, saídas e testes próprios |
| [x] | 12 | v1.3.0 | [Especialistas (9 de 9)](especialistas.md) | Entregas 12.1 a 12.9 com casos por domínio e medição do ganho adicional |
| [ ] | 13 | v1.4.0 | Seleção por risco | Ativar apenas os revisores relevantes conforme arquivos, alteração, política do projeto e risco. Registrar decisões e consumo |
| [ ] | 14 | v1.5.0 | Benchmark de 100 casos | Separar desenvolvimento, regressão e avaliação inédita. Reservar exemplos específicos para os especialistas |
| [ ] | 15 | v1.6.0 | Calibração por especialista | Comparar precisão, recall, falsos positivos, custo, latência e defeitos exclusivos em amostras equivalentes |
| [ ] | 16 | v1.7.0 | Contexto entre arquivos | Usar CodeGraph para localizar chamadores, contratos e testes impactados, limitando volume de contexto |
| [ ] | 17 | v1.8.0 | Verificação de correções | Reavaliar achados em novo commit, priorizar testes reproduzíveis e distinguir resolvido, pendente e inconclusivo |
| [ ] | 18 | v1.9.0 | Relatório consolidado no PR | Mostrar risco, autor e revisor, gates, cobertura, achados por especialista, duplicatas, correções verificadas, pendências, tempo e consumo |
| [ ] | 19 | v2.0.0 | Estabilização e auditoria | Revalidar consumidores, reversão, compatibilidade, custos, indisponibilidade, regressões e comparação com o uReview. Reavaliar maturidade |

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

Os nove módulos têm instruções, contexto, categorias, testes e métricas por domínio. A ativação atual exige uma escolha explícita e uma especificação. A etapa 13 tratará da seleção automática.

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

Exemplos de seleção a validar com os consumidores. Uma mudança de texto pode dispensar especialistas adicionais. Para React, avaliar testes. Para SQL, integridade e desempenho. Para endpoints, contratos, segurança e testes. Para pagamentos, lógica, integridade e segurança. Para prompts, engenharia de IA. Para infraestrutura, arquitetura e revisão defensiva.

## Etapas 14 a 19 — medição e evolução

O ponto de partida tem 30 casos principais e 4 adicionais. A proposta de 100 casos inclui 20 bugs funcionais, 15 de autorização e segurança, 15 de integridade, 10 de arquitetura, 10 de testes, 20 mudanças corretas e 10 falsos positivos históricos. Pares para deduplicação complementam a avaliação e não contam como defeitos novos. Avaliar ganho por especialista em relação ao fluxo anterior e levar em conta o tamanho da amostra.

Fluxo pretendido — planejamento e especificação → CodeGraph e prevenção → TDD e implementação → gates → seleção por risco → contexto e revisão especializada → deduplicação → Judge seletivo → reprodução quando aplicável → correções e nova verificação → relatório no PR → decisão humana → histórico e feedback locais.

O relatório da etapa 18 deve distinguir achados originais de consolidados,
correção comprovada de resolução declarada, indisponibilidade de dispensa e
custo estimado de medição ausente.
