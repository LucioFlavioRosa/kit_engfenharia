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

## Quem pode mudar este arquivo

O `quality-gates.toml`, os contratos de arquitetura e a chamada do pipeline são o que
define "passou". Um PR que falha em um gate não deveria poder afrouxá-lo: por isso eles
entram no CODEOWNERS, com revisor obrigatório ([adoção](adocao.md)). O `AGENTS.md` do
projeto repete a regra para o agente: não alterar esses arquivos para fazer um gate passar.
