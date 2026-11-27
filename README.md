# Kit de engenharia: gates de qualidade (v0.2.0)

Sete verificações que rodam em todo pull request de um projeto Python. O kit mora em
um repositório só, no GitHub, e os projetos o referenciam por versão: nenhum projeto
guarda cópia dos gates.

```
LucioFlavioRosa/kit_engfenharia (GitHub)
│
├── projeto no GitHub ──── chama o workflow reutilizável ──── @v0
├── projeto no Azure ───── inclui o template de steps ─────── refs/tags/v0
└── máquina do dev ─────── pip install por git ────────────── @v0
```

Nos três caminhos roda o mesmo script (`gates/run_gates.py`), então o resultado é
idêntico, seja o código escrito por uma pessoa, pelo Claude Code ou pelo Codex.

Por que no GitHub: o Azure Pipelines consegue usar template e código de um repositório
do GitHub (por service connection), e o GitHub Actions só referencia workflows e
actions hospedados no GitHub.

## Conteúdo

| Caminho | O que é |
|---|---|
| `gates/run_gates.py` | O script dos gates |
| `gates/pyproject.toml` | Empacotamento e versões fixadas das ferramentas |
| `gates/action.yml` | Action do GitHub que instala e roda os gates |
| `.github/workflows/quality-gates.yml` | Workflow reutilizável que os projetos chamam |
| `gates/azure-steps.yml` | Template de steps do Azure Pipelines |
| `gates/tests/` | Suíte de regressão do kit (16 cenários) |
| `.github/workflows/kit-ci.yml` | CI do próprio kit |
| `examples/` | Arquivos que cada projeto copia: chamador do pipeline, CODEOWNERS, blocos do pyproject |

## 1. Publicar o kit (uma vez)

1. Faça o merge deste conteúdo na `main` de `LucioFlavioRosa/kit_engfenharia`.
2. Crie as duas tags, a exata e a móvel:

   ```
   git checkout main && git pull
   git tag v0.2.0 && git tag v0
   git push origin v0.2.0 v0
   ```

3. Em Settings > Actions > General > Access, libere o uso por outros repositórios.
   Sem isso, os projetos não conseguem chamar o workflow.
4. Proteja a `main`: pull request obrigatório, check `gates-tests` obrigatório e revisão
   do dono do kit (`.github/CODEOWNERS`).

Para projetos no Azure DevOps, em cada projeto do Azure DevOps que for usar o kit:

5. Em Project settings > Service connections, crie uma conexão do tipo GitHub chamada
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

- Copie os blocos de `examples/pyproject.example.toml` para o `pyproject.toml` do
  projeto e ajuste os nomes dos pacotes. O gate de arquitetura falha enquanto os
  contratos não forem declarados: a estrutura inicial precisa estar escrita.
- Adicione ao `AGENTS.md` do projeto:

  ```
  Antes de abrir um pull request, rode `quality-gates` e corrija cada falha seguindo a
  linha "Como corrigir". Não altere limites no pyproject.toml, contratos de arquitetura
  nem a chamada do pipeline para fazer um gate passar.
  ```

### Projeto no GitHub

1. Copie `examples/github-workflow.yml` para `.github/workflows/quality-gates.yml`.
2. Copie `examples/CODEOWNERS` para `.github/CODEOWNERS` e ajuste o time.
3. Na regra da branch `main` (Settings > Rules), exija o status check dos gates e
   ative "Require review from Code Owners". O check de um workflow reutilizável costuma
   aparecer como `gates / gates`; confirme o nome no primeiro PR.

### Projeto no Azure DevOps

1. Copie `examples/azure-pipelines.yml` para a raiz do repositório e crie um pipeline
   apontando para ele.
2. **Código no Azure Repos:** o gatilho de PR não vem do YAML. Em Repos > Branches >
   `main` > Branch policies > Build validation, adicione o pipeline como obrigatório.
3. Na mesma tela, em "Automatically included reviewers", adicione o grupo dos Líderes
   de Portfólio como revisor obrigatório para os caminhos:
   `/azure-pipelines.yml;/pyproject.toml;/requirements*.txt;/vulture_whitelist.py`
4. **Código no GitHub rodando Azure Pipelines:** o bloco `pr` do YAML já dispara, e a
   proteção da branch é a do GitHub (use o `examples/CODEOWNERS`).

O revisor obrigatório por caminho tem duas funções: aprovar dependência nova e impedir
que o mesmo PR que falha em um gate afrouxe o gate.

## 3. Rodar na máquina (pessoa ou agente)

No ambiente virtual do projeto, porque os gates rodam os testes do projeto:

```
pip install "quality-gates @ git+https://github.com/LucioFlavioRosa/kit_engfenharia@v0#subdirectory=gates"
quality-gates                        # compara com origin/main
quality-gates --base origin/develop
```

Precisa de Python 3.11+, Node.js (o gate de duplicação roda o jscpd via `npx`) e do
histórico do git. Mudanças ainda não commitadas entram na comparação. A primeira linha
da saída mostra a versão do kit em uso. Para atualizar depois de uma versão nova,
repita o mesmo `pip install`. Códigos de saída: 0 passou, 1 algum gate falhou,
2 ambiente incompleto.

## 4. Lançar uma versão do kit

Toda mudança no kit atinge todos os projetos no próximo pull request deles.

