# Antes de escrever o código: evitar duplicação

Os [gates](nucleo.md) cobram a duplicação **depois** que o código existe: o agente escreve,
o pull request falha, o agente reescreve. Esta parte do kit age **antes**, para o código
chegar ao gate já limpo.

O comando `anti-duplicacao` prepara um projeto para isso. Ele não bloqueia nada: dá ao
agente (Claude Code ou Codex) duas ferramentas para consultar e regras escritas para ele
seguir.

## Como funciona: três momentos

| Momento | Pergunta | Ferramenta | Quem aciona |
|---|---|---|---|
| 1. Antes de escrever | "Já existe algo que faz isso?" | CodeGraph: `codegraph_search` com 3 palavras e, depois, `codegraph_explore` | O agente, por regra do `AGENTS.md` |
| 2. Depois de escrever cada função | "O que acabei de escrever repete algo?" | jscpd: `check_duplication` | O agente, por regra do `AGENTS.md` |
| 3. Antes de abrir o PR | "O PR passa nos gates?" | `quality-gates` (gate de duplicação, com `duplication_renamed`; e, se ligado, o gate `docstring`) | O agente, e depois o CI, sem opção |

Os momentos 1 e 2 são conselho: dependem de o agente seguir o `AGENTS.md`. O momento 3 é
a garantia, porque o CI bloqueia o PR. As três camadas se somam: quanto mais o agente
pega nos dois primeiros, menos retrabalho no terceiro.

O que cada ferramenta **não** faz:

| Ferramenta | Não faz |
|---|---|
| CodeGraph | Não encontra por significado: a busca é por nome e por palavras do código. Uma função chamada `conferir_prazo` não aparece para quem busca "validar vencimento". Também não detecta código repetido |
| jscpd (`check_duplication`) | Só enxerga o que se parece no texto do código: cópia exata, com nomes ou valores trocados, ou parecida acima de um limite. Duas funções que fazem a mesma coisa escritas de forma diferente passam |
| `AGENTS.md` | É instrução, não trava. O agente pode não segui-la |

Por isso o `AGENTS.md` orienta a buscar com mais de uma formulação, usando as palavras que
o próprio código usa.

## Instalar em um projeto

