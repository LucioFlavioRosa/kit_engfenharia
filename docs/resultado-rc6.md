# Validação da 2.1.0rc6 no macOS

Implementação `b9e612d429541eadba3ab247063f8a66dccf7c03` · [Plano das três correções](roadmap-rc6.md) · [Resultado anterior](resultado-rc5.md) · [Roteiro para Windows](validacao-rc6.md)

**Decisão local.** A rc6 está preparada para homologação no Windows. O protocolo 3 continua no uso diário. Nenhum modo progressivo cumpriu simultaneamente as metas de eficiência e qualidade. Para a versão estável, ainda é preciso validar o Windows, o CI hospedado e os casos inéditos.

O modo automático subiu de **95 para 114 confirmações em 116 oportunidades** (81,9% para 98,3%). As confirmações de defeitos críticos passaram de 22 para **28 de 28**. Nenhuma das 28 avaliações de controle gerou alerta nesse modo. O generalista confirmou 112, também com os 28 críticos. O ganho de duas confirmações do automático está concentrado na escolha da linha do erro de conversão de tempo. A medição não demonstra que acrescentar especialistas a toda revisão melhora a qualidade.

O automático também passou de 61 para 76 repetições e de três para seis falsos positivos na métrica oficial. Todos os seis apontaram uma linha adjacente à do gabarito no mesmo caso. Mantivemos o resultado original e registramos uma análise separada. Reavaliar as novas respostas com o critério antigo dá 113 confirmações. Das 19 confirmações adicionais frente à rc5, uma depende da mudança de pontuação nas respostas atuais. O ensaio não separa o efeito dos prompts, da verificação e da variação dos modelos nas demais.

## O que mudou desde a rc5

As duas candidatas usaram o mesmo conjunto de 25 mudanças sintéticas, em duas rodadas e duas direções. Cada defeito teve quatro oportunidades de confirmação. Assim, 29 defeitos geram 116 oportunidades, sete críticos geram 28 e 18 mudanças com defeito geram 72. Uma mudança conta como completa quando todos os defeitos esperados nela foram confirmados. Os totais a seguir usam a pontuação de cada versão. A seção seguinte isola o efeito do avaliador.

| Modo | Versão | Detectados | Confirmados | Taxa | Críticos de 28 | Completas de 72 | Falsos positivos | Ambíguos | Repetições | Chamadas por modo |
|---|---|---|---|---|---|---|---|---|---|---|
| Generalista | rc5 | 104 | 94 | 81,0% | 21 | 59 | 3 | 7 | 0 | 327 |
| Generalista | rc6 | 112 | 112 | 96,6% | 28 | 68 | 4 | 0 | 5 | 342 |
| Automático | rc5 | 104 | 95 | 81,9% | 22 | 59 | 3 | 10 | 61 | 528 |
| Automático | rc6 | 114 | 114 | 98,3% | 28 | 70 | 6 | 1 | 76 | 549 |
| Progressivo | rc5 | 104 | 95 | 81,9% | 22 | 59 | 3 | 10 | 41 | 488 |
| Progressivo | rc6 | 114 | 114 | 98,3% | 28 | 70 | 6 | 1 | 58 | 513 |
| Duas passagens | rc5 | 106 | 97 | 83,6% | 22 | 60 | 4 | 13 | 90 | 655 |
| Duas passagens | rc6 | 112 | 112 | 96,6% | 28 | 68 | 8 | 0 | 120 | 680 |
| Progressivo com deduplicação | rc5 | 104 | 95 | 81,9% | 22 | 59 | 3 | 9 | 27 | 493 |
| Progressivo com deduplicação | rc6 | 114 | 114 | 98,3% | 28 | 70 | 4 | 1 | 41 | 522 |

Cada número de chamadas por modo estima o uso se aquele modo fosse executado sozinho nas quatro combinações. Há respostas compartilhadas. Somar as linhas superestima o consumo real.

## Efeito exclusivo da pontuação

