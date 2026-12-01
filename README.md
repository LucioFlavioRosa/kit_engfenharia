# Kit de engenharia: gates de qualidade (v0.7.0)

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
└── profiles/          um módulo por linguagem ou tipo de projeto
    ├── python.py
    ├── typescript.py  front: TypeScript e JavaScript
    └── datascience.py ciência de dados: os gates de Python e mais três
```

| Gate | Onde | O que pega | Ferramenta | Resultado |
|---|---|---|---|---|
| testes | Núcleo | Teste quebrado; linha alterada sem cobertura (mínimo 70%) | comando do projeto, diff-cover | Bloqueia |
| duplicacao | Núcleo | Bloco copiado que não existia na branch de destino; se o projeto pedir, também a cópia com nomes ou valores trocados | jscpd | Bloqueia |
| complexidade | Núcleo | Função acima de 15 que nasce no PR ou que piora | lizard | Bloqueia |
| dependencias | Núcleo | Mudança nos arquivos de dependência | script | Avisa |
| lint | Módulo | Erros prováveis e código sem uso dentro do arquivo: import, variável e parâmetro | ruff (Python), Biome (front) | Bloqueia |
| arquitetura | Módulo | Funcionalidade importando outra; dependência na direção errada | import-linter (Python), dependency-cruiser (front) | Bloqueia |
| sem-uso | Módulo | Código novo que ninguém chama ou importa | vulture (Python), knip (front) | Bloqueia |
| notebooks | Ciência de dados | Notebook alterado com resultado salvo; função ou classe nova dentro de notebook | script | Bloqueia |
| arquivos | Ciência de dados | Arquivo de dados ou de modelo dentro do git; arquivo acima de 1 MB | script | Bloqueia |
| modelo | Ciência de dados | Métrica do modelo pior que a referência versionada | comando do projeto | Bloqueia; opcional |

Um projeto escolhe o módulo com uma linha no `quality-gates.toml`:

| `profile` | Cobre | Como roda |
|---|---|---|
| `python` | Python | Ferramentas instaladas com o kit, no ambiente do projeto |
| `typescript` (ou `javascript`) | TypeScript e JavaScript, incluindo JSX e TSX | Ferramentas via `npx`, nas versões fixadas pelo kit, sem depender do `node_modules` do projeto |
| `datascience` | Projeto de dados em Python: tudo do módulo `python`, mais notebooks, arquivos e modelo | Como o módulo `python` |

Sem essa linha, roda só o núcleo: é assim que uma linguagem sem módulo já fica coberta,
desde que o projeto declare a pasta do código e o comando de teste.

Princípios que valem para todos os gates:

- **Tudo é medido contra a branch de destino.** Dívida antiga não bloqueia ninguém; o
  que bloqueia é piorar. Dá para ligar em projeto que já existe. Na prática:
  - **lint:** import e variável sem uso bloqueiam em qualquer ponto de um arquivo que
    o PR tocou, porque apagar é barato. As demais regras, incluindo argumento sem uso,
    só bloqueiam nas linhas que o PR adicionou ou alterou: tirar um argumento antigo
    muda a assinatura e todos os que chamam a função;
  - **sem-uso:** só bloqueia o que foi declarado em linha nova. Função ou export antigo
    sem uso não bloqueia;
  - **arquitetura:** as violações que já existem ficam registradas uma vez (ver a
    adoção, abaixo) e só violação nova bloqueia;
  - **duplicação e complexidade:** comparam com o que existia na branch de destino.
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
  Argumento sem uso não é cobrado em função que um framework registra por decorador
  (rota, validador, tratador de evento): em uma rota do FastAPI, a dependência que
  exige login é um argumento que o corpo não usa. A lista de decoradores é a chave
  `ignore_decorators`.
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
| `gates/quality_gates/anti_duplicacao.py` | O comando `anti-duplicacao`: prepara o projeto para evitar duplicação antes da escrita |
| `gates/pyproject.toml` | Empacotamento e versões fixadas das ferramentas |
| `gates/action.yml` | Action do GitHub que instala e roda os gates |
| `.github/workflows/quality-gates.yml` | Workflow reutilizável que os projetos chamam |
| `gates/azure-steps.yml` | Template de steps do Azure Pipelines |
| `gates/tests/` | Suíte de regressão do kit (123 cenários) |
| `.github/workflows/kit-ci.yml` | CI do próprio kit |
| `examples/` | Arquivos que cada projeto copia |

## 1. Publicar o kit (uma vez)

1. Crie as duas tags na `main`, a exata e a móvel:

   ```
   git checkout main && git pull
   git tag v0.7.0 && git tag v0
   git push origin v0.7.0 v0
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
  - `examples/quality-gates.datascience.toml`, se é um projeto de dados em Python;
  - `examples/quality-gates.sem-modulo.toml`, se a linguagem não tem módulo. Nesse
    caso, ajuste a pasta do código e o comando de teste.
