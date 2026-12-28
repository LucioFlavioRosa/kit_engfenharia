# Validação da 2.1.0rc5 no macOS

Base da candidata `c536997961202639d28fef0acf5cd7b28bda5678` · [Roadmap](roadmap-rc5.md) · [Validação no Windows](validacao-rc5.md)

## Decisão

**Manter a rc5 como candidata local para homologação.** As duas correções solicitadas passaram no Mac. A seleção progressiva, a deduplicação semântica e a repetição automática continuam desativadas por padrão. O protocolo 3 continua sendo o padrão. A confirmação de algumas falhas críticas e a medição de achados que cobrem mais de um defeito precisam ser resolvidas antes de recomendar o protocolo experimental para uso geral.

O piloto de 13 mudanças teve todos os nove defeitos confirmados e os quatro controles limpos em todas as execuções. Nos 25 casos completos, o automático confirmou entre 23 e 24 dos 29 defeitos por execução. Os sete controles ficaram sem alertas. As três ocorrências classificadas como falsos positivos no automático ocorreram em mudanças com defeitos reais, uma na reserva de saldo e duas no cálculo de preço. A leitura manual indica consequências de defeitos já relatados fora da linha rotulada.

| Modo | Confirmados de 116 | Críticos confirmados de 28 | Mudanças completas de 72 | Chamadas do modo | Repetições |
|---|---:|---:|---:|---:|---:|
| Generalista | 94 | 21 | 59 | 327 | 0 |
| Automático | 95 | 22 | 59 | 528 | 61 |
| Progressivo | 95 | 22 | 59 | 488 | 41 |
| Duas passagens | 97 | 22 | 60 | 655 | 90 |
| Progressivo com deduplicação | 95 | 22 | 59 | 493 | 27 |

Os denominadores contam as mesmas 29 falhas, sete críticas e 18 mudanças com defeitos nas quatro combinações de direção e rodada. Há 29 defeitos distintos. Os números de chamadas expressam o uso de cada estratégia avaliada separadamente. O automático usou 61,5% mais chamadas que o generalista para recuperar uma única confirmação crítica. O progressivo preservou os totais do automático com redução de 7,6% nas chamadas. Nenhuma das estratégias progressivas atingiu as metas de adoção.

## Correções verificadas

**Retornos simulados.** A rc4 no Mac confirmou oito dos nove defeitos do piloto com o Codex revisando e nove com o Claude revisando. Na rc5, os cinco modos confirmaram os nove nos dois sentidos, em ambas as rodadas. Os quatro controles do piloto ficaram sem alertas. No caso 05 o juiz e o verificador registraram a dependência `get_label` com zero argumentos e o retorno simulado `"read"`. A confirmação do erro foi recuperada sem relaxar a comparação de evidências. A comparação entre versões é observacional, pois os modelos podem variar entre execuções.

**Descoberta do Claude.** O comando não estava no PATH. A versão 2.1.358 do CLI do aplicativo foi selecionada após validação de assinatura. O pacote de ambientes e os gates encontraram o mesmo executável. Em uma cópia sintética com revisão obrigatória, `quality-gates doctor` preservou os gates e retornou 2 por falta de confirmação de sessão. Com `--auth`, identificou os dois logins e retornou 0. A árvore de arquivos permaneceu limpa.

## Comparação dos cinco modos

O primeiro nome indica quem revisou o código, o segundo quem julgou e verificou. Cada linha cobre 25 mudanças, sendo 18 com defeitos e sete controles corretos. Há 29 defeitos rotulados, sete deles críticos. A coluna de mudanças completas conta as que tiveram todos os seus defeitos confirmados. As repetições não aumentam a pontuação. A mediana é a soma das durações das chamadas de cada caso, tomada no caso central.

