# Revisão cruzada

Leitura independente da mudança pelo **outro** agente: quem roda no Claude Code chama o Codex; quem roda no Codex chama o Claude Code. O revisor de outro modelo não herda as suposições de quem escreveu o código, e é por isso que ele vale. Só leitura: nenhuma edição, nenhum commit.

Roda **uma vez por entrega**, depois que o `code-review` próprio e as correções dele terminaram e antes do PR, e só quando o nível de risco é crítico, quando a passada própria achou algo grave ou quando há divergência explícita em tarefa normal no modo estruturado ([nivel-de-risco.md](nivel-de-risco.md)). Na `rodada`, as tarefas críticas têm a sua; as demais entram numa revisão cruzada única no fim, sobre a pilha inteira.

**O revisor não executa nada.** Ele recebe tudo pela entrada padrão, num único pacote. No piloto, no Windows, o sandbox somente leitura do Codex recusou qualquer comando, até ler um arquivo ou rodar `git status`, e um pedido do tipo "leia o arquivo e rode o `git diff`" nunca funciona ali. Com o pacote inteiro na entrada, o revisor não precisa de comando nenhum, o sandbox continua somente leitura e o resultado não depende de como cada máquina o configura. Vale nos dois sentidos.

## Projetos com .quality-kit.json

A partir da candidata `2.0.0rc2`, leia o perfil do projeto. No Essencial ou sem
`[cross_review]` aprovado, a revisão externa fica inativa. Registre essa condição
e não use outra rota de envio. Em um projeto habilitado, Claude Code e Codex usam
a mesma entrada. Confira antes a autoria, o risco, os trechos permitidos e a base.

```
quality-gates review <gates.json> --author <autor> --risk <risco> --spec <texto> --plan
```

Para executar, substitua `--plan` por `--run --output <novo.json>`. Use as
opções de gravidade e divergência do modo estruturado quando aplicáveis. O kit
seleciona o outro CLI. Confira o resultado conforme a seção abaixo e não execute
a revisão uma segunda vez. A instalação das skills não autoriza enviar código.

## Modo estruturado

Use esta rota quando a política aprovada do projeto tiver `[cross_review]` em `quality-gates.toml`
e permitir enviar os trechos aos dois provedores. Uma alteração da própria branch não autoriza
envio. Sem adesão ou para uma mudança só de remoções, siga a seção 1. Não execute as duas rotas.

Na raiz, depois do commit, use o relatório JSON dos gates da mesma base e HEAD com árvore limpa.
Se necessário, gere-o com `quality-gates --base <base> --report-json <arquivo>`. Guarde os arquivos
em `git rev-parse --git-path`, com nomes únicos por execução. Prepare um texto com o plano,
a especificação e os padrões pertinentes, sem segredos, conversa ou conclusões da revisão própria.
Execute no ambiente Python do kit:

```
python -m quality_gates.cross_review <gates.json> <novo.json> --spec <texto> --author <autor> --risk <risco>
```

- Autor é `claude` ou `codex`, conforme quem implementou. O comando escolhe o outro CLI.
- Risco é `light`, `normal` ou `critical`. Acrescente `--grave` se a passada própria achou algo grave.
  Para divergências conhecidas acrescente `--dispute caminho:linha` por posição.
- Se a política aprovada usa `auto_specialists` (kit `1.4.0rc1` ou superior), mantenha a
  seleção local do kit. Não amplie a lista durante a revisão. Para conferir o custo antes
  da execução, substitua `<novo.json>` por `--plan`. A prévia não substitui a revisão.
  Confira os módulos e as dispensas em `cross_review.reviewers` no relatório final.
- A partir da candidata `2.0.0rc1`, se a política aprovada inclui `codegraph_paths`,
  confirme o escopo dos trechos adicionais antes de chamar os provedores. Confira
  `codegraph` na prévia e `cross_review.codegraph` no resultado. Quando o índice
  estiver indisponível, informe que a revisão seguiu apenas com o contexto normal.
- Ao verificar uma correção, preserve o relatório anterior e a mesma base. Com
  um exemplo reproduzível, use `quality-regression verify --help` para conferir
  o novo commit. A ausência de alerta ou um voto de resolução não prova a correção.
  `quality-comments summary <relatorio.json>` gera uma prévia local para conferência.
  A publicação exige autorização do projeto. O benchmark é uma avaliação separada.
- Na `rodada`, preserve a revisão única da pilha pelo pacote da seção 1. Não duplique a revisão
  cruzada por tarefa normal ou leve.
- Leia `cross_review.status`. Em `skipped`, registre a dispensa. Em `incomplete` ou falha do comando,
  informe qual etapa ficou pendente e o motivo disponível, sem reenviar o pacote por outra rota.
- Compare `original.findings`, `decisions` e `unmatched_disputes` dentro de `cross_review`.
  Leve as divergências sem correspondência, os inconclusivos e os graves à conferência humana do
  passo 5. Mantenha as pendências médias e as correções dos gates. Não trate a ausência de
  confirmados como aprovação automática. Registre o caminho do relatório e o SHA no plano e encerre
  a passagem cruzada aqui.

## 1. Montar o pacote

Escreva um arquivo só, em `$(git rev-parse --git-path revisao-cruzada-pacote.md)` (dentro de `.git`, fora de qualquer commit). Seções, nesta ordem:

