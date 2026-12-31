# Procedimento de validação da RC7

A pessoa informa as origens. O mesmo executável interpreta as políticas, valida as entradas e decide o resultado nos três canais. A integração nunca aprova pulos, gera SQL, reescreve requisitos ou decide qual evidência ignorar.

## Adoção por projeto

A equipe que mantém o repositório revisa os requisitos uma vez. Em `quality-gates.toml`, use a seção existente para os critérios dos testes. Os números do exemplo são ilustrativos. Compare a coleta de uma referência confiável antes de adotá-los.

```toml
[test_evidence]
min_tests = 12
required_suites = ["tests.test_totais"]
allowed_skips = []
```

Sem mínimo declarado, os gates exigem pelo menos uma execução válida. Esse piso técnico não comprova a quantidade esperada pelo cliente. Um título autorizado precisa corresponder por inteiro. Um plano manual não pode remover módulos nem ampliar dispensas da política.

Cada repositório pode incluir `kit.validation.toml` na raiz. Atribua a responsabilidade por cada verificação a um único componente. Por exemplo, no back de uma aplicação com serviços locais `api` e `db` já definidos no Compose ou em `kit.toml`:

```toml
schema = 1
ci_required = true

[api]
service = "api"
port = 8000
paths = ["/products"]

[[endpoints]]
service = "api"
port = 8000
path = "/search"
required_query = ["page"]
query = {page = 1}
expect = 200
json = true

[database]
service = "db"
database = "catalog"
table = "public.products"
user = "postgres"
```

O kit lê um único contrato OpenAPI 3 local na raiz, em `openapi.json`, `openapi.yaml` ou `openapi.yml`. Em `[api]`, a porta é a interna do serviço. `prefix` é opcional. Sem `paths`, a descoberta considera todos os GETs do contrato. Revise se são seguros para leitura. Uma rota com autenticação, referência indireta, parâmetro obrigatório ou resposta ambígua pede revisão. Restrinja a descoberta com `paths` e declare casos sintéticos em `[[endpoints]]`. Para projetos sem contrato use apenas os casos explícitos. O kit não segue links externos, não adivinha IDs e não grava o corpo das respostas no relatório. Uma resposta negativa esperada não comprova disponibilidade por si só.

A consulta ao PostgreSQL usa uma transação de leitura no contêiner identificado e saudável. A evidência distingue tabela vazia de tabela com registros. A consulta não testa o conteúdo de negócio e não carrega dados.

Exemplo para o repositório do front:

```toml
schema = 1
[browser]
service = "web"
port = 8080
url_env = "E2E_URL"
engine = "system"
dependencies = [{ service = "web", port = 8080, url_env = "E2E_URL_SEGUNDO" }]
```

O navegador definido nessa política usa uma aplicação descartável gerada pelo kit com portas locais dinâmicas e volumes separados. A preparação npm ou pnpm usa um snapshot temporário, fora do clone. A execução do Playwright ocorre no host. Antes de autorizar, confira que o código respeita os endereços locais e não contata serviços externos. Um Compose incompatível, executor ausente ou Playwright detectado sem configuração deixa uma pendência. Um plano legado fornecido por `--input` não tem a mesma garantia de alvo descartável. Não o utilize em uma pilha preservada.

## Operação

Use a prévia de `kit prepare --client APELIDO --auto-plan --build-images --provision --json`. A opção `--existing` preserva a pilha detectada. Depois da conferência e autorização, adicione `--apply --trust`. A prévia valida as receitas locais. A execução prepara imagens antes das suítes e usa o Node privado quando necessário. A RC7 aceita pnpm v9 com origens íntegras e pacote único. Workspaces complexos precisam de uma receita revisada.

Em uma rodada interrompida de gates por projeto, `--retry-pending` permite reutilizar uma aprovação por até uma hora no mesmo cliente. Exige árvore limpa, commit, base, imagens, opções e configuração idênticos. Uma rodada completa encerra a retomada. O kit verifica novamente os serviços, rotas, banco e navegador. Sem opção de retomada a execução é nova.

Para comprovar o escopo comum com o CI, forneça `--ci-evidence api=ARQUIVO` para cada relatório JSON de gates obtido de uma execução confiável. A versão efetiva vem do relatório. A comparação inclui revisão, base, perfil, versão, resultados e contagens. Não autentica a procedência do arquivo nem atesta igualdade de toda a infraestrutura. O estado da paridade é separado do resultado local. Uma evidência divergente impede a verificação. Com `ci_required = true`, a ausência de evidência também impede. Uma referência móvel como `v2` sozinha deixa a paridade sem comprovação.

## Repositórios ainda sem adoção

`kit qualify --client APELIDO --json` ou `kit qualify --repo api=PASTA --repo web=PASTA --json` gera o inventário. Confira a revisão, os manifests e o escopo. Com `--apply --trust`, o kit constrói todas as imagens e roda pytest ou Vitest em snapshots descartáveis sem rede nos testes. O build obtém dependências públicas. Em Python, requirements sem hashes são permitidos somente nesse ensaio de compatibilidade com pacotes binários e versão declarada. Intervalos podem resolver versões diferentes. O relatório inclui o ID da imagem. O front executa as etapas de tipos e build reconhecidas. O ensaio não executa comandos copiados livremente do CI.

Pulos não autorizados ou relatórios ausentes reprovam a suíte. Mesmo quando tudo passa, `verified` permanece falso. O ensaio isolado não substitui gates, serviços, login, tarefas de negócio, integração ou homologação completa. O retorno `approved` é sempre limitado ao escopo local declarado em `prepare`. Verifique separadamente `ci_equivalence` e o conjunto de requisitos.