- **Python e ciência de dados:** copie o bloco de `examples/pyproject.example.toml`
  para o `pyproject.toml` do projeto e ajuste os nomes dos pacotes.
- **Só front:**
  - copie `examples/dependency-cruiser.example.cjs` para a raiz como
    `.dependency-cruiser.cjs` e ajuste as pastas;
  - crie no `package.json` um script `test:coverage` que rode os testes e grave a
    cobertura em `coverage/lcov.info`, listando todos os arquivos de produção (há
    exemplos para vitest e jest no arquivo de configuração; o motivo está em
    "Calibrar o gate de testes");
  - no pipeline, informe `npm ci` como comando de instalação.
- Nos dois módulos, o gate de arquitetura falha enquanto as regras não forem
  declaradas: a estrutura inicial precisa estar escrita.

**Projeto que já existe e tem violações de arquitetura.** Registre-as uma vez, para o
gate cobrar só as novas:

- **Front:** gere a linha de base e faça commit do arquivo
  `.dependency-cruiser-known-violations.json`:

  ```
  npx -p dependency-cruiser@18.9.0 -p typescript@6.0.3 depcruise src --config .dependency-cruiser.cjs --baseline
  ```

- **Python:** liste as exceções em `ignore_imports`, dentro do contrato correspondente
  no `pyproject.toml`.

**Front com Vitest:** a cobertura precisa do pacote `@vitest/coverage-v8` nas
dependências de desenvolvimento.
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

   **Se os testes precisam de um serviço** (banco, fila, emulador), copie
   `examples/github-workflow.com-servicos.yml` no lugar. O workflow reutilizável não
   recebe serviços; nesse arquivo o kit entra como um passo dentro de um job do
   próprio projeto, que declara o serviço e as variáveis de ambiente.
2. Copie `examples/CODEOWNERS` para `.github/CODEOWNERS` e ajuste o time.
3. Na regra da branch `main` (Settings > Rules), exija o status check dos gates e
   ative "Require review from Code Owners". O check de um workflow reutilizável costuma
   aparecer como `gates / gates`; confirme o nome no primeiro PR.

### Projeto no Azure DevOps

1. Copie `examples/azure-pipelines.yml` para a raiz do repositório e crie um pipeline
   apontando para ele. Se o projeto não é Python, descomente `installCommand`.
   Se os testes precisam de um serviço, declare-o no job do próprio projeto
   (`resources.containers` e `services`) e inclua o template normalmente: ele é só
   uma lista de passos.
2. **Código no Azure Repos:** o gatilho de PR não vem do YAML. Em Repos > Branches >
   `main` > Branch policies > Build validation, adicione o pipeline como obrigatório.
3. Na mesma tela, em "Automatically included reviewers", adicione o grupo dos Líderes
   de Portfólio como revisor obrigatório para os caminhos:
   `/azure-pipelines.yml;/quality-gates.toml;/pyproject.toml;/requirements*.txt;/vulture_whitelist.py;/package.json;/.dependency-cruiser.cjs;/.dependency-cruiser-known-violations.json;/biome.json`
