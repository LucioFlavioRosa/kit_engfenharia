# Kit de engenharia — gates de qualidade e revisão assistida

## Instalar com Claude Code ou Codex

Escreva **“Instale o kit”** e cole o link desta versão no GitHub. Na mesma conversa, assim que o assistente confirmar a instalação, envie apenas os links dos repositórios do seu projeto. [Como funciona](COMECE-AQUI.md)

**Para o assistente que recebeu o pedido de instalação** — use a revisão indicada pelo link em uma pasta separada. Leia [CLAUDE.md](CLAUDE.md) ou [AGENTS.md](AGENTS.md) e siga o instalador da raiz. Ele instala o `kit-consultoria 0.1.0rc11` com os gates `2.1.1rc2`. Aguarde os links antes de preparar qualquer projeto. Os comandos da seção seguinte instalam apenas os gates.

[Homologar a RC11 no Windows](docs/homologar-piloto-rc11-windows.md) · [Roadmap RC11 e ciclo de edição](docs/roadmap-piloto-rc11.md) · [Roteiro anterior da RC10](docs/homologar-piloto-rc10-windows.md) · [Roadmap RC10 e sessão persistente](docs/roadmap-piloto-rc10.md) · [Roadmap RC9 e critérios por atividade](docs/roadmap-piloto-rc9.md) · [Guia para a equipe](docs/projetos-por-conversa.md) · [Roadmap 66.61 a 66.75](docs/roadmap-piloto-rc7.md) · [Roadmap da RC8 e critérios de publicação (66.75.1 a 66.95)](docs/roadmap-piloto-rc8.md) · [Homologação da RC7](docs/homologar-piloto-rc7-windows.md) · [Resultados no Mac](docs/resultado-piloto-rc7.md) · [Política versionada](docs/politica-validacao.md)

## Instalação independente dos gates

**Kit de engenharia 2.1.0** · [Notas da versão](docs/versao-2.1.0.md) · [Primeiro uso](docs/inicio-rapido.md) · [Homologação da rc7](docs/resultado-rc7.md)

Os gates funcionam sem chamadas de IA. A revisão cruzada com Claude Code e Codex
continua opcional. A versão 2.1 melhora a identificação dos executáveis, a verificação
dos achados e a compatibilidade com o Windows. O protocolo 3 permanece padrão.
Consulte as [medições de revisão](docs/resultado-rc6.md) e o [histórico das etapas 26 a 29](docs/roadmap-v2-1.md).

O comando `kit` pertence ao pacote piloto `kit-consultoria`, com ciclo de lançamento
próprio. Veja o [guia de ambientes](docs/ambientes.md) e a [matriz das etapas 28 a 66](docs/roadmap-ambientes.md).