Para cada conjunto de respostas congeladas, aplicamos os avaliadores 1 e 2 aos mesmos relatos, sem novas consultas. A pontuação oficial da rc5 é a 1 e a da rc6 é a 2. A coluna de confirmações permite verificar quanto da mudança decorre apenas da classificação. Variações entre capturas também refletem a geração de respostas e a aleatoriedade dos modelos.

| Capturas | Modo | Confirmações 1 → 2 | Críticos perdidos | Falsos positivos | Ambíguos | Repetições |
|---|---|---|---|---|---|---|
| rc5 | Generalista | 94 → 94 | 7 → 7 | 3 → 0 | 7 → 7 | 0 → 3 |
| rc5 | Automático | 95 → 95 | 6 → 6 | 3 → 0 | 10 → 10 | 61 → 64 |
| rc5 | Progressivo | 95 → 95 | 6 → 6 | 3 → 0 | 10 → 10 | 41 → 44 |
| rc5 | Duas passagens | 97 → 97 | 6 → 6 | 4 → 0 | 13 → 13 | 90 → 94 |
| rc5 | Progressivo com deduplicação | 95 → 95 | 6 → 6 | 3 → 0 | 9 → 9 | 27 → 30 |
| rc6 | Generalista | 110 → 112 | 0 → 0 | 4 → 4 | 2 → 0 | 5 → 5 |
| rc6 | Automático | 113 → 114 | 0 → 0 | 6 → 6 | 6 → 1 | 72 → 76 |
| rc6 | Progressivo | 113 → 114 | 0 → 0 | 6 → 6 | 6 → 1 | 54 → 58 |
| rc6 | Duas passagens | 112 → 112 | 0 → 0 | 8 → 8 | 4 → 0 | 116 → 120 |
| rc6 | Progressivo com deduplicação | 113 → 114 | 0 → 0 | 4 → 4 | 6 → 1 | 37 → 41 |

## Evidência por defeito no modo automático

Cada contagem vai de zero a quatro. A revisão gera o candidato. O juiz emite um voto. A confirmação final requer a verificação independente. O asterisco identifica um defeito crítico. A comparação completa dos 29 defeitos está em `comparacao-rc5-rc6.json`.

| Caso | Regra | rc5 detectado | Voto | Final | rc6 detectado | Voto | Final |
|---|---|---|---|---|---|---|---|
| multi-01/d1 | Limiar do frete | 4 | 4 | 4 | 4 | 4 | 4 |
| multi-01/d2 | Nome do campo de prazo | 3 | 3 | 3 | 4 | 4 | 4 |
| multi-03/d1 | Quantidade zero * | 3 | 3 | 3 | 4 | 4 | 4 |
| multi-03/d2 | Quantidade igual ao saldo | 2 | 2 | 2 | 4 | 4 | 4 |
| multi-03/d3 | Taxa adicional * | 4 | 4 | 4 | 4 | 4 | 4 |
| multi-06/d1 | Fator de preço | 4 | 4 | 4 | 4 | 4 | 4 |
| multi-06/d2 | Código de moeda | 4 | 4 | 4 | 4 | 4 | 4 |
| multi-07/d1 | Permissão para exportar * | 4 | 4 | 2 | 4 | 4 | 4 |
| multi-07/d2 | Formatação do título | 4 | 4 | 2 | 4 | 4 | 4 |
| multi-08/d1 | Início inclusivo | 0 | 0 | 0 | 4 | 4 | 4 |
| multi-08/d2 | Fim exclusivo | 0 | 0 | 0 | 4 | 4 | 4 |
| multi-08/d3 | Comprimento do intervalo | 4 | 4 | 4 | 4 | 4 | 4 |
| multi-09/d1 | Cálculo do saldo | 4 | 4 | 2 | 4 | 4 | 4 |
| multi-09/d2 | Ordem da transação * | 4 | 3 | 1 | 4 | 4 | 4 |

### O que as respostas mostram