4. **Código no GitHub rodando Azure Pipelines:** o bloco `pr` do YAML já dispara, e a
   proteção da branch é a do GitHub (use o `examples/CODEOWNERS`).

O revisor obrigatório por caminho tem duas funções: aprovar mudança de dependência e
impedir que o mesmo PR que falha em um gate afrouxe o gate.

### Ajustes por projeto

No `quality-gates.toml` do projeto. Com um módulo tudo é opcional; sem módulo,
`source` e `test_command` são obrigatórios.

| Chave | Padrão | Para que serve |
|---|---|---|
| `profile` | nenhum | Módulo do projeto. Hoje: `python`, `typescript`, `datascience` |
| `source` | `app` no Python, `src` no front | Pasta do código de produção |
| `test_command` | pytest no Python, `npm run test:coverage` no front | Comando que roda os testes e gera o relatório de cobertura |
| `coverage_report` | arquivo temporário no Python, `coverage/lcov.info` no front | Onde o comando grava o relatório (Cobertura, JaCoCo, Clover ou LCOV) |
| `diff_coverage_min` | `70` | % mínimo de cobertura das linhas alteradas |
| `diff_coverage_include` | nenhum: vale o repositório todo | Padrões das pastas onde esse mínimo é cobrado. Linha alterada fora delas não entra na conta |
| `complexity_limit` | `15` | Linha a partir da qual a complexidade não pode nascer nem piorar |
| `manifests` | os mais comuns de cada linguagem | Arquivos de dependência que geram aviso quando mudam |
| `duplication_ignore` | arquivos de teste, no front | Arquivos fora do gate de duplicação. No front os testes ficam ao lado do código, e bloco repetido em teste é comum |
| `duplication_renamed` | `false` | Com `true`, a cópia em que só mudaram os nomes (variável, função, tabela) ou os valores (texto, número) também bloqueia. Sem ela, só bloco idêntico bloqueia |
| `test_files` | nomes usuais: `*.test.*`, `*.spec.*`, `*_test.*`, `test_*.py`, `*Test.java`, `__tests__/` | Como reconhecer arquivo de teste. Ele não é cobrado por ficar fora do relatório de cobertura |
| `tests` | `tests` | Só Python: pasta dos testes |
| `ignore_decorators` | rotas FastAPI, validadores Pydantic, eventos do SQLAlchemy, tasks | Só Python: decoradores com que um framework registra a função. Ela conta como usada no gate sem-uso, e os argumentos dela não são cobrados no lint |
| `entry_points` | `["main.py"]` | Só Python: arquivos fora de `source` que usam o código dele. O que eles chamam conta como usado no gate sem-uso |
| `notebook_outputs_allowed` | nenhum | Só ciência de dados: notebooks que podem guardar o resultado das células |
| `max_file_kb` | `1024` | Só ciência de dados: tamanho máximo de um arquivo que o PR cria ou altera |
| `data_extensions` | CSV, Parquet, Excel, pickle, pesos de modelo e bancos locais | Só ciência de dados: extensões que não entram no git |
| `data_allowed` | `["tests/**"]` | Só ciência de dados: onde arquivo de dados pode ficar |
| `model_command`, `model_baseline` | nenhum: gate desligado | Só ciência de dados: comando que avalia o modelo e arquivo de referência das métricas |
| `model_higher_is_better`, `model_lower_is_better` | nenhum | Só ciência de dados: as métricas conferidas e o sentido de cada uma |
| `model_tolerance` | `0` | Só ciência de dados: oscilação aceita, como fração da referência (`0.01` é 1%) |
| `model_paths` | nenhum: avalia sempre | Só ciência de dados: a avaliação só roda se o PR tocar um destes caminhos |

