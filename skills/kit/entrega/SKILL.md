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

Inclua no plano a interface pública usada para observar cada comportamento relevante, como
o comando do CLI, o contrato da API ou o artefato produzido. Consulte `codebase-design` se a
fronteira de teste estiver em dúvida. Combine essas fronteiras na aprovação do plano e
reabra a decisão quando uma mudança de contrato sair do escopo aprovado.

Grave o plano aprovado em `$(git rev-parse --git-path entrega-plano.md)` (dentro de `.git`, fora de qualquer commit): o `code-review` lê dali.

Crie a branch `tipo/assunto-curto` a partir de `origin/<principal>` atualizado (`git fetch` antes), seja qual for a branch atual: uma branch já mesclada por squash faria o PR trazer de volta commits que a principal já tem. Só empilhe sobre outra branch aberta se o plano disser, com essa base escrita nele.

Pedido que cruza repositórios: um plano, uma branch e um PR por repositório; no relatório, ligue os PRs.

Se uma entrega grande tiver dependências entre fatias, registre no plano o que cada fatia
entrega, de quais decisões ou fatias depende e como será verificada. Avance pelas fatias
disponíveis dentro do escopo aprovado. Se uma depender de decisão ou acesso, registre o
bloqueio e prossiga com as demais quando forem independentes. Use o rastreador do projeto
quando a publicação dos tickets fizer parte do pedido.

## 4. Implementar

Chame a skill `tdd` e siga o plano: uma fatia vertical por vez, teste vermelho pelo motivo certo, depois verde. Siga as regras do `AGENTS.md` sobre buscar antes de escrever (`codegraph_search`) e conferir depois (`check_duplication`). Ao fim de cada fatia, rode os gates do projeto e faça um commit pequeno, com mensagem no padrão do repositório.

Quando um teste, gate ou comando falhar de forma inesperada, leia o erro e reproduza com o menor comando que preserve o problema. Confira o que mudou e, se houver dúvida sobre regressão, compare com a base sob as mesmas condições. Teste uma hipótese por vez antes de editar código ou repetir a suíte. Corrija a causa dentro do escopo e rode primeiro a verificação que falhou, depois os checks exigidos que a mudança afeta.

Registre nas *Observações* a causa comprovada ou que a falha ficou sem explicação. Uma repetição bem-sucedida, por si só, é evidência insuficiente para classificar um teste como instável. Se o ambiente impediu a execução, registre o check como bloqueado até conseguir rodá-lo.

Pronto quando todos os testes do plano existem e passam e os gates estão verdes.

## 5. Revisar e corrigir

Chame `code-review` sobre a diferença desde o ponto de partida da branch, com `entrega-plano.md` como spec (mais a especificação do projeto, se houver). Antes de agir sobre um achado, confira-o no código, na especificação ou com uma reprodução. Registre a evidência junto com o destino.

- **Aplicar**: dentro do escopo aprovado e sem mudar a regra aprovada (teste fraco, texto impreciso, nome, duplicação, padrão do repositório).
- **Registrar**: muda a regra, amplia o escopo ou toca outra tela ou módulo. Vai para o arquivo de pendências do projeto; sem esse arquivo, para a seção *Pendências* do corpo do PR. Não crie uma lista de pendências nova.
- **Perguntar**: o achado mostra que uma premissa do plano estava errada, ou pede para fazer menos ou diferente do que o plano aprovado citava. Tirar o que o plano pedia é desvio do plano, mesmo quando parece sobra.
- **Descartar** quando a evidência contradiz o achado. Se a verificação ficar inconclusiva, registre a pendência e o que falta verificar.

Rode os gates de novo. Se alguma correção alterou código de produção (inclusive tipo ou remoção de linha), revise outra vez, uma só. Não pule por ser pequena: é nela que a afirmação "não muda nada" precisa de um segundo olhar.

Em seguida, peça a **revisão cruzada**: o outro agente lê a mudança, só leitura (Claude Code chama o Codex; Codex chama o Claude Code). Comandos e prompt em [revisao-cruzada.md](revisao-cruzada.md). Os achados dele passam pela mesma triagem acima. Sem o outro agente disponível, ou se ele não rodou de verdade (a seção *Quando não rodar* de [revisao-cruzada.md](revisao-cruzada.md) diz como reconhecer), escreva "revisão cruzada não rodou" e o motivo no relatório e nas *Observações* do PR, e siga.

