# Refinamento da v2.1.0rc6

A [medição da rc5](resultado-rc5.md) revelou três problemas diferentes. A revisão encontrou defeitos que a verificação independente deixou inconclusivos. A avaliação também confundiu defeitos distintos com repetições. Esta candidata permite conferir cada etapa separadamente.

## Três correções

| Entrega | Mudança implementada | Como verificar |
|---|---|---|
| Evidência por função | No protocolo experimental 4, o cenário inclui escopo, nome da função, argumentos tipados em ordem e eventual retorno simulado. Análise estática tem nome vazio e listas vazias. | Misturar os escopos, inverter a ordem e usar nomes diferentes com entradas iguais. Recusar um cenário ausente, duplicado ou contraditório. Medir a falha de permissão de `multi-07` separadamente da outra regra. |
| Funções como argumentos | Uma referência `callback` carrega somente um nome simples ou qualificado. O kit não importa nem executa a referência. A ordem das chamadas é representada por uma lista. | Distinguir texto e referência, recusar expressões e verificar a troca de `save` e `commit`. Uma entrada incerta de outra função não deve impedir a conferência do cálculo em `multi-09`. A incerteza na própria função continua impedindo a confirmação. |
| Pontuação por defeito | Cada hipótese tem causa, exemplo e impacto. Quando os termos de mais de um defeito aparecem na mesma posição, a versão 2 procura uma causa única ou um exemplo inequívoco. | Pontuar no máximo um defeito por relato. Conservar a ambiguidade quando a prova não separa as causas. Reaplicar os dois avaliadores às mesmas capturas, incluindo `multi-01`, `multi-03`, `multi-06` e `multi-08`. |

Na pontuação, um relato na linha seguinte pode ser repetição de uma causa já identificada. A regra se limita a código Python com vários defeitos esperados. Ela verifica a árvore sintática, a atribuição simples e o retorno imediato que lê a variável. Também exige menção à variável, evidência compartilhada ou o mesmo par observado e esperado, e uma única causa compatível. A regra só classifica relatos no benchmark. Ela não oculta observações na revisão do projeto. Casos ambíguos ficam para conferência humana.

O gabarito, os termos, a divisão dos casos e o placar publicado da rc5 foram preservados. A função `benchmark_metrics.match(..., version=1)` permite auditar a classificação antiga. Os novos campos do protocolo 4 alteram o contrato de captura. Cada versão deve ler suas próprias respostas antes de comparar as pontuações.

## Plano de validação

1. Reproduzir as falhas em testes isolados antes de alterar a implementação. Executar os testes de regressão, os contratos do Promptfoo e o replay dos 125 casos históricos.
2. Congelar prompts e implementação. Rodar 25 mudanças sintéticas duas vezes, com Codex revisando Claude e Claude revisando Codex em ambas. Cada execução tem 29 defeitos, dos quais sete são críticos, e sete controles sem defeito. Comparar cinco modos com reutilização de respostas idênticas dentro de cada execução.
3. Conferir detecções, confirmações por defeito, perdas críticas, repetições, ambiguidades, controles, tempo e chamadas. Reproduzir integralmente as quatro execuções sem novas chamadas. Isolar a mudança de avaliador aplicando as pontuações 1 e 2 a ambas as candidatas.
4. Validar montagem dos pacotes, instalação, adulteração, atualização e reversão locais. Exportar fontes e evidências sanitizadas com SHA-256. Seguir o [roteiro de Windows](validacao-rc6.md) depois da medição no Mac.

## Critérios de decisão

O protocolo 3 permanece padrão. Seleção progressiva, deduplicação semântica e repetição de formato continuam opcionais. O benchmark não entra no fluxo de cada PR. As metas [definidas na rc5](roadmap-rc5.md) exigem preservar detecções, confirmações e precisão, sem omissões críticas ou ambiguidades. Em cada direção e rodada, a redução frente ao automático deve atingir 30% nas chamadas, 25% na mediana de tempo e 70% nas repetições ao mesmo tempo.

Os 25 casos já serviram ao diagnóstico. São regressões conhecidas, inclusive os quatro antes reservados. A adoção exige casos inéditos, uma decisão humana e a validação em projetos autorizados prevista no [plano de ambientes](roadmap-ambientes.md). A preparação da candidata é local. A homologação inclui Windows nativo e CI hospedado antes de uma decisão sobre publicação.

## Fechamento no Mac

As três alterações foram implementadas e as quatro execuções completas foram reproduzidas sem novas chamadas. No automático, as confirmações passaram de 95 para 114 em 116 oportunidades, com 28 de 28 confirmações críticas. Os 28 controles permaneceram limpos. A decisão é manter o padrão atual. O [relatório da rc6](resultado-rc6.md) separa os efeitos da pontuação, as omissões, as chamadas e os tempos.

Antes de mudar o gabarito, revisar a atribuição e o retorno imediato de `multi-04`. O placar oficial preserva as duas omissões e os seis relatos excedentes do automático. Registrar também a ambiguidade residual de `multi-01` e avaliar separadamente as duas combinações de organização e permissão em `multi-07`. Validar eventuais ajustes primeiro em exemplos inéditos e publicar o resultado anterior ao lado da nova pontuação. Windows e CI hospedado continuam pendentes.

A homologação no Windows encontrou problemas na distribuição e nos testes de caminhos. A continuação está no [roadmap da rc7](roadmap-rc7.md).
