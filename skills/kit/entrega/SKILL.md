---
name: entrega
description: "Use ao receber qualquer pedido que altere código (funcionalidade, correção ou ajuste), antes de editar arquivo. Leva o pedido até o PR em rascunho: lê o código, pergunta só o que ele não responde, pede uma aprovação do plano, implementa com tdd e revisa na medida do risco."
---

Entrega o pedido (dito na conversa ou em `/entrega <pedido>`) até o PR em rascunho. A pessoa é consultada em três momentos: uma rodada de **perguntas**, uma **aprovação do plano** e o **relatório final**. Do plano aprovado ao PR, siga sem parar, exceto nas paradas do passo 6.

**Tudo o que você diz à pessoa segue [conversa.md](conversa.md):** linguagem de negócio, uma fase por vez, curto, e o detalhe técnico num arquivo que só se abre se ela pedir. Os passos abaixo dizem *o que* trabalhar; o que vai para a conversa é o que `conversa.md` define.

## Várias fases

Pedido com várias fases dependentes entre si, ou que deve andar sem a pessoa por perto ("siga sozinho", "vou dormir"): use a skill `rodada`, se estiver instalada: ela mantém o estado em arquivo e chama estes passos por tarefa. Sem ela, siga os passos abaixo tratando cada fase como uma fatia do plano (passo 3).

## Uso local com o kit instalado

Nos projetos com `.quality-kit.json`, use `quality-gates doctor` no primeiro
acesso ao ambiente. Para retorno durante a edição, `quality-gates quick --plan`
prevê a seleção e `quality-gates quick` executa as verificações locais. Se a
mudança for crítica, informe `--risk critical`. Resultado parcial não substitui
os gates completos exigidos pelo projeto. Siga a política de revisão em
[revisão cruzada](revisao-cruzada.md). O benchmark é uma atividade separada.

## Caminho curto

Mudança em um só arquivo que não altera comportamento (texto, nome, comentário, formatação): faça direto, rode os gates e relate em duas linhas, sem plano e sem PR, a menos que a pessoa peça o PR. Na dúvida se altera comportamento, siga os passos abaixo.

## 1. Ler antes de perguntar

Explore com o CodeGraph (`codegraph_search` com as palavras que o próprio código usa, depois `codegraph_explore`) e leia o `AGENTS.md` ou `CLAUDE.md`, os testes vizinhos e a especificação, se existir. Anote:

- arquivos afetados, quem os chama e quais testes já os cobrem;
- os comandos dos gates do projeto e onde ele registra pendências;
- a branch atual e o remoto (GitHub ou Azure DevOps).

Pronto quando você diz em uma frase onde a mudança entra e como será testada.

## 2. Dúvidas: perguntar só o que muda o resultado

Antes de classificar, faça a **varredura** de [esclarecimento.md](esclarecimento.md): percorra as oito categorias contra o pedido, a especificação e o que leu no passo 1, e marque cada uma como Claro, Parcial ou Ausente. Só os pontos Parcial e Ausente viram dúvida. Pule a varredura quando a mudança não toca contrato, dado nem tela, e escreva o motivo no plano.

Classifique cada dúvida:

- **O código ou os documentos respondem**: resolva lendo.
- **Há um padrão razoável** (nome, local, texto provisório, formato): adote e escreva em *Assunções* do plano.
- **Só a pessoa decide** (o que o usuário final vê, contrato com outro sistema, dado ou segurança, escopo que o pedido deixa aberto): pergunte.

Antes das perguntas, diga à pessoa em 3 a 5 linhas o que você entendeu (*Entendi assim*, em [conversa.md](conversa.md)). Junte as perguntas numa única rodada de `AskUserQuestion`, até três, com a opção recomendada primeiro. Se sobrarem mais de três, pergunte as de maior impacto × incerteza, de categorias diferentes quando der, e escreva as demais no plano como *Adiadas*, com o padrão adotado e o motivo. Cada pergunta cabe em duas linhas, se entende sozinha, diz em português simples o que cada opção muda na prática e traz a razão da recomendada. Sem dúvida do terceiro grupo, a rodada não existe.

