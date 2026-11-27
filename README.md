# Kit de engenharia: gates de qualidade (v0.4.0)

Verificações que rodam em todo pull request, com o mesmo resultado seja o código
escrito por uma pessoa, pelo Claude Code ou pelo Codex. O kit mora em um repositório
só, no GitHub, e os projetos o referenciam por versão: nenhum projeto guarda cópia.

```
LucioFlavioRosa/kit_engfenharia (GitHub)
│
├── projeto no GitHub ──── chama o workflow reutilizável ──── @v0
├── projeto no Azure ───── inclui o template de steps ─────── refs/tags/v0
└── máquina do dev ─────── pip install por git ────────────── @v0
```

Por que no GitHub: o Azure Pipelines consegue usar template e código de um repositório
do GitHub (por service connection), e o GitHub Actions só referencia workflows e
actions hospedados no GitHub.

## Núcleo e módulos

Os gates se dividem em duas partes:

```
gates/quality_gates/
├── core.py            núcleo: vale para qualquer linguagem
└── profiles/          um módulo por linguagem
    ├── python.py
    └── typescript.py  front: TypeScript e JavaScript
```

| Gate | Onde | O que pega | Ferramenta | Resultado |
|---|---|---|---|---|
| testes | Núcleo | Teste quebrado; linha alterada sem cobertura (mínimo 70%) | comando do projeto, diff-cover | Bloqueia |
| duplicacao | Núcleo | Bloco copiado que não existia na branch de destino | jscpd | Bloqueia |
| complexidade | Núcleo | Função acima de 15 que nasce no PR ou que piora | lizard | Bloqueia |
| dependencias | Núcleo | Mudança nos arquivos de dependência | script | Avisa |
| lint | Módulo | Erros prováveis e código sem uso dentro do arquivo: import, variável e parâmetro | ruff (Python), Biome (front) | Bloqueia |
| arquitetura | Módulo | Funcionalidade importando outra; dependência na direção errada | import-linter (Python), dependency-cruiser (front) | Bloqueia |
| sem-uso | Módulo | Código novo que ninguém chama ou importa | vulture (Python), knip (front) | Bloqueia |

Um projeto escolhe o módulo com uma linha no `quality-gates.toml`:

| `profile` | Cobre | Como roda |
|---|---|---|
| `python` | Python | Ferramentas instaladas com o kit, no ambiente do projeto |
| `typescript` (ou `javascript`) | TypeScript e JavaScript, incluindo JSX e TSX | Ferramentas via `npx`, nas versões fixadas pelo kit, sem depender do `node_modules` do projeto |

Sem essa linha, roda só o núcleo: é assim que uma linguagem sem módulo já fica coberta,
desde que o projeto declare a pasta do código e o comando de teste.

Princípios que valem para todos os gates:

- **Tudo é medido contra a branch de destino.** Dívida antiga não bloqueia ninguém; o
  que bloqueia é piorar. Dá para ligar em projeto que já existe.
- **Complexidade é catraca, não teto apertado.** Função abaixo de 15 cresce à vontade.
  Acima de 15 ela não pode nascer nem piorar. Teto apertado leva o agente a fatiar o
  código em funções minúsculas, que é outra forma de over-engineering.
- **Cada falha traz uma linha "Como corrigir".** O agente lê essa linha. Ela diz, por
  exemplo, para apagar o código sem uso em vez de inventar um uso para ele.
- **Dependência só avisa** porque quem bloqueia é o revisor obrigatório dos arquivos de
  dependência.

Sobre o lint:

- **Python:** se o projeto não configura o ruff, valem os padrões da versão fixada
  (0.17.6), que já são amplos (cerca de 400 regras de erro provável, simplificação e
  modernização). Nenhuma delas é teto de complexidade ou de tamanho de função.
- **Front:** valem as regras recomendadas do Biome, com avisos tratados como erro. Se o
  projeto tem um `biome.json`, ele é respeitado, mas import, variável e parâmetro sem
  uso continuam bloqueando. O ESLint do projeto, se houver, não é rodado pelo kit.

Diferença entre os módulos no gate sem-uso: no Python, código usado só pelos testes
conta como sem uso; no front, os testes contam como uso.

## Conteúdo

