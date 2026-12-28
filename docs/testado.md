# O que foi testado e o que não foi

## Etapas 26 e 27 na candidata 2.1.0rc1

- Construção do wheel e do pacote fonte. Instalação isolada do wheel,
  `pip check`, instalação dos perfis, reexecução, preservação de edições e
  calibração offline fora do checkout.
- [Comparação com Codex](roadmap-v2-1.md) em 27 casos conhecidos, 12 novos e
  uma contraprova externa. O controle ambíguo permanece no placar original.
- Projeto Python sintético com pacote 0.7.14, troca para 2.0.0 e retorno
  a 0.7.14. Os gates passaram antes e depois da troca. Na 2.0.0, um teste
  adicional com falha deliberada bloqueou a execução. A cópia terminou limpa.
- Prévia dos dois sentidos com a 2.0.0. A revisão real com Claude autenticado
  e a medição em projetos de clientes seguem pendentes. Consulte o
  [roteiro de migração e ensaio sintético](validacao-claude.md).

## Etapas 20 a 25 na candidata 2.0.0rc2

O [guia de primeiro uso](inicio-rapido.md) acompanha o [roadmap de adoção](roadmap-adocao.md).
As verificações abaixo usam ambientes temporários. Os projetos consumidores
mantêm suas versões e configurações.

| Cenário | Verificação |
|---|---|
| Pacote | Construção do wheel e do pacote fonte, instalação fora do checkout, licenças, repetição de `init` e preservação de edições em `update`. O [teste de aceitação](../gates/tests/ci_adoption.py) também roda no CI. |
| Python | Projeto com Pytest e índice do CodeGraph. Seleção por impacto, propagação de falhas e retorno ao caminho completo em caso de incerteza. |
| TypeScript | Projeto com Vitest declarado no `package.json`. O teste alterado rodou junto com as verificações estáticas. Sem a dependência declarada, o Knip sinalizou o arquivo de teste como sem uso. |
| Migração | Em cópia de um projeto Python existente, instalação da 1.0.0, migração para a candidata e reinstalação da 1.0.0 em ambiente virtual. Verificação das dependências e preservação dos arquivos versionados. A reversão dos arquivos gerados é separada. |
| Revisão cruzada | Prévia local e testes automatizados das duas direções com respostas simuladas. A execução com Claude Code autenticado e a publicação do novo resumo em PRs reais continuam pendentes. |
| Calibração | Reprodução das três partições com 100 casos gravados. Os resultados coincidiram com as referências. Não houve nova medição de qualidade dos provedores. |

## Etapas 14 a 19 na candidata 2.0.0rc1

Consulte a [auditoria](auditoria-v2.md) e a [calibração por especialista](benchmark-v2.md).
A primeira avaliação da reserva já ocorreu. O guia separa testes reais, simulações e
pendências de validação em produção. As seções abaixo descrevem as versões anteriores.

## Seleção por risco na candidata 1.4.0rc1

O pacote instalado foi exercitado com os dois autores e os três modos de
deduplicação. Em 18 revisões simuladas, o generalista, a seleção manual de
lógica e a dos nove especialistas preservaram os resultados da etapa 12.
Em mais 24 simulações de uma cobrança, a prévia e a execução concordaram
nos riscos leve, normal, normal com achado grave e crítico. As dispensas
não chamaram modelos. Os testes usam substitutos locais dos dois CLIs.