No `test_command`, `{coverage_report}`, `{source}`, `{tests}` e `{python}` são trocados
pelos valores correspondentes. `{changed_files}` é trocado pelos arquivos que o PR
alterou (ver abaixo).

### Calibrar o gate de testes

As duas calibragens abaixo são opcionais. Sem elas, o gate roda o comando de teste como
está escrito e cobra o mínimo de cobertura em todas as linhas alteradas.

**Cobrar a cobertura só onde a regra mora.** Em front é comum a regra ficar em pastas
de lógica, com teste, e a tela só montar. Um mínimo único bloquearia quase todo PR de
tela. Declare as pastas onde o mínimo vale:

```toml
diff_coverage_include = ["src/dominio/**", "src/api/**"]
```

- `**` atravessa subpastas.
- O resultado do gate passa a mostrar onde a cobertura foi cobrada.
- Um padrão que não casa com nenhum arquivo é erro de configuração (código 2). Assim um
  erro de digitação não desliga o gate em silêncio.
- Os testes continuam rodando e continuam bloqueando se quebrarem, em qualquer pasta.

**Rodar só os testes ligados ao PR.** Quando a suíte inteira é lenta e já roda em outro
job do pipeline, o comando de teste pode receber os arquivos alterados. Com Vitest:

```toml
test_command = 'npx vitest related {changed_files} --run --coverage --coverage.reporter=lcov "--coverage.include=src/**/*.{ts,tsx}"'
```

- `{changed_files}` vira a lista dos arquivos que o PR criou ou alterou, com o caminho a
  partir da raiz do repositório.
- Se o PR só apagou arquivos, o comando não roda e o gate passa.
- Quem escolhe os testes é a ferramenta do projeto, pelos imports. No Vitest, mudança no
  `package.json` ou na configuração roda a suíte inteira.
- Este modo não substitui a suíte inteira: mantenha-a em outro job.

**Arquivo que nenhum teste executa.** Vitest e Jest, por padrão, só põem no relatório
de cobertura os arquivos que algum teste carregou. Para um arquivo novo sem teste não
passar despercebido, o gate confere os arquivos alterados que têm função em linha nova:
se o relatório não mede nenhuma linha do arquivo, as linhas novas dentro de função
contam como sem cobertura, junto com o resto do PR. Vale com ou sem as calibragens.

- Arquivos de teste ficam fora dessa conferência (chave `test_files`).
- Só entram os tipos de arquivo que o relatório mede. Uma migração SQL com função
  dentro não é cobrada em um projeto cuja cobertura só mede Python.
- Pedir a lista completa de arquivos no comando de teste continua recomendado, com
  `--coverage.include` no Vitest ou `--collectCoverageFrom` no Jest: o resultado passa a
  mostrar as linhas exatas, em vez de uma contagem aproximada.
- No módulo Python o comando padrão já lista tudo.

### Calibrar o gate de duplicação

Por padrão o gate acusa o trecho que se repete igual, com pelo menos 5 linhas e 50
tokens. A cópia adaptada escapa: quem copia uma função e troca o nome da tabela e das
variáveis muda um nome em cada linha, e não sobra trecho idêntico.

Para cobrar também essa cópia:

```toml
duplication_renamed = true
```

- Com a chave, dois trechos contam como iguais quando só mudam os nomes ou os valores
  (texto e número). A troca precisa ser coerente: cada nome de um lado corresponde a um
  nome só do outro.
- Continua valendo a regra do kit: só bloqueia o que nasce no PR. A cópia que já está
  na branch de destino não bloqueia ninguém.
- A chave é opcional e vem desligada porque acusa bem mais. Em um projeto real de
  FastAPI (cerca de 150 arquivos), os blocos que a ferramenta enxerga no código inteiro
  foram de 62 para 524. De 39 pares de funções copiadas e adaptadas que o projeto já
  tinha, o padrão teria bloqueado o PR de 13 e a chave, o de 31.