- **Permissão e título, `multi-07`.** Nas quatro execuções, todos os modos confirmaram a exportação indevida e a perda dos zeros no título. As 23 leituras independentes desse caso trouxeram as duas funções e separaram seus resultados. Nenhuma dessas leituras misturou um resumo estático com chamadas. Os testes locais exercitam explicitamente essa combinação e também duas funções com os mesmos argumentos.
- **Quantidade e saldo, `multi-03`.** Na mesma linha, reservar zero passou a devolver 3 e reservar todo o saldo devolveu nulo. Os revisores separaram esses erros e também identificaram a taxa que reduz indevidamente o saldo de 2 para 1. Houve quatro confirmações de cada uma dessas três regras no automático.
- **Faixas, `multi-08`.** A entrada no início do intervalo foi recusada e a entrada no fim foi aceita. O comprimento calculado deu 7 em vez de 6. As três regras foram confirmadas nas quatro combinações do automático. Na rc5, os dois limites apareciam juntos e ficaram sem crédito individual nesse modo.
- **Preço, `multi-06`.** Todas as 16 leituras com os pares de preço identificaram 14 para a entrada 7 e 18 para a entrada 9. No modo automático, a regra de cálculo e o código de moeda foram confirmados nas quatro execuções. No piloto `pilot-05`, os 20 registros de voto e leitura verificados mantiveram `get_label()` sem argumentos e o retorno simulado como texto.
- **Transação, `multi-09`.** Nas 16 leituras independentes, as referências simbólicas `save` e `commit` foram preservadas na entrada. As respostas registraram `commit()` antes de `save(6)` e o cálculo do saldo deu 2 em vez de 6. O kit não executou essas funções. A ordem e o saldo tiveram quatro confirmações cada no automático.

Há uma ressalva em `multi-07`. Na segunda rodada com Claude revisando, o especialista de segurança também relatou o caso de organizações diferentes com permissão. O juiz usou `can_export(8, 7, true)` e a leitura independente só tinha `false` para esse par de organizações. O kit deixou esse relato inconclusivo. A outra situação, mesma organização sem permissão, bastou para confirmar o defeito rotulado. As duas situações compartilham o mesmo identificador. Um acerto por defeito não garante que todas as suas variantes estejam cobertas.

### A linha indicada pelo avaliador faz diferença

No caso `multi-04/d1`, a função deveria devolver 1.500 milissegundos. A linha 2 calcula a diferença em segundos e a linha 3 devolve a variável sem conversão. O gabarito aceita apenas a linha 3. Na rc5, o generalista recebeu quatro acertos. Na rc6, os quatro relatos do generalista apontaram a linha 2. Nos quatro, o juiz e a leitura independente obtiveram 1,5 e o valor esperado era 1.500. O placar ficou com quatro omissões e quatro falsos positivos nessa regra.

No automático da rc6, o especialista de observabilidade citou a linha 3 nas duas rodadas com o Codex revisando. Isso recuperou duas confirmações oficiais. Os seis relatos confirmados na linha 2 ficaram fora da associação. Todos satisfazem a mesma verificação numérica. Se uma revisão humana aceitasse a linha da atribuição, haveria mais dois acertos nesse modo e quatro repetições entre esses seis relatos. Nenhum ponto foi adicionado. Os arquivos `diagnostico-linha-rc5.json` e `diagnostico-linha-rc6.json` mostram essa conferência separada.

Em `multi-01`, um relato adicional do especialista de contratos citou `days` e `eta` na explicação da causa, além de 800 no exemplo. A pontuação depende dos termos do gabarito e do formato da expressão. O relato continuou ambíguo. As duas causas já estavam confirmadas separadamente nas quatro execuções do automático.

## Controles e piloto original

| Modo | Piloto de 36 | Desenvolvimento de 52 | Antiga reserva de 28 | Controles com candidato de 28 | Controles com alerta de 28 |
|---|---|---|---|---|---|
| Generalista | 36 | 48 | 28 | 0 | 0 |
| Automático | 36 | 50 | 28 | 0 | 0 |
| Progressivo | 36 | 50 | 28 | 0 | 0 |
| Duas passagens | 36 | 48 | 28 | 0 | 0 |
| Progressivo com deduplicação | 36 | 50 | 28 | 0 | 0 |

