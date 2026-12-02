# Publicar o kit e adotá-lo em um projeto

Três passos, em ordem: publicar o kit (uma vez), adotar em cada projeto e, se quiser,
rodar na máquina de quem desenvolve.

## Publicar o kit (uma vez)

1. Crie as duas tags na `main`, a exata e a móvel:

   ```
   git checkout main && git pull
   git tag v0.7.3 && git tag v0
   git push origin v0.7.3 v0
   ```

   Faça o `git pull` **antes** de criar as tags: a tag marca o commit em que você está.

2. Em Settings > Actions > General > Access, libere o uso por outros repositórios. Sem
   isso, os projetos não conseguem chamar o workflow.
3. Proteja a `main`: pull request obrigatório, check `gates-tests` obrigatório e revisão do
   dono do kit (`.github/CODEOWNERS`).

Para projetos no Azure DevOps, em cada projeto do Azure DevOps que for usar o kit:

4. Em Project settings > Service connections, crie uma conexão do tipo GitHub chamada
   `github-kit-engenharia`, autenticada com acesso de leitura ao repositório do kit. Na
   primeira execução, o pipeline pede autorização para usar a conexão.

**Atenção ao dono do repositório.** Enquanto o kit for privado em uma conta pessoal, só
repositórios privados dessa mesma conta conseguem chamar o workflow e a action. Para
projetos que ficam em uma organização do GitHub, mova o kit para essa organização e troque
o caminho em todos os arquivos:

```
grep -rl "LucioFlavioRosa/kit_engfenharia" . | xargs sed -i 's#LucioFlavioRosa/kit_engfenharia#ORG/REPO#g'
```

O consumo pelo Azure Pipelines não tem essa restrição: depende só da service connection.

## Adotar em um projeto

### Comum às duas plataformas

- Copie para a raiz do projeto, com o nome `quality-gates.toml`:
  - `examples/quality-gates.python.toml`, se o projeto é Python;
  - `examples/quality-gates.typescript.toml`, se é front em TypeScript ou JavaScript;
  - `examples/quality-gates.datascience.toml`, se é um projeto de dados em Python;
  - `examples/quality-gates.sem-modulo.toml`, se a linguagem não tem módulo. Nesse caso,
    ajuste a pasta do código e o comando de teste.
- **Python e ciência de dados:** copie o bloco de `examples/pyproject.example.toml` para o
  `pyproject.toml` do projeto e ajuste os nomes dos pacotes.
- **Front:** siga [o que o projeto precisa ter](modulo-front.md#o-que-o-projeto-precisa-ter).
- Nos dois módulos, o gate de arquitetura falha enquanto as regras não forem declaradas: a
  estrutura inicial precisa estar escrita.
- Adicione ao `AGENTS.md` do projeto:

  ```
  Antes de abrir um pull request, rode `quality-gates` e corrija cada falha seguindo a
  linha "Como corrigir". Não altere o quality-gates.toml, os contratos de arquitetura
  nem a chamada do pipeline para fazer um gate passar.
  ```

  (O comando [`anti-duplicacao`](antes-da-escrita.md) já escreve a parte sobre rodar o
  `quality-gates` no `AGENTS.md`; a regra de não afrouxar os gates fica por sua conta.)

### Projeto que já existe e tem violações de arquitetura

Registre-as uma vez, para o gate cobrar só as novas:

- **Front:** gere a linha de base e faça commit de `.dependency-cruiser-known-violations.json`
  ([comando](modulo-front.md#arquitetura)).
- **Python:** liste as exceções em `ignore_imports`, dentro do contrato correspondente no
  `pyproject.toml` ([exemplo](modulo-python.md#arquitetura)).

### Projeto no GitHub

1. Copie `examples/github-workflow.yml` para `.github/workflows/quality-gates.yml`. Se o
   projeto não é Python, descomente `install-command` e informe o comando que instala as
   dependências dele (`npm ci` no front).

   **Se os testes precisam de um serviço** (banco, fila, emulador), copie
   `examples/github-workflow.com-servicos.yml` no lugar. O workflow reutilizável não recebe
   serviços; nesse arquivo o kit entra como um passo dentro de um job do próprio projeto,
   que declara o serviço e as variáveis de ambiente.
2. Copie `examples/CODEOWNERS` para `.github/CODEOWNERS` e ajuste o time.
3. Na regra da branch `main` (Settings > Rules), exija o status check dos gates e ative
   "Require review from Code Owners". O check de um workflow reutilizável costuma aparecer
   como `gates / gates`; confirme o nome no primeiro PR.

### Projeto no Azure DevOps

1. Copie `examples/azure-pipelines.yml` para a raiz do repositório e crie um pipeline
   apontando para ele. Se o projeto não é Python, descomente `installCommand`. Se os testes
   precisam de um serviço, declare-o no job do próprio projeto (`resources.containers` e
   `services`) e inclua o template normalmente: ele é só uma lista de passos.
2. **Código no Azure Repos:** o gatilho de PR não vem do YAML. Em Repos > Branches > `main`
   > Branch policies > Build validation, adicione o pipeline como obrigatório.
3. Na mesma tela, em "Automatically included reviewers", adicione o grupo dos Líderes de
   Portfólio como revisor obrigatório para os caminhos:
   `/azure-pipelines.yml;/quality-gates.toml;/pyproject.toml;/requirements*.txt;/vulture_whitelist.py;/package.json;/.dependency-cruiser.cjs;/.dependency-cruiser-known-violations.json;/biome.json`
4. **Código no GitHub rodando Azure Pipelines:** o bloco `pr` do YAML já dispara, e a
   proteção da branch é a do GitHub (use o `examples/CODEOWNERS`).

O revisor obrigatório por caminho tem duas funções: aprovar mudança de dependência e
impedir que o mesmo PR que falha em um gate afrouxe o gate.

Antes de tornar o check obrigatório, abra um PR de teste em um projeto de cada plataforma.

## Rodar na máquina

Para a pessoa ou o agente rodarem os gates antes de abrir o PR. Em projeto Python, instale
no ambiente virtual do projeto, porque os gates rodam os testes dele. Nas outras
linguagens, qualquer ambiente Python serve.

```
pip install "quality-gates @ git+https://github.com/LucioFlavioRosa/kit_engfenharia@v0#subdirectory=gates"
quality-gates                        # compara com origin/main
quality-gates --base origin/develop
```

Esse `pip install` instala também o comando `anti-duplicacao`
([antes da escrita](antes-da-escrita.md)).

- Precisa de Python 3.11+, Node.js (o gate de duplicação roda o jscpd via `npx`) e do
  histórico do git.
- Mudanças ainda não commitadas entram na comparação, inclusive arquivo novo.
- A primeira linha da saída mostra a versão do kit e o módulo em uso.
- Para atualizar depois de uma versão nova, repita o mesmo `pip install` (se o `pip`
  mantiver a versão antiga, acrescente `--upgrade --force-reinstall`).
- Códigos de saída: `0` passou, `1` algum gate falhou, `2` ambiente incompleto.