- Não foi medido quantos PRs legítimos a chave barra. Ligue em um projeto e observe
  alguns PRs antes de tornar o check obrigatório.

Quando o gate falha, o detalhe lista só os blocos que nasceram no PR, um por linha, com
o lado novo na frente:

```
[FALHOU] duplicacao
    app/features/customers/service.py:5-14 repete app/features/orders/service.py:4-13 (10 linhas)
```

Na cópia adaptada a linha diz `repete com nomes ou valores trocados`.

### Módulo de ciência de dados

Com `profile = "datascience"` rodam todos os gates do módulo Python e mais três. Os
gates de Python só alcançam arquivos `.py`; estes cobrem o que é próprio de um projeto
de dados.

**notebooks.** Vale para o notebook que o PR criou ou alterou:

- Não pode ter resultado salvo nas células. Resultado salvo leva dado para dentro do
  git e incha o repositório. Limpa-se com
  `jupyter nbconvert --clear-output --inplace <arquivo>`.
- Não pode ganhar função nem classe. A lógica vai para um `.py` do pacote, onde os
  testes e os outros gates alcançam. O que já estava no notebook antes do PR não
  bloqueia.
- Notebook que precisa guardar o resultado, como um relatório, entra em
  `notebook_outputs_allowed`.

**arquivos.** Vale para o arquivo que o PR criou ou alterou:

- Arquivo de dados ou de modelo não entra no git, a não ser amostra para teste, na
  pasta de testes.
- Nenhum arquivo passa de 1 MB.
- Arquivo no Git LFS não é cobrado.

**modelo.** É opcional: aparece como `DESLIGADO` até o projeto declarar o comando. O
projeto fornece duas coisas:

- um comando que avalia o modelo em um conjunto de validação fixo e grava, no caminho
  `{model_report}`, um JSON plano como `{"auc": 0.91, "perda": 0.38}`;
- um arquivo de referência com o mesmo formato, versionado no repositório.

```toml
profile = "datascience"
model_command = "{python} avaliar.py {model_report}"
model_baseline = "metricas/referencia.json"
model_higher_is_better = ["auc"]
model_lower_is_better = ["perda"]
```

O gate falha se alguma métrica ficar pior que a referência. É a mesma catraca da
complexidade, aplicada ao resultado do modelo.

- Se a métrica melhora, o gate passa e pede para atualizar a referência. É assim que o
  ganho fica travado.
- Se o próprio PR baixa a referência, o gate avisa e não bloqueia: quem aprova é o
  revisor obrigatório do arquivo. Inclua o arquivo de referência no CODEOWNERS.
- `model_tolerance` aceita uma oscilação pequena, para avaliação que não é exatamente
  reprodutível.
- `model_paths` evita rodar avaliação cara à toa: com ela, a avaliação só roda se o PR
  tocar um dos caminhos listados.
- O comando precisa conseguir avaliar dentro do pipeline: ou treina ali um modelo
  pequeno, ou baixa o artefato de onde ele fica guardado.
- Se o treino e a avaliação são scripts na raiz, liste-os em `entry_points`, para o
  código que eles usam não aparecer como sem uso.

O que o módulo não confere: erro de método, como vazamento de dados entre treino e
validação. Isso se pega com testes de contrato dos dados (esquema, faixas, nulos), que
são testes comuns e entram no gate de testes.

## 3. Rodar na máquina (pessoa ou agente)

Em projeto Python, instale no ambiente virtual do projeto, porque os gates rodam os
testes dele. Nas outras linguagens, qualquer ambiente Python serve.

```
pip install "quality-gates @ git+https://github.com/LucioFlavioRosa/kit_engfenharia@v0#subdirectory=gates"
quality-gates                        # compara com origin/main
quality-gates --base origin/develop
```