Precisa de Python 3.11+ (para o comando), Node.js (para os dois servidores e o índice) e
do kit instalado ([como instalar](adocao.md#rodar-na-máquina)).

```
cd meu-projeto
anti-duplicacao
```

Saída esperada, num projeto Python:

```
anti-duplicacao (kit 0.7.6) em /caminho/meu-projeto
  pasta do codigo: app
  linguagem/formato do jscpd: python

`.mcp.json` criado.
`AGENTS.md` criado.
indice do CodeGraph criado.
  *  Indexed 149 files
  •  3,470 nodes, 9,733 edges in 3.6s
```

Depois:

1. Feche o Claude Code e abra de novo **dentro da pasta do projeto**.
2. Aprove os dois servidores quando ele perguntar. O `.mcp.json` do projeto só vale
   depois dessa aprovação.
3. Digite `/mcp` e confira que `jscpd` e `codegraph` aparecem conectados. Fora do chat,
   `claude mcp list` mostra o mesmo.
4. Faça o commit de `.mcp.json` e `AGENTS.md`. **Não** commite o `.codegraph/`: é o índice
   local, e o comando já o mantém fora do git.

A configuração vive no repositório de cada projeto, então o comando se roda **uma vez por
projeto**. Quem clonar o repositório depois recebe os dois arquivos e só precisa gerar o
índice na própria máquina (`npx --yes @colbymchenry/codegraph@1.6.7 init -y --local-only`).

## O que o comando cria

### Como ele decide a pasta e a linguagem

1. O que você passou em `--source` e `--format`.
2. O que o `quality-gates.toml` do projeto declara (`source` e `profile`).
3. O que o código mostra: a pasta de primeiro nível com mais arquivos de Python,
   TypeScript ou JavaScript, ignorando testes, documentação, migrações e pastas de
   dependência (`node_modules`, `venv` e similares). Em projeto com duas linguagens
   relevantes, usa a maior e avisa na saída.

Se não achar código reconhecível, o comando para com código de saída 2 e não cria nada.

### `.mcp.json`

```json
{
  "mcpServers": {
    "jscpd": {
      "command": "npx",
      "args": ["--yes", "-p", "jscpd@5.4.3", "jscpd", "--mcp", "app", "--format", "python"]
    },
    "codegraph": {
      "command": "npx",
      "args": ["--yes", "@colbymchenry/codegraph@1.6.7", "serve", "--mcp"],
      "env": {
        "CODEGRAPH_TELEMETRY": "0",
        "CODEGRAPH_MCP_TOOLS": "explore,search,callers,impact"
      }
    }
  }
}
```

(O arquivo real vem com os argumentos um por linha.) Linha a linha:

- `jscpd ... --mcp app --format python`: sobe o jscpd como servidor MCP sobre a pasta
  `app`, só para arquivos Python. Pasta e formato são o que muda de projeto para
  projeto. Ferramentas que ele expõe ao agente: `check_duplication`, `get_file_clones`,
  `get_statistics`, `check_current_directory` e `compare_folders`.
- `@colbymchenry/codegraph@1.6.7 serve --mcp`: sobe o CodeGraph como servidor MCP. A
  versão é fixada, como a do jscpd, para o comportamento não mudar sem aviso.
- `CODEGRAPH_TELEMETRY=0`: desliga a telemetria.
- `CODEGRAPH_MCP_TOOLS=explore,search,callers,impact`: por padrão o CodeGraph expõe só
  `codegraph_explore`. Aqui se liberam também a busca, quem chama uma função e o impacto
  de mudá-la. Poucas ferramentas de propósito: cada uma que o agente enxerga é uma
  decisão a mais que ele toma.

A versão do jscpd é a mesma do gate de duplicação (uma constante só no kit), então o que
o agente vê ao escrever é o que o CI vai ver no PR.

### `AGENTS.md`

O comando escreve (ou acrescenta ao fim do arquivo que já existe) um bloco com três
partes:

**Fluxo do kit**

Se o projeto tiver a skill `entrega`, o kit orquestra todo pedido que altera código: a
`entrega` (ou a `rodada`, quando há várias fases) conduz o passo a passo e chama cada skill no
passo em que ela serve. Outra skill ou plugin, como o superpowers, só roda quando um passo do kit
a chama ou quando a pessoa a pede pelo nome; a pessoa também pode pedir, com todas as letras,
para não usar o kit naquele pedido. Pergunta, explicação e leitura não abrem fluxo. Fica no
`AGENTS.md`, e não na `entrega`, porque a escolha da skill acontece antes de qualquer skill
carregar: só o texto sempre carregado decide essa disputa.

**Ao escrever código**

1. Procurar o que já existe com `codegraph_search`, com **3 palavras** do negócio na mesma
   consulta; ler o candidato com `codegraph_explore` só depois, porque ele devolve muito
   texto. A busca é por palavras, sem radical nem sinônimo: tentar o começo da palavra
   (`valid`, `venc`) e sinônimos, e refazer com outras palavras antes de concluir que não
   existe.
2. Achou um molde? Não copiar: estender ou parametrizar a função original.
3. Depois de escrever cada função nova, chamar `check_duplication` com o código dela e
   `kinds: ["exact", "renamed", "similar"]`. Se voltar ocorrência, reutilizar a função
   apontada.
4. Toda função, método ou classe pública nova leva docstring: primeira linha com verbo no
   presente, termos do negócio e de 3 a 5 sinônimos entre parênteses; um parágrafo curto só
   para regra que o código não mostra; `Args`, `Returns` e `Raises` com uma linha cada, só
   com o que o tipo não diz. É por esse texto que a próxima busca vai achar o código. O
   padrão completo está em [Padrão de docstring](docstring.md).
5. Nunca registrar histórico nem decisão no docstring. Mudança ou decisão que vale lembrar
   vai em `docs/historico.md` (uma entrada de 1 a 3 linhas: data, área, o que mudou, por
   quê, PR), ou no `CHANGELOG` do projeto, se houver.
6. Antes de abrir o PR, se houver `quality-gates.toml`, rodar `quality-gates` e corrigir
   cada falha pela linha "Como corrigir".

**Ao revisar um PR** (para quem revisa, por exemplo o Codex)

1. Rodar `quality-gates --base origin/main`.
2. Para cada função nova do diff, procurar equivalente com
   `npx @colbymchenry/codegraph@1.6.7 query <nome>`.
3. Conferir os docstrings novos: primeira linha com sinônimos, `Args`/`Returns` que dizem o
   que o tipo não diz e nenhum histórico ou decisão; pedir para refazer o vazio, o verboso e
   o que conta a história do código.
4. Rodar os testes que `npx @colbymchenry/codegraph@1.6.7 affected <arquivos>` listar.

O bloco fica entre duas marcas (`<!-- anti-duplicacao: kit_engfenharia -->` e
`<!-- /anti-duplicacao -->`). É por elas que o comando sabe que já escreveu, não repete e,
com `--atualizar`, troca só o que está entre elas.

## Claude Code e Codex

| | Claude Code | Codex |
|---|---|---|
| Lê o `AGENTS.md`? | Só quando **não** existe `CLAUDE.md`. Se existir, acrescente nele a linha `@AGENTS.md` (o comando avisa) | Sim |
| Onde ficam os servidores MCP? | `.mcp.json` na raiz do projeto, com aprovação na primeira vez | `~/.codex/config.toml` ou `.codex/config.toml` no projeto (só em projeto confiável). O comando **não** gera este arquivo |

Para o Codex usar os dois servidores, acrescente ao `.codex/config.toml` do projeto:

```toml
[mcp_servers.jscpd]
command = "npx"
args = ["--yes", "-p", "jscpd@5.4.3", "jscpd", "--mcp", "app", "--format", "python"]

[mcp_servers.codegraph]
command = "npx"
args = ["--yes", "@colbymchenry/codegraph@1.6.7", "serve", "--mcp"]

[mcp_servers.codegraph.env]
CODEGRAPH_TELEMETRY = "0"
CODEGRAPH_MCP_TOOLS = "explore,search,callers,impact"
```

Troque `app` e `python` como no `.mcp.json`. A forma `[mcp_servers.<nome>]` com `command` e
`args` vem da [documentação do Codex](https://developers.openai.com/codex/mcp); a chave de
variáveis de ambiente (`env`) não foi conferida contra a documentação, então confira a
sintaxe dela ao configurar. Sem isso o Codex ainda lê as regras do
`AGENTS.md` e consegue rodar os comandos `npx ... query` e `quality-gates` na revisão, que
são as que a parte "Ao revisar um PR" usa; só não tem as ferramentas MCP.

O desenho previsto: o Claude Code escreve, com os dois servidores; o Codex revisa, com o
`quality-gates` e o `query`/`affected` do CodeGraph; o CI barra o que escapar.

## Opções e código de saída

```
anti-duplicacao [--source PASTA] [--format FORMATO] [--sem-indice] [--atualizar] [--dry-run]
```

| Opção | Efeito |
|---|---|
| `--source` | Pasta do código de produção, no lugar da descoberta |
| `--format` | Formato do jscpd (`python` ou `typescript,tsx,javascript,jsx`), no lugar da descoberta. É o valor do jscpd, não o nome da linguagem: `typescript` sozinho deixa de fora os `.tsx`. Com `--source` e `--format` juntos, o comando não olha o código |
| `--sem-indice` | Não roda o índice do CodeGraph |
| `--atualizar` | Troca o bloco do kit que já está no `AGENTS.md` pela versão atual. Só mexe no que está entre as duas marcas; o resto do arquivo fica como estava |
| `--dry-run` | Mostra o que faria, sem escrever nada |

Código de saída: `0` terminou (inclusive quando o índice falha, caso em que mostra o
comando para rodar depois); `2` não foi possível decidir a pasta ou a linguagem, ou a
pasta informada não existe.

Depois do índice, se o `.codegraph/` não estiver ignorado pelo git, o comando acrescenta
`.codegraph/` ao `.gitignore` do projeto.

Garantias: nunca sobrescreve (a única exceção é o `--atualizar`, que troca o bloco do kit no `AGENTS.md`, e só ele). `.mcp.json` que já existe é mostrado, junto com o bloco para
acrescentar, e não é alterado; `AGENTS.md` que já existe recebe o bloco no fim, sem mexer
no resto; `CLAUDE.md` nunca é editado. Rodar de novo não muda nada.

## Manter

- **Índice desatualizado.** O índice é uma foto do código. Depois de muitas mudanças,
  atualize: `npx --yes @colbymchenry/codegraph@1.6.7 sync`.
- **Atualizar versões.** As versões do jscpd e do CodeGraph são constantes em
  `gates/quality_gates/` (a do jscpd em `core.py`, a do CodeGraph em
  `anti_duplicacao.py`) e sobem com uma versão nova do kit, como as demais ferramentas
  ([como lançar](contribuir.md#lançar-uma-versão-do-kit)). Nos projetos que já rodaram o
  comando, o `.mcp.json` guarda a versão antiga até alguém editar.
- **Atualizar o bloco do `AGENTS.md`.** Quando uma versão nova do kit muda as regras
  (a 0.7.1 acrescentou a do docstring e a dica de busca; a 0.7.2 trouxe `Args`/`Returns` e a regra do histórico em `docs/historico.md`), os projetos que já rodaram o
  comando continuam com o bloco antigo. Atualize o kit (`pip install --upgrade`, como em
  [Rodar na máquina](adocao.md#rodar-na-máquina)) e rode `anti-duplicacao --atualizar` na
  pasta de cada projeto. Ele reconhece o bloco da 0.7.0 e o das versões seguintes; se o
  bloco foi editado à mão, não mexe e diz como proceder.
- **Remover.** Apague `.mcp.json`, o bloco do `AGENTS.md` e a pasta `.codegraph/`.

## Como buscar: `codegraph_search` com 3 palavras

Medido no código real do `back-reputacional` (cerca de 150 arquivos), com 40 funções e
classes escolhidas ao acaso que já tinham docstring. A consulta usa palavras da primeira
linha do docstring que **não** estão no nome:

| Consulta | Achou a função |
|---|---|
| `codegraph_search`, 1 palavra, até 10 resultados | 67% (27 de 40) |
| `codegraph_search`, 1 palavra, até 50 resultados | 92% (37 de 40) |
| `codegraph_search`, 2 palavras, até 10 resultados | 77% (31 de 40) |
| `codegraph_search`, **3 palavras**, até 10 resultados | **92% (37 de 40)** |
| `codegraph_explore`, 3 palavras | 50% (20 de 40) |
| `codegraph_explore`, a primeira linha inteira como frase | 27% (11 de 40) |

O que isso diz:

- **Uma palavra só costuma achar, mas se perde:** a função existe no índice (92% com 50
  resultados), mas nomes e campos com a mesma palavra aparecem antes do docstring. Com 3
  palavras, o que casa com várias sobe.
- **`codegraph_explore` serve para ler, não para procurar:** acha menos e devolve cerca de
  21 mil caracteres por consulta (mais de 5 mil tokens), contra cerca de 1 mil do
  `codegraph_search`. Por isso o bloco do `AGENTS.md` manda procurar com o `search` e ler o
  candidato com o `explore`.
- **Frase inteira não ajuda:** palavras soltas e distintivas funcionam melhor do que uma
  descrição em linguagem natural.

E o efeito do docstring, no mesmo projeto: uma função nova com o nome `frente_por_rotulo` e
sem docstring não foi achada por `canal`, `digitado canal` nem `converte digitado` (0 de 3);
depois de escrever o docstring "Converte o rótulo digitado na frente correspondente (nome,
texto, canal)." foi achada por todas (3 de 3). Palavras que estão só no docstring são
invisíveis sem ele.

Os números valem para código que já tem docstring e são de um projeto só; não há medição em
outras bases.

## Docstring: o texto que a busca enxerga

A busca do CodeGraph acha o código pelo nome e pelo texto do docstring e dos comentários
**acima** da declaração (os de dentro do corpo e os do fim da linha não são indexados). Por
isso a regra 4 do `AGENTS.md` pede docstring no padrão do kit em todo código público novo, e o kit
oferece o gate opcional `require_docstring`, que faz o CI cobrar a existência do docstring em
função, método e classe novos ([módulo Python](modulo-python.md#docstring-opcional)).

- O padrão (uma linha, com sinônimos, sem verbosidade), os exemplos e a tabela do que a
  busca indexa, medida em Python e em TypeScript, estão em
  [Padrão de docstring](docstring.md).
- O gate confere que o docstring existe, não que é bom, e só vale para Python. Em TypeScript
  a mesma regra vai no `AGENTS.md`, sem gate.

## Problemas comuns

| Sintoma | Causa provável | O que fazer |
|---|---|---|
| Os servidores não aparecem em `/mcp` | O Claude Code foi aberto fora da pasta do projeto, ou os servidores não foram aprovados, ou a sessão já estava aberta quando o arquivo foi criado | Feche, abra na pasta do projeto, aprove. `claude mcp list` confirma |
| `npx nao encontrado` | Node.js não instalado | Instale o Node.js e rode `anti-duplicacao` de novo (ou só o comando do índice, que a saída mostra) |
| O jscpd varre a pasta errada | A descoberta escolheu outra pasta | `anti-duplicacao --source PASTA --format FORMATO`, depois de apagar o `.mcp.json` ou editando-o |
| O agente não segue as regras | Há `CLAUDE.md` sem `@AGENTS.md` | Acrescente a linha `@AGENTS.md` no `CLAUDE.md` |
| O CodeGraph não acha uma função que existe | A busca é por nome, não por significado | Tentar outras palavras; rodar `sync` se o código mudou |
| `.mcp.json` já existe | Projeto com outros servidores | Copie para dentro dele os blocos `jscpd` e `codegraph` que o comando mostrou |

## Privacidade

O CodeGraph guarda o índice em `.codegraph/`, dentro do projeto (`--local-only`), com a
telemetria desligada. O jscpd roda local. Nada do código é enviado para fora por estas
ferramentas; o que o agente faz com o que lê continua sendo regido pelo próprio agente.

## O que foi testado e o que não foi

Testado: o comando (descoberta, não sobrescrever, idempotência, versões, índice e falha do
índice) na suíte do kit, com um `npx` de mentira; o índice real do CodeGraph no código de
um projeto FastAPI de cerca de 150 arquivos; os dois servidores MCP respondendo a um
cliente de teste.

**Testado em uso real:** duas tarefas curtas numa sessão do Claude Code, num backend no
Windows: o agente buscou o que existia com `codegraph_search` e, ao escrever uma função
nova, chamou `check_duplication` e escreveu o docstring no padrão.

**Não testado:** uma sessão do Codex; o quanto o agente efetivamente deixa de duplicar por
causa dele, ao longo de várias tarefas; o comando no Windows pela suíte, que roda em Linux
(ver [testado](testado.md)). Antes de contar com esta camada, rode uma
funcionalidade piloto em um projeto e confira se o agente consultou o CodeGraph e o
`check_duplication`.
