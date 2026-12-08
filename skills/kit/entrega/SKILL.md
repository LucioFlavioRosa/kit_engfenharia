---
name: entrega
description: "Use ao receber qualquer pedido que altere código (funcionalidade, correção ou ajuste), antes de editar arquivo. Leva o pedido até o PR em rascunho: lê o código, pergunta só o que ele não responde, pede uma aprovação do plano, implementa com tdd e revisa com code-review."
---

Entrega o pedido (dito na conversa ou em `/entrega <pedido>`) até o PR em rascunho. A pessoa é consultada em três momentos: uma rodada de **perguntas**, uma **aprovação do plano** e o **relatório final**. Do plano aprovado ao PR, siga sem parar, exceto nas paradas do passo 6.

## Caminho curto

Mudança em um só arquivo que não altera comportamento (texto, nome, comentário, formatação): faça direto, rode os gates e relate em duas linhas, sem plano e sem PR, a menos que a pessoa peça o PR. Na dúvida se altera comportamento, siga os passos abaixo.

## 1. Ler antes de perguntar

Explore com o CodeGraph (`codegraph_search` com as palavras que o próprio código usa, depois `codegraph_explore`) e leia o `AGENTS.md` ou `CLAUDE.md`, os testes vizinhos e a especificação, se existir. Anote:

- arquivos afetados, quem os chama e quais testes já os cobrem;
- os comandos dos gates do projeto e onde ele registra pendências;
- a branch atual e o remoto (GitHub ou Azure DevOps).

Pronto quando você diz em uma frase onde a mudança entra e como será testada.

## 2. Dúvidas: perguntar só o que muda o resultado

Classifique cada dúvida:

- **O código ou os documentos respondem**: resolva lendo.
- **Há um padrão razoável** (nome, local, texto provisório, formato): adote e escreva em *Assunções* do plano.
- **Só a pessoa decide** (o que o usuário final vê, contrato com outro sistema, dado ou segurança, escopo que o pedido deixa aberto): pergunte.

Junte as perguntas numa única rodada de `AskUserQuestion`, até quatro, com a opção recomendada primeiro. Sem dúvida do terceiro grupo, a rodada não existe.

Pronto quando toda dúvida está num dos três grupos.

## 3. Plano de uma tela, uma aprovação

Mostre: o que muda (arquivos), a base da branch, os testes a escrever, as *Assunções*, o que fica fora e o que a aprovação autoriza: **branch, commits, push e PR em rascunho**. Peça um único "Aprovar" com `AskUserQuestion`. A aprovação é o que autoriza push e PR: a tela só é dispensada quando o pedido autoriza os dois por escrito (por exemplo, "pode abrir o PR direto").

Grave o plano aprovado em `$(git rev-parse --git-path entrega-plano.md)` (dentro de `.git`, fora de qualquer commit): o `code-review` lê dali.

Crie a branch `tipo/assunto-curto` a partir de `origin/<principal>` atualizado (`git fetch` antes), seja qual for a branch atual: uma branch já mesclada por squash faria o PR trazer de volta commits que a principal já tem. Só empilhe sobre outra branch aberta se o plano disser, com essa base escrita nele.

Pedido que cruza repositórios: um plano, uma branch e um PR por repositório; no relatório, ligue os PRs.

## 4. Implementar

Chame a skill `tdd` e siga o plano: uma fatia vertical por vez, teste vermelho pelo motivo certo, depois verde. Siga as regras do `AGENTS.md` sobre buscar antes de escrever (`codegraph_search`) e conferir depois (`check_duplication`). Ao fim de cada fatia, rode os gates do projeto e faça um commit pequeno, com mensagem no padrão do repositório.

Teste que falha por tempo ou por motivo alheio ao plano: rode-o sozinho e depois a suíte uma vez; passando, registre como instável nas Observações do PR e siga.

Pronto quando todos os testes do plano existem e passam e os gates estão verdes.

## 5. Revisar e corrigir

Chame `code-review` sobre a diferença desde o ponto de partida da branch, com `entrega-plano.md` como spec (mais a especificação do projeto, se houver). Dê a cada achado um destino:

- **Aplicar**: dentro do escopo aprovado e sem mudar a regra aprovada (teste fraco, texto impreciso, nome, duplicação, padrão do repositório).
- **Registrar**: muda a regra, amplia o escopo ou toca outra tela ou módulo. Vai para o arquivo de pendências do projeto; sem esse arquivo, para a seção *Pendências* do corpo do PR. Não crie uma lista de pendências nova.
- **Perguntar**: o achado mostra que uma premissa do plano estava errada, ou pede para fazer menos ou diferente do que o plano aprovado citava. Tirar o que o plano pedia é desvio do plano, mesmo quando parece sobra.

Rode os gates de novo. Se alguma correção alterou código de produção (inclusive tipo ou remoção de linha), revise outra vez, uma só. Não pule por ser pequena: é nela que a afirmação "não muda nada" precisa de um segundo olhar.

Em seguida, peça a **revisão cruzada**: o outro agente lê a mudança, só leitura (Claude Code chama o Codex; Codex chama o Claude Code). Comandos e prompt em [revisao-cruzada.md](revisao-cruzada.md). Os achados dele passam pela mesma triagem acima. Sem o outro agente disponível, ou se ele não rodou de verdade (a seção *Quando não rodar* de [revisao-cruzada.md](revisao-cruzada.md) diz como reconhecer), escreva "revisão cruzada não rodou" e o motivo no relatório e nas *Observações* do PR, e siga.

Pronto quando cada achado, dos dois revisores, tem um destino cumprido e o relatório lista o que ficou sem revisor independente (revisão pulada ou revisão cruzada que não rodou).

## 6. Parar de verdade

Pare e pergunte quando: um teste vermelho resiste a duas tentativas; um gate falha por causa fora do plano; o código contradiz o pedido; a ação não se desfaz (apagar dado, migração, mexer em outro repositório). O que o plano aprovado já autorizou segue sem confirmação.

## 7. Abrir o PR

Com `git status` limpo, envie a branch (`git push -u origin <branch>`) e abra o PR **em rascunho** no remoto detectado: `gh pr create --draft` no GitHub; no Azure DevOps, a ferramenta de Azure DevOps disponível (MCP `ado`) ou `az repos pr create --draft`. Sem ferramenta que abra o PR, entregue título, corpo e o comando pronto.

Corpo, em português: o que mudou e por quê; como testar; *Assunções*; achados da revisão (aplicados e adiados); *Pendências*; *Observações*.

## 8. Relatório final

Em poucas linhas: link do PR, o que mudou, resultado do `code-review` e da revisão cruzada (total de achados de cada um e o destino de cada achado: aplicado, registrado ou perguntado, de modo que a soma bata), o que ficou sem revisor independente, *Assunções* e pendências.

Depois, acrescente ao fim de `$(git rev-parse --git-path piloto-skills.md)` (dentro de `.git`, só local) uma linha com: data, pedido, interações com a pessoa (perguntas + aprovação + paradas), achados da revisão que os gates não pegariam, achados que só a revisão cruzada trouxe, alertas falsos.