Pronto quando cada achado, dos dois revisores, tem um destino cumprido e o relatório lista o que ficou sem revisor independente (revisão pulada ou revisão cruzada que não rodou).

### Revisão defensiva de mudanças sensíveis

Quando o diff tocar autorização, isolamento de dados, segredos, dependências sensíveis ou
execução de comandos, confira o comportamento esperado na interface usada pelo consumidor.
Use testes com dados fictícios para verificar operações permitidas, recusas e efeitos
observáveis, conforme o contrato do projeto. Registre regra, evidência do check ou teste e
SHA verificado. Trate resultados inconclusivos como pendências. Mantenha os responsáveis pela
política no fluxo quando a mudança exigir aprovação de uma exceção.

## 6. Parar de verdade

Pare quando o diagnóstico apontar um bloqueio que exige acesso, uma decisão de escopo ou uma ação irreversível. Informe a evidência, o que falta e qual decisão ou acesso permite seguir. Se o código contradiz o pedido, explicite a contradição e peça uma decisão. O que o plano aprovado já autorizou segue sem confirmação.

## 7. Verificar e abrir o PR

Depois da última revisão, confira o plano e o diff final. Para cada verificação local exigida, registre o comando, o resultado observado e o SHA ao qual a evidência se aplica. Reaproveite uma execução anterior se ela cobriu o mesmo conteúdo e as condições relevantes continuarem iguais. Se o conteúdo ou o ambiente mudar, rode novamente os checks afetados. Se um check local exigido falhar ou estiver bloqueado, trate a falha antes de prosseguir conforme o passo 6.

Registre como pendente o que ainda depende do CI remoto. Para mudanças em ferramentas compartilhadas, identifique de qual repositório veio a evidência do CI e registre separadamente a validação nos consumidores, quando ela fizer parte do plano.

Com `git status` limpo, envie a branch (`git push -u origin <branch>`) e abra o PR **em rascunho** no remoto detectado. Use `gh pr create --draft` no GitHub e o MCP `ado` ou `az repos pr create --draft` no Azure DevOps. Confirme o resultado do push e a URL retornada pelo provedor na criação do PR. Se o push ou a criação falhar, registre a operação que falhou e preserve o estado confirmado. Sem ferramenta que abra o PR, entregue título, corpo e o comando pronto.

O corpo em português traz o que mudou e por quê, como testar, *Assunções*, o destino dos achados de revisão, *Pendências* e *Observações*.

## 8. Relatório final

Em poucas linhas, informe o que mudou, o resultado local, o estado do CI remoto e a URL do PR confirmado ou o motivo de ele estar pendente. Inclua o resultado do `code-review` e da revisão cruzada, com os totais por revisor e por destino (aplicado, registrado, perguntado ou descartado). Indique o que ficou sem revisor independente, as *Assunções* e as pendências.

Depois, acrescente ao fim de `$(git rev-parse --git-path piloto-skills.md)` (dentro de `.git`, só local) uma linha com: data, pedido, interações com a pessoa (perguntas + aprovação + paradas), achados da revisão que os gates não pegariam, achados que só a revisão cruzada trouxe, alertas falsos.


## Evidência dos gates no CI

Quando o projeto usa o Kit, leia o artefato `quality-gates.json` da execução do CI. Confira
`head_sha`, `base_sha` e `kit_version` antes de usar o resultado na revisão. Para reproduzir
localmente, use a mesma revisão e versão do Kit com os argumentos de `reproduce`. Se o
relatório indicar alterações locais, considere também o conteúdo avaliado além do commit.

Use as regras e os locais dos apontamentos para investigar violações. Se `error.kind`
indicar falha de ambiente, verifique a causa antes de editar código. Registre os estados
`PULADO` e `NAO_EXECUTADO` ao relatar a verificação. Quando `policy_changes` apontar uma
mudança, registre o diff de política para os responsáveis revisarem no provedor.


Se uma falha recorrente tiver critério observável, registre no `retro` o teste ou check que
poderia tê-la detectado. Inclua a alteração no escopo aprovado ou siga o fluxo de pendências
da revisão quando for trabalho adicional. Use evidências sanitizadas no relatório e no PR.