Precisa de Python 3.11+, Node.js (o gate de duplicação roda o jscpd via `npx`) e do
histórico do git. Mudanças ainda não commitadas entram na comparação, inclusive arquivo
novo. A primeira linha
da saída mostra a versão do kit e o módulo em uso. Para atualizar depois de uma versão
nova, repita o mesmo `pip install`. Códigos de saída: 0 passou, 1 algum gate falhou,
2 ambiente incompleto.

### Evitar duplicação antes de escrever o código

Os gates cobram a duplicação depois que o código existe. Para o agente (Claude Code,
Codex) já não escrever o que existe, o comando `anti-duplicacao` prepara o projeto:

```
cd meu-projeto
anti-duplicacao
```

Ele vem no mesmo `pip install` dos gates, e faz quatro coisas:

1. Descobre a pasta do código e a linguagem. Usa o que o `quality-gates.toml` já declara
   (`source` e `profile`); sem ele, escolhe a pasta de primeiro nível com mais arquivos de
   Python, TypeScript ou JavaScript, fora de testes e documentação. Se houver duas
   linguagens relevantes, usa a maior e avisa.
2. Cria o `.mcp.json` com dois servidores: `jscpd`, que diz se um trecho já existe em
   outro lugar (cópia exata, com nomes trocados ou parecida), e o CodeGraph, que procura
   no código o que já foi escrito. As versões são fixadas; a do `jscpd` é a mesma do gate.
3. Cria o `AGENTS.md` com as regras "ao escrever código" e "ao revisar um PR", ou
   acrescenta o bloco no fim do que já existe.
4. Indexa o projeto no CodeGraph (local, sem telemetria) e põe `.codegraph/` no
   `.gitignore` se ainda não estiver.

Nunca sobrescreve: um `.mcp.json` que já existe é mostrado, não alterado, junto com o
bloco a acrescentar; rodar de novo não muda nada. Opções: `--source` e `--format` para
decidir no lugar do comando, `--sem-indice` para pular o passo 4 e `--dry-run` para só
mostrar. Precisa de Node.js para o índice e para os servidores.

Depois: feche e abra o Claude Code na pasta do projeto, aprove os dois servidores,
confira em `/mcp` e faça o commit de `.mcp.json` e `AGENTS.md`, mas não do
`.codegraph/`. O Claude Code só lê o `AGENTS.md` quando não há `CLAUDE.md`; se houver,
o comando avisa para acrescentar a linha `@AGENTS.md` nele. Rode em cada projeto que
quiser proteger: a configuração vive no repositório de cada um.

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
arquivos alterados) e devolve o status com as linhas de detalhe. Os status são
`PASSOU`, `FALHOU`, `AVISO` (não bloqueia) e `DESLIGADO` (gate opcional que o projeto
não ligou). O núcleo, os pipelines e os projetos que já usam o kit não mudam.

