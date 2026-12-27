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

## Adicionar um módulo de revisão

Consulte o [contrato dos revisores](revisores.md#como-adicionar-um-módulo-ao-kit).
Ele descreve os campos permitidos, o registro, as regras de ativação e os
testes de integração com a revisão cruzada e o histórico.

## Lançar uma versão do kit

Mudanças na `main` chegam aos consumidores conforme a referência escolhida por cada projeto.

Gere o wheel com `python -m pip wheel --no-deps ./gates` na raiz de um checkout
completo. [O empacotamento](../gates/setup.py) inclui skills, licenças, exemplos e
dados das avaliações. Copiar somente a pasta `gates/` antes da construção perde
essas fontes. Para testar em outro diretório, instale o wheel em um ambiente
limpo e execute `python /caminho/do/kit/gates/tests/ci_adoption.py` com esse
ambiente ativo. Veja os [critérios de promoção](roadmap-adocao.md#critérios-para-promover-a-candidata).

1. Atribua um número novo a `VERSION` em `gates/quality_gates/__init__.py` quando
   mudar o pacote. A instalação pode manter o wheel anterior se o número se repetir.
2. Para uma candidata como `1.0.0rc1`, grave primeiro o pacote e a Action em um commit.
   Em outro commit, fixe o SHA completo dele em `.github/workflows/quality-gates.yml`.
   O CI exige que esse commit seja ancestral e que o código do pacote, o manifesto e
   a Action sejam idênticos aos da revisão. Preserve o histórico no merge. Ao alterar
   esses arquivos prepare outra candidata e atualize o SHA.
3. Para uma versão estável, use o número final no pacote e `gates@vX.Y.Z` no
   workflow. A suíte exige a correspondência. Valide os checks do PR e da `main`,
   inclusive os wheels em Python 3.11 e 3.12 e os três cenários da Action.
4. Publique a tag exata só após decidir pelo lançamento. Teste a chamada externa
   dessa tag e confira os artefatos antes de promover uma referência de major.
   O lançamento de v2 preserva as linhas v0 e v1. Consulte [adoção e reversão](adocao.md#piloto-e-reversão).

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
