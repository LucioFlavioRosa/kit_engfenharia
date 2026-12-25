# Skills próprias do kit

Diferente das outras pastas de `skills/`, esta não é cópia de terceiros: o texto é do kit e
muda por PR, como o resto. Por isso não há `LICENSE` nem `ORIGEM.md` aqui.

| Skill | Como chamar | Para que serve |
|---|---|---|
| [`entrega`](entrega/SKILL.md) | Sozinha, em qualquer pedido que altere código. Também por `/entrega <pedido>` | Do pedido ao PR em rascunho, com o mínimo de idas e vindas: lê o código antes de perguntar, faz as perguntas numa só rodada, pede uma aprovação do plano e segue sozinha por `tdd`, `code-review` e PR |
| [`rodada`](rodada/SKILL.md) | Sozinha, em pedido de várias fases ou que deve andar sem a pessoa. Também por `/rodada <pedido>` | De um plano com fases a uma fila de PRs em rascunho, com o estado num `rodada.toml` que sobrevive a contexto perdido e a troca de agente, convergência contra as referências, decisões sem a pessoa registradas como pendência e relatório no fim |

## Por que existe

As skills de [`mattpocock/`](../mattpocock/README.md) fazem cada uma o seu passo, e quem
chama cada passo, na ordem, é a pessoa. No piloto isso virou idas e vindas: pergunta no meio
do trabalho, "quer que eu aplique?" depois da revisão, três comandos manuais. A `entrega`
amarra os passos num fluxo só, e o agente a segue sozinho.

Ela chama `tdd` e `code-review` (em `../mattpocock/`), que precisam estar instaladas no mesmo
projeto; as três são acionáveis pelo agente, por isso uma pode chamar a outra. A `rodada` chama a
`entrega` por tarefa e precisa das quatro. Para Codex, não
verificamos que o encadeamento funciona; o fluxo foi escrito para o Claude Code.

## Disparo automático

Ninguém precisa digitar `/entrega`. A descrição da skill fica sempre carregada e diz ao agente
para usá-la ao receber um pedido que altere código, antes de editar arquivo. Pergunta,
explicação e leitura não ativam o fluxo, e mudança de um arquivo sem efeito no comportamento
(texto, nome, comentário) segue o **caminho curto**, sem plano nem PR.

- **Skill instalada ou atualizada com a sessão aberta.** A documentação do Claude Code diz que
  as skills de `.claude/skills/` recarregam na hora, mas isso não foi testado com o kit. Se a
  skill nova não aparecer, ou o agente seguir o texto antigo, abra uma sessão nova. No Codex
  não há essa garantia: abra uma sessão nova depois de instalar ou atualizar.
- **O disparo é decisão do agente**, então pode falhar. Por isso o bloco que o `anti-duplicacao`
  escreve no `AGENTS.md` abre com a seção *Fluxo do kit*: o kit orquestra todo pedido que
  altera código, e outra skill ou plugin (como o superpowers) só roda quando um passo do kit a
  chama ou quando a pessoa a pede pelo nome. Só a pessoa, pedindo com todas as letras, dispensa
  o kit. Se mesmo assim o agente editar
  código sem seguir o fluxo, chame `/entrega` e registre no piloto.

## Como funciona