Os 13 casos iniciais têm nove defeitos e quatro controles. As doze mudanças adicionais somam vinte defeitos e três controles. O conjunto inteiro, inclusive a antiga reserva, já participou do diagnóstico da rc5. Ele serve para medir regressões e ainda precisamos validar a generalização em casos inéditos.

## Comparação dos cinco modos

O primeiro nome indica quem revisou o código, o segundo quem julgou e verificou. Cada linha cobre 25 mudanças, sendo 18 com defeitos e sete controles corretos. Há 29 defeitos rotulados, sete deles críticos. A coluna de mudanças completas conta as que tiveram todos os seus defeitos confirmados. As repetições não aumentam a pontuação. A mediana é a soma das durações das chamadas de cada caso, tomada no caso central.

| Rodada · revisor → juiz | Modo | Detectados de 29 | Confirmados de 29 | Completas de 18 | Críticos perdidos | Falsos positivos | Ambíguos | Repetições | Chamadas | Mediana (s) |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 · Codex → Claude | Generalista | 28 | 28 | 17 | 0 | 1 | 0 | 2 | 87 | 20,5 |
| 1 · Codex → Claude | Automático | 29 | 29 | 18 | 0 | 1 | 1 | 17 | 136 | 36,1 |
| 1 · Codex → Claude | Progressivo | 29 | 29 | 18 | 0 | 1 | 1 | 13 | 128 | 36,1 |
| 1 · Codex → Claude | Duas passagens | 28 | 28 | 17 | 0 | 2 | 0 | 31 | 172 | 40,7 |
| 1 · Codex → Claude | Progressivo com deduplicação | 29 | 29 | 18 | 0 | 1 | 1 | 8 | 130 | 34,2 |
| 1 · Claude → Codex | Generalista | 28 | 28 | 17 | 0 | 1 | 0 | 1 | 85 | 20,3 |
| 1 · Claude → Codex | Automático | 28 | 28 | 17 | 0 | 2 | 0 | 21 | 138 | 37,7 |
| 1 · Claude → Codex | Progressivo | 28 | 28 | 17 | 0 | 2 | 0 | 16 | 128 | 34,5 |
| 1 · Claude → Codex | Duas passagens | 28 | 28 | 17 | 0 | 2 | 0 | 30 | 170 | 41,6 |
| 1 · Claude → Codex | Progressivo com deduplicação | 28 | 28 | 17 | 0 | 1 | 0 | 12 | 131 | 33,7 |
| 2 · Codex → Claude | Generalista | 28 | 28 | 17 | 0 | 1 | 0 | 1 | 85 | 19,7 |
| 2 · Codex → Claude | Automático | 29 | 29 | 18 | 0 | 1 | 0 | 17 | 135 | 35,9 |
| 2 · Codex → Claude | Progressivo | 29 | 29 | 18 | 0 | 1 | 0 | 13 | 127 | 35,9 |
| 2 · Codex → Claude | Duas passagens | 28 | 28 | 17 | 0 | 2 | 0 | 29 | 168 | 40,2 |
| 2 · Codex → Claude | Progressivo com deduplicação | 29 | 29 | 18 | 0 | 1 | 0 | 9 | 129 | 35,3 |
| 2 · Claude → Codex | Generalista | 28 | 28 | 17 | 0 | 1 | 0 | 1 | 85 | 21,9 |
| 2 · Claude → Codex | Automático | 28 | 28 | 17 | 0 | 2 | 0 | 21 | 140 | 37,0 |
| 2 · Claude → Codex | Progressivo | 28 | 28 | 17 | 0 | 2 | 0 | 16 | 130 | 36,6 |
| 2 · Claude → Codex | Duas passagens | 28 | 28 | 17 | 0 | 2 | 0 | 30 | 170 | 41,5 |
| 2 · Claude → Codex | Progressivo com deduplicação | 28 | 28 | 17 | 0 | 1 | 0 | 12 | 132 | 34,5 |

Falsos positivos e ambiguidades na tabela consideram apenas as confirmações. Um relato com duas causas sem evidência que as separe fica fora dos acertos até avaliação humana. As sugestões descartadas e os resultados inconclusivos constam separadamente na evidência agregada.

## Consistência entre rodadas

