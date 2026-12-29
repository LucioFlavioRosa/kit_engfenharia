# Adotar o kit em um projeto

Para configurar Claude Code e Codex, consulte o [guia de primeiro uso](inicio-rapido.md).
O procedimento manual permanece disponível.

## Escolher a versão

Os exemplos usam a tag móvel `v2`. Após a publicação, use `v2.1.0` para fixar essa versão.
Antes da publicação, teste o [wheel local](versao-2.1.0.md#atualização-e-reversão) e preserve as referências de CI existentes.
Projetos que usam `v0` ou `v1` continuam nessas linhas até mudarem de referência.
Veja as [notas da versão](versao-2.1.0.md) e a [auditoria da linha 2](auditoria-v2.md).

| Integração | Acompanhar a linha 2 | Fixar a versão 2.1.0 |
|---|---|---|
| GitHub Actions | `@v2` | `@v2.1.0` |
| Azure Pipelines | `refs/tags/v2` | `refs/tags/v2.1.0` |
| pip via Git | `@v2#subdirectory=gates` | `@v2.1.0#subdirectory=gates` |

A preparação de uma versão é tarefa dos [mantenedores do kit](contribuir.md#lançar-uma-versão-do-kit).

No GitHub, confira as permissões de leitura e as políticas de Actions do consumidor.
O piloto cobriu dois repositórios públicos. Valide o acesso separadamente em ambientes
privados. No Azure DevOps, crie no projeto uma conexão de serviço GitHub de leitura
chamada `github-kit-engenharia` e autorize seu uso pelo pipeline. A execução real
desse caminho continua pendente.

## Piloto e reversão

1. Registre a referência atual, o commit do projeto e a base. Guarde o JSON dos
   gates fora da árvore de trabalho. Use um ambiente virtual descartável com as
   dependências do projeto. No checkout da tag `v2.1.0` do kit, construa o wheel com
   `python -m pip wheel --no-deps ./gates -w dist` e instale o arquivo específico
   com `python -m pip install dist/quality_gates-2.1.0-py3-none-any.whl`.
2. Para migrar no GitHub, troque a referência do workflow em uma branch de teste
   para `LucioFlavioRosa/kit_engfenharia/.github/workflows/quality-gates.yml@v2.1.0`.
   Para o exemplo com serviços, use `LucioFlavioRosa/kit_engfenharia/gates@v2.1.0`.
   Confira o artefato, o commit e os códigos de saída antes de exigir o check.
3. Para reverter, restaure a referência anterior no CI e no ambiente local. Para a
   linha 1, por exemplo, use `@v1.0.0` no GitHub, `refs/tags/v1.0.0` no Azure e
   o comando abaixo em um ambiente virtual. Se já houver um pacote de desenvolvimento
   antigo com o mesmo número, reinstale pelo wheel conhecido ou use um ambiente novo.

```bash
python -m pip install "quality-gates @ git+https://github.com/LucioFlavioRosa/kit_engfenharia@v1.0.0#subdirectory=gates"
python -m pip check
python -c 'from quality_gates import VERSION; print(VERSION)'
```

Rode novamente com a mesma base, commit, configuração e suíte de testes. Compare
`head_sha`, `base_sha`, `exit_code`, `gates` e `error`. A restauração do pacote
não reverte edições no projeto, skills copiadas ou comentários publicados. Guarde
os JSONs e o histórico local. Para retornar à linha v0 ou v1, desative os passos opcionais
que dependem dos comandos novos e restaure a configuração e as skills anteriores.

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
versão escolhida do kit. Confira um PR limpo, uma violação conhecida e uma configuração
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

O artefato associa o resultado ao SHA avaliado e à base da comparação. O
[checkout padrão do GitHub](https://github.com/actions/checkout#checkout-pull-request-head-commit-instead-of-merge-commit)
pode gerar um relatório do merge temporário, inclusive na linha v0. Nas linhas v1 e v2,
o workflow reutilizável e o exemplo com serviços escolhem o commit da branch do PR.
Isso permite validar o SHA antes de comentar. Mantenha no CI do projeto uma verificação
da integração com a base. Para reproduzir a falha,
use a versão do Kit e a revisão indicadas no relatório. Leia as linhas de evidência como
saída das ferramentas do projeto. O campo `reproduce` contém os argumentos do comando
reprodutível do Kit.

## Rodar na máquina

Para a pessoa ou o agente rodarem os gates antes de abrir o PR. Em projeto Python, instale
no ambiente virtual do projeto, porque os gates rodam os testes dele. Nas outras
linguagens, qualquer ambiente Python serve.

```
pip install "quality-gates @ git+https://github.com/LucioFlavioRosa/kit_engfenharia@v2#subdirectory=gates"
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
- Códigos de saída: `0` passou, `1` algum gate falhou, `2` ambiente incompleto ou erro de configuração.