| Momento | O que acontece | A pessoa participa? |
|---|---|---|
| 1. Ler | CodeGraph e leitura do `AGENTS.md`, dos testes e da especificação | Não |
| 2. Dúvidas | Varredura por categorias ([`esclarecimento.md`](entrega/esclarecimento.md)); cada dúvida é resolvida lendo, adotada como assunção ou perguntada. Pergunta só o que muda o resultado, numa rodada, até três, em até duas linhas cada e em linguagem de negócio; o que sobra fica como *Adiada* | Só se houver pergunta |
| 3. Plano | Conferência do plano só de leitura ([`conferencia.md`](entrega/conferencia.md)); a pessoa vê um resumo em três blocos (o que muda para quem usa, etapas, o que preciso de você), o detalhe técnico fica no arquivo do plano; uma aprovação, que autoriza branch, commits, push e PR em rascunho | Sim, uma vez |
| 4. Implementar | `tdd`, gates ao fim de cada fatia e diagnóstico de falhas inesperadas, com limite de duas hipóteses sem avanço | Não |
| 5. Revisar | Na medida do risco ([`nivel-de-risco.md`](entrega/nivel-de-risco.md)): leve só com os gates; normal com uma passada do `code-review`; crítico com a passada, uma revisão cruzada e, se o diff tocar acesso ou dado sensível, a [`revisao-defensiva.md`](entrega/revisao-defensiva.md). Só achado grave bloqueia; médio vira pendência; baixo se descarta | Quando o achado grave exige decisão |
| 6. Parar | Duas hipóteses sem explicar a falha, gate que falha por causa da mudança fora do plano, acesso ou decisão de escopo faltando, ação irreversível. Não param: falha que a base já tem e check que só o CI executa (viram pendência) | Só nesses casos |
| 7. Verificar e abrir PR | Conferir a evidência dos checks no commit final e o resultado contra o plano, ler o relatório dos gates do CI (GitHub ou Azure DevOps) quando existir ([`evidencia-ci.md`](entrega/evidencia-ci.md)), publicar a branch e confirmar a URL do rascunho | Não |
| 8. Relatório | Até cinco linhas à pessoa (o que ficou pronto, o que muda para quem usa, o que falta dela, o link do PR); o resto vai para o corpo do PR. Mais uma linha do piloto em `.git/piloto-skills.md` | Lê |

### Falar com a pessoa

[`entrega/conversa.md`](entrega/conversa.md) fixa como o agente fala: linguagem de negócio, uma fase
por vez (*Entendi assim*, perguntas, plano, andamento, relatório), cada mensagem curta e o detalhe
técnico (arquivos, critérios com id, testes, assunções) no arquivo do plano e no corpo do PR, só
mostrado se a pessoa pedir. Perguntas: no máximo três, de até duas linhas.

### Revisar na medida do risco

Os gates rodam sempre. A revisão depois deles depende do nível que o plano escreve
([`entrega/nivel-de-risco.md`](entrega/nivel-de-risco.md)): **leve** (texto, estilo, teste sem regra
nova) só tem gates; **normal** (regra de negócio, tela com dado) tem uma passada do `code-review`;
**crítico** (dado, acesso, segredo, contrato, concorrência) tem a passada e uma revisão cruzada, uma
vez por entrega. Só achado grave bloqueia; o médio vira pendência e o baixo se descarta; corrigir não
abre nova rodada de revisão, a menos que a correção crie regra nova. Na `rodada`, a revisão cruzada
roda nas tarefas críticas e uma vez só, no fim, sobre a pilha. A medida de onde isto vem está no
piloto do próprio kit: a revisão cruzada trouxe achados únicos de dado, acesso e concorrência e
quase nenhum em ajuste de tela.

### Esclarecer e conferir

Uma dúvida que ninguém levantou custa mais que um erro de código. No piloto do Inventário de IA, o
pacote inicial ia até a pendência IA-P14 e, no fim da rodada, até a IA-P35. Pelo título, as 17 de
IA-P19 a IA-P35 eram casos de borda, estados vazios, ciclo de vida, termos ambíguos ou segurança
(classificação do autor, de um projeto só). Por isso o passo 2 ganhou uma lista de onde procurar, e
o passo 3 ganhou uma conferência.

