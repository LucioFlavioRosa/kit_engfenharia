# Skills próprias do kit

Diferente das outras pastas de `skills/`, esta não é cópia de terceiros: o texto é do kit e
muda por PR, como o resto. Por isso não há `LICENSE` nem `ORIGEM.md` aqui.

| Skill | Como chamar | Para que serve |
|---|---|---|
| [`entrega`](entrega/SKILL.md) | Sozinha, em qualquer pedido que altere código. Também por `/entrega <pedido>` | Do pedido ao PR em rascunho, com o mínimo de idas e vindas: lê o código antes de perguntar, faz as perguntas numa só rodada, pede uma aprovação do plano e segue sozinha por `tdd`, `code-review` e PR |

## Por que existe

As skills de [`mattpocock/`](../mattpocock/README.md) fazem cada uma o seu passo, e quem
chama cada passo, na ordem, é a pessoa. No piloto isso virou idas e vindas: pergunta no meio
do trabalho, "quer que eu aplique?" depois da revisão, três comandos manuais. A `entrega`
amarra os passos num fluxo só, e o agente a segue sozinho.

Ela chama `tdd` e `code-review` (em `../mattpocock/`), que precisam estar instaladas no mesmo
projeto; as três são acionáveis pelo agente, por isso uma pode chamar a outra. Para Codex, não
verificamos que o encadeamento funciona; o fluxo foi escrito para o Claude Code.

## Disparo automático

Ninguém precisa digitar `/entrega`. A descrição da skill fica sempre carregada e diz ao agente
para usá-la ao receber um pedido que altere código, antes de editar arquivo. Pergunta,
explicação e leitura não ativam o fluxo, e mudança de um arquivo sem efeito no comportamento
(texto, nome, comentário) segue o **caminho curto**, sem plano nem PR.

- **Skill instalada depois de a sessão abrir não conta.** O agente só lista as skills no início
  da sessão: depois de instalar ou atualizar, abra uma sessão nova.
- **O disparo é decisão do agente**, então pode falhar. Se numa sessão ele editar código sem
  seguir o fluxo, chame `/entrega` uma vez e registre no piloto. Falhando mais de uma vez,
  o passo seguinte é uma regra de uma linha no bloco do `AGENTS.md` que o `anti-duplicacao`
  escreve, apontando para a skill.

## Como funciona

| Momento | O que acontece | A pessoa participa? |
|---|---|---|
| 1. Ler | CodeGraph e leitura do `AGENTS.md`, dos testes e da especificação | Não |
| 2. Dúvidas | Cada dúvida é resolvida lendo, adotada como assunção ou perguntada. Pergunta só o que muda o resultado, numa rodada, até quatro | Só se houver pergunta |
| 3. Plano | Uma tela, uma aprovação, que autoriza branch, commits, push e PR em rascunho | Sim, uma vez |
| 4. Implementar | `tdd`, gates ao fim de cada fatia e diagnóstico de falhas inesperadas, com limite de duas hipóteses sem avanço | Não |
| 5. Revisar | `code-review` com o plano como spec, revisão cruzada e triagem dos achados com evidência. Mudança sensível segue [`revisao-defensiva.md`](entrega/revisao-defensiva.md) | Quando o achado exige decisão |
| 6. Parar | Duas hipóteses sem explicar a falha, gate que falha por causa da mudança fora do plano, acesso ou decisão de escopo faltando, ação irreversível. Não param: falha que a base já tem e check que só o CI executa (viram pendência) | Só nesses casos |
| 7. Verificar e abrir PR | Conferir a evidência dos checks no commit final, ler o `quality-gates.json` do CI quando existir ([`evidencia-ci.md`](entrega/evidencia-ci.md)), publicar a branch e confirmar a URL do rascunho | Não |
| 8. Relatório | Resultados locais, estado do CI e do PR, assunções, pendências e uma linha do piloto em `.git/piloto-skills.md` | Lê |

### Exemplos do Kit

- Na primeira rodada da suíte Python, 113 testes falharam. O erro do npm apontava para um cache inacessível. Redirecionar `npm_config_cache` para um diretório gravável permitiu rodar a suíte com o mesmo código. A primeira rodada mostrou um bloqueio de ambiente.
- Na tentativa de publicar as correções dos gates, o commit local estava pronto e a suíte tinha passado. O GitHub retornou 403 no push. O relatório registrou os testes locais como aprovados e o PR como pendente de acesso de escrita.

O diagnóstico, a checagem dos achados e o registro de evidência foram adaptados das práticas do Superpowers. [Diagnóstico sistemático](https://github.com/obra/superpowers/blob/22f0b463e7a5e579904dd6211a520321035526f7/skills/systematic-debugging/SKILL.md) · [Tratamento de feedback](https://github.com/obra/superpowers/blob/22f0b463e7a5e579904dd6211a520321035526f7/skills/receiving-code-review/SKILL.md) · [Verificação antes de concluir](https://github.com/obra/superpowers/blob/22f0b463e7a5e579904dd6211a520321035526f7/skills/verification-before-completion/SKILL.md)

## Revisão cruzada

Antes do PR, o outro agente revisa a mudança em modo somente leitura: no Claude Code, quem
revisa é o Codex; no Codex, é o Claude Code. Um revisor de outro modelo não herda as
suposições de quem escreveu o código. Os comandos e o prompt estão em
[`entrega/revisao-cruzada.md`](entrega/revisao-cruzada.md).

- **Precisa** dos dois CLIs instalados e autenticados na máquina (`codex --version` e
  `claude --version`). Cada revisão gasta o limite do plano do agente que revisa.
- **O revisor não executa nada.** A skill monta um pacote (plano, padrões do repositório,
  commits, diferença e arquivos alterados inteiros) e o entrega pela entrada padrão. O
  primeiro pedido, "leia o arquivo e rode o `git diff`", falhou no Windows: o sandbox somente
  leitura do Codex recusou qualquer comando, até ler um arquivo. Com o pacote na entrada, o
  revisor não depende do sandbox da máquina.
- **Falha à vista.** Se o outro agente não rodar (sem CLI, sem login, tempo esgotado) ou
  responder sem revisar (pede para colar conteúdo, cita comando bloqueado), a skill chama de
  novo uma vez; se persistir, não contorna: escreve "revisão cruzada não rodou" e o motivo no
  relatório e no PR. Revisão ausente registrada vale mais que revisão ausente em silêncio.
- **O que já foi verificado.** `codex exec` com o pacote pela entrada padrão e esforço
  `high` rodou no piloto (front, Windows, Codex 0.167.0) e trouxe achados que os gates não
  pegam. O sentido Codex chamando Claude Code foi checado só na documentação e num teste de
  fumaça do `claude -p --effort high --permission-mode dontAsk`; o primeiro uso real confirma.
- **Critério do piloto:** quantos achados só a revisão cruzada trouxe, em relação ao
  `code-review` próprio. Se for sempre zero em duas semanas, o custo não se paga.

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