Pronto quando toda dúvida está num dos três grupos e o plano tem a linha de resumo da varredura.

## 3. Plano de uma tela, uma aprovação

Antes de pedir o "Aprovar", faça a **conferência** de [conferencia.md](conferencia.md): releia o plano, só lendo, contra os critérios de aceite, as decisões já tomadas, o `AGENTS.md` ou `CLAUDE.md` e os termos usados, e escreva o resultado na seção *Conferência* do plano. Conflito com decisão tomada ou com regra obrigatória bloqueia o "Aprovar" até ser resolvido; o resto é aviso e vai para a tela.

Escreva o plano completo em `entrega-plano.md` (ver abaixo): o que muda (arquivos), a base da branch, os *Critérios de aceite* (os do pedido ou da especificação e, se faltarem, de três a cinco que você escreve, numerados `CA-1`, `CA-2`..., como em [esclarecimento.md](esclarecimento.md)), os testes a escrever, as *Assunções*, os *Esclarecimentos* e as *Adiadas* (formato em [esclarecimento.md](esclarecimento.md)), o resultado da *Conferência*, o *Nível de risco* com o motivo ([nivel-de-risco.md](nivel-de-risco.md)) e o que fica fora.

**À pessoa, mostre só o resumo em três blocos** ([conversa.md](conversa.md)): *O que muda para quem usa*, *Etapas* e *O que preciso de você*, com o nível de risco em uma linha. Diga que o detalhe técnico está no plano e mostre-o se ela pedir. Peça um único "Aprovar" com `AskUserQuestion`, dizendo em palavras simples o que a aprovação autoriza: **branch, commits, push e PR em rascunho**. A aprovação é o que autoriza push e PR: a tela só é dispensada quando o pedido autoriza os dois por escrito (por exemplo, "pode abrir o PR direto"). Conflito da *Conferência* que bloqueia o "Aprovar" é dito à pessoa como problema de negócio, sem o id do item.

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

Chame a skill `tdd` e siga o plano: uma fatia vertical por vez, teste vermelho pelo motivo certo, depois verde. Cite o id do critério (`CA-1`) no nome ou num comentário de cada teste que o verifica, para o `criterios.py` achá-lo. As fronteiras de teste que o plano aprovado já traz contam como confirmadas: a `tdd` não precisa perguntar de novo, e só se reabre uma que saia do que foi aprovado. Siga as regras do `AGENTS.md` sobre buscar antes de escrever (`codegraph_search`) e conferir depois (`check_duplication`). Ao fim de cada fatia, rode os gates do projeto e faça um commit pequeno, com mensagem no padrão do repositório.

Quando um teste, gate ou comando falhar de forma inesperada, leia o erro e reproduza com o menor comando que preserve o problema. Confira o que mudou e, se houver dúvida sobre regressão, compare com a base sob as mesmas condições. Teste uma hipótese por vez antes de editar código ou repetir a suíte. Corrija a causa dentro do escopo e rode primeiro a verificação que falhou, depois os checks exigidos que a mudança afeta.

Duas hipóteses seguidas sem explicar a falha encerram o diagnóstico: pare, conforme o passo 6, com o que foi testado. Falha que a base também tem (confirmada rodando o mesmo comando na base, nas mesmas condições) não é desta mudança: registre-a como pendência e siga. Se a falha veio do CI do projeto, leia a evidência conforme [evidencia-ci.md](evidencia-ci.md).

Registre nas *Observações* a causa comprovada ou que a falha ficou sem explicação. Uma repetição bem-sucedida, por si só, é evidência insuficiente para classificar um teste como instável. Se o ambiente impediu a execução, registre o check como bloqueado até conseguir rodá-lo.

Pronto quando todos os testes do plano existem e passam e os gates estão verdes.

## 5. Revisar na medida do risco

Os gates já rodaram a cada fatia. A revisão que vem depois tem a medida do **nível de risco** que o plano escreveu (leve, normal ou crítico; a tabela e as regras estão em [nivel-de-risco.md](nivel-de-risco.md)). Na dúvida entre dois níveis, vale o mais alto.

