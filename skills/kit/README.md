# Skills próprias do kit

Diferente das outras pastas de `skills/`, esta não é cópia de terceiros: o texto é do kit e
muda por PR, como o resto. Por isso não há `LICENSE` nem `ORIGEM.md` aqui.

| Skill | Como chamar | Para que serve |
|---|---|---|
| [`entrega`](entrega/SKILL.md) | `/entrega <pedido>` | Do pedido ao PR em rascunho, com o mínimo de idas e vindas: lê o código antes de perguntar, faz as perguntas numa só rodada, pede uma aprovação do plano e segue sozinha por `tdd`, `code-review` e PR |

## Por que existe

As skills de [`mattpocock/`](../mattpocock/README.md) fazem cada uma o seu passo, e quem
chama cada passo, na ordem, é a pessoa. No piloto isso virou idas e vindas: pergunta no meio
do trabalho, "quer que eu aplique?" depois da revisão, três comandos manuais. A `entrega`
amarra os passos num fluxo só.

Ela depende de `tdd` e `code-review` (em `../mattpocock/`) instaladas no mesmo projeto: uma
skill que a pessoa chama pelo nome só consegue acionar skills que o agente também pode
acionar sozinho, e essas duas são assim. Para Codex, não verificamos que o encadeamento
funciona; o fluxo foi escrito para o Claude Code.

## Como funciona

| Momento | O que acontece | A pessoa participa? |
|---|---|---|
| 1. Ler | CodeGraph e leitura do `AGENTS.md`, dos testes e da especificação | Não |
| 2. Dúvidas | Cada dúvida é resolvida lendo, adotada como assunção ou perguntada. Pergunta só o que muda o resultado, numa rodada, até quatro | Só se houver pergunta |
| 3. Plano | Uma tela, uma aprovação, que autoriza branch, commits, push e PR em rascunho | Sim, uma vez |
| 4. Implementar | `tdd`, uma fatia por vez, gates ao fim de cada fatia | Não |
| 5. Revisar | `code-review` com o plano como spec. Achado no escopo é aplicado; o que muda a regra vira pendência | Não |
| 6. Parar | Só em teste que resiste, gate fora do plano, contradição com o pedido ou ação irreversível | Só nesses casos |
| 7. PR | Rascunho, no GitHub ou no Azure DevOps | Não |
| 8. Relatório | Link, assunções, pendências e uma linha do piloto em `.git/piloto-skills.md` | Lê |

## O que a skill não resolve sozinha

- **Pedidos de permissão do Claude Code.** Cada comando que o projeto não liberou pede um
  "sim". Para o fluxo correr sem interrupção, libere em `.claude/settings.local.json` os
  comandos que o projeto sempre roda (testes, gates, `git add`, `git commit`, `git push`)
  e confira a lista antes de salvar.
- **Decisão de produto.** Se o pedido deixa aberto o que o usuário final vê, a pergunta
  continua necessária; a skill só a antecipa para o começo.

## Critério do piloto

Compare com o fluxo manual: **interações com a pessoa por PR** (a linha que a skill grava em
`.git/piloto-skills.md` já traz o número) e os achados da revisão que os gates não pegariam.
Se as interações não caírem, ou se o PR em rascunho sair pior que o do fluxo manual, ajuste o
texto da skill antes de descartar a ideia.
