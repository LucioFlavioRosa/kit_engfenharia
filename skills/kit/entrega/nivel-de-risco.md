# Revisar na medida do risco

Usado no passo 3 (o plano diz o nível) e no passo 5 da `entrega`. Os gates rodam sempre, em
qualquer nível. O que muda é quanta revisão de uma pessoa ou de um agente vem depois deles.

## O nível

O plano escreve o nível e uma frase do motivo. A pessoa vê na aprovação e pode mudar. Na dúvida entre
dois níveis, vale o mais alto.

| Nível | Quando | Revisão própria | Revisão cruzada | Defensiva |
|---|---|---|---|---|
| **Leve** | Texto, estilo, documentação, teste novo que não muda regra, tela sem dado novo | Não. Vale a conferência do passo 7 | Não | Não |
| **Normal** | Regra de negócio, tela com dado, API que só o próprio produto consome | Uma passada | Se a passada achar algo **grave** ou houver divergência explícita no modo estruturado | Não |
| **Crítico** | Dado (migration, apagar ou reescrever), acesso, autorização ou segredo, contrato com outro sistema, concorrência e travas | Uma passada | Sim, uma vez | Quando o diff tocar o que o passo 5 lista |

**Uma passada** é um revisor só, que lê o diff com os dois eixos do `code-review` (padrões do
repositório e especificação) e devolve uma lista. No `code-review`, isso quer dizer um sub-agente com
os dois briefs, em vez de dois em paralelo.

**Revisão cruzada** roda uma vez por entrega. Na `rodada`, as tarefas críticas têm a própria; as demais
entram numa revisão cruzada só, no fim, sobre a pilha inteira e antes do relatório.

## A gravidade

Todo achado, de qualquer revisor, chega com uma gravidade. Quem triou confere antes de classificar.

- **Grave**: perde, expõe ou corrompe dado; dá ou nega acesso a quem não devia; quebra uma regra
  aprovada (no plano, na especificação ou numa decisão); quebra o contrato com quem consome; ou é um
  teste que passaria mesmo com a regra errada (não prova o que o plano aprovou).
- **Médio**: erro visível mas contornável; caso de borda sem teste que não chega ao grave; padrão do
  repositório que nenhum gate cobre.
- **Baixo**: nome, texto, estilo, duplicação pequena, preferência.

## O destino

- **Grave**: aplicar, se está no escopo aprovado, ou perguntar, se muda a regra ou o escopo.
- **Médio**: registrar como pendência (arquivo de pendências do projeto, ou *Pendências* do PR). Só se
  aplica quando a correção é trivial e o trecho já está sendo editado.
- **Baixo**: descartar, sem registrar.

Só o grave bloqueia o PR. Isso vale também para o que a revisão cruzada traz.

## Depois de corrigir

A correção de um achado é conferida por quem corrigiu, com os gates e os testes do trecho. Um novo
revisor só entra quando a correção cria uma regra nova ou muda comportamento que o plano aprovado não
citava. Corrigir nome, texto ou teste não pede nova revisão.

## O que a revisão não deve relatar

Os revisores não relatam o que já se repetiu como alerta falso nas linhas do piloto: o campo de PR ou
de branch no `docs/historico.md`, o que um gate já confere e preferência de estilo sem regra escrita.