1. Abra um PR no kit. O CI roda a suíte de regressão (`pytest gates/tests -q`).
2. No mesmo PR, suba o número da versão em dois lugares: `VERSION` em
   `gates/run_gates.py` e a linha `uses: .../gates@vX.Y.Z` em
   `.github/workflows/quality-gates.yml`. A suíte falha se os dois divergirem.
3. Depois do merge, crie a tag exata e mova a tag do major:

   ```
   git tag v0.3.0 && git tag -f v0
   git push origin v0.3.0 && git push -f origin v0
   ```

Projetos em `@v0` (GitHub) ou `refs/tags/v0` (Azure) passam a usar a versão nova.
Para segurar um projeto em uma versão, aponte para a tag exata (`@v0.2.0`). Mudança
incompatível vira `v1`, e os projetos migram quando trocarem a referência.

Ao atualizar as ferramentas em `gates/pyproject.toml`, atualize todas juntas e deixe a
suíte dizer o que mudou de comportamento.

## Os gates

| Gate | O que pega | Ferramenta | Resultado |
|---|---|---|---|
| lint | Regras do ruff do projeto, com um mínimo garantido: import, variável e argumento sem uso; código comentado; `except` genérico | ruff | Bloqueia |
| testes | Teste quebrado; linha alterada sem cobertura (mínimo 70%) | pytest, diff-cover | Bloqueia |
| arquitetura | Funcionalidade importando outra; dependência na direção errada | import-linter | Bloqueia |
| duplicacao | Bloco copiado que não existia na branch de destino | jscpd | Bloqueia |
| complexidade | Função acima de 15 que nasce no PR ou que piora | radon | Bloqueia |
| sem-uso | Função, classe ou método novo que ninguém chama | vulture | Bloqueia |
| dependencias | Biblioteca nova em `pyproject.toml` ou `requirements*.txt` | script | Avisa |

- **Tudo é medido contra a branch de destino.** Dívida antiga não bloqueia ninguém; o
  que bloqueia é piorar. Dá para ligar em projeto que já existe.
- **Complexidade é catraca, não teto apertado.** Função abaixo de 15 cresce à vontade.
  Acima de 15 ela não pode nascer nem piorar. Teto apertado leva o agente a fatiar o
  código em funções minúsculas, que é outra forma de over-engineering.
- **Cada falha traz uma linha "Como corrigir".** O agente lê essa linha. Ela diz, por
  exemplo, para apagar o código sem uso em vez de inventar um uso para ele.
- **Dependência nova só avisa** porque quem bloqueia é o revisor obrigatório dos
  arquivos de dependência.
- **Lint:** se o projeto não configura o ruff, valem os padrões da versão fixada
  (0.17.6), que já são amplos (cerca de 400 regras de erro provável, simplificação e
  modernização). Nenhuma delas é teto de complexidade ou de tamanho de função.

### Ajustes por projeto

Em `[tool.quality_gates]` no `pyproject.toml` do projeto:

| Chave | Padrão | Para que serve |
|---|---|---|
| `source` | `app` | Pasta do código de produção |
| `tests` | `tests` | Pasta dos testes |
| `diff_coverage_min` | `70` | % mínimo de cobertura das linhas alteradas |
| `complexity_limit` | `15` | Linha a partir da qual a complexidade não pode nascer nem piorar |
| `ignore_decorators` | rotas FastAPI, validadores Pydantic, tasks | Decoradores que contam como uso para o gate sem-uso |

Falso positivo do gate sem-uso (código chamado por reflexão ou por framework): registre
o nome em `vulture_whitelist.py` na raiz do projeto. O arquivo fica sob revisor
obrigatório de propósito.

## O que foi testado e o que não foi

Testado localmente:

- A suíte de regressão (16 cenários): PR limpo passa; cada violação é acusada pelo gate
  certo e só por ele; detecção da branch de destino com as variáveis do GitHub Actions
  e do Azure Pipelines; versão do workflow coerente com a do script.
- Os passos da action do GitHub e do template do Azure, reproduzidos à mão a partir de
  uma tag do kit, em ambientes virtuais limpos.
- A instalação por git com tag e subdiretório, e a suíte rodando a partir de
  `pip install ./gates`, como faz o CI do kit.
- Sintaxe: os três workflows do GitHub passaram no `actionlint`; `action.yml` e os dois
  YAMLs do Azure tiveram a sintaxe validada.

Não testado, porque depende das plataformas reais:

- Nenhum YAML foi executado no GitHub nem no Azure DevOps.
- O acesso entre repositórios privados (passo 4 da publicação) e a service connection
  do Azure.
- O nome exato do status check no GitHub e o formato do filtro de caminhos do revisor
  obrigatório no Azure Repos.

Antes de tornar o check obrigatório, publique o kit e abra um PR de teste em um projeto
de cada plataforma.

## Fora desta versão

- TypeScript/React.
- Orçamento por ponto de BCP, abstração de uso único e revisão por agente: dependem de
  histórico para calibrar.
- Varredura de segurança (SAST, segredos, dependências vulneráveis).
- Skills, AGENTS.md base e templates de projeto: este repositório é o lugar deles, mas
  ainda não estão aqui.
- Obrigatoriedade no nível da organização. No GitHub Enterprise Cloud, um ruleset da
  organização pode exigir um workflow em todos os repositórios, sem depender de cada
  projeto adicionar a chamada.
