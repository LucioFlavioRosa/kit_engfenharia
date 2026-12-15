# Esclarecer antes do plano

Usado no passo 2 da `entrega` e no passo 3 da `rodada`. Serve para achar as dúvidas que mudam o
resultado antes de escrever código, sem encher a pessoa de perguntas.

## Quando varrer

Varra quando a mudança toca contrato (API, arquivo de entrada ou saída, mensagem entre sistemas),
dado (tabela, campo, regra de retenção) ou tela. Em correção que não toca nenhum dos três, pule e
escreva no plano "varredura pulada" e o motivo.

## A varredura

Percorra a lista contra o pedido, a especificação e o que leu no passo 1. Marque cada categoria
como **Claro**, **Parcial** ou **Ausente**. Em Dados, Não funcionais e Bordas, só vale Claro com o
arquivo ou o trecho da especificação que o sustenta; sem isso, é Parcial.

1. **Escopo.** O que entra e o que fica fora.
2. **Dados.** Entidades, identidade e unicidade, ciclo de vida e estados, o que acontece com o dado antigo.
3. **Telas e fluxos.** Erro, vazio e carregando; o texto de cada tela.
4. **Não funcionais.** Segurança e privacidade, desempenho, observabilidade.
5. **Integrações.** Formatos de entrada e saída, falha do outro lado.
6. **Bordas.** Entrada inválida, a mesma ação repetida, duas ações ao mesmo tempo.
7. **Termos.** A mesma coisa com dois nomes, ou o mesmo nome para duas coisas.
8. **Critérios de aceite.** Cada um diz como será verificado, sem adjetivo solto ("rápido",
   "simples", "intuitivo") no lugar de um número ou de um comportamento?

Cada ponto Parcial ou Ausente vira uma dúvida e segue para a classificação do passo 2: o código ou
os documentos respondem, há um padrão razoável, ou só a pessoa decide. Escreva no plano uma linha
de resumo: quantos pontos ficaram Parcial ou Ausente, e quantos acabaram resolvidos lendo, adotados
como *Assunções*, perguntados ou adiados.

## Pedido sem critérios de aceite

Se o pedido e a especificação não trazem critérios de aceite, o plano os escreve: de três a cinco,
numerados (`CA-1`, `CA-2`...), cada um verificável por um teste ou por uma verificação que você nomeia
(o CI, dado real, a pessoa). A pessoa os aprova junto com o plano. Quando o número ou o limite de um
critério só a pessoa sabe (quantos segundos, quantos itens por página), a pergunta entra no terceiro
grupo do passo 2.

## Escolher o que perguntar

Do terceiro grupo, pergunte no máximo três. Escolha as de
maior **impacto × incerteza**:

- **Impacto:** o que quebra, ou quanto código se refaz, se a resposta for outra.
- **Incerteza:** o quão longe de decidido o ponto está, pelo código, pela especificação e pelo
  padrão do projeto.

Prefira categorias diferentes a quatro perguntas do mesmo ponto. O que sobrar vira **Adiada**: adote
o padrão razoável e escreva o motivo de não ter perguntado.

Não pergunte o que o código responde, preferência de estilo nem método de implementação.

## Forma da pergunta

- **Entende-se sozinha.** Quem lê só a pergunta sabe do que se trata, sem abrir o plano.
- **Até duas linhas**, em linguagem de negócio ([conversa.md](conversa.md)): sem arquivo, sigla nem id.
- **O que cada opção muda na prática**, em português simples. Isso faz o papel do "por que importa".
- **De duas a quatro opções**, a recomendada primeiro, com a razão em uma frase.

## Registrar

O plano ganha duas seções:

- **Esclarecimentos:** uma linha por resposta, com a pergunta, a resposta e onde ela afeta o plano.
- **Adiadas:** uma linha por dúvida não perguntada, com o padrão adotado e o motivo.

Copie as duas para o corpo do PR. À pessoa, elas aparecem só no resumo do plano ([conversa.md](conversa.md)); o texto completo fica no arquivo do plano. Se o projeto mantém um arquivo de pendências, registre as
*Adiadas* nele, como o passo 5 faz com os achados da revisão. Sem esse arquivo, elas ficam na seção
*Pendências* do PR.

## Na rodada

Com a pessoa presente, a varredura cobre a especificação inteira, não uma tarefa de cada vez, e as
perguntas vêm antes do "Aprovar". Com a pessoa ausente não há pergunta, mas a varredura continua
valendo: registre as lacunas como pendência `decisao` antes da primeira tarefa, em vez de
descobri-las uma a uma no meio de uma.
