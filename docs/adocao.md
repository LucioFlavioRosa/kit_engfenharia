# Publicar o kit e adotá-lo em um projeto

Três passos, em ordem: publicar o kit (uma vez), adotar em cada projeto e, se quiser,
rodar na máquina de quem desenvolve.

## Publicar o kit (uma vez)

1. Crie as duas tags na `main`, a exata e a móvel:

   ```
   git checkout main && git pull
   git tag v0.7.6 && git tag v0
   git push origin v0.7.6 v0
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
- Opcional: instale o hook que roda os gates antes de cada push
  (`quality-gates --install-hook`, [detalhes](configuracao.md#rodar-os-gates-antes-do-push)) e
  acrescente ao `AGENTS.md`: "Não use `git push --no-verify`." O hook reduz os PRs que o CI
  reprovaria; ele não substitui o CI com revisão obrigatória, porque `--no-verify` o ignora.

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
2. Copie `examples/CODEOWNERS` para `.github/CODEOWNERS` e ajuste o time. Inclua nele
   os caminhos adicionais de `policy_paths`, os templates de CI próprios e o
   `model_baseline` se o projeto usa outro caminho.
3. Na regra da branch `main` (Settings > Rules), exija o status check dos gates, ative
   **Require review from Code Owners** e, se o check precisar considerar a ponta atual
   da base, ative **Require branches to be up to date before merging**. Confirme no
   primeiro PR o nome do check que abrange o workflow dos gates.

### Projeto no Azure DevOps

1. Copie `examples/azure-pipelines.yml` para a raiz do repositório e crie um pipeline
   apontando para ele. Se o projeto não é Python, descomente `installCommand`. Se os testes
   precisam de um serviço, declare-o no job do próprio projeto (`resources.containers` e
   `services`) e inclua o template normalmente: ele é só uma lista de passos.
2. **Código no Azure Repos:** o gatilho de PR não vem do YAML. Em Repos > Branches > `main`
   > Branch policies > Build validation, adicione o pipeline como obrigatório. Configure a
   expiração da validação quando a branch de destino mudar, conforme a política do projeto.
3. Em **Automatically included reviewers**, exija o grupo que mantém a política dos gates.
   Use os caminhos do [CODEOWNERS de exemplo](../examples/CODEOWNERS) como inventário. Inclua
   os caminhos reais dos templates Azure, dos subprojetos, dos lockfiles, dos contratos,
   de `policy_paths` e de `model_baseline`. Valide os filtros com um PR de teste.
4. **Código no GitHub rodando Azure Pipelines:** o bloco `pr` do YAML já dispara, e a
   proteção da branch é a do GitHub (use o `examples/CODEOWNERS`).

O revisor obrigatório por caminho tem duas funções: aprovar mudança de dependência e
impedir que o mesmo PR que falha em um gate afrouxe o gate.

Antes de tornar o check obrigatório, teste em um consumidor de cada plataforma usando a
versão candidata do Kit. Confira um PR limpo, uma violação conhecida e uma configuração
inválida. Verifique a conclusão do check e o artefato JSON em cada um. Para validar a regra
de revisão, use um PR que altere somente um arquivo protegido em uma subpasta e confirme que
o provedor pede a aprovação do responsável.

### Revisão defensiva no GitHub

Copie [`github-security-checks.yml`](../examples/github-security-checks.yml) para
`.github/workflows/security-checks.yml` se quiser um piloto separado dos gates gerais.
O Gitleaks verifica o intervalo de commits introduzido pelo PR com saída sanitizada.
O Dependency Review examina as alterações de dependências e usa severidade alta como
limiar de bloqueio quando sair do modo de aviso. Ele depende da disponibilidade do
Dependency Review e do grafo de dependências no repositório. A execução usa permissões
de leitura e publica o resumo no CI.

Durante o piloto, registre quais achados foram úteis. Para bloquear após validar o sinal,
preserve o código `10` no passo do Gitleaks quando houver achado e desative `warn-only` no
Dependency Review. Depois, marque os dois checks como obrigatórios nas regras da branch,
se fizerem parte da política do projeto. No Azure, use os
[checks defensivos do CLI](configuracao.md#checks-defensivos) com os scanners disponíveis
no agente do pipeline.

## Relatório do CI para revisão

O GitHub Actions publica um artefato `quality-gates.*` e o Azure Pipelines publica um artefato
`quality-gates-<job>` com o JSON da execução, mesmo quando o comando retorna falha. O relatório
é gerado pelo CLI, então falhas anteriores à sua inicialização, como instalação ou checkout,
aparecem no log do pipeline.

O artefato associa o resultado ao SHA avaliado e à base da comparação. Em um PR do GitHub,
o SHA avaliado pode ser o commit de merge que o runner fez checkout. Ao reproduzir a falha,
use a versão do Kit e a revisão indicadas no relatório. Leia as linhas de evidência como
saída das ferramentas do projeto. O campo `reproduce` contém os argumentos do comando
reprodutível do Kit.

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