A [comparação offline](selecao-por-risco.md#comparação-com-a-etapa-12) utilizou
as respostas de Codex já gravadas em 48 casos. Os resultados descrevem exemplos
conhecidos. Validação com casos inéditos, projetos reais e Claude autenticado
continua pendente.

## Nove especialistas na candidata 1.3.0rc2

O [piloto dos oito módulos novos](especialistas.md#comparação-por-domínio)
comparou 32 mudanças sintéticas com Codex autenticado. Todos os 16 defeitos
já apareciam entre os candidatos do generalista. A dupla com o especialista
do domínio passou de 9 para 12 confirmações distintas, sem falsos positivos
confirmados. Quatro casos ficaram inconclusivos. As chamadas passaram de 64
para 128, ou 125 com comparação semântica em `apply`.

O pacote instalado passou por 18 revisões simuladas. Cruzamos dois autores,
três modos de deduplicação e três configurações (generalista, com lógica e
com os nove especialistas). As duas primeiras preservaram os resultados da
candidata anterior. A terceira gerou dez chamadas de revisão por execução
e preservou os gates e o julgamento protegido de segurança e contratos.
A referência do piloto de lógica continuou reproduzível. O teste com Claude
autenticado e a avaliação em projetos reais continuam pendentes.

## Especialista de lógica da candidata 1.3.0rc1

O [piloto sintético](especialista-logica.md#comparação-inicial) comparou os
mesmos 16 casos com e sem o especialista. Codex autenticado executou os papéis
em sessões independentes. O generalista já identificou os oito defeitos.
O especialista repetiu os mesmos oito. O comparador suprimiu as oito cópias
em `apply`. A validação com Claude autenticado e o ganho em PRs reais seguem
pendentes.

O wheel instalado passou por 12 revisões simuladas em um projeto temporário.
Os dois autores, três modos de deduplicação e duas configurações de especialistas
preservaram o resultado dos gates. Sem o especialista, os resultados coincidiram
com a etapa 11. Com ele, a cópia exata recebeu a dispensa prevista.

## Registro de revisores da candidata 1.2.0rc1

Os [testes do registro](../gates/tests/test_reviewers.py) usam dois perfis
sintéticos para exercitar seleção, restrições de contexto, respostas inválidas,
falha parcial, agrupamento, atribuição e consumo por módulo. O CLI de catálogo
também foi verificado fora do checkout, com o wheel instalado.

Em seis execuções de um projeto temporário, com os dois CLIs simulados e nos
três modos de deduplicação, os achados, as decisões e a quantidade de chamadas
coincidiram com a etapa 10. O resultado dos gates foi preservado.
O [Promptfoo](../evals/cross/promptfooconfig.yaml) com Codex autenticado
identificou a regressão de preço e aceitou a mudança intencional nos dois
casos do generalista. O prompt e o esquema do generalista permaneceram iguais.
Claude autenticado e o ganho de especialistas em projetos reais seguem pendentes.

## Deduplicação da candidata 1.1.0rc1

O [piloto sintético](deduplicacao-semantica.md#reproduzir-a-validação) avaliou
16 pares com o Codex autenticado. Os testes locais simulam os dois sentidos de
revisão, os modos de operação, falhas, preservação de evidências e métricas.
A qualidade em projetos reais e a comparação autenticada com Claude ainda
precisam de validação.

## Estabilização da candidata 1.0.0rc1

A [auditoria da etapa 9](auditoria-ureview.md) registra os commits de dois consumidores,
a troca e a reversão do wheel, o teste sem provedores e os resultados do benchmark.
A cobertura de validação varia por plataforma e por provedor.

## Comentários por achado

O [PR 47 do kit](https://github.com/LucioFlavioRosa/kit_engfenharia/pull/47) recebeu um
[comentário sintético na linha 36](https://github.com/LucioFlavioRosa/kit_engfenharia/pull/47#discussion_r5060353113).
A repetição da publicação retornou `unchanged`. O comando coletou os quatro campos da
[resposta simulada](https://github.com/LucioFlavioRosa/kit_engfenharia/pull/47#discussion_r5060354165).
O teste utilizou uma conta de usuário. A integração com comentários do Azure DevOps
tem [testes simulados](comentarios-pr.md#validação) e aguarda um PR real.

## Testado localmente

A suíte de regressão fica em `gates/tests/`.

- **Módulo Python:** PR limpo passa; cada violação é acusada pelo gate certo e só por ele;
  problema antigo em arquivo tocado não bloqueia.
- **Módulo de front,** em um projeto TypeScript: o mesmo, incluindo o mínimo de lint quando
  o projeto desliga a regra e a linha de base de arquitetura.
- **Núcleo sozinho,** em um projeto JavaScript: os quatro gates funcionam sem módulo, com
  cobertura em LCOV.
- **Comando `anti-duplicacao`:** descobre pasta e linguagem, não sobrescreve arquivo
  existente, é idempotente, usa as versões fixadas pelo kit e roda o índice sem telemetria,
  com um `npx` de mentira (a suíte não baixa nada).
- **Gate `docstring`:** desligado por padrão; função, método e classe públicos novos sem
  docstring bloqueiam, e docstring vazio conta como ausente; o que já existia sem docstring
  no mesmo arquivo, os nomes privados, as funções e classes aninhadas, `setter` e arquivos de
  teste não bloqueiam; valor que não é `true` nem `false` é erro de configuração.
- **`anti-duplicacao --atualizar`:** troca o bloco da 0.7.0 (reconhecido byte a byte) e o
  bloco com marcas de fim, sem tocar no resto do arquivo; não mexe em bloco editado à mão; é
  idempotente.
- **Calibragens do gate de testes:** cobertura cobrada só nas pastas declaradas; padrão
  errado vira erro de configuração; `{changed_files}` roda só o que o PR tocou.
- **Arquivo novo que nenhum teste executa** conta como sem cobertura, esteja fora do
  relatório ou dentro dele sem linhas; comentário em arquivo medido, arquivo de teste e tipo
  de arquivo que o relatório não mede não são acusados; arquivo novo ainda não commitado
  entra na conta; arquivo com acento no nome é enxergado.
- **Argumento sem uso:** bloqueia em linha nova, não bloqueia em linha antiga nem em função
  registrada por decorador; código usado só pelo ponto de entrada fora da pasta do código
  conta como usado.
- **Módulo de ciência de dados:** notebook limpo passa; resultado salvo e função nova em
  notebook são acusados, e o que já estava no notebook não é; arquivo de dados fora da pasta
  de testes, arquivo grande e arquivo no Git LFS; métrica igual, pior, melhor, dentro da
  tolerância e com a referência afrouxada no próprio PR.
- **Gate de duplicação:** o detalhe da falha traz só o bloco que nasceu no PR, com o lado
  novo na frente e o caminho a partir da raiz, e deixa de fora o que já estava copiado; a
  cópia com os nomes trocados passa por padrão e bloqueia com `duplication_renamed`, em
  Python e em JavaScript; a mesma cópia, quando já está na branch de destino, não bloqueia;
  valor que não é `true` nem `false` na chave é erro de configuração.
- **Detecção da branch de destino** com as variáveis do GitHub Actions e do Azure
  Pipelines; erros de configuração; versão do workflow coerente com a do pacote.

Fora da suíte:

- Instalação em ambiente virtual novo a partir de `pip install ./gates`, como faz o CI do
  kit.
- Sintaxe: os três workflows do GitHub passaram no `actionlint`.
- O índice real do CodeGraph no código de um projeto FastAPI (149 arquivos), e os dois
  servidores MCP (jscpd e CodeGraph) respondendo a um cliente de teste.

## CI do kit e validação em projetos consumidores

A [execução 86 do GitHub Actions](https://github.com/LucioFlavioRosa/kit_engfenharia/actions/runs/49535789777) passou no push
de `8c132438` para a `main`. O [workflow dessa revisão](https://github.com/LucioFlavioRosa/kit_engfenharia/blob/8c132438e11e17de0cae454545bda171dcddf125/.github/workflows/kit-ci.yml)
cobre os dois primeiros cenários da tabela.

| Cenário | Resultado | Escopo |
|---|---|---|
| GitHub Actions no próprio kit | Passou | Suíte de regressão, construção e instalação do wheel em Python 3.11 e 3.12, comandos instalados fora do checkout e análise dos YAMLs do GitHub com `actionlint`. |
| Consumidor de teste no mesmo workflow | Passou | A Action local (`./gates`) produziu o resultado e o relatório JSON esperados para sucesso, violação e configuração inválida. O teste lê o arquivo no runner. |
| PR real em outro repositório GitHub | [PR 178](https://github.com/LucioFlavioRosa/back-reputacional/pull/178) e [três jobs aprovados](https://github.com/LucioFlavioRosa/back-reputacional/actions/runs/52035860110) | Repositórios públicos. `piloto / gates` chamou o workflow da candidata. Dois controles executaram a Action com falhas intencionais. Três JSONs baixados e conferidos. Acesso privado e proteção de branch seguem fora do piloto. |
| PR real com Azure Pipelines | Pendente de confirmação | Conexão de serviço, execução do template e filtro de caminhos do revisor obrigatório no Azure Repos. |

Antes de exigir o check, siga o [guia de adoção](adocao.md) em cada plataforma.
Abra PRs com os três cenários da tabela. Em cada caso, confira a conclusão do check,
baixe o artefato publicado e verifique se o JSON corresponde à revisão avaliada.
Registre o link do PR e da execução, a versão do kit e o resultado observado.

## Testado em projeto real, só localmente

- **Python:** um projeto real de FastAPI com Postgres (cerca de 150 arquivos e 2.900
  testes), com a suíte real em 14 commits. Foi esse teste que mostrou os alarmes falsos de
  argumento sem uso e de migração SQL.
- **Front:** um projeto real de React com Vite e Vitest (cerca de 380 arquivos). Foi esse
  teste que mostrou a necessidade de cobrar só o que é novo no lint, de registrar as
  violações de arquitetura existentes e das duas calibragens do gate de testes. Não há
  teste com Next, Vue, Angular ou Svelte.
- **Comando `anti-duplicacao`, `--atualizar` e gate `docstring`** (0.7.1): rodaram em uma cópia
  do back-reputacional. Instalação nova com índice real (288 arquivos, 8.584 nós, 27.218
  arestas, `.codegraph/` fora do git) e segunda rodada sem mudança; `--atualizar` partindo de um
  `AGENTS.md` escrito pela 0.7.0, com uma regra do time antes do bloco, que foi preservada; o
  gate sobre um diff real (função, classe e método novos sem docstring bloqueiam; os já
  existentes, os privados e os com docstring no padrão não). O gate `docstring` foi exercitado
  chamando a função do gate sobre o diff, não pelo pipeline inteiro, porque os gates de
  testes do projeto dependem de um Postgres que não há no ambiente de teste.
- **Padrão de docstring com `Args`/`Returns`/`Raises` e regra do histórico** (0.7.2): coberto
  por testes que conferem o conteúdo do bloco do `AGENTS.md`, a dica do gate e o modelo
  `examples/historico.md`; o teste da regra "nunca registrar histórico" falha quando a frase é
  trocada. Não rodou em projeto real nem com agente de verdade: não se mediu se o agente passa a
  seguir a estrutura nem se o `docs/historico.md` é preenchido.
- **Lote do piloto do portal de TI** (0.7.10): cinco correções vindas das fricções de um piloto
  em projeto real (back e front em um mesmo Claude Code, Windows). Cada uma tem cenário que falha sem
  ela: o `.coverage` deixa de nascer na raiz (`COVERAGE_FILE` na pasta temporária, e o valor do
  ambiente continua valendo); o lint alcança os `.py` que o PR altera fora de `source` e `tests`, com
  a configuração do projeto e o `exclude` dela (sem `--force-exclude` o cenário do `exclude` falha); os
  arquivos que o gate lê (TOML, manifestos, relatórios, código) passam a ser lidos como UTF-8 (a 0.7.3
  tratou só a saída dos subprocessos), com um cenário que roda os gates com a localidade "C" e sem
  modo UTF-8, e falha sem a correção por quebrar no acento do `quality-gates.toml`; e os gates de
  lint, de sem-uso (Python) e de lint e sem-uso do front (biome e knip) leem o caminho com barra
  invertida que as ferramentas podem escrever no Windows (sem a normalização, o gate comparava
  `app\x.py` com `app/x.py` e ignorava tudo em silêncio), e o relatório do lint sai com a barra normal
  em qualquer sistema. **Não rodou num Windows de verdade:** os cenários da barra invertida alimentam
  o gate com a saída no formato do Windows, e o da codificação simula o padrão do Windows em Linux.
  Não se sabe se o knip escreve com barra invertida no Windows; onde já escreve com a barra normal, a
  normalização não muda nada (o ruff e o biome escrevem com barra invertida: ver a medição no Windows
  mais abaixo).
  **Repetido no código real do #75 do portal** (commit `406045f`, base `origin/main`, ruff 0.17.6):
  três linhas longas (E501) em `app/` passaram no gate local do piloto (Windows) e reprovaram no gate
  do CI (Linux), os dois na 0.7.9. A 0.7.9 acusa as três no Linux, igual ao CI; com o ruff trocado por
  um que escreve o caminho com barra invertida (simulação do que se supõe no Windows), a 0.7.9 passa
  sem acusar nada, e a 0.7.10 acusa as três nos dois formatos. Em 13 PRs do mesmo projeto
  (do #62 ao #75, cada um no seu commit final, todos já limpos no CI) as duas versões dão o mesmo
  resultado: a 0.7.10 não inventou apontamento, o que não mede se ela pega mais. O alcance do lint fora de `source` não foi exercitado por esse caso
  (os três arquivos estão em `app/`) nem por esses PRs.
  **Medido num Windows de verdade** (relato da rodada do Claude Code na máquina do piloto, Python 3.14,
  Node 25.9.0; eu não repeti), nos mesmos commits com o kit 0.7.9 e com o 0.7.11 num venv separado:
  no back (`406045f`, ruff 0.17.6) a 0.7.9 deu `PASSOU` com 0 achados e a 0.7.11 deu `FALHOU` com 3
  (E501), os mesmos do CI; no front, num commit de controle (`6080d4f`, antes da correção do #61) o
  biome 2.6.9 pelo kit deu 0 achados na 0.7.9 e 2 (`noArrayIndexKey`) na 0.7.11. O ruff e o biome
  chamados direto escrevem os caminhos com `\`; o relatório do kit sai com `/`. Isto confirma a
  barra invertida como a causa do "verde local, vermelho no CI" desse piloto. No commit atual da F8 do
  front as duas versões deram 0 achados, porque os achados dela foram corrigidos antes do push: só o
  controle distingue as duas.
- **Lote 2 do piloto: Node não suportado e a `rodada` após squash** (0.7.12): vieram do relatório da
  rodada noturna do front e do back (Windows, Node 25). O dependency-cruiser fixado aceita Node
  `^22||^24||>=26` e, no 25, sai com erro; o gate de arquitetura mostrava isso como `FALHOU`, e a
  pendência "arquitetura já falha na `main`" pode ser só isso (na ponta do #61 do front, com Node 22, o
  gate passou: 264 módulos, sem violação; não rodei na `main` nem com o Node 25 do projeto). Reproduzi o
  erro com `npx -p node@25 -p dependency-cruiser@18.9.0 depcruise` num projeto mínimo (sai com 1 e a
  mensagem de versão; com Node 22 sai com 0). Agora o gate para com erro de ambiente (saída 2) dizendo a
  versão recusada e as aceitas; o cenário falha sem a correção, e um cenário garante que violação de
  verdade continua `FALHOU`. Os dois cenários alimentam o gate com a saída do dependency-cruiser.
  **Rodado com um Node 25 de verdade** (relato da rodada do Claude Code no Windows do piloto, Node
  25.9.0, eu não repeti): o kit deste PR sai com código 2 e "Ambiente incompleto ... Isto não é
  violação de arquitetura", e o 0.7.11 no mesmo caso dá `[FALHOU] arquitetura`. Na `main` do front
  (`ecb1283`), com Node 22.23.5, o gate passa com `--ignore-known`, como roda no CI; sem ele aparece
  uma violação já registrada como conhecida. O `knip` e o `biome` não ganharam a mesma checagem (não
  vi a mensagem deles). Na `rodada`, o texto passou a mandar atualizar as branches empilhadas com
  `git merge origin/<principal>` (sem force-push) depois que a anterior é mesclada por squash: o relatório
  real tinha três branches do back "atrás da main depois dos squashes". Isso é só texto, testado como texto.
- **Skill `rodada`** (`skills/kit/rodada/`): só a parte que é código foi testada, o validador do
  `rodada.toml` (70 cenários em `test_rodada_skill.py`). Cada regra tem um cenário que reprova e foi
  derrubada de propósito, e uma mutação escapou até o teste ser corrigido (a leitura do relatório como
  UTF-8 não era exercitada porque o `python -I` ignora `PYTHONUTF8=0`). Cobre campos obrigatórios e
  desconhecidos, ids, dependências e ciclo, o que cada estado exige (`pr-rascunho` só com PR, CI verde,
  SHA e convergência; `pr-rascunho` não pode depender de trabalho não mesclado; `empilhada` só sobre uma
  branch que já contém as dependências não mescladas), convergência, pendências, marcador `<...>` do modelo
  esquecido, `--final` (nada pendente, decisão aberta com pergunta, relatório citando todos os ids), códigos
  de saída e leitura em UTF-8 com a localidade "C" e saída que não imprime acento. O modelo e a skill são
  conferidos contra o validador (o modelo preenchido é válido; os estados e tipos que a skill cita existem).
  O esquema foi conferido contra o plano real do portal (`IA-0` a `IA-9`, com a coluna "Depende de"): ele
  expôs uma regra que estava errada (a primeira versão exigia empilhar só sobre dependência direta, o que
  impede a cadeia linear que o plano real precisa). **Não rodou numa cadeia real:** não se mediu se o agente
  segue a skill, se mantém o `rodada.toml` em dia nem se o relatório sai melhor que o da rodada à noite. O
  validador não sabe se o PR existe nem se o CI está verde, e não confere se a convergência foi feita.
  Para o Codex, o encadeamento com a `entrega` não foi verificado. O plano do portal manda não empilhar; a
  skill manda empilhar e registrar a decisão quando ninguém está por perto para mesclar, o que é um julgamento
  nosso, sem teste em projeto real.
  O CI do #31 (empilhado sobre o #30, depois reapontado para a `main`) mostrou um teste antigo que
  herdava `GITHUB_BASE_REF` (`test_ci_revision`, o que chama `cli.main()` sem `--base`): com a base do PR
  apagada ele falhava, e só ele (reproduzido com a variável apontando para uma branch que não existe).
  O teste agora ignora as variáveis de base do CI, como o auxiliar `run_gates` já fazia.
- **Skill `entrega`: esclarecimento e conferência do plano** (`esclarecimento.md`, `conferencia.md` e
  `criterios.py`, 46 cenários em `test_entrega_skill.py`). O `criterios.py` é código e foi testado como
  tal: ordem natural dos ids, id colado a outras letras, id que só os testes citam, vários arquivos de
  especificação e de teste, padrão trocado, pastas de dependência e de cache ignoradas, arquivo binário,
  grande ou fora de UTF-8, especificação sem nenhum critério (erro, não "tudo citado"), caminho que não
  existe, padrão inválido, o plano dentro de `.git` como especificação e a localidade "C". O resto é texto da
  skill, testado como texto: cada regra (as oito categorias e o adjetivo sem medida, o teto de quatro
  perguntas, as *Adiadas*, os três a cinco critérios que o plano escreve quando o pedido não traz nenhum, a
  conferência antes do "Aprovar" e a regra que bloqueia, o corpo do PR, os números da linha do piloto, o
  passo 3 da `rodada`) está no passo certo e
  todo link relativo existe. Cada regra foi derrubada de propósito e um teste falhou; uma mutação escapou
  (trocar "Antes de classificar" por "Depois de classificar" no passo 2: o teste só olhava a posição) e o
  teste foi corrigido. **Teste de texto não prova que o agente segue a skill.** Não rodou numa
  entrega real: não se mediu se a varredura acha o que o piloto só achou depois, nem se pergunta demais.
  O experimento de medida está em `skills/kit/README.md`, em "Critério do piloto". O `criterios.py` só
  procura a string do critério: não vê teste que o cobre sem citar o número, e citar não prova que o
  teste o confere.
- **Rastro e resumo do piloto** (`entrega/piloto-resumo.py`, 38 cenários em `test_piloto_resumo.py` e 4 de
  texto em `test_entrega_skill.py`). `registrar` roda como hook e foi testado como tal: skill do agente e
  skill digitada como `/nome` (dois eventos diferentes), rodada de perguntas, codegraph e jscpd; o que não
  interessa (Bash, outro MCP, `mcp_prompt`) não grava; **o texto do pedido, da pergunta, da resposta e os
  argumentos nunca chegam ao arquivo**; entrada estragada, pasta fora de repositório e erro qualquer saem
  com 0 e em silêncio; o arquivo para de crescer no limite; o stdin é lido em UTF-8 mesmo com o console em
  cp1252 e o caminho acentuado; a worktree grava na `.git` comum e o rastro sobrevive a `git worktree
  remove`. `resumo` soma os campos `chave=valor`, conta as linhas antigas sem campos, ignora campo
  numérico com texto, aponta onde a linha declara codegraph ou skill que o rastro do mesmo dia não mostra,
  lê o `piloto-skills.md` que ficou em `.git/worktrees/*/` sem contar duas vezes e funciona com saída
  ASCII. Os testes de texto amarram o passo 8 da `entrega` e da `rodada` às chaves que o script conhece e
  o trecho de `settings.local.json` do README ao que o script grava (o JSON é válido, o `matcher` casa as
  quatro ferramentas e só elas). Seis mutações no código, todas derrubadas por algum teste. Rodou sobre os
  `piloto-skills.md` reais do front (6 linhas) e do back (8), todas antigas. **Não foi exercitado dentro de
  uma sessão real do Claude Code**: o JSON do hook segue a documentação, e não se confirmou que `python`
  está no PATH do shell dos hooks no Windows.
- **Texto das skills contra o que o projeto instalado tem** (2 cenários em `test_entrega_skill.py`, vindos do
  `/doctor prompt-audit`): o nome do relatório dos gates na `evidencia-ci.md` acompanha o que o GitHub
  (`quality-gates.json`) e o Azure DevOps (`quality-gates-<JobId>.json`) publicam de fato, lido de
  `action.yml` e `azure-steps.yml`, e os outros textos não repetem o nome; a `entrega` não manda ver o README
  do kit, trata a `rodada` como opcional e diz no passo 4 que as fronteiras de teste do plano aprovado contam
  como confirmadas. Os dois derrubam a versão anterior dos textos. Testam o texto, não o que o agente faz.
- **Console do Windows que não escreve todo caractere** (0.7.14): no front do Portal TI (Windows,
  Python 3.14) o `quality-gates` quebrava com `UnicodeEncodeError` (cp1252) ao mostrar a saída do
  comando de teste, e o traceback escondia o resultado. O CLI agora troca por `?` o caractere que o
  console não escreve. Um cenário em `test_core_only.py` roda os gates com a saída em cp1252 e bytes
  inválidos na saída do teste; ele derruba a 0.7.13. Medido também no front com o kit em venv: sem
  `PYTHONUTF8=1`, a 0.7.13 quebra e a 0.7.14 mostra o resultado. Fica de fora: no Windows, comando de
  teste que não existe no PATH (o `pnpm`, por exemplo) sai com 1 pelo `cmd /c`, igual a teste que
  falhou, e o gate ainda mostra `FALHOU` com a dica de teste.
- **Fluxo do kit no `AGENTS.md`** (0.7.13, vindo do `/doctor prompt-audit` no front): o bloco do
  `anti-duplicacao` abre com a seção *Fluxo do kit*: o kit orquestra todo pedido que altera código,
  outra skill ou plugin só roda quando um passo do kit a chama ou quando a pessoa a pede pelo nome, e
  só a pessoa, pedindo com todas as letras, dispensa o kit. Um cenário em `test_anti_duplicacao.py`
  confere a seção antes de *Ao escrever código*, a condição (`entrega` instalada) e as duas saídas; ele
  derruba o bloco da 0.7.12. A suíte inteira, neste Windows (Python 3.14, Node 25), dá as mesmas 27
  falhas com e sem a mudança, a maioria do módulo TypeScript; o CI do kit decide. Testa o texto, não o que
  o agente faz: **não foi medido** se, com o superpowers instalado, o agente passa a escolher a `entrega`.
- **Lint do projeto e hook de pre-push** (0.7.11): o check opcional `project_lint` roda o comando de lint
  do projeto na árvore inteira (cenários: comando que acusa bloqueia só o `project_lint`; comando limpo
  passa; o nome `lint` continua fora dos checks, para não colidir com o gate do módulo Python). O
  `--skip` deixa gates de fora e diz que deixou (`[PULADO]`, a última linha do resultado e `reproduce`
  no JSON); nome de gate que não existe é erro de configuração, tanto na execução quanto na instalação do
  hook (sem o teste, um erro de digitação viraria gate ignorado em silêncio). `--install-hook` e
  `--remove-hook` escrevem e tiram o `pre-push`: o script sai com LF, é executável, não sobrescreve hook
  que não é do kit nem mexe em repositório com `core.hooksPath`. O hook foi exercitado com `git push` de
  verdade num remoto local: gate reprovado barra o push e a branch não chega ao remoto; gate aprovado
  deixa passar; os testes ficam de fora por padrão; apagar branch e enviar tag não rodam nada;
  ferramenta fora do `PATH` barra o push com mensagem que não cita `--no-verify`; `--no-verify` ignora
  o hook (o CI segue como a barreira). Cada cenário que protege um comportamento foi derrubado de
  propósito (hook que deixa passar quando a ferramenta falta, hook sem o filtro de refs, `--skip` que
  ignora nome errado) e falha sem ele. **Não rodou num Windows de verdade:** o hook é um script `sh` e
  só foi exercitado em Linux; não se sabe como o Git for Windows resolve o `quality-gates` no `PATH` do
  terminal de cada agente. Também não se mediu se o hook reduz PRs reprovados no CI de um projeto real.
- **Gate de duplicação: fração mínima de linhas do PR no bloco** (0.7.8, `duplication_min_new_share`,
  opcional e desligada): coberto por cenários que falham sem a mudança (bloco antigo que cresce uma
  linha bloqueia por padrão e passa com `0.5`; função copiada de verdade continua bloqueando com `0.5`;
  valor fora de 0 a 1 é erro de configuração) e por testes de unidade da fração e do limite inclusivo.
  Medido em 36 saídas de agentes (Claude, 12 tarefas do back do portal de TI, 3 configurações, uma
  execução por célula), em cópias do repositório, com `duplication_renamed` ligada: 14 execuções foram
  acusadas. Um juiz que não sabia qual configuração gerou cada uma classificou 9 como cópia e 5 como
  código que já reaproveitava (o jscpd acusou um trecho antigo ao lado do código novo). Medindo como o
  kit mede (linhas da branch sobre o trecho do lado novo), as 9 cópias ficaram entre 67% e 100% e os 5
  casos sem cópia entre 8% e 33%. Reproduzido com o `new_clones` do kit: o limiar `0.5` deixa 8 das 14
  acusadas, todas cópias; sai uma cópia, em que só 1 linha do PR (8%) fazia parte do bloco acusado, e
  `0.7` já perde 2 cópias. O `0.5` foi escolhido olhando esses dados e **não foi validado em amostra
  nova nem em PR real**: por isso a chave vem desligada. Os agentes viram só a mensagem do gate de
  duplicação, não o `quality-gates` inteiro; um dos 14 consertos deixou um nome indefinido (F821), que
  o gate `lint` do kit teria acusado.
- **Gate de duplicação: bloco só de import** (0.7.7): coberto por cenários que falham sem a
  mudança (lista de import colada em função pequena passa; a função copiada ao lado dela
  continua falhando) e por testes de unidade do separador de imports, com import entre
  parênteses, trecho que começa ou termina no meio dele e JavaScript/TypeScript. Medido no
  back do portal de TI, na branch de correções de entrada, com o comando do gate e a chave
  `duplication_renamed` ligada: dos 2 blocos novos que bloqueavam o PR, os 2 eram listas de
  import e passam; no repositório inteiro, 10 dos 222 blocos eram só de import e 6 misturavam
  import com código suficiente e seguem acusados. Não se mediu em projeto TypeScript real, e a
  regra só reconhece import de Python, JavaScript e TypeScript.
- **Gate de duplicação: bloco antigo que encolheu e duplicação aceita** (0.7.6): coberto por
  cenários que falham sem a mudança. Apagar linhas de dentro de um bloco que já se repetia
  passava a bloquear (visto no portal de TI, ao tirar um campo de várias listas); agora passa.
  A variável `QUALITY_GATES_DUPLICACAO_ACEITA` troca a falha por aviso com o nome de quem aceitou.
  O caminho com barra invertida do relatório do jscpd no Windows é coberto por teste de unidade.
  O passo do `action.yml` que confere quem pôs o rótulo não roda nos testes: a prova é o primeiro
  PR com o rótulo.
- **Gate de dependências no Windows** (0.7.5): num projeto em subpasta ele montava o caminho do
  manifesto com barra invertida e pedia ao git a versão da base com ela; o git não achava, tratava a
  base como vazia e acusava todas as 36 dependências como novas. Visto numa execução real no
  Windows. A correção usa barra normal; o cenário novo confere a conversão com caminhos no formato
  do Windows, e não roda o gate num Windows de verdade.
- **Projeto em subpasta (`project_dir`)** (0.7.4): coberto por 5 cenários com o código em
  `frontend/` e a configuração na raiz. Sem `project_dir`, o knip falha por não achar o
  `package.json`; com ele, o knip roda na subpasta e o relatório LCOV é corrigido. Os cenários
  falham sem cada uma das duas correções. Não rodou com pnpm, com Vitest nem no repositório
  real que motivou a mudança: o primeiro PR de CI dele é a prova.
- **Comando `anti-duplicacao` no Windows** (0.7.2, corrigido na 0.7.3): rodou em dois projetos
  reais no Windows, um backend FastAPI e um front React com Vite. No front a primeira execução
  criou os arquivos e o índice, mas quebrou ao ler a saída do CodeGraph (UTF-8 lido como cp1252).
  A 0.7.3 lê a saída dos subprocessos em UTF-8, com substituição de caracteres inválidos, também
  no comando de teste do gate de testes e no da avaliação do modelo (ciência de dados). Os dois
  cenários novos simulam o defeito com bytes inválidos em Linux e falham sem a correção; a
  correção não foi repetida no Windows pela suíte, só pelo caso real.
- **Ciência de dados:** não rodou em projeto real. Rodou em um projeto de exemplo com um
  modelo de verdade (scikit-learn) e um notebook gravado pelas ferramentas do Jupyter:
  piorar os hiperparâmetros derrubou a métrica e o gate acusou; melhorar passou. Não há
  teste com avaliação cara, com GPU ou com artefato baixado de armazenamento.

## Lacunas conhecidas

- O Jest não foi executado: a opção `--collectCoverageFrom` citada nos exemplos vem da
  documentação dele.
- `{changed_files}` no Windows com centenas de arquivos alterados: o shell do Windows limita
  a linha de comando a 8.191 caracteres. No CI em Linux o limite é muito maior.
- Nomes de arquivo com acento no Windows: a suíte roda em Linux.
- Cobertura no Windows: a rodada do piloto relatou que, com o kit 0.7.9 e todos os testes passando, o
  gate de testes dá 0% a todos os arquivos, porque o relatório de cobertura traz os caminhos em
  minúsculas e o `diff-cover` não os casa com os do git. Não foi visto o relatório, não foi repetido
  com a 0.7.11 e não há cenário: é uma suspeita, não uma causa conhecida.
- A chave `duplication_renamed` não rodou em PRs reais. Rodou em simulação sobre o projeto
  real de FastAPI: para cada função copiada, o repositório foi remontado sem ela e o gate
  rodou como se o PR a acrescentasse. Não há cenário dela no módulo de front.
- O núcleo em linguagens além de Python, JavaScript e TypeScript. As ferramentas suportam
  Java e C#, mas não há cenário na suíte para elas.
- **Antes da escrita:** a busca do CodeGraph por docstring e por comentário foi medida em dois projetos pequenos de teste (Python e TypeScript) e, a taxa de acerto por número de palavras, no código real do back-reputacional (só Python, só um projeto); houve duas sessões reais do Claude Code (um backend, no Windows) em que o agente buscou com
  `codegraph_search` e chamou `check_duplication` seguindo o `AGENTS.md`, mas nenhuma do Codex,
  e não se mediu quanta duplicação o agente deixa de escrever por causa disso
  ([detalhes](antes-da-escrita.md#o-que-foi-testado-e-o-que-não-foi)).

## Fora desta versão

- Módulo Java.
- Comando próprio do projeto como gate adicional.
- Mais de um projeto por repositório (por exemplo, front e back em linguagens diferentes).
- Orçamento por ponto de BCP, abstração de uso único e bloqueio automático por achado
  de IA. A revisão assistida é opcional e a decisão permanece humana.
- Varredura de segurança (SAST, segredos, dependências vulneráveis).
- Configuração de MCP para o Codex (`.codex/config.toml`) gerada pelo `anti-duplicacao`.
- Gate de docstring para TypeScript (o módulo de front não o tem). A busca por comentário `/** */` e `//` acima da declaração foi medida e funciona; falta só o gate.
- Skills e templates de projeto além do comando `anti-duplicacao`.
- Obrigatoriedade no nível da organização. No GitHub Enterprise Cloud, um ruleset da
  organização pode exigir um workflow em todos os repositórios, sem depender de cada projeto
  adicionar a chamada.