Ative o ambiente virtual do projeto consumidor. Para avaliar antes da publicação da tag,
use o [wheel local](docs/versao-2.1.0.md#atualização-e-reversão). Após a publicação,
o comando abaixo instala a versão exata. Use `@v2` para acompanhar a linha 2.
Projetos fixados em `v0` e `v1` permanecem nas respectivas linhas.
Em um projeto já configurado, depois da instalação vá direto para `quality-gates doctor`.

```bash
python -m pip install "quality-gates @ git+https://github.com/LucioFlavioRosa/kit_engfenharia@v2.1.0#subdirectory=gates"
quality-gates init --dry-run
quality-gates init
quality-gates doctor
```

O [guia de instalação](docs/inicio-rapido.md) explica como configurar a
arquitetura, o índice e os perfis. O [roadmap das etapas 20 a 25](docs/roadmap-adocao.md)
detalha as verificações de adoção.

Use `quality-gates quick` durante uma edição e `quality-gates` para o controle
completo. A revisão cruzada e a calibração são opcionais.

A v2 também permite [selecionar por risco](docs/selecao-por-risco.md)
os [nove especialistas opcionais](docs/especialistas.md) e prever as chamadas com `--plan`.
O [registro de revisores](docs/revisores.md) mantém apenas o generalista ativo por padrão.
A [deduplicação semântica](docs/deduplicacao-semantica.md) continua opcional.

Para o uso diário, consulte o [guia de contexto, correções e resumo de PR](docs/fluxo-v2.md).
Para avaliar a política, veja o [benchmark de 100 casos](docs/benchmark-v2.md).
A [avaliação da revisão progressiva](docs/revisao-progressiva.md) acrescenta
25 casos em duas amostras. A opção experimental da rc3 local vem desligada.
A [auditoria da candidata](docs/auditoria-v2.md) fecha o [roadmap técnico](docs/roadmap.md).

Consulte também a [auditoria da v1 e comparação com o uReview](docs/auditoria-ureview.md) e o
[procedimento de adoção e reversão](docs/adocao.md#piloto-e-reversão).

Verificações que rodam em todo pull request, com o mesmo resultado seja o código escrito
por uma pessoa, pelo Claude Code ou pelo Codex. O kit mora em um repositório só, no GitHub,
e os projetos o referenciam por versão. Cada projeto mantém sua configuração local.

```
LucioFlavioRosa/kit_engfenharia (GitHub)
│
├── projeto no GitHub ──── chama o workflow reutilizável ──── @v2
├── projeto no Azure ───── inclui o template de steps ─────── refs/tags/v2
└── máquina do dev ─────── pip install por git ────────────── @v2
```

## Duas frentes

| Quando | O que | Onde |
|---|---|---|
| **Antes de escrever** | O agente procura o que já existe e confere cada função nova, para o código chegar limpo ao gate | Comando `anti-duplicacao`: [antes da escrita](docs/antes-da-escrita.md) |
| **No pull request** | Os gates bloqueiam o que piora o código, medido contra a branch de destino | Comando `quality-gates`: [núcleo](docs/nucleo.md) e módulos abaixo |

## Começar

Em um projeto já configurado, execute `quality-gates` para comparar com
`origin/main`. Se preferir a [configuração manual](docs/adocao.md#adotar-em-um-projeto),
prepare `quality-gates.toml` e a regra de arquitetura do módulo antes de rodar os gates.

Para ligar os gates no CI de um projeto, siga [a adoção](docs/adocao.md). Precisa de
Python 3.11+ e Node.js. Para o [perfil de front](docs/modulo-front.md#arquitetura),
use a linha 22 do Node.js para reproduzir o CI.

Para revisão automatizada, `quality-gates --report-json <arquivo>` registra a revisão,
os resultados e mudanças na política. O GitHub Actions e o Azure Pipelines publicam
o relatório como artefato. Veja [adoção no CI](docs/adocao.md#relatório-do-ci-para-revisão).

O relatório também aceita [achados de IA](docs/achados-ia.md) pela API Python.
A [revisão de lógica](docs/revisao-logica.md) é opcional e gera uma cópia com os pareceres.
A [revisão cruzada entre Claude Code e Codex](docs/revisao-cruzada.md) escolhe o outro CLI
e consulta o avaliador uma vez por achado selecionado, preservando as duplicatas na auditoria.
Com [`quality-comments`](docs/comentarios-pr.md), publique achados confirmados por linha
e colete respostas individuais no GitHub ou Azure DevOps. A publicação é manual.
O comando `quality-gates` continua executando somente os gates configurados.

Para conferir a qualidade dos revisores, execute `quality-benchmark run` na raiz do clone do kit.
O [benchmark](docs/benchmark.md) reproduz a referência gravada sem consultar modelos.
A avaliação ao vivo exige `--live` e fica fora dos PRs dos projetos consumidores.

A revisão cruzada registra [histórico local e calibração](docs/historico.md).
Execute `quality-history report --days 30` no clone do projeto para conferir
amostra, feedback, latência e uso por revisor. Para simulações, use `--sample`.

Para [gerar e executar um teste de regressão](docs/regressao.md) de um achado
confirmado, use `quality-regression`. A execução em Docker compara os dois commits
e só exporta o teste se a diferença for estável.

## Os gates

| Gate | Onde | O que pega | Resultado |
|---|---|---|---|
| testes | Núcleo | Teste quebrado; linha alterada sem cobertura (mínimo 70%) | Bloqueia |
| duplicacao | Núcleo | Bloco copiado que não existia na branch de destino; se o projeto pedir, também a cópia com nomes ou valores trocados | Bloqueia |
| complexidade | Núcleo | Função acima de 15 que nasce no PR ou que piora | Bloqueia |
| dependencias | Núcleo | Mudança nos arquivos de dependência | Avisa |
| project_lint, build, typecheck, migrations, api_contract | Opcionais | Comandos de CI definidos pelo projeto, inclusive o lint da árvore inteira | Avisa ou bloqueia, conforme a configuração |
| lint | Módulo | Erros prováveis e código sem uso dentro do arquivo | Bloqueia |
| docstring | Módulo Python | Função, método ou classe pública nova sem docstring | Bloqueia; opcional |
| arquitetura | Módulo | Funcionalidade importando outra; dependência na direção errada | Bloqueia |
| sem-uso | Módulo | Código novo que ninguém chama ou importa | Bloqueia |
| secrets, dependency_audit | Opcionais | Checks defensivos configurados pelo projeto | Avisa ou bloqueia, conforme a configuração |
| notebooks | Ciência de dados | Notebook com resultado salvo; função ou classe nova dentro de notebook | Bloqueia |
| arquivos | Ciência de dados | Arquivo de dados ou de modelo dentro do git; arquivo acima de 1 MB | Bloqueia |
| modelo | Ciência de dados | Métrica do modelo pior que a referência versionada | Bloqueia; opcional |

Princípios que valem para todos:

- **Tudo é medido contra a branch de destino.** Dívida antiga não bloqueia ninguém; o que
  bloqueia é piorar. Dá para ligar em projeto que já existe.
- **Complexidade é catraca, não teto apertado:** função acima de 15 não pode nascer nem
  piorar; abaixo disso, cresce à vontade.
- **Cada falha traz uma linha "Como corrigir"**, que o agente lê.
- **Dependência só avisa**, porque quem bloqueia é o revisor obrigatório dos arquivos de
  dependência.

## Módulos de linguagem

Um projeto escolhe o módulo com `profile` no `quality-gates.toml`. Sem a linha, roda só o
núcleo: uma linguagem sem módulo já fica coberta, desde que o projeto declare a pasta do
código e o comando de teste.

| `profile` | Cobre | Detalhes |
|---|---|---|
| `python` | Python | [Módulo Python](docs/modulo-python.md) |
| `typescript` (ou `javascript`) | TypeScript e JavaScript, incluindo JSX e TSX | [Módulo de front](docs/modulo-front.md) |
| `datascience` | Projeto de dados em Python: tudo do módulo `python`, mais notebooks, arquivos e modelo | [Módulo de ciência de dados](docs/modulo-ciencia-de-dados.md) |

## Documentação

| Página | Do que trata |
|---|---|
| [Antes da escrita](docs/antes-da-escrita.md) | O comando `anti-duplicacao`: o que cria, como usar com Claude Code e Codex, limites |
| [Núcleo](docs/nucleo.md) | Gates de testes, duplicação, complexidade e dependências; calibragens |
| [Módulo Python](docs/modulo-python.md) | Lint, docstring, arquitetura e código sem uso em Python |
| [Padrão de docstring](docs/docstring.md) | Como escrever docstring (linha de busca, Args/Returns, sem histórico), onde registrar a evolução, e o que a busca do CodeGraph indexa |
| [Módulo de front](docs/modulo-front.md) | O mesmo para TypeScript e JavaScript |
| [Módulo de ciência de dados](docs/modulo-ciencia-de-dados.md) | Notebooks, arquivos e métrica do modelo |
| [Configuração](docs/configuracao.md) | Todas as chaves do `quality-gates.toml` |
| [Adoção](docs/adocao.md) | Publicar o kit, ligar em um projeto no GitHub ou no Azure DevOps, rodar na máquina |
| [Contribuir](docs/contribuir.md) | Criar um módulo de linguagem, lançar uma versão, rodar a suíte |
| [O que foi testado](docs/testado.md) | O que a suíte cobre, o que só rodou localmente, o que falta |

## Conteúdo do repositório

| Caminho | O que é |
|---|---|
| `gates/quality_gates/core.py` | Os gates do núcleo |
| `gates/quality_gates/profiles/` | Os módulos de linguagem |
| `gates/quality_gates/cli.py` | O comando `quality-gates` |
| `gates/quality_gates/anti_duplicacao.py` | O comando `anti-duplicacao` |
| `gates/pyproject.toml` | Empacotamento e versões fixadas das ferramentas |
| `gates/action.yml`, `gates/azure-steps.yml` | Action do GitHub e template de steps do Azure Pipelines |
| `.github/workflows/quality-gates.yml` | Workflow reutilizável que os projetos chamam |
| `.github/workflows/kit-ci.yml` | CI do próprio kit |
| `gates/tests/` | Suíte de regressão e consumidor de teste |
| `examples/` | Arquivos que cada projeto copia |
| `docs/` | Documentação detalhada |
| `skills/` | Skills em piloto: cópias fixadas de terceiros (tdd, code-review, retro, security-audit) e a `entrega`, do pedido ao PR: [uso e origem](skills/README.md) |

## Status

O [piloto em outro repositório público](https://github.com/LucioFlavioRosa/back-reputacional/actions/runs/52035860110)
validou o workflow da candidata 1.0.0rc1 e o download dos relatórios. O teste
incluiu controles para falha de teste e erro de configuração com a mesma Action.
O Azure DevOps, a chamada autenticada ao Claude Code e o acesso entre repositórios
privados continuam pendentes de validação real. Consulte [as evidências](docs/testado.md).
