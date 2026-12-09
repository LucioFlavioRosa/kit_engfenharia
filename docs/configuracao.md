# Configuração: `quality-gates.toml`

Arquivo na raiz do projeto. Os modelos prontos estão em `examples/`
(`quality-gates.python.toml`, `quality-gates.typescript.toml`,
`quality-gates.datascience.toml`, `quality-gates.sem-modulo.toml`).

Com um módulo de linguagem tudo é opcional; sem módulo, `source` e `test_command` são
obrigatórios. A ordem de precedência é: padrões do núcleo, depois os do módulo, depois o
que o projeto escreve.

## Chaves

| Chave | Padrão | Para que serve |
|---|---|---|
| `profile` | nenhum | Módulo do projeto. Hoje: `python`, `typescript` (ou `javascript`), `datascience` |
| `source` | `app` no Python, `src` no front | Pasta do código de produção |
| `test_command` | pytest no Python, `npm run test:coverage` no front | Comando que roda os testes e gera o relatório de cobertura |
| `coverage_report` | arquivo temporário no Python, `coverage/lcov.info` no front | Onde o comando grava o relatório (Cobertura, JaCoCo, Clover ou LCOV) |
| `project_dir` | nenhum: o projeto está na raiz | Pasta do projeto quando ele fica numa subpasta do repositório (por exemplo `frontend`). O knip roda nela, e os caminhos do relatório LCOV passam a valer a partir da raiz. Ver [projeto em subpasta](modulo-front.md#projeto-em-subpasta) |
| `diff_coverage_min` | `70` | % mínimo de cobertura das linhas alteradas |
| `diff_coverage_include` | nenhum: vale o repositório todo | Padrões das pastas onde esse mínimo é cobrado. Linha alterada fora delas não entra na conta |
| `complexity_limit` | `15` | Linha a partir da qual a complexidade não pode nascer nem piorar |
| `manifests` | os mais comuns de cada linguagem | Arquivos de dependência que geram aviso quando mudam |
| `duplication_ignore` | arquivos de teste, no front | Arquivos fora do gate de duplicação |
| `duplication_renamed` | `false` | Com `true`, a cópia em que só mudaram os nomes ou os valores também bloqueia. Sem ela, só bloco idêntico bloqueia. Detalhes em [núcleo](nucleo.md#gate-de-duplicação) |
| `duplication_min_new_share` | `0` | Fração mínima (0 a 1) das linhas do bloco copiado que o PR escreveu para o bloco contar. `0` conta o bloco com qualquer linha do PR. Com `0.5`, o bloco em que o PR escreveu menos da metade não bloqueia. Detalhes em [núcleo](nucleo.md#gate-de-duplicação) |
| `test_files` | nomes usuais: `*.test.*`, `*.spec.*`, `*_test.*`, `test_*.py`, `*Test.java`, `__tests__/` | Como reconhecer arquivo de teste. Ele não é cobrado por ficar fora do relatório de cobertura |
| `tests` | `tests` | Só Python: pasta dos testes |
| `ignore_decorators` | rotas FastAPI, validadores Pydantic, eventos do SQLAlchemy, tasks | Só Python: decoradores com que um framework registra a função. Ela conta como usada no gate sem-uso, e os argumentos dela não são cobrados no lint |
| `entry_points` | `["main.py"]` | Só Python: arquivos fora de `source` que usam o código dele. O que eles chamam conta como usado no gate sem-uso |
| `require_docstring` | `false` | Só Python: com `true`, função, método e classe públicos novos precisam de docstring (gate `docstring`). Ver [módulo Python](modulo-python.md#docstring-opcional) |
| `notebook_outputs_allowed` | nenhum | Só ciência de dados: notebooks que podem guardar o resultado das células |
| `max_file_kb` | `1024` | Só ciência de dados: tamanho máximo de um arquivo que o PR cria ou altera |
| `data_extensions` | CSV, Parquet, Excel, pickle, pesos de modelo e bancos locais | Só ciência de dados: extensões que não entram no git |
| `data_allowed` | `["tests/**"]` | Só ciência de dados: onde arquivo de dados pode ficar |
| `model_command`, `model_baseline` | nenhum: gate desligado | Só ciência de dados: comando que avalia o modelo e arquivo de referência das métricas |
| `model_higher_is_better`, `model_lower_is_better` | nenhum | Só ciência de dados: as métricas conferidas e o sentido de cada uma |
| `model_tolerance` | `0` | Só ciência de dados: oscilação aceita, como fração da referência (`0.01` é 1%) |
| `model_paths` | nenhum: avalia sempre | Só ciência de dados: a avaliação só roda se o PR tocar um destes caminhos |

Dois erros de configuração têm tratamento próprio: `duplication_renamed` com valor que não
seja `true` ou `false`, e um padrão de `diff_coverage_include` que não casa com nenhum
arquivo. Nos dois o comando sai com código 2 e diz o que corrigir, em vez de desligar o
gate em silêncio.

Quando o comando usa `{coverage_report}` ou `{model_report}`, o kit fornece um arquivo
temporário exclusivo da execução, mantendo o nome configurado. Se o runner escreve
em caminho fixo, configure um arquivo gerado dentro do projeto, fora do Git e sem
links simbólicos. O gate exige que o comando atualize esse arquivo durante a execução
e preserva o relatório anterior quando o comando é pulado.

## Quem pode mudar este arquivo

O `quality-gates.toml`, os contratos de arquitetura e a chamada do pipeline são o que
define "passou". Um PR que falha em um gate não deveria poder afrouxá-lo: por isso eles
entram no CODEOWNERS, com revisor obrigatório ([adoção](adocao.md)). O `AGENTS.md` do
projeto repete a regra para o agente: não alterar esses arquivos para fazer um gate passar.


## Checks opcionais de CI

Cada tabela em `[checks]` ativa um comando que o projeto já sabe executar. As opções são
`project_lint`, `build`, `typecheck`, `migrations`, `api_contract`, `secrets` e `dependency_audit`. Podem ser combinadas com qualquer
perfil. Os comandos rodam na raiz do repositório, com as dependências e os serviços
preparados pelo pipeline.

```toml
[checks.project_lint]
command = "ruff check ."
finding_exit_code = 1
mode = "block"

[checks.build]
command = "npm run build"

[checks.typecheck]
command = "npm run typecheck"
mode = "warn"

[checks.migrations]
command = "make check-migrations"
timeout_seconds = 180

[checks.api_contract]
command = "make check-api-contract"
mode = "block"
```

Os scripts npm e os targets Make do exemplo precisam existir no projeto. Para migrações,
aponte o comando para um banco descartável de teste. Para contratos, use a referência de
compatibilidade adotada pelo projeto. Em subpastas, use o comando apropriado, como
`npm --prefix frontend run build`.

O padrão é `mode = "warn"` e `timeout_seconds = 300`. O modo `block` reprova a execução
quando o comando detecta uma violação. Um comando indisponível ou que excedeu o tempo
é erro de ambiente em ambos os modos. Ative como aviso para medir o resultado e passe
a bloquear quando a equipe validar a regra.

`project_lint` roda o lint do projeto na árvore inteira, com o mesmo comando do pipeline dele.
É diferente do gate `lint` do módulo Python, que olha só os arquivos que o PR alterou: um erro
de lint que passa pelo `quality-gates` e reprova no CI do projeto quase sempre vem dessa
diferença. Declare aqui o comando que o CI já roda. O nome `lint` não serve para o check,
porque já é o do gate do módulo.

## Rodar os gates antes do push

O CI continua sendo a barreira. Para o agente (ou a pessoa) descobrir o problema antes de abrir
o PR, o kit instala um hook de `pre-push` que roda os gates em cada push de branch:

```
quality-gates --install-hook                      # roda tudo, menos os testes
quality-gates --install-hook --skip testes,project_lint
quality-gates --install-hook --skip ""            # roda todos os gates
quality-gates --remove-hook
```

- O padrão deixa de fora o gate `testes`: ele costuma precisar de banco e leva minutos, então
  fica para o CI. `--skip` aceita qualquer nome de gate, e um nome que não existe é erro (o hook
  não é instalado com o nome errado).
- Apagar uma branch e enviar tag não rodam nada. Push de branch com gate reprovado é recusado.
- Se `quality-gates` não estiver no `PATH` do terminal, o push também é recusado, com a mensagem
  dizendo o que fazer. O hook não deixa o push passar em silêncio quando a ferramenta falta.
- O hook roda na árvore de trabalho atual, não no commit enviado: mudança não commitada entra na
  conta. Para uma conta exata, deixe a árvore limpa antes do push.
- Não sobrescreve um `pre-push` que não seja dele, nem mexe em repositório com `core.hooksPath`
  (gerenciador de hooks, como o pre-commit ou o husky). Nesses casos, chame
  `quality-gates --skip testes` dentro do hook que já existe.
- `git push --no-verify` ignora o hook. Ele reduz os pushes que o CI reprovaria, mas não é
  garantia: quem precisa de garantia usa o CI com revisão obrigatória. Um agente não deve usar
  `--no-verify` (ver [adoção](adocao.md)).
- O hook é um script `sh`, que o Git for Windows executa. Foi testado em Linux, com `git push`
  de verdade; **não foi testado no Windows**.

`quality-gates --skip <gates>` também vale sem o hook (uma execução avulsa). Os gates pulados
aparecem como `[PULADO]`, na última linha do resultado e em `reproduce` no JSON, para que
quem lê o resultado veja que ele não cobre tudo.

## Checks defensivos

`secrets` e `dependency_audit` são opcionais. Use ferramentas com versões fixas no ambiente do
projeto. Os comandos recebem `QUALITY_GATES_BASE_SHA`, o commit usado pelo Kit na comparação
com a base. Para scanners que usam códigos diferentes para achado e erro de execução, defina
`finding_exit_code`. A saída `0` é sucesso, o código configurado segue `mode` e outras saídas
interrompem com erro de ambiente.

```toml
[checks.secrets]
command = 'gitleaks git --redact=100 --no-banner --exit-code 10 --log-opts="$QUALITY_GATES_BASE_SHA..HEAD" .'
finding_exit_code = 10
mode = "warn"
```

Esse comando usa o Git e um Gitleaks instalado para verificar os commits introduzidos desde
a base. Mudanças ainda fora de commits requerem uma verificação local da árvore de trabalho.
Para dependências, use em `checks.dependency_audit.command` o comando do projeto que compara
as versões introduzidas com a base. No GitHub, o
[workflow defensivo de exemplo](../examples/github-security-checks.yml) já usa Gitleaks e
Dependency Review para checar o PR. Use esse exemplo ou os checks equivalentes no CLI
conforme os scanners disponíveis no seu provedor.

## Mudanças na política dos gates

A execução lista mudanças em configurações, lockfiles, contratos, baselines e workflows.
Inclua padrões adicionais relativos à raiz com `policy_paths = ["ci/*.yml"]` no topo do
TOML. O Kit considera os padrões da base e os atuais, inclusive para arquivos removidos.
Para exigir aprovação, configure também esses caminhos no provedor. Veja
[adoção](adocao.md#projeto-no-github).

## Saída JSON

Use `quality-gates --report-json <arquivo>` para gerar o relatório schema 1. Informe um
arquivo de saída em um diretório existente e prefira um caminho temporário ou ignorado
pelo Git. A saída do terminal continua disponível.

- `head_sha`, `base_sha`, `kit_version` e `worktree_dirty` identificam a revisão avaliada e
  se a execução incluiu mudanças locais. Campos que o CLI ainda não conseguiu resolver
  ficam nulos.
- `gates` contém o status, a evidência e, nos resultados de falha ou aviso, os apontamentos.
  Regra, arquivo, linha e coluna aparecem com a precisão disponível na saída do gate.
- `PULADO` indica um gate aplicável cuja execução foi pulada por escopo. `DESLIGADO` indica
  uma opção desativada. Se a execução for interrompida, os gates já conhecidos que ainda
  não rodaram ficam como `NAO_EXECUTADO`. Os concluídos preservam o resultado.
- `error.kind` distingue `configuracao`, `ambiente` e `interno`. `exit_code` vale `0` se nenhum
  gate bloqueou, `1` em violação bloqueante e `2` quando a execução foi interrompida.
- `policy_changes` lista arquivos que precisam de revisão no provedor. `reproduce` traz os
  argumentos para repetir a comparação quando a base foi resolvida.


O CLI sanitiza o terminal e o JSON do Kit antes de publicar evidências. Ele mascara
formatos reconhecidos de tokens, cabeçalhos, URLs com credenciais e chaves privadas,
além de valores de variáveis de ambiente com nomes comuns de segredo. Dessas ficam de fora
a pasta de trabalho (`PWD`), os valores que são uma pasta absoluta existente e as palavras de
configuração (`true`, `false`, `none`, `null`, `enabled`, `disabled`): mascará-los apagaria
caminhos e palavras comuns da evidência. Para incluir variáveis com nomes próprios do projeto,
ou uma delas que o filtro deixou passar, informe seus **nomes** em
`QUALITY_GATES_REDACT_ENV`, separados por vírgulas; essas são sempre mascaradas. Use a sanitização do próprio scanner
e configure comandos para emitir somente a evidência necessária. A máscara cobre os
formatos reconhecidos e a saída gerada pelo CLI.