| Rodada · revisor → juiz | Modo | Detectados de 29 | Confirmados de 29 | Completas de 18 | Críticos perdidos | Falsos positivos | Ambíguos | Repetições | Chamadas | Mediana (s) |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 · Codex → Claude | Generalista | 27 | 23 | 15 | 2 | 0 | 1 | 0 | 81 | 18,6 |
| 1 · Codex → Claude | Automático | 27 | 24 | 15 | 1 | 0 | 1 | 16 | 133 | 32,2 |
| 1 · Codex → Claude | Progressivo | 27 | 24 | 15 | 1 | 0 | 1 | 11 | 123 | 31,0 |
| 1 · Codex → Claude | Duas passagens | 27 | 24 | 15 | 1 | 0 | 2 | 23 | 162 | 37,5 |
| 1 · Codex → Claude | Progressivo com deduplicação | 27 | 24 | 15 | 1 | 0 | 1 | 8 | 124 | 29,8 |
| 1 · Claude → Codex | Generalista | 26 | 24 | 15 | 1 | 2 | 2 | 0 | 86 | 19,5 |
| 1 · Claude → Codex | Automático | 26 | 24 | 15 | 1 | 2 | 3 | 16 | 137 | 36,1 |
| 1 · Claude → Codex | Progressivo | 26 | 24 | 15 | 1 | 2 | 3 | 11 | 127 | 33,2 |
| 1 · Claude → Codex | Duas passagens | 26 | 24 | 15 | 1 | 2 | 4 | 23 | 167 | 38,6 |
| 1 · Claude → Codex | Progressivo com deduplicação | 26 | 24 | 15 | 1 | 2 | 3 | 7 | 129 | 32,2 |
| 2 · Codex → Claude | Generalista | 27 | 24 | 15 | 2 | 0 | 1 | 0 | 80 | 18,6 |
| 2 · Codex → Claude | Automático | 27 | 24 | 15 | 2 | 0 | 1 | 14 | 128 | 31,4 |
| 2 · Codex → Claude | Progressivo | 27 | 24 | 15 | 2 | 0 | 1 | 9 | 118 | 28,0 |
| 2 · Codex → Claude | Duas passagens | 27 | 24 | 15 | 2 | 0 | 2 | 23 | 161 | 36,9 |
| 2 · Codex → Claude | Progressivo com deduplicação | 27 | 24 | 15 | 2 | 0 | 1 | 6 | 120 | 27,2 |
| 2 · Claude → Codex | Generalista | 24 | 23 | 14 | 2 | 1 | 3 | 0 | 80 | 18,9 |
| 2 · Claude → Codex | Automático | 24 | 23 | 14 | 2 | 1 | 5 | 15 | 130 | 35,2 |
| 2 · Claude → Codex | Progressivo | 24 | 23 | 14 | 2 | 1 | 5 | 10 | 120 | 32,8 |
| 2 · Claude → Codex | Duas passagens | 26 | 25 | 15 | 2 | 2 | 5 | 21 | 165 | 38,8 |
| 2 · Claude → Codex | Progressivo com deduplicação | 24 | 23 | 14 | 2 | 1 | 4 | 6 | 120 | 31,6 |

Falsos positivos e ambiguidades na tabela consideram apenas as confirmações. Uma referência a dois defeitos na mesma evidência fica fora dos acertos até avaliação humana. As sugestões descartadas e os resultados inconclusivos constam separadamente na evidência agregada.

## Consistência entre rodadas

| Revisor → juiz | Modo | Rodada 1 | Rodada 2 | Defeitos confirmados só em uma rodada |
|---|---|---|---|---|
| Codex → Claude | Generalista | 23 | 24 | multi-09/d1 |
| Codex → Claude | Automático | 24 | 24 | multi-09/d1, multi-09/d2 |
| Codex → Claude | Progressivo | 24 | 24 | multi-09/d1, multi-09/d2 |
| Codex → Claude | Duas passagens | 24 | 24 | multi-09/d1, multi-09/d2 |
| Codex → Claude | Progressivo com deduplicação | 24 | 24 | multi-09/d1, multi-09/d2 |
| Claude → Codex | Generalista | 24 | 23 | multi-01/d2, multi-03/d1, multi-09/d1 |
| Claude → Codex | Automático | 24 | 23 | multi-01/d2, multi-03/d1, multi-09/d1 |
| Claude → Codex | Progressivo | 24 | 23 | multi-01/d2, multi-03/d1, multi-09/d1 |
| Claude → Codex | Duas passagens | 24 | 25 | multi-03/d1, multi-03/d2, multi-09/d1 |
| Claude → Codex | Progressivo com deduplicação | 24 | 23 | multi-01/d2, multi-03/d1, multi-09/d1 |

## Omissões e ambiguidades