| Caminho | O que é |
|---|---|
| `gates/quality_gates/core.py` | Os quatro gates do núcleo |
| `gates/quality_gates/profiles/` | Os módulos de linguagem |
| `gates/quality_gates/cli.py` | O comando `quality-gates`: junta núcleo e módulo |
| `gates/pyproject.toml` | Empacotamento e versões fixadas das ferramentas |
| `gates/action.yml` | Action do GitHub que instala e roda os gates |
| `.github/workflows/quality-gates.yml` | Workflow reutilizável que os projetos chamam |
| `gates/azure-steps.yml` | Template de steps do Azure Pipelines |
| `gates/tests/` | Suíte de regressão do kit (38 cenários) |
| `.github/workflows/kit-ci.yml` | CI do próprio kit |
| `examples/` | Arquivos que cada projeto copia |

## 1. Publicar o kit (uma vez)

1. Crie as duas tags na `main`, a exata e a móvel:

   ```
   git checkout main && git pull
   git tag v0.4.0 && git tag v0
   git push origin v0.4.0 v0
   ```

2. Em Settings > Actions > General > Access, libere o uso por outros repositórios.
   Sem isso, os projetos não conseguem chamar o workflow.
3. Proteja a `main`: pull request obrigatório, check `gates-tests` obrigatório e revisão
   do dono do kit (`.github/CODEOWNERS`).

Para projetos no Azure DevOps, em cada projeto do Azure DevOps que for usar o kit:

4. Em Project settings > Service connections, crie uma conexão do tipo GitHub chamada
   `github-kit-engenharia`, autenticada com acesso de leitura ao repositório do kit.
   Na primeira execução, o pipeline pede autorização para usar a conexão.

**Atenção ao dono do repositório.** Enquanto o kit for privado em uma conta pessoal, só
repositórios privados dessa mesma conta conseguem chamar o workflow e a action. Para
projetos que ficam em uma organização do GitHub, mova o kit para essa organização e
troque o caminho em todos os arquivos:

```
grep -rl "LucioFlavioRosa/kit_engfenharia" . | xargs sed -i 's#LucioFlavioRosa/kit_engfenharia#ORG/REPO#g'
```

O consumo pelo Azure Pipelines não tem essa restrição: depende só da service connection.

## 2. Adotar em um projeto

Comum às duas plataformas:

- Copie para a raiz do projeto, com o nome `quality-gates.toml`:
  - `examples/quality-gates.python.toml`, se o projeto é Python;
  - `examples/quality-gates.typescript.toml`, se é front em TypeScript ou JavaScript;
  - `examples/quality-gates.sem-modulo.toml`, se a linguagem não tem módulo. Nesse
    caso, ajuste a pasta do código e o comando de teste.
- **Só Python:** copie o bloco de `examples/pyproject.example.toml` para o
  `pyproject.toml` do projeto e ajuste os nomes dos pacotes.
- **Só front:**
  - copie `examples/dependency-cruiser.example.cjs` para a raiz como
    `.dependency-cruiser.cjs` e ajuste as pastas;
  - crie no `package.json` um script `test:coverage` que rode os testes e grave a
    cobertura em `coverage/lcov.info` (há exemplos para vitest e jest no arquivo de
    configuração);
  - no pipeline, informe `npm ci` como comando de instalação.
- Nos dois módulos, o gate de arquitetura falha enquanto as regras não forem
  declaradas: a estrutura inicial precisa estar escrita.
- Adicione ao `AGENTS.md` do projeto:

  ```
  Antes de abrir um pull request, rode `quality-gates` e corrija cada falha seguindo a
  linha "Como corrigir". Não altere o quality-gates.toml, os contratos de arquitetura
  nem a chamada do pipeline para fazer um gate passar.
  ```

### Projeto no GitHub

1. Copie `examples/github-workflow.yml` para `.github/workflows/quality-gates.yml`.
   Se o projeto não é Python, descomente `install-command` e informe o comando que
   instala as dependências dele (`npm ci` no front).
2. Copie `examples/CODEOWNERS` para `.github/CODEOWNERS` e ajuste o time.
3. Na regra da branch `main` (Settings > Rules), exija o status check dos gates e
   ative "Require review from Code Owners". O check de um workflow reutilizável costuma
   aparecer como `gates / gates`; confirme o nome no primeiro PR.

