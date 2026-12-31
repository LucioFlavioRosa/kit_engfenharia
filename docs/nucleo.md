# Núcleo: os gates que valem para qualquer linguagem

O núcleo (`gates/quality_gates/core.py`) não conhece Python, Java ou TypeScript. O que
varia por projeto vem do `quality-gates.toml` ([todas as chaves](configuracao.md)) ou dos
padrões do [módulo de linguagem](../README.md#módulos-de-linguagem).

| Gate | O que pega | Ferramenta | Resultado |
|---|---|---|---|
| testes | Teste quebrado; linha alterada sem cobertura (mínimo 70%) | comando do projeto, diff-cover | Bloqueia |
| duplicacao | Bloco copiado que não existia na branch de destino; se o projeto pedir, também a cópia com nomes ou valores trocados | jscpd | Bloqueia |
| complexidade | Função acima de 15 que nasce no PR ou que piora | lizard | Bloqueia |
| dependencias | Mudança nos arquivos de dependência | script | Avisa |

Sem módulo de linguagem, roda só o núcleo. Uma linguagem sem módulo já fica coberta, desde
que o projeto declare a pasta do código (`source`) e o comando de teste (`test_command`).

## Princípios (valem para todos os gates, inclusive os dos módulos)

- **Tudo é medido contra a branch de destino.** Dívida antiga não bloqueia ninguém; o que
  bloqueia é piorar. Dá para ligar em projeto que já existe.
  - **lint:** import e variável sem uso bloqueiam em qualquer ponto de um arquivo que o PR
    tocou, porque apagar é barato. As demais regras, incluindo argumento sem uso, só
    bloqueiam nas linhas que o PR adicionou ou alterou: tirar um argumento antigo muda a
    assinatura e todos os que chamam a função;
  - **sem-uso:** só bloqueia o que foi declarado em linha nova;
  - **arquitetura:** as violações que já existem ficam registradas uma vez
    ([adoção](adocao.md#projeto-que-já-existe-e-tem-violações-de-arquitetura)) e só
    violação nova bloqueia;
  - **duplicação e complexidade:** comparam com o que existia na branch de destino.
- **Complexidade é catraca, não teto apertado.** Função abaixo de 15 cresce à vontade.
  Acima de 15 ela não pode nascer nem piorar. Teto apertado leva o agente a fatiar o código
  em funções minúsculas, que é outra forma de over-engineering.
- **Cada falha traz uma linha "Como corrigir".** O agente lê essa linha. Ela diz, por
  exemplo, para apagar o código sem uso em vez de inventar um uso para ele.
- **Dependência só avisa**, porque quem bloqueia é o revisor obrigatório dos arquivos de
  dependência.

## Gate de testes

Roda o comando de teste do projeto (`test_command`), que precisa gravar um relatório de
cobertura (Cobertura, JaCoCo, Clover ou LCOV, em `coverage_report`). Falha se algum teste
quebrar ou se as linhas alteradas pelo PR ficarem abaixo de `diff_coverage_min` (70%).

No `test_command`, `{coverage_report}`, `{source}`, `{tests}` e `{python}` são trocados
pelos valores correspondentes. `{changed_files}` é trocado pelos arquivos que o PR alterou.

O gate define `COVERAGE_FILE` na pasta temporária da execução, para o arquivo de dados da
cobertura (`.coverage`) não nascer na raiz do projeto: na raiz ele sujaria a árvore, e em um
projeto que o versiona entraria num commit sem ninguém ver. Se o ambiente já declara
`COVERAGE_FILE`, vale o valor dele.

Duas calibragens, ambas opcionais. Sem elas, o gate roda o comando como está escrito e
cobra o mínimo em todas as linhas alteradas.

**Cobrar a cobertura só onde a regra mora.** Em front é comum a regra ficar em pastas de
lógica, com teste, e a tela só montar. Um mínimo único bloquearia quase todo PR de tela.
Declare as pastas onde o mínimo vale:

```toml
diff_coverage_include = ["src/dominio/**", "src/api/**"]
```

- `**` atravessa subpastas.
- O resultado do gate passa a mostrar onde a cobertura foi cobrada.
- Um padrão que não casa com nenhum arquivo é erro de configuração (código 2). Assim um
  erro de digitação não desliga o gate em silêncio.
- Os testes continuam rodando e continuam bloqueando se quebrarem, em qualquer pasta.

**Rodar só os testes ligados ao PR.** Quando a suíte inteira é lenta e já roda em outro
job, o comando de teste pode receber os arquivos alterados. Com Vitest:

```toml
test_command = 'npx vitest related {changed_files} --run --coverage --coverage.reporter=lcov "--coverage.include=src/**/*.{ts,tsx}"'
```

- `{changed_files}` vira a lista dos arquivos que o PR criou ou alterou, com o caminho a
  partir da raiz do repositório.
- Se o PR só apagou arquivos, o comando não roda e o gate passa.
- Quem escolhe os testes é a ferramenta do projeto, pelos imports. No Vitest, mudança no
  `package.json` ou na configuração roda a suíte inteira.
- Este modo não substitui a suíte inteira: mantenha-a em outro job.

**Arquivo que nenhum teste executa.** Vitest e Jest, por padrão, só põem no relatório de
cobertura os arquivos que algum teste carregou. Para um arquivo novo sem teste não passar
despercebido, o gate confere os arquivos alterados que têm função em linha nova: se o
relatório não mede nenhuma linha do arquivo, as linhas novas dentro de função contam como
sem cobertura, junto com o resto do PR. Vale com ou sem as calibragens.

- Arquivos de teste ficam fora dessa conferência (chave `test_files`).
- Só entram os tipos de arquivo que o relatório mede. Uma migração SQL com função dentro
  não é cobrada em um projeto cuja cobertura só mede Python.
- Pedir a lista completa de arquivos no comando de teste continua recomendado, com
  `--coverage.include` no Vitest ou `--collectCoverageFrom` no Jest: o resultado passa a
  mostrar as linhas exatas, em vez de uma contagem aproximada.
- No módulo Python o comando padrão já lista tudo.

## Gate de duplicação

Por padrão o gate acusa o trecho que se repete **igual**, com pelo menos 5 linhas e 50
tokens, e só o que nasceu no PR. A cópia adaptada escapa: quem copia uma função e troca o
nome da tabela e das variáveis muda um nome em cada linha, e não sobra trecho idêntico.

Para cobrar também essa cópia:

```toml
duplication_renamed = true
```

- Com a chave, dois trechos contam como iguais quando só mudam os nomes ou os valores
  (texto e número). A troca precisa ser coerente: cada nome de um lado corresponde a um
  nome só do outro.
- Continua valendo a regra do kit: só bloqueia o que nasce no PR. A cópia que já está na
  branch de destino não bloqueia ninguém.
- Só conta o bloco com ao menos uma linha que o PR escreveu ou alterou. Tirar um campo de
  dentro de um bloco que já se repetia muda o conteúdo dele, e o jscpd o vê como novo; como
  nenhuma linha foi escrita, o gate passa e diz `so blocos antigos que a branch encolheu`.
- Bloco que só existe por causa de `import` não conta (0.7.7). Duas listas de import
  parecidas viram cópia para o jscpd, sobretudo com a chave ligada, e não há o que reaproveitar
  nelas: cada arquivo importa o que usa. O gate tira as linhas de import do bloco e só o
  ignora se o que sobra, sozinho, ficaria abaixo do mínimo do jscpd (5 linhas e 50 tokens). Uma
  função copiada ao lado do import continua sendo acusada. Vale para Python, JavaScript e
  TypeScript, inclusive o import entre parênteses ou chaves, e o gate passa dizendo
  `blocos so de import, que nao se reaproveitam (N)`.
- Bloco em que o PR escreveu só uma fração pequena das linhas pode ser descartado com
  `duplication_min_new_share` (0.7.8: opcional, padrão `0`, que mantém a regra acima). Com
  `duplication_min_new_share = 0.5`, o bloco só conta se o PR escreveu ao menos metade das
  linhas do lado novo. A mensagem do gate diz quantas linhas do bloco são do PR
  (`10 linhas, 3 da branch`), e o gate passa dizendo `blocos em que a branch escreveu menos de
  50% das linhas (N)`. Serve para o caso em que o PR acrescenta uma ou duas linhas ao lado de
  um trecho que já se repetia (por exemplo, uma função nova colada antes de uma rota que já
  tinha o mesmo cabeçalho que outra): sem o limiar, o gate acusa o trecho antigo e o
  agente, para o gate passar, refatora código que funcionava. Veja o que foi medido em
  [testado](testado.md); o valor `0.5` saiu de uma amostra pequena e não foi validado em PR real.
- A chave `duplication_renamed` é opcional e vem desligada porque acusa bem mais. Em um projeto real de FastAPI
  (cerca de 150 arquivos), os blocos que a ferramenta enxerga no código inteiro foram de
  62 para 524. De 39 pares de funções copiadas e adaptadas que o projeto já tinha, o
  padrão teria bloqueado o PR de 13 e a chave, o de 31.
- Não foi medido quantos PRs legítimos a chave barra. Ligue em um projeto e observe alguns
  PRs antes de tornar o check obrigatório.

Quando o gate falha, o detalhe lista só os blocos que nasceram no PR, um por linha, com o
lado novo na frente:

```
[FALHOU] duplicacao
    app/features/customers/service.py:5-14 repete app/features/orders/service.py:4-13 (10 linhas, 10 da branch)
```

Na cópia adaptada a linha diz `repete com nomes ou valores trocados`.

Duplicação legítima existe. Para um trecho que precisa mesmo repetir, o jscpd aceita
`# jscpd:ignore-start` e `# jscpd:ignore-end` em volta dele; arquivos inteiros saem do gate
com `duplication_ignore` (por exemplo, o código gerado, pelo caminho exato:
`"frontend/src/api/schema.d.ts"`). A decisão de ignorar é de quem revisa: inclua o
`quality-gates.toml` no CODEOWNERS.

### Duplicação aceita na revisão

Quando a repetição é necessária, o autor explica no PR e **quem revisa** aprova o PR e
põe o rótulo `duplicacao-aceita`. O gate continua listando os blocos, mas como `AVISO`, e diz
quem aceitou:

```
[AVISO] duplicacao
    app/features/customers/service.py:5-14 repete app/features/orders/service.py:4-13 (10 linhas, 10 da branch)
    aceito na revisao por revisora (rotulo `duplicacao-aceita` e aprovacao neste commit)
```

- No GitHub, o `action.yml` confere que quem pôs o rótulo não é o autor e aprovou o PR no
  commit que está sendo verificado. Senão o gate segue bloqueando e o log diz por quê. Um
  push depois da aprovação volta a bloquear: a cópia nova precisa de nova aprovação, e o
  rótulo, de ser posto de novo para o gate rodar.
- O projeto precisa de `pull-requests: read` nas permissões e de `labeled` e `unlabeled` nos
  tipos do gatilho, para o gate rodar de novo quando o rótulo entra ou sai:

  ```yaml
  on:
    pull_request:
      branches: [main]
      types: [opened, synchronize, reopened, labeled, unlabeled]
  permissions:
    contents: read
    pull-requests: read
  ```

- No Azure Pipelines não há rótulo: quem aprova define a variável
  `QUALITY_GATES_DUPLICACAO_ACEITA` com o próprio nome na execução do pipeline. Ali o kit não
  confere quem é: restrinja quem pode definir variáveis na execução.
- Falha do jscpd sem nenhum bloco novo no relatório continua bloqueando, com a saída da
  ferramenta: não é tratada como bloco encolhido.

O gate só enxerga a duplicação que já está escrita. Para o agente consultar o que existe
**antes** de escrever, veja [antes da escrita](antes-da-escrita.md).

## Gate de complexidade

Mede cada função alterada com o lizard. Uma função com complexidade acima de
`complexity_limit` (15) não pode nascer no PR nem ficar mais complexa do que era.
Em Python, cada declaração é identificada pelo nome qualificado. Nas outras
linguagens, declarações homônimas são comparadas na ordem em que o Lizard as reporta.
Quando o Git reconhece uma renomeação de arquivo, a comparação usa o caminho anterior na base.

## Gate de dependências

Avisa quando um arquivo listado em `manifests` é criado, alterado ou removido. Isso
inclui mudanças de versão e lockfiles que o projeto listar. Quando o módulo
identifica uma dependência nova, o aviso também cita o nome dela. Quem bloqueia é o revisor obrigatório desses
arquivos ([adoção](adocao.md)).

## Piloto RC5 • verificações portáveis e execução comprovada

Na candidata quality-gates 2.1.1rc1, cada padrão de `diff_coverage_include` precisa alcançar um arquivo real do projeto. Diretórios vazios e padrões inválidos são erro de configuração. Uma mudança que só toque arquivos fora de um escopo válido continua permitida.

Para comandos opcionais, prefira argumentos em lista. O exemplo a seguir deve reprovar o check de propósito.

```toml
[checks.typecheck]
command = ["node", "-e", "process.exit(5)"]
mode = "block"
```

A lista usa um executável diretamente. No Windows, arquivos de lote não são executáveis portáveis e aspas simples fora de aspas duplas no texto de comando são ambíguas. O gate devolve erro de configuração nesse caso.

### Política de execução

O CI da candidata detecta pytest e Vitest inclusive nos scripts npm reconhecidos. Nesse caso exige evidência da execução. Em outro executor, use o marcador `{kit_junit}` ou faça o comando produzir JUnit em `KIT_JUNIT_FILE` e declare a tabela abaixo. A tabela também ativa a validação na execução direta fora do CI.

```toml
[test_evidence]
min_tests = 12
required_suites = ["tests.db"]
allowed_skips = []
```

Substitua os valores com base na suíte de referência da mesma revisão. Cada módulo exige um caso aprovado com classname igual ao nome ou filho dele. Exceções são identificadores exatos de casos. Pulos não somam no mínimo. O relatório JSON inclui contagens e motivo de bloqueio. O kit local combina a política versionada e o plano da estação com o maior mínimo e a união das suítes. Quando a tabela existe, uma exceção só vale na estação se ambas as políticas a autorizarem. Sem uma referência de casos ou módulos, um teste que desapareceu da coleta pode não ser identificável. Os projetos que continuam em v2 não recebem a candidata automaticamente.