- **Leve:** sem revisão própria nem cruzada. Vale a conferência do passo 7.
- **Normal:** **uma** passada do `code-review` sobre a diferença desde o ponto de partida da branch, com `entrega-plano.md` como spec (mais a especificação do projeto, se houver). Ao chamá-lo, peça **um único sub-agente** com os dois briefs (padrões e especificação), em vez de dois em paralelo, e a gravidade em cada achado; a skill `code-review` em si não muda. Revisão cruzada só se a passada achar algo grave ou se houver divergência explícita no modo estruturado.
- **Crítico:** a passada, mais **uma** [revisão cruzada](revisao-cruzada.md): o outro agente lê a mudança, só leitura (Claude Code chama o Codex; Codex chama o Claude Code). Se o diff tocar autorização, isolamento de dados, segredos, dependências sensíveis ou execução de comandos, siga também [revisao-defensiva.md](revisao-defensiva.md).

Se o projeto adotou o modo estruturado em `[cross_review]`, siga a seção *Modo estruturado* da [revisão cruzada](revisao-cruzada.md) uma vez. Informe o agente que implementou, o risco e se a revisão própria foi grave. Nesse modo uma divergência explícita também justifica cruzar uma tarefa normal. A decisão do avaliador é consultiva. Mantenha a revisão própria e a defensiva.

Todo achado chega com gravidade (grave, médio ou baixo, definidas em [nivel-de-risco.md](nivel-de-risco.md)). Antes de agir sobre um achado, confira-o no código, na especificação ou com uma reprodução, e registre a evidência junto com o destino:

- **Grave, aplicar**: dentro do escopo aprovado e sem mudar a regra aprovada (teste que não prova a regra, bug, falha de acesso ou de dado).
- **Grave, perguntar**: o achado mostra que uma premissa do plano estava errada, muda a regra, amplia o escopo, ou pede para fazer menos ou diferente do que o plano aprovado citava. Tirar o que o plano pedia é desvio do plano, mesmo quando parece sobra.
- **Médio, registrar**: vai para o arquivo de pendências do projeto; sem esse arquivo, para a seção *Pendências* do corpo do PR. Não crie uma lista de pendências nova. Só se aplica quando a correção é trivial e o trecho já está sendo editado.
- **Baixo, descartar**, sem registrar. Também se descarta o achado que a evidência contradiz; se a verificação ficar inconclusiva, registre a pendência e o que falta verificar.

Só o achado **grave** bloqueia o PR. Depois de corrigir, rode os gates e os testes do trecho; **não abra nova rodada de revisão**, a menos que a correção crie regra nova ou mude comportamento que o plano aprovado não citava (nesse caso, uma passada só, sobre a correção). Revisão cruzada roda uma vez por entrega, mesmo que a correção mude código de produção.

Sem o outro agente disponível, ou se ele não rodou de verdade (a seção *Conferir se rodou e usar o resultado* de [revisao-cruzada.md](revisao-cruzada.md) diz como reconhecer, e *Quando não rodar* diz o que registrar), escreva "revisão cruzada não rodou" e o motivo no relatório e nas *Observações* do PR, e siga.

Pronto quando cada achado grave tem um destino cumprido, os médios estão registrados e o relatório lista o que ficou sem revisor independente (revisão dispensada pelo nível, ou revisão cruzada que não rodou).

## 6. Parar de verdade

Pare e pergunte quando: o diagnóstico não achou a causa depois de duas hipóteses; um gate falha por causa da mudança, mas fora do plano aprovado; o bloqueio exige acesso, decisão de escopo ou ação irreversível (apagar dado, migração, mexer em outro repositório); o código contradiz o pedido (explicite a contradição). Informe a evidência, o que falta e qual decisão ou acesso permite seguir.

Não param: falha que a base também tem (vira pendência) e check que o ambiente impede de rodar aqui mas que o CI do projeto executa (vira pendência do CI). O que o plano aprovado já autorizou segue sem confirmação.