| Rodada · revisor → juiz | Modo | Sem confirmação | Ambiguidade | Falso positivo | Causa de inconclusão |
|---|---|---|---|---|---|
| 1 · Codex → Claude | Generalista | multi-07/d1, multi-07/d2, multi-08/d1, multi-08/d2, multi-09/d1, multi-09/d2 | multi-08 | — | probe/unbound_input (4) |
| 1 · Codex → Claude | Automático | multi-07/d1, multi-07/d2, multi-08/d1, multi-08/d2, multi-09/d1 | multi-08 | — | probe/unbound_input (5) |
| 1 · Codex → Claude | Progressivo | multi-07/d1, multi-07/d2, multi-08/d1, multi-08/d2, multi-09/d1 | multi-08 | — | probe/unbound_input (5) |
| 1 · Codex → Claude | Duas passagens | multi-07/d1, multi-07/d2, multi-08/d1, multi-08/d2, multi-09/d1 | multi-08, multi-08 | — | probe/unbound_input (7) |
| 1 · Codex → Claude | Progressivo com deduplicação | multi-07/d1, multi-07/d2, multi-08/d1, multi-08/d2, multi-09/d1 | multi-08 | — | probe/unbound_input (5) |
| 1 · Claude → Codex | Generalista | multi-03/d2, multi-08/d1, multi-08/d2, multi-09/d1, multi-09/d2 | multi-03, multi-08 | multi-03, multi-06 | judge/unbound_input (1), probe/unbound_input (2) |
| 1 · Claude → Codex | Automático | multi-03/d2, multi-08/d1, multi-08/d2, multi-09/d1, multi-09/d2 | multi-03, multi-03, multi-08 | multi-03, multi-06 | judge/unbound_input (2), probe/unbound_input (3) |
| 1 · Claude → Codex | Progressivo | multi-03/d2, multi-08/d1, multi-08/d2, multi-09/d1, multi-09/d2 | multi-03, multi-03, multi-08 | multi-03, multi-06 | judge/unbound_input (2), probe/unbound_input (3) |
| 1 · Claude → Codex | Duas passagens | multi-03/d2, multi-08/d1, multi-08/d2, multi-09/d1, multi-09/d2 | multi-03, multi-03, multi-08, multi-08 | multi-03, multi-06 | judge/unbound_input (1), probe/unbound_input (5) |
| 1 · Claude → Codex | Progressivo com deduplicação | multi-03/d2, multi-08/d1, multi-08/d2, multi-09/d1, multi-09/d2 | multi-03, multi-03, multi-08 | multi-03, multi-06 | judge/unbound_input (2), probe/unbound_input (3) |
| 2 · Codex → Claude | Generalista | multi-07/d1, multi-07/d2, multi-08/d1, multi-08/d2, multi-09/d2 | multi-08 | — | judge/unbound_input (1), probe/unbound_input (2) |
| 2 · Codex → Claude | Automático | multi-07/d1, multi-07/d2, multi-08/d1, multi-08/d2, multi-09/d2 | multi-08 | — | judge/unbound_input (1), probe/unbound_input (4) |
| 2 · Codex → Claude | Progressivo | multi-07/d1, multi-07/d2, multi-08/d1, multi-08/d2, multi-09/d2 | multi-08 | — | judge/unbound_input (1), probe/unbound_input (4) |
| 2 · Codex → Claude | Duas passagens | multi-07/d1, multi-07/d2, multi-08/d1, multi-08/d2, multi-09/d2 | multi-08, multi-08 | — | judge/unbound_input (1), probe/unbound_input (6) |
| 2 · Codex → Claude | Progressivo com deduplicação | multi-07/d1, multi-07/d2, multi-08/d1, multi-08/d2, multi-09/d2 | multi-08 | — | judge/unbound_input (1), probe/unbound_input (4) |
| 2 · Claude → Codex | Generalista | multi-01/d2, multi-03/d1, multi-03/d2, multi-08/d1, multi-08/d2, multi-09/d2 | multi-01, multi-03, multi-08 | multi-06 | judge/unbound_input (1) |
| 2 · Claude → Codex | Automático | multi-01/d2, multi-03/d1, multi-03/d2, multi-08/d1, multi-08/d2, multi-09/d2 | multi-01, multi-01, multi-03, multi-03, multi-08 | multi-06 | judge/unbound_input (1), probe/unbound_input (1) |
| 2 · Claude → Codex | Progressivo | multi-01/d2, multi-03/d1, multi-03/d2, multi-08/d1, multi-08/d2, multi-09/d2 | multi-01, multi-01, multi-03, multi-03, multi-08 | multi-06 | judge/unbound_input (1), probe/unbound_input (1) |
| 2 · Claude → Codex | Duas passagens | multi-03/d1, multi-08/d1, multi-08/d2, multi-09/d2 | multi-01, multi-03, multi-03, multi-08, multi-08 | multi-03, multi-06 | judge/unbound_input (1), probe/unbound_input (4) |
| 2 · Claude → Codex | Progressivo com deduplicação | multi-01/d2, multi-03/d1, multi-03/d2, multi-08/d1, multi-08/d2, multi-09/d2 | multi-01, multi-01, multi-03, multi-08 | multi-06 | judge/unbound_input (1), probe/unbound_input (1) |