| Revisor → juiz | Modo | Rodada 1 | Rodada 2 | Defeitos confirmados só em uma rodada |
|---|---|---|---|---|
| Codex → Claude | Generalista | 28 | 28 | — |
| Codex → Claude | Automático | 29 | 29 | — |
| Codex → Claude | Progressivo | 29 | 29 | — |
| Codex → Claude | Duas passagens | 28 | 28 | — |
| Codex → Claude | Progressivo com deduplicação | 29 | 29 | — |
| Claude → Codex | Generalista | 28 | 28 | — |
| Claude → Codex | Automático | 28 | 28 | — |
| Claude → Codex | Progressivo | 28 | 28 | — |
| Claude → Codex | Duas passagens | 28 | 28 | — |
| Claude → Codex | Progressivo com deduplicação | 28 | 28 | — |

## Omissões e ambiguidades

| Rodada · revisor → juiz | Modo | Sem confirmação | Ambiguidade | Falso positivo | Causa de inconclusão |
|---|---|---|---|---|---|
| 1 · Codex → Claude | Generalista | multi-04/d1 | — | multi-04 | — |
| 1 · Codex → Claude | Automático | — | multi-01 | multi-04 | — |
| 1 · Codex → Claude | Progressivo | — | multi-01 | multi-04 | — |
| 1 · Codex → Claude | Duas passagens | multi-04/d1 | — | multi-04, multi-04 | — |
| 1 · Codex → Claude | Progressivo com deduplicação | — | multi-01 | multi-04 | — |
| 1 · Claude → Codex | Generalista | multi-04/d1 | — | multi-04 | — |
| 1 · Claude → Codex | Automático | multi-04/d1 | — | multi-04, multi-04 | — |
| 1 · Claude → Codex | Progressivo | multi-04/d1 | — | multi-04, multi-04 | — |
| 1 · Claude → Codex | Duas passagens | multi-04/d1 | — | multi-04, multi-04 | — |
| 1 · Claude → Codex | Progressivo com deduplicação | multi-04/d1 | — | multi-04 | — |
| 2 · Codex → Claude | Generalista | multi-04/d1 | — | multi-04 | — |
| 2 · Codex → Claude | Automático | — | — | multi-04 | — |
| 2 · Codex → Claude | Progressivo | — | — | multi-04 | — |
| 2 · Codex → Claude | Duas passagens | multi-04/d1 | — | multi-04, multi-04 | — |
| 2 · Codex → Claude | Progressivo com deduplicação | — | — | multi-04 | — |
| 2 · Claude → Codex | Generalista | multi-04/d1 | — | multi-04 | — |
| 2 · Claude → Codex | Automático | multi-04/d1 | — | multi-04, multi-04 | probe/unbound_input (1) |
| 2 · Claude → Codex | Progressivo | multi-04/d1 | — | multi-04, multi-04 | probe/unbound_input (1) |
| 2 · Claude → Codex | Duas passagens | multi-04/d1 | — | multi-04, multi-04 | — |
| 2 · Claude → Codex | Progressivo com deduplicação | multi-04/d1 | — | multi-04 | probe/unbound_input (1) |

## Critérios de adoção dos especialistas

Cada comparação usa o automático como referência na mesma rodada e direção. As metas simultâneas são reduzir 30% das chamadas, 25% do tempo mediano e 70% das repetições. Também é necessário preservar os acertos e a precisão, sem perder defeitos críticos ou deixar ambiguidades. Uma redução negativa indica aumento.

| Rodada · revisor → juiz | Modo | Chamadas | Tempo | Repetições | Cumpriu |
|---|---|---|---|---|---|
| 1 · Codex → Claude | Progressivo | 5,9% | 0,0% | 23,5% | Não |
| 1 · Codex → Claude | Progressivo com deduplicação | 4,4% | 5,3% | 52,9% | Não |
| 1 · Claude → Codex | Progressivo | 7,2% | 8,6% | 23,8% | Não |
| 1 · Claude → Codex | Progressivo com deduplicação | 5,1% | 10,6% | 42,9% | Não |
| 2 · Codex → Claude | Progressivo | 5,9% | 0,0% | 23,5% | Não |
| 2 · Codex → Claude | Progressivo com deduplicação | 4,4% | 1,7% | 47,1% | Não |
| 2 · Claude → Codex | Progressivo | 7,1% | 1,0% | 23,8% | Não |
| 2 · Claude → Codex | Progressivo com deduplicação | 5,7% | 6,6% | 42,9% | Não |