## 7. Verificar e abrir o PR

Depois da última revisão, confira o plano e o diff final e compare o resultado com o plano aprovado, como em *Depois da última revisão* de [conferencia.md](conferencia.md): o que ficou diferente ou não feito vai para o relatório. Para cada verificação local exigida, registre o comando, o resultado observado e o SHA ao qual a evidência se aplica. Reaproveite uma execução anterior se ela cobriu o mesmo conteúdo e as condições relevantes continuarem iguais. Se o conteúdo ou o ambiente mudar, rode novamente os checks afetados. Check local que falhou por causa da mudança: corrija (passo 4). Check que o ambiente impede de rodar aqui e que o CI do projeto executa: registre como pendente do CI e siga. Check bloqueado que o CI também não executa, ou falha sem explicação: passo 6.

Registre como pendente o que ainda depende do CI remoto. Se o CI do projeto publica o relatório dos gates, leia-o conforme [evidencia-ci.md](evidencia-ci.md). Para mudanças em ferramentas compartilhadas, identifique de qual repositório veio a evidência do CI e registre separadamente a validação nos consumidores, quando ela fizer parte do plano.

Com `git status` limpo, envie a branch (`git push -u origin <branch>`) e abra o PR **em rascunho** no remoto detectado. Use `gh pr create --draft` no GitHub e o MCP `ado` ou `az repos pr create --draft` no Azure DevOps. Confirme o resultado do push e a URL retornada pelo provedor na criação do PR. Se o push ou a criação falhar, registre a operação que falhou e preserve o estado confirmado. Sem ferramenta que abra o PR, entregue título, corpo e o comando pronto.

O corpo em português traz o que mudou e por quê, como testar, *Assunções*, *Esclarecimentos* e *Adiadas* do plano, o destino dos achados de revisão, *Pendências* e *Observações*.

## 8. Relatório final

À pessoa, até cinco linhas ([conversa.md](conversa.md)): o que ficou pronto, o que muda para quem usa, o que falta dela e o link do PR (ou o motivo de ele estar pendente). O resto vai para o corpo do PR e para o `entrega-plano.md`: resultado local, estado do CI remoto, o resultado de cada revisão com os totais por destino (aplicado, registrado, perguntado ou descartado), o que ficou sem revisor independente, as *Assunções* e as pendências. Se a pessoa pedir o detalhe, mostre-o.

Depois, acrescente ao fim de `$(git rev-parse --git-path piloto-skills.md)` (dentro de `.git`, só local) uma linha com: data, pedido, interações com a pessoa (perguntas + aprovação + paradas), achados da revisão que os gates não pegariam, achados que só a revisão cruzada trouxe, alertas falsos. Termine a linha com campos `chave=valor`, cada um separado por ` | ` e sem `|` no valor, sempre com estas chaves, para o `piloto-resumo.py` somar: `tipo=entrega`, `varredura=rodou` (ou `pulada`), `parcial_ausente=N` (pontos Parcial ou Ausente que a varredura achou), `perguntas=N`, `adiadas=N`, `corrigidas=N` (assunções que a pessoa corrigiu), `conferencia=N` (o que a *Conferência* apontou), `apos_aprovar=N` (pendências ou divergências que só apareceram depois do "Aprovar"), `min_ate_aprovar=N` (minutos entre o pedido e o "Aprovar"; anote as duas horas com `date`), `skills=a,b,c` (as que foram chamadas), `codegraph=sim` ou `nao`, e `pulou=` com o passo pulado e o motivo em poucas palavras (sem esse campo quando nada foi pulado). Se existir o rastro (`.git/piloto-trace.jsonl`, que só existe com o hook instalado), rode `python <pasta desta skill>/piloto-resumo.py resumo .` e copie de lá, da linha do dia, as skills e o uso do codegraph, em vez de lembrar de cabeça.

Falha recorrente com critério observável: registre no `retro` o teste ou check que a teria detectado, dentro do escopo aprovado ou como pendência. No relatório e no PR, use só evidência sanitizada.
