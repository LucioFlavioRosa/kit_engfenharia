# Contribuir com o kit

## Adicionar um módulo de linguagem

Um módulo é um arquivo em `gates/quality_gates/profiles/`, com o nome da linguagem. Use
`python.py` ou `typescript.py` como modelo. Cada um declara:

| Nome | O que é |
|---|---|
| `NAME` | Nome do módulo, igual ao do arquivo |
| `DEFAULTS` | Padrões da linguagem: `source`, `test_command`, `manifests` e o que mais o módulo usar |
| `GATES` | Lista de `(nome, função)` com os gates específicos: lint, arquitetura, sem-uso |
| `HINTS` | A linha "Como corrigir" de cada gate do módulo |
| `dependency_names` | Opcional: lê os arquivos de dependência e devolve os nomes, para o aviso citar a biblioteca |

Cada gate recebe um `Context` (raiz do repositório, configuração, commit de base, arquivos
alterados) e devolve o status com as linhas de detalhe. Os status são `PASSOU`, `FALHOU`,
`AVISO` (não bloqueia), `PULADO` (fora do escopo da execução) e `DESLIGADO` (gate opcional que o projeto não ligou). O núcleo, os
pipelines e os projetos que já usam o kit não mudam.

Um módulo pode partir de outro. O de ciência de dados (`datascience.py`) reaproveita os
padrões e os gates do módulo Python e acrescenta os seus; é o modelo a seguir para um tipo
de projeto que usa uma linguagem que já tem módulo.

Antes de publicar um módulo:

1. Acrescente os cenários dele em `gates/tests/`, no formato de `test_python_module.py`:
   um projeto de exemplo, uma mudança por cenário, e a conferência de que o gate certo, e
   só ele, acusa.
2. Inclua as ferramentas do módulo em `gates/pyproject.toml` (ou, se não forem Python, no
   `action.yml` e no `azure-steps.yml`) com versão fixada.
3. Acrescente um `examples/quality-gates.<linguagem>.toml`.
4. Documente o módulo em `docs/` e ponha o link no README.

## Lançar uma versão do kit

Toda mudança no kit atinge todos os projetos no próximo pull request deles.

1. Abra um PR no kit. O CI roda a suíte de regressão (`pytest gates/tests -q`), verifica
   os workflows, instala o wheel em Python 3.11 e 3.12 e exercita a Action composta nos
   três cenários do consumidor de teste.
2. No mesmo PR, suba o número da versão em dois lugares: `VERSION` em
   `gates/quality_gates/__init__.py` e a linha `uses: .../gates@vX.Y.Z` em
   `.github/workflows/quality-gates.yml`. A suíte falha se os dois divergirem.
3. Depois do merge, **atualize a `main` local** e crie a tag exata e mova a tag do major:

   ```
   git checkout main && git pull
   git tag v0.7.11 && git tag -f v0
   git push origin v0.7.11 && git push -f origin v0
   ```

   A tag marca o commit em que você está: sem o `git pull` antes, ela aponta para o commit
   anterior ao merge. Confira com `git ls-remote --tags origin v0 v0.7.11`: os dois devem
   mostrar o mesmo commit, o do merge.

Projetos em `@v0` (GitHub) ou `refs/tags/v0` (Azure) passam a usar a versão nova. Para
segurar um projeto em uma versão, aponte para a tag exata (`@v0.7.11`). Mudança
incompatível vira `v1`, e os projetos migram quando trocarem a referência.

Ao atualizar as ferramentas em `gates/pyproject.toml`, atualize todas juntas e deixe a
suíte dizer o que mudou de comportamento. A versão do jscpd (`core.py`) e a do CodeGraph
(`anti_duplicacao.py`) são constantes: o gate e o comando `anti-duplicacao` usam o mesmo
jscpd.

## Rodar a suíte

```
pip install ./gates
pytest gates/tests -q
```

Precisa de Python 3.11+ e Node.js. A suíte leva alguns minutos.