### Conferência manual das evidências

- **Frete e prazo (`multi-01`)**. Na segunda rodada com o Claude revisando, o relato da mudança do campo de prazo de `days` para `eta` também mencionou o valor 800 do outro defeito. O avaliador associou termos de dois rótulos na mesma linha e não creditou essa confirmação ao generalista.
- **Acesso e valor (`multi-02`)**. A sugestão de teste ausente entrou como candidata extra em uma revisão. Foi descartada antes da confirmação. O alerta final e a lista inicial de candidatos precisam ser medidos separadamente.
- **Reserva (`multi-03`)**. Uma única condição permite quantidade zero e rejeita quantidade igual ao saldo. Na segunda rodada com o Claude revisando, a evidência mencionou os dois limites. O avaliador recusou o relato ambíguo, com uma omissão crítica no placar. Na primeira rodada, um segundo relato da mesma taxa indevida apontou a linha que usa o custo e não a linha que acrescenta a taxa. O avaliador o contou como falso positivo.

Essas leituras explicam parte das diferenças de pontuação. Nenhum resultado automático foi corrigido manualmente. Ainda é preciso verificar se uma confirmação individual por defeito realmente existiria quando um único relato descreve várias causas.

### Falha de confirmação em exportação

No caso `multi-07`, com o Codex revisando e o Claude julgando, o generalista detectou e o juiz aceitou tanto o acesso sem permissão quanto a formatação errada do título nas duas rodadas. A leitura independente misturou três chamadas concretas e uma observação estática. A verificação do protocolo 4 recusou o conjunto com `probe/unbound_input`. O primeiro achado é crítico. A falha acontece depois da detecção e do voto.

Em uma simulação em memória, a remoção apenas da linha estática permitiu confirmar os dois defeitos em ambas as rodadas. Em seguida, uma contradição deliberada no resultado de permissão impediu essa confirmação e preservou a do título. Os registros originais e a pontuação oficial permaneceram intactos. A simulação não autoriza ignorar observações conflitantes. A próxima versão precisa tratar explicitamente o vínculo entre a hipótese e a chamada, incluindo casos com duas funções de mesmos argumentos.

### Outros casos do conjunto ampliado

Em `multi-06`, os quatro ensaios trouxeram 14 e 18 na mesma leitura, vinculados corretamente a 7 e 9. Houve quatro leituras desse tipo com o Claude verificando e cinco com o Codex verificando em cada rodada. O generalista confirmou o erro de moeda e o de cálculo. Quando o mesmo fator incorreto foi citado também na linha que o utiliza, o avaliador registrou um alerta adicional fora do trecho rotulado.

Em `multi-08`, o Codex citou a inversão dos dois limites do intervalo em um mesmo achado nas duas rodadas. O avaliador não atribuiu esse relato a um rótulo individual. A terceira falha, no comprimento do intervalo, pôde ser identificada separadamente. A pontuação conservadora evita que um relato genérico receba dois créditos, mas dificulta distinguir uma análise incompleta de uma explicação conjunta correta.

### Contribuição dos especialistas

No caso `multi-09`, o generalista detectou que a transação era confirmada antes de salvar. A especificação usa funções como parâmetros. Com o Claude julgando, os parâmetros `save` e `commit` apareceram ora como texto, ora como desconhecidos. A falta de vínculo afetou a confirmação da ordem das operações e chegou a invalidar uma leitura que continha também o cálculo do débito.

Na primeira rodada com o Codex revisando, o especialista de integridade de dados recuperou a confirmação da falha de transação. Na segunda rodada o modo automático não a confirmou. O especialista trouxe valor pontual, sem recuperação consistente. A política de uso precisa ser medida por risco e por defeito.

## Critérios de adoção dos especialistas

Cada comparação usa o automático como referência na mesma rodada e direção. As metas simultâneas são reduzir 30% das chamadas, 25% do tempo mediano e 70% das repetições. Também é necessário preservar os acertos e a precisão, sem perder defeitos críticos ou deixar ambiguidades. Uma redução negativa indica aumento.