### Projeto no Azure DevOps

1. Copie `examples/azure-pipelines.yml` para a raiz do repositório e crie um pipeline
   apontando para ele. Se o projeto não é Python, descomente `installCommand`.
2. **Código no Azure Repos:** o gatilho de PR não vem do YAML. Em Repos > Branches >
   `main` > Branch policies > Build validation, adicione o pipeline como obrigatório.
3. Na mesma tela, em "Automatically included reviewers", adicione o grupo dos Líderes
   de Portfólio como revisor obrigatório para os caminhos:
   `/azure-pipelines.yml;/quality-gates.toml;/pyproject.toml;/requirements*.txt;/vulture_whitelist.py;/package.json;/.dependency-cruiser.cjs;/biome.json`
4. **Código no GitHub rodando Azure Pipelines:** o bloco `pr` do YAML já dispara, e a
   proteção da branch é a do GitHub (use o `examples/CODEOWNERS`).

O revisor obrigatório por caminho tem duas funções: aprovar mudança de dependência e
impedir que o mesmo PR que falha em um gate afrouxe o gate.

### Ajustes por projeto

No `quality-gates.toml` do projeto. Com um módulo tudo é opcional; sem módulo,
`source` e `test_command` são obrigatórios.

| Chave | Padrão | Para que serve |
|---|---|---|
| `profile` | nenhum | Módulo de linguagem. Hoje: `python`, `typescript` |
| `source` | `app` no Python, `src` no front | Pasta do código de produção |
| `test_command` | pytest no Python, `npm run test:coverage` no front | Comando que roda os testes e gera o relatório de cobertura |
| `coverage_report` | arquivo temporário no Python, `coverage/lcov.info` no front | Onde o comando grava o relatório (Cobertura, JaCoCo, Clover ou LCOV) |
| `diff_coverage_min` | `70` | % mínimo de cobertura das linhas alteradas |
| `complexity_limit` | `15` | Linha a partir da qual a complexidade não pode nascer nem piorar |
| `manifests` | os mais comuns de cada linguagem | Arquivos de dependência que geram aviso quando mudam |
| `tests` | `tests` | Só Python: pasta dos testes |
| `ignore_decorators` | rotas FastAPI, validadores Pydantic, tasks | Só Python: decoradores que contam como uso para o gate sem-uso |

No `test_command`, `{coverage_report}`, `{source}`, `{tests}` e `{python}` são trocados
pelos valores correspondentes.

Falso positivo do gate sem-uso (código chamado por reflexão ou por framework): no
Python, registre o nome em `vulture_whitelist.py` na raiz do projeto; no front, declare
o ponto de entrada em um `knip.json`. Os dois arquivos ficam sob revisor obrigatório de
propósito.

## 3. Rodar na máquina (pessoa ou agente)

Em projeto Python, instale no ambiente virtual do projeto, porque os gates rodam os
testes dele. Nas outras linguagens, qualquer ambiente Python serve.

```
pip install "quality-gates @ git+https://github.com/LucioFlavioRosa/kit_engfenharia@v0#subdirectory=gates"
quality-gates                        # compara com origin/main
quality-gates --base origin/develop
```

Precisa de Python 3.11+, Node.js (o gate de duplicação roda o jscpd via `npx`) e do
histórico do git. Mudanças ainda não commitadas entram na comparação. A primeira linha
da saída mostra a versão do kit e o módulo em uso. Para atualizar depois de uma versão
nova, repita o mesmo `pip install`. Códigos de saída: 0 passou, 1 algum gate falhou,
2 ambiente incompleto.

## 4. Adicionar um módulo de linguagem

Um módulo é um arquivo em `gates/quality_gates/profiles/`, com o nome da linguagem.
Use `python.py` ou `typescript.py` como modelo. Cada um declara:

| Nome | O que é |
|---|---|
| `NAME` | Nome do módulo, igual ao do arquivo |
| `DEFAULTS` | Padrões da linguagem: `source`, `test_command`, `manifests` e o que mais o módulo usar |
| `GATES` | Lista de `(nome, função)` com os gates específicos: lint, arquitetura, sem-uso |
| `HINTS` | A linha "Como corrigir" de cada gate do módulo |
| `dependency_names` | Opcional: lê os arquivos de dependência e devolve os nomes, para o aviso citar a biblioteca |