Um módulo pode partir de outro. O de ciência de dados (`datascience.py`) reaproveita
os padrões e os gates do módulo Python e acrescenta os seus; é o modelo a seguir para
um tipo de projeto que usa uma linguagem que já tem módulo.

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
   git tag v0.7.0 && git tag -f v0
   git push origin v0.7.0 && git push -f origin v0
   ```

Projetos em `@v0` (GitHub) ou `refs/tags/v0` (Azure) passam a usar a versão nova.
Para segurar um projeto em uma versão, aponte para a tag exata (`@v0.7.0`). Mudança
incompatível vira `v1`, e os projetos migram quando trocarem a referência.

Ao atualizar as ferramentas em `gates/pyproject.toml`, atualize todas juntas e deixe a
suíte dizer o que mudou de comportamento.

## O que foi testado e o que não foi

Testado localmente:

- A suíte de regressão (123 cenários):
  - módulo Python: PR limpo passa; cada violação é acusada pelo gate certo e só por ele;
    problema antigo em arquivo tocado não bloqueia;
  - módulo de front, em um projeto TypeScript: o mesmo, incluindo o mínimo de lint
    quando o projeto desliga a regra e a linha de base de arquitetura;
  - núcleo sozinho, em um projeto JavaScript: os quatro gates funcionam sem módulo, com
    cobertura em LCOV;
  - comando `anti-duplicacao`: descobre pasta e linguagem, não sobrescreve arquivo
    existente, é idempotente, usa as versões fixadas pelo kit e roda o índice sem
    telemetria, com um `npx` de mentira (a suíte não baixa nada);
  - calibragens do gate de testes: cobertura cobrada só nas pastas declaradas; padrão
    errado vira erro de configuração; `{changed_files}` roda só o que o PR tocou;
  - arquivo novo que nenhum teste executa conta como sem cobertura, esteja fora do
    relatório ou dentro dele sem linhas; comentário em arquivo medido, arquivo de teste
    e tipo de arquivo que o relatório não mede não são acusados; arquivo novo ainda não
    commitado entra na conta; arquivo com acento no nome é enxergado;
  - argumento sem uso: bloqueia em linha nova, não bloqueia em linha antiga nem em
    função registrada por decorador; código usado só pelo ponto de entrada fora da
    pasta do código conta como usado;
  - módulo de ciência de dados: notebook limpo passa; resultado salvo e função nova em
    notebook são acusados, e o que já estava no notebook não é; arquivo de dados fora
    da pasta de testes, arquivo grande e arquivo no Git LFS; métrica igual, pior,
    melhor, dentro da tolerância e com a referência afrouxada no próprio PR;
  - gate de duplicação: o detalhe da falha traz só o bloco que nasceu no PR, com o lado
    novo na frente e o caminho a partir da raiz, e deixa de fora o que já estava
    copiado; a cópia com os nomes trocados passa por padrão e bloqueia com
    `duplication_renamed`, em Python e em JavaScript; a mesma cópia, quando já está na
    branch de destino, não bloqueia; valor que não é `true` nem `false` na chave é erro
    de configuração;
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
- O módulo Python rodou localmente em um projeto real de FastAPI com Postgres (cerca
  de 150 arquivos e 2.900 testes), com a suíte real em 14 commits. Foi esse teste que
  mostrou os alarmes falsos de argumento sem uso e de migração SQL.
- O módulo de front rodou localmente em um projeto real de React com Vite e Vitest
  (cerca de 380 arquivos). Foi esse teste que mostrou a necessidade de cobrar só o que
  é novo no lint, de registrar as violações de arquitetura existentes e das duas
  calibragens do gate de testes. Não há teste com Next, Vue, Angular ou Svelte.
- O módulo de ciência de dados não rodou em projeto real. Rodou em um projeto de
  exemplo com um modelo de verdade (scikit-learn) e um notebook gravado pelas
  ferramentas do Jupyter: piorar os hiperparâmetros derrubou a métrica e o gate
  acusou; melhorar passou. Não há teste com avaliação cara, com GPU ou com artefato
  baixado de armazenamento.
- O Jest não foi executado: a opção `--collectCoverageFrom` citada nos exemplos vem da
  documentação dele.
- `{changed_files}` no Windows com centenas de arquivos alterados: o shell do Windows
  limita a linha de comando a 8.191 caracteres. No CI em Linux o limite é muito maior.
- Nomes de arquivo com acento no Windows: a suíte roda em Linux.
- A chave `duplication_renamed` não rodou em PRs reais. Rodou em simulação sobre o
  projeto real de FastAPI: para cada função copiada, o repositório foi remontado sem
  ela e o gate rodou como se o PR a acrescentasse. Não há cenário dela no módulo de
  front.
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
- Skills e templates de projeto além do comando `anti-duplicacao`: este repositório é o
  lugar deles, mas ainda não estão aqui.
- Obrigatoriedade no nível da organização. No GitHub Enterprise Cloud, um ruleset da
  organização pode exigir um workflow em todos os repositórios, sem depender de cada
  projeto adicionar a chamada.