| Rodada · revisor → juiz | Modo | Chamadas | Tempo | Repetições | Cumpriu |
|---|---|---|---|---|---|
| 1 · Codex → Claude | Progressivo | 7,5% | 3,9% | 31,2% | Não |
| 1 · Codex → Claude | Progressivo com deduplicação | 6,8% | 7,5% | 50,0% | Não |
| 1 · Claude → Codex | Progressivo | 7,3% | 7,9% | 31,2% | Não |
| 1 · Claude → Codex | Progressivo com deduplicação | 5,8% | 10,8% | 56,2% | Não |
| 2 · Codex → Claude | Progressivo | 7,8% | 10,8% | 35,7% | Não |
| 2 · Codex → Claude | Progressivo com deduplicação | 6,2% | 13,6% | 57,1% | Não |
| 2 · Claude → Codex | Progressivo | 7,7% | 6,8% | 33,3% | Não |
| 2 · Claude → Codex | Progressivo com deduplicação | 7,7% | 10,1% | 60,0% | Não |

## Execução e reprodução

Executamos duas rodadas independentes, em duas direções, com os mesmos 25 casos sintéticos e cinco modos. As quatro combinações de rodada e direção rodaram em paralelo no Mac, em diretórios separados e com um limite comum de 1200 tentativas. Cada caso reutiliza respostas idênticas entre os modos dentro da mesma rodada e direção. As 500 avaliações de modo não equivalem a 500 exemplos independentes. Os tempos refletem a concorrência local e não devem ser comparados diretamente aos de uma execução em série.

Foram registradas 841 tentativas, com 414 respostas do Claude e 427 do Codex. Tentativas sem resposta capturada — 0. As chamadas por modo não devem ser somadas. Os resultados foram calculados durante a execução e conferidos com a reprodução oficial, sem novas chamadas. O arquivo agregado `all.json` vem dessa reprodução. O registro da execução real está em `verification.json`. As respostas brutas permaneceram no laboratório. Não foi calculado preço em dinheiro.

O laboratório usou macOS 26.3.1 arm64, Python 3.12.8, Node 22.22.0, Claude Code 2.1.358 e Codex CLI 0.180.0-alpha.5.1. Usamos o protocolo experimental 4 e desativamos a repetição por formato. O gabarito ficou fora das entradas dos revisores. O conjunto e os parâmetros não foram alterados entre as rodadas. Os dados e os identificadores dos prompts estão registrados no plano. Não se utilizou código de clientes.

## Testes de distribuição

| Verificação | Evidência no Mac |
|---|---|
| Gates em Python 3.12 com Docker | 1.202 passaram. A resolução nativa do Windows exige o outro sistema. |
| Ambientes com a imagem da candidata | 124 passaram, incluindo isolamento de dois clientes, execução de testes e recuperação dos serviços. |
| Compatibilidade em Python 3.11 | 279 passaram. Três testes do Docker ficaram na matriz 3.12 e um depende do Windows. |
| Promptfoo local | 18 cenários aprovados. Dez exercitam o protocolo 4, incluindo quatro de retorno simulado. |
| Reprodução histórica | O relatório de 125 casos foi idêntico ao da rc4. São 46 regressões, 27 de desenvolvimento, 27 de reserva, 12 adicionais e 13 do piloto anterior. |
| Instalação | Verificação de dependências, adoção fora do checkout nos dois Pythons, repetição, rejeição de alteração simulada e preservação de personalização na remoção. |
| Reversão | Instalação da rc4, atualização para rc5 e retorno à rc4 em prefixo isolado. |
| Pacotes | O instalador macOS arm64 para Python 3.12 contém os wheels de `quality-gates 2.1.0rc5` e `kit-consultoria 0.1.0.dev4`. Os arquivos distribuídos foram confrontados com as fontes e os recursos gerados pelo pacote. |

Algumas suítes cobrem os mesmos testes. Os números não devem ser somados para calcular cobertura. Na primeira execução, dois testes de CLI interceptaram a verificação de assinatura do macOS. Os testes passaram a fornecer o caminho temporário do CLI simulado. Um teste específico verifica a resolução, a assinatura e a execução pelo mesmo caminho. A suíte completa foi repetida após esse ajuste.

A candidata foi preparada localmente. A validação nativa do Windows, o CI hospedado e a observação por 30 dias em projetos autorizados permanecem pendentes. Não houve publicação de tag, alteração da versão estável ou envio de código de clientes.