1. **Instrução do revisor**, o texto abaixo.
2. **Plano aprovado**: o conteúdo de `entrega-plano.md` e, se houver, a especificação do projeto.
3. **Padrões do repositório**: `AGENTS.md`, `CLAUDE.md`, `CONTRIBUTING.md` e o que mais o repositório documentar, inteiros.
4. **Commits**: `git log --oneline <base>..HEAD`.
5. **Diferença**: `git diff <base>...HEAD`.
6. **Arquivos alterados**, cada um **inteiro**, sob o título do caminho: os modificados ou criados pela branch (`git diff --name-only --diff-filter=AM <base>...HEAD`) e os ainda não rastreados (`git ls-files --others --exclude-standard`). O diff sozinho esconde o contexto em que a mudança mora.

`<base>` é o ponto de partida da branch (`git merge-base origin/<principal> HEAD`). Texto da instrução:

```
Você é revisor independente, só leitura: não edite arquivo, não faça commit e não execute comando. Tudo o que você precisa está neste material, em seções.
Revise a mudança das seções "Commits", "Diferença" e "Arquivos alterados".
Spec: seção "Plano aprovado".
Padrões: seção "Padrões do repositório".
Relate por arquivo e trecho, cada achado com gravidade (grave, médio, baixo):
1. requisito da spec ausente, parcial ou implementado errado, ou item que o plano citava e a mudança deixou de fazer;
2. violação de padrão documentado;
3. bug, caso de borda sem teste ou risco de segurança.
Relate só o que for grave (perde ou expõe dado, dá ou nega acesso indevido, quebra regra aprovada ou contrato, ou teste que passaria com a regra errada) ou médio; ignore nome, texto, estilo e o que um gate já confere. Até 300 palavras. Sem achado, diga "nenhum achado" e o que você conferiu.
```

Não inclua os achados do `code-review` próprio: a independência é o que se está comprando. Se o pacote ficar grande demais (o `claude -p` recusa entrada acima de 10 MB; o Codex tem o limite de contexto do modelo), tire os arquivos inteiros e deixe o diff com mais contexto (`git diff -U20`).

## 2. Chamar o outro agente

Rode em primeiro plano, na raiz do repositório (a revisão leva minutos). A instrução vai dentro do pacote; a entrada padrão é o prompt inteiro.

**Você é o Claude Code, chame o Codex.** `codex exec` roda em sandbox somente leitura por padrão, e `-` faz a entrada padrão virar o prompt completo:

```
codex exec --sandbox read-only -c model_reasoning_effort="high" - < "$(git rev-parse --git-path revisao-cruzada-pacote.md)"
```

`codex review --base <base>` também revisa a diferença, mas não aceita prompt junto (verificado só em scripts de terceiros, pode variar por versão) e lê a diferença por conta própria, o que o sandbox do Windows pode recusar. Não leva a spec: prefira o `codex exec`.

**Você é o Codex, chame o Claude Code.** `-p` lê a entrada padrão e a acrescenta ao prompt. `--permission-mode dontAsk` nega tudo o que pediria aprovação (edição, comando):

```
claude -p "Siga a instrução do início do material recebido." --effort high --permission-mode dontAsk < "$(git rev-parse --git-path revisao-cruzada-pacote.md)"
```

O `<` é do shell tipo bash. No Windows PowerShell 5.1 ele não existe, e o pipe (`Get-Content ... | comando`) converte a codificação e pode trocar os acentos por `?`; nesse caso rode por `cmd /c "<comando> < <arquivo>"`, que entrega os bytes como estão. Essa forma não foi testada aqui: se o pacote chegar com acento quebrado, registre como "revisão cruzada não rodou".

Os dois precisam estar instalados e autenticados na máquina (`codex --version`, `claude --version`).

**Esforço de raciocínio alto.** O padrão de cada CLI pode ser baixo ou nenhum (o Codex da máquina do piloto mostrava `reasoning effort: none`), e revisão rasa não serve a este passo. Por isso as duas chamadas pedem `high`. O cabeçalho que o `codex exec` imprime confirma o valor aplicado; se ele não mostrar `high`, ou se o `claude` rejeitar `--effort`, siga sem a opção e registre o valor usado nas *Observações* do PR.

## 3. Conferir se rodou e usar o resultado

**Resposta válida** lista achados por arquivo e trecho, cada um com gravidade, ou diz "nenhum achado" e o que o revisor conferiu.

**Não rodou de verdade** quando a resposta pede para colar conteúdo ou arquivo, cita comando ou sandbox bloqueado, vem vazia ou não segue o formato. Chame de novo **uma vez**, com o mesmo pacote. Isso repete a revisão que não aconteceu e não conta como segunda rodada. Se a segunda resposta também for inválida, siga o passo 4.

Com resposta válida, os achados entram na mesma triagem do passo 5 da `entrega` (grave aplica ou pergunta, médio registra, baixo descarta), junto com os do `code-review`. Achado que os dois revisores apontam sobe de importância. Achado que pede para refazer o que o plano aprovado citava e a implementação tirou é grave e vai para *perguntar*. Não rode uma segunda rodada cruzada depois de uma resposta válida.

## 4. Quando não rodar

Comando não encontrado, sem autenticação, tempo esgotado, pacote que o revisor recusa ou resposta inválida mesmo na segunda chamada: **não contorne** (não desligue o sandbox, não troque permissões, não peça ao revisor para executar comandos). Escreva "revisão cruzada não rodou: <motivo>" no relatório final e na seção *Observações* do PR, e siga. Ausência registrada é o que mantém a garantia honesta.