| O que | Como | Onde |
|---|---|---|
| Varredura | Oito categorias (escopo, dados, telas, não funcionais, integrações, bordas, termos, critérios de aceite), cada uma Claro, Parcial ou Ausente; só Parcial e Ausente viram dúvida. Adjetivo sem medida ("rápido", "simples") conta como lacuna. Pulada quando a mudança não toca contrato, dado nem tela | [`esclarecimento.md`](entrega/esclarecimento.md) |
| Critérios de aceite | O pedido de uma feature é a especificação. Se ele e a especificação não trazem critérios, o plano escreve de três a cinco, numerados (`CA-1`...), e os testes citam o id | [`esclarecimento.md`](entrega/esclarecimento.md) |
| Escolha das perguntas | Até quatro, as de maior impacto × incerteza, cada uma com "por que importa" e a recomendada com a razão. O resto vira *Adiada*, com o padrão adotado | [`esclarecimento.md`](entrega/esclarecimento.md) |
| Registro | *Esclarecimentos* e *Adiadas* no plano e no corpo do PR; as *Adiadas* também no arquivo de pendências do projeto | [`esclarecimento.md`](entrega/esclarecimento.md) |
| Conferência antes do "Aprovar" | Só leitura: critérios de aceite com verificação, plano contra decisões já tomadas, contra o `AGENTS.md` e o `CLAUDE.md`, e termos repetidos. Conflito com decisão ou regra obrigatória bloqueia; o resto é aviso | [`conferencia.md`](entrega/conferencia.md) |
| Critérios sem citação | [`criterios.py`](entrega/criterios.py) lista os critérios numerados da especificação ou do plano que nenhum teste cita. Só procura a string | [`conferencia.md`](entrega/conferencia.md) |
| Depois da revisão | Cada item do plano e cada critério citado: feito, feito diferente ou não feito. Na `rodada`, é a Convergência | [`conferencia.md`](entrega/conferencia.md) |

Na `rodada`, com a pessoa presente, a varredura cobre a especificação inteira e as perguntas vêm
antes do "Aprovar"; sem ela, as lacunas viram pendência `decisao` antes da primeira tarefa.