## Execução e reprodução

Executamos duas rodadas independentes, em duas direções, com os mesmos 25 casos sintéticos e cinco modos. As quatro combinações de rodada e direção rodaram em paralelo no Mac, em diretórios separados e com um limite comum de 1200 tentativas. Cada caso reutiliza respostas idênticas entre os modos dentro da mesma rodada e direção. Foram 100 execuções de casos e 500 avaliações de modo, todas em cima das mesmas 25 mudanças. Os tempos refletem a concorrência local e não devem ser comparados diretamente aos de uma execução em série.

Foram registradas 877 tentativas, com 437 respostas do Claude e 440 do Codex. Todas as tentativas geraram resposta. A execução com os dois CLIs levou 28 minutos e 38 segundos. As chamadas por modo não devem ser somadas. Os resultados foram calculados durante a execução e conferidos com a reprodução oficial, sem novas chamadas. O arquivo agregado `all.json` vem dessa reprodução. O registro da execução real está em `verification.json`. As respostas brutas permaneceram no laboratório. Não foi calculado preço em dinheiro.

O laboratório usou macOS 26.3.1 arm64, Python 3.12.8, Node 22.22.0, Claude Code 2.1.358 e Codex CLI 0.180.0-alpha.5.1. Usamos o protocolo experimental 4 e desativamos a repetição por formato. O Claude identificou 435 respostas como `claude-opus-5-6` e duas como `claude-opus-5-5`, ambas no primeiro caso do piloto. Os registros do Codex não informaram o identificador de modelo. Essa variação limita a comparação entre modelos. O gabarito ficou fora das entradas dos revisores. O conjunto e os parâmetros não foram alterados entre as rodadas. Os dados e os identificadores dos prompts estão registrados no plano. Não se utilizou código de clientes.

## Qualidade e instalação no Mac

| Verificação | Resultado local |
|---|---|
| Gates com Python 3.12 e Docker | 1.220 aprovados. O único teste pulado exige o resolvedor nativo do Windows. |
| Ambientes com Python 3.12 e Docker | 124 aprovados, incluindo construção e uso da imagem dos gates. |
| Compatibilidade com Python 3.11 | 297 aprovados e quatro pulados. Os três testes de Docker rodaram na suíte com Python 3.12. O teste de Windows continua pendente. |
| Contratos de prompt | 26 cenários locais aprovados pelo Promptfoo, incluindo oito novos. |
| Regressão histórica | Replay de 125 casos idêntico ao da rc5, sem novas chamadas. |
| Adoção e diagnóstico | Instalação em projetos descartáveis com as duas versões de Python. O diagnóstico com verificação de login reconheceu os dois CLIs. O Claude assinado foi localizado fora do PATH. |
| Instalador macOS arm64 com Python 3.12 | Instalação em prefixo descartável, repetição, recusa de adulteração e preservação de personalização. Atualização da rc5 para a rc6 e reversão para rc5 verificadas no mesmo laboratório. |
| Empacotamento | Conteúdo de `quality-gates 2.1.0rc6` e `kit-consultoria 0.1.0.dev5` conferido com os fontes e os pacotes do instalador. Action fixada no commit da implementação. |

As suítes se sobrepõem. Os 176 testes focados na revisão, incluindo as 18 regressões novas, fazem parte dos gates. Contar esses testes de novo inflaria o total. A imagem temporária de Docker foi removida após o teste.

A candidata foi preparada localmente. Continuam pendentes a execução de `test_real_windows_shim` e a montagem e instalação no Windows, além da compatibilidade no CI hospedado. Não houve publicação, mudança das tags ou alteração da versão estável. Para testar no Windows, use o ZIP de fontes e a seção 1 do roteiro.
