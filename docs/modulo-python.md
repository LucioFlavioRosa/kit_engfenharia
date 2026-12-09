# Módulo Python

`profile = "python"` no `quality-gates.toml`. Acrescenta ao [núcleo](nucleo.md) três gates.
As ferramentas são instaladas com o kit, no ambiente virtual do projeto, porque os gates
rodam os testes dele.

| Gate | O que pega | Ferramenta | Resultado |
|---|---|---|---|
| lint | Erros prováveis e código sem uso dentro do arquivo: import, variável e argumento | ruff | Bloqueia |
| docstring | Função, método ou classe pública nova sem docstring | AST do Python | Bloqueia; opcional, desligado por padrão |
| arquitetura | Funcionalidade importando outra; dependência na direção errada | import-linter | Bloqueia |
| sem-uso | Código novo que ninguém chama ou importa | vulture | Bloqueia |

## Padrões do módulo

| Chave | Padrão |
|---|---|
| `source` | `app` |
| `tests` | `tests` |
| `test_command` | pytest com cobertura da pasta do código, gravando o relatório em `{coverage_report}` |
| `manifests` | `pyproject.toml`, `requirements*.txt` |
| `entry_points` | `["main.py"]` |
| `require_docstring` | `false` |
| `ignore_decorators` | rotas FastAPI, validadores Pydantic, eventos do SQLAlchemy, tasks (lista abaixo) |

O gate de duplicação usa o formato `python` do jscpd.

## Lint

- Se o projeto não configura o ruff, valem os padrões da versão fixada (0.17.6), que já são
  amplos (cerca de 400 regras de erro provável, simplificação e modernização). Nenhuma
  delas é teto de complexidade ou de tamanho de função.
- Mínimo garantido, somado à configuração do projeto: código sem uso (`F`), argumento sem
  uso (`ARG`), código comentado (`ERA`) e `except` genérico (`BLE`).
- **Import e variável sem uso** (`F401`, `F841`) bloqueiam em qualquer ponto de um arquivo
  que o PR tocou. As demais regras só bloqueiam nas linhas que o PR adicionou ou alterou.
- **Argumento sem uso** não é cobrado em função que um framework registra por decorador
  (rota, validador, tratador de evento): em uma rota do FastAPI, a dependência que exige
  login é um argumento que o corpo não usa. A lista é a chave `ignore_decorators`:
  `@*.get`, `@*.post`, `@*.put`, `@*.patch`, `@*.delete`, `@*.websocket`, `@*.on_event`,
  `@*.exception_handler`, `@*.middleware`, `@*.task`, `@*.command`, `@*.listens_for`,
  `@field_validator`, `@model_validator`, `@validator`, `@root_validator`.
- **Alcance:** o ruff roda em `source` e em `tests`, com o mínimo do kit. Os arquivos `.py`
  que o PR altera fora dessas pastas (`scripts/`, `docs/`, a raiz) também passam pelo gate,
  só com a configuração do projeto e respeitando o `exclude` dela. O que o PR não tocou
  continua fora: o código antigo não vira bloqueio. Assim, o que o CI do projeto pega ao rodar
  o ruff no repositório todo, o gate pega antes.
- **Como corrigir:** corrija o apontamento (vários têm correção automática,
  `ruff check --fix`); código sem uso se apaga; não silencie a regra com `noqa`.

## Docstring (opcional)

Desligado por padrão: aparece como `DESLIGADO` no resultado. Ligue com
`require_docstring = true` no `quality-gates.toml`. O motivo é a busca do CodeGraph
([antes da escrita](antes-da-escrita.md)): ela acha o código pelo nome e pelo texto do
docstring, então uma função sem docstring só é achada por quem já sabe o nome.

O que cobra, só em código que nasceu ou mudou de linha no PR (o que já existia sem docstring
não bloqueia):

- função e classe no topo do módulo, e métodos de classe pública;
- docstring vazio (só espaços) conta como ausente.

O que não cobra:

- nomes que começam com sublinhado (privados, inclusive `__init__` e os demais dunders);
- função dentro de função e classe dentro de classe (a `Config` do Pydantic, por exemplo);
- `@x.setter`, `@x.deleter` e `@overload`;
- arquivos de teste (`test_files`, ou a pasta `tests`) e arquivos fora de `source`.

**O gate confere que o docstring existe, não que é bom.** Um docstring que repete só o nome
da função passa. A qualidade vem da regra no `AGENTS.md` e de quem revisa: uma linha com o
que o código faz no vocabulário do negócio e de 3 a 5 sinônimos, `Args`/`Returns` só com o que
o tipo não diz, e nenhum histórico (esse vai em `docs/historico.md`). O padrão e os exemplos
estão em [Padrão de docstring](docstring.md).

**Como corrigir:** escreva a primeira linha do docstring, por exemplo
`"""Valida o vencimento do boleto (prazo, data limite, expiração)."""`, e acrescente `Args`
e `Returns` se houver parâmetro ou retorno com regra.

Recomendação: ligue depois de ver o agente seguindo a regra de docstring do `AGENTS.md`.
Ligar antes só gera retrabalho num projeto que ainda não tem o hábito.

## Arquitetura

O gate falha enquanto o projeto não declarar as regras: a estrutura inicial precisa estar
escrita. Copie o bloco de `examples/pyproject.example.toml` para o `pyproject.toml` e
ajuste os nomes dos pacotes. O modelo declara dois contratos:

```toml
[tool.importlinter]
root_package = "app"

# Cada funcionalidade é independente: orders não importa customers e vice-versa.
# O que for comum vai para app.shared.
[[tool.importlinter.contracts]]
name = "Funcionalidades nao importam umas das outras"
type = "independence"
modules = ["app.features.*"]

# Dependência só desce: main > features > shared.
[[tool.importlinter.contracts]]
name = "Camadas: main > features > shared"
type = "layers"
layers = ["app.main", "app.features", "app.shared"]
```

Projeto que já existe e tem violações: liste as exceções em `ignore_imports`, dentro do
contrato correspondente; o gate passa a cobrar só as novas.

**Como corrigir:** respeite a fronteira, movendo o código para o módulo certo ou usando a
camada compartilhada. Não altere o contrato para passar.

## Sem uso

Código novo (declarado em linha nova) que nada chama ou importa. Código usado só pelos
testes conta como sem uso. Arquivos fora de `source` que usam o código dele, como um
`main.py` na raiz, entram em `entry_points`: o que eles chamam conta como usado. Funções
registradas por decorador (`ignore_decorators`) contam como usadas.

**Como corrigir:** apague o código que ninguém chama. Não crie um uso artificial.

## Exemplo mínimo de `quality-gates.toml`

```toml
profile = "python"

# Tudo abaixo é opcional; os valores são os padrões do módulo.
# source = "app"
# tests = "tests"
# diff_coverage_min = 70
# complexity_limit = 15
# entry_points = ["main.py"]
# duplication_renamed = true
# duplication_min_new_share = 0.5
# require_docstring = true
```

O modelo completo está em `examples/quality-gates.python.toml`.