Cada gate recebe um `Context` (raiz do repositório, configuração, commit de base,
arquivos alterados) e devolve o status (`PASSOU`, `FALHOU` ou `AVISO`) com as linhas de
detalhe. O núcleo, os pipelines e os projetos que já usam o kit não mudam.

Antes de publicar um módulo:

1. Acrescente os cenários dele em `gates/tests/`, no formato de
   `test_python_module.py`: um projeto de exemplo, uma mudança por cenário, e a
   conferência de que o gate certo, e só ele, acusa.
2. Inclua as ferramentas do módulo em `gates/pyproject.toml` (ou, se não forem
   Python, no `action.yml` e no `azure-steps.yml`) com versão fixada.
3. Acrescente um `examples/quality-gates.<linguagem>.toml`.

## 5. Lançar uma versão do kit

Toda mudança no kit atinge todos os projetos no próximo pull request deles.

1. Abra um PR no kit. O CI roda a suíte de regressão (`pytest gates/tests -q`).
2. No mesmo PR, suba o número da versão em dois lugares: `VERSION` em
   `gates/quality_gates/__init__.py` e a linha `uses: .../gates@vX.Y.Z` em
   `.github/workflows/quality-gates.yml`. A suíte falha se os dois divergirem.
3. Depois do merge, crie a tag exata e mova a tag do major:

   ```
   git tag v0.5.0 && git tag -f v0
   git push origin v0.5.0 && git push -f origin v0
   ```

Projetos em `@v0` (GitHub) ou `refs/tags/v0` (Azure) passam a usar a versão nova.
Para segurar um projeto em uma versão, aponte para a tag exata (`@v0.4.0`). Mudança
incompatível vira `v1`, e os projetos migram quando trocarem a referência.

Ao atualizar as ferramentas em `gates/pyproject.toml`, atualize todas juntas e deixe a
suíte dizer o que mudou de comportamento.

## O que foi testado e o que não foi

Testado localmente:

- A suíte de regressão (38 cenários):
  - módulo Python: PR limpo passa; cada violação é acusada pelo gate certo e só por ele;
  - módulo de front, em um projeto TypeScript: o mesmo, incluindo o mínimo de lint
    quando o projeto desliga a regra;
  - núcleo sozinho, em um projeto JavaScript: os quatro gates funcionam sem módulo, com
    cobertura em LCOV;
  - detecção da branch de destino com as variáveis do GitHub Actions e do Azure
    Pipelines; erros de configuração; versão do workflow coerente com a do pacote.
- Instalação em ambiente virtual novo a partir de `pip install ./gates`, como faz o CI
  do kit.
- Sintaxe: os três workflows do GitHub passaram no `actionlint`.

Não testado, porque depende das plataformas reais:

- Nenhum YAML foi executado com sucesso no GitHub nem no Azure DevOps.
- O acesso entre repositórios privados e a service connection do Azure.
- O nome exato do status check no GitHub e o formato do filtro de caminhos do revisor
  obrigatório no Azure Repos.
- O módulo de front em um projeto real. O projeto da suíte é TypeScript sem
  dependências, com o test runner do Node. Não há cenário com React, Vite ou Next
  instalados, nem com Vue, Angular ou Svelte.
- O núcleo em linguagens além de Python, JavaScript e TypeScript. As ferramentas
  suportam Java e C#, mas não há cenário na suíte para elas.

Antes de tornar o check obrigatório, abra um PR de teste em um projeto de cada plataforma.

## Fora desta versão

- Módulo Java.
- Comando próprio do projeto como gate adicional.
- Mais de um projeto por repositório (por exemplo, front e back em linguagens diferentes).
- Orçamento por ponto de BCP, abstração de uso único e revisão por agente: dependem de
  histórico para calibrar.
- Varredura de segurança (SAST, segredos, dependências vulneráveis).
- Skills, AGENTS.md base e templates de projeto: este repositório é o lugar deles, mas
  ainda não estão aqui.
- Obrigatoriedade no nível da organização. No GitHub Enterprise Cloud, um ruleset da
  organização pode exigir um workflow em todos os repositórios, sem depender de cada
  projeto adicionar a chamada.