**Ainda não rodou numa entrega real.** O texto e o `criterios.py` foram testados; não se mediu se a
varredura acha o que o piloto só achou depois, nem se pergunta demais. O experimento de medida está
em [Critério do piloto](#critério-do-piloto).

**De onde vêm as ideias.** A varredura por categorias com Claro, Parcial ou Ausente, a fila por
impacto × incerteza e a lista de adiadas vêm do comando `clarify` do
[Spec Kit](https://github.com/github/spec-kit); a conferência só de leitura, com gravidade e
cobertura de requisitos, do `analyze`. Foram lidos os modelos de comando do repositório (versão 1.5.0),
e o texto aqui é próprio. Não foram adotados: o pipeline de arquivos por feature, a pergunta uma de
cada vez (a rodada única de até quatro fica), a constituição em arquivo próprio (o `AGENTS.md` e o
`CLAUDE.md` já são isso) e a CLI.

### Exemplos do Kit

- Na primeira rodada da suíte Python, 113 testes falharam. O erro do npm apontava para um cache inacessível. Redirecionar `npm_config_cache` para um diretório gravável permitiu rodar a suíte com o mesmo código. A primeira rodada mostrou um bloqueio de ambiente.
- Na tentativa de publicar as correções dos gates, o commit local estava pronto e a suíte tinha passado. O GitHub retornou 403 no push. O relatório registrou os testes locais como aprovados e o PR como pendente de acesso de escrita.

O diagnóstico, a checagem dos achados e o registro de evidência foram adaptados das práticas do Superpowers. [Diagnóstico sistemático](https://github.com/obra/superpowers/blob/22f0b463e7a5e579904dd6211a520321035526f7/skills/systematic-debugging/SKILL.md) · [Tratamento de feedback](https://github.com/obra/superpowers/blob/22f0b463e7a5e579904dd6211a520321035526f7/skills/receiving-code-review/SKILL.md) · [Verificação antes de concluir](https://github.com/obra/superpowers/blob/22f0b463e7a5e579904dd6211a520321035526f7/skills/verification-before-completion/SKILL.md)

## A `rodada`: várias fases, sem a pessoa por perto

A `entrega` leva um pedido a um PR. No piloto, uma cadeia de fases (F0 a F5) rodou à noite sem
skill própria, e foi onde apareceram as variações de padrão entre os pedidos. A `rodada` fixa o
que se repete numa cadeia: o estado, a regra de decisão, a convergência e o relatório.

| O que | Como |
|---|---|
| Estado | [`rodada.toml`](rodada/rodada.modelo.toml) versionado: tarefas, dependências, estado de cada uma, PR, CI, SHA verificado e pendências |
| Estados da tarefa | `pendente`, `em-andamento`, `pr-rascunho` (PR contra a principal, tudo o que ela pede já mesclado), `empilhada` (depende de trabalho ainda não mesclado), `concluida` (mesclada pela pessoa) e `parada`; cada um exige as evidências dele (`pr-rascunho` só com PR, CI verde, SHA e convergência) |
| Decisão sem a pessoa | Pela regra da rodada (padrão: manter o mais perto da plataforma atual). Vira pendência numerada, com o adotado e a pergunta para o fim |
| Convergência | Antes do push, a implementação é comparada com as referências da tarefa, e cada diferença vira uma pendência de divergência |
| Antes do push | O hook de pre-push do kit (`quality-gates --install-hook`) e o `project_lint`, sem `--no-verify` |
| Fim | `RELATORIO.md` com cada tarefa e pendência pelo id, a partir do que o provedor mostra agora |
| Limites | Sem merge, sem tag, sem mover `v0`, sem force push, sem afrouxar gate |

O [validador](rodada/validar.py) é só Python (3.11 ou mais novo) e confere a **estrutura**: campos,
estados, dependências, o que cada estado exige e, com `--final`, que nada ficou pendente e que o
relatório cita todos os ids. Não confere se o PR existe nem se o CI está verde: isso é do agente,
no provedor. A convergência também não: `sem-divergencia` é uma afirmação que o validador não
consegue checar.

**Ainda não rodou numa cadeia real.** A estrutura foi testada; não se mediu se o agente segue a
skill, se o `rodada.toml` é mantido em dia nem se o relatório sai melhor que o da rodada à noite.
Para o Codex, o encadeamento com a `entrega` não foi verificado. O critério do piloto é o mesmo
da `entrega`, mais um: **quantas pendências o relatório trouxe que a pessoa teria perguntado no
meio da rodada**, contra quantas decisões foram tomadas sem registro.

### De onde vêm as ideias

A skill é texto próprio; o que ela toma emprestado são padrões. O estado em arquivo estruturado,
em que o agente muda só os campos de estado, vem do
[artigo da Anthropic sobre harnesses de agentes de longa duração](https://www.anthropic.com/engineering/effective-harnesses-for-long-running-agents),
que usa uma lista de funcionalidades em JSON em que o agente só altera o campo `passes`, e um
arquivo de progresso entre sessões. O relatório gerado do estado em arquivo e do estado vivo de PR
e CI segue o que o projeto [Elves](https://github.com/aigorahub/elves) descreve (MIT; lido só por
descrições de terceiros, o repositório e o código não foram examinados). Nenhum texto foi copiado, por isso não há `LICENSE` nem `ORIGEM.md` aqui.

## Revisão cruzada

Nos projetos que adotam a tabela `[cross_review]`, o [modo estruturado](entrega/revisao-cruzada.md) também aceita divergências explícitas em mudanças normais e avalia seletivamente os achados.

Nas mudanças de nível crítico (ou quando a passada própria achou algo grave), o outro agente revisa a mudança, uma vez, antes do PR, em modo somente leitura: no Claude Code, quem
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

Para o esclarecimento e a conferência, a linha do piloto traz também as perguntas feitas e
adiadas, as assunções que a pessoa corrigiu, o que a *Conferência* apontou, o que só apareceu
depois do "Aprovar" e os minutos até o "Aprovar", como campos `chave=valor` que o
[`piloto-resumo.py`](#rastro-do-piloto) soma. Duas medidas retrospectivas, com o pacote
inicial do piloto (commit `ea3479d` do back):

1. **Varredura.** Rodar só a varredura, com um agente sem o contexto do piloto, e casar a lista com
   as pendências IA-P15 a IA-P35 e as divergências IA-V11 a IA-V19. Quem casa não deve ser quem as
   classificou. Fixe o limiar de sucesso antes de ver o resultado; uma sugestão, sem base, é achar um
   terço delas com no máximo 15 perguntas. Espere recall abaixo de 100%: umas aparecem só com o
   código aberto. Se o recall for baixo, a varredura não paga o custo e o ganho está na conferência.
2. **Conferência.** Rodar a conferência (a) a (d) nos planos `.git/entrega-plano-F*.md` e ver se ela
   acha as divergências IA-V11 a IA-V19 e os seis critérios sem citação (de 29).

Sem base de comparação (o log antigo não guarda esses números), comece a registrá-los nas
próximas duas entregas e compare com as duas seguintes.

## Rastro do piloto

A linha de `.git/piloto-skills.md` é escrita pelo agente no fim, de memória: se a sessão cai, ou ele
esquece, não há linha, e ele pode errar o que usou. Por isso a linha agora termina em campos
`chave=valor` fixos (passo 8 da `entrega`), e um hook opcional grava, sem depender do agente, o que
de fato rodou. O `entrega/piloto-resumo.py` junta os dois.

**O que o rastro grava.** Uma linha JSON em `.git/piloto-trace.jsonl` por skill chamada (pelo
agente ou digitada como `/entrega`), por rodada de perguntas ao usuário e por chamada de codegraph
ou jscpd: tipo, nome, hora, sessão e, nas perguntas, quantas foram. Nunca grava o texto do pedido,
da pergunta, da resposta nem os argumentos da ferramenta. O arquivo fica em `.git`, fora de
qualquer commit, e para de crescer em 5 MB. Numa worktree ele vai para a `.git` principal do
repositório. As linhas do piloto não: o `git rev-parse --git-path` leva para
`.git/worktrees/<nome>/`, pasta que o git apaga junto com a worktree, então copie a linha antes de
removê-la; o `resumo` lê essas pastas também.

**Instalar (por projeto, uma vez).** No `.claude/settings.local.json` do projeto, que fica fora do
git, junte esta chave às que já existem:

```json
{
  "hooks": {
    "UserPromptExpansion": [
      {
        "hooks": [
          { "type": "command", "command": "python \"${CLAUDE_PROJECT_DIR}/.claude/skills/entrega/piloto-resumo.py\" registrar || true" }
        ]
      }
    ],
    "PostToolUse": [
      {
        "matcher": "^(Skill|AskUserQuestion|mcp__codegraph__.*|mcp__jscpd__.*)$",
        "hooks": [
          { "type": "command", "command": "python \"${CLAUDE_PROJECT_DIR}/.claude/skills/entrega/piloto-resumo.py\" registrar || true" }
        ]
      }
    ]
  }
}
```

São duas entradas porque um `/entrega` digitado expande a skill sem chamar a ferramenta `Skill`
(evento `UserPromptExpansion`), enquanto uma skill escolhida pelo agente passa pela ferramenta. O
`|| true` vale para o `bash`, o padrão do Claude Code no Windows quando o Git Bash está instalado;
em PowerShell, tire-o. O `python` precisa estar no PATH desse shell (teste `python --version` nele).
O comando sai sempre com 0 e não escreve nada, para nunca atrapalhar a sessão. Pasta de worktree
não tem `.claude` (está no `.gitignore`): nelas o rastro não é gravado.

**Ler.** `python .claude/skills/entrega/piloto-resumo.py resumo <pasta do front> <pasta do back>`
imprime, por repositório e no total: linhas do piloto (novas e antigas), skills, codegraph,
perguntas e eventos por dia, a soma e a média dos campos fixos e as **divergências**, onde a linha
declara uma skill ou o codegraph que o rastro do mesmo dia não mostra (ou o contrário no codegraph).
Linha antiga, sem campos fixos, só é contada. O que não foi verificado: o script foi testado com
JSON no formato da documentação, não dentro de uma sessão real do Claude Code. Depois de instalar,
rode o `resumo` uma vez: se o rastro continuar vazio depois de uma sessão, o hook não rodou. O
Codex não tem esse hook: o que ele fez na revisão cruzada continua registrado pelo relato do
agente.
