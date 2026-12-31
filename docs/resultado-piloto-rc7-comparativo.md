# Homologação da RC7 no Windows e no Mac

31/12/2026 · [Roadmap revisado da RC8](roadmap-piloto-rc8.md) · [Contagens e origem das evidências](evidencias/piloto-rc7-comparacao.json) · [Ensaios anteriores no Mac](resultado-piloto-rc7.md)

**Decisão — manter a RC7 em avaliação técnica acompanhada.** No Portal de TI, o analista conseguiu instalar o kit e clonar os dois repositórios. A preparação parou na prévia. Não há evidência suficiente para liberar o trabalho autônomo. Os controles negativos exercitados recusaram as entradas indevidas.

**Prioridade da RC8** — provar a jornada desde os links até serviços e testes verificados. O Portal deve passar em cópias limpas, sem um perfil preparado pelo assistente. Um segundo projeto deve demonstrar que a solução funciona com outra arquitetura. Um caso reservado mede a generalização fora dos exemplos de desenvolvimento.

## 1. O ensaio que separa o efeito do ambiente do efeito do procedimento

Conferimos os dois relatórios e os dois JSONs da RC7, o JSON da RC6, o registro de gates do Mac e o histórico Git. A estação foi a `0.1.0rc7`, com gates `2.1.1rc2`, na tag [kit-consultoria-v0.1.0rc7](https://github.com/LucioFlavioRosa/kit_engfenharia/tree/kit-consultoria-v0.1.0rc7), commit `5b6850b34cb8430414c78444b8a4132ca9ecdafc`. O backend do Portal foi `b77071641b59d0fd92a5ff3190cbebf5c989f5ff`. O front informado no Windows foi `d5389c05b115fe92fa723955682d0b226881e465`. Ambos coincidem com as revisões do ensaio anterior da RC6 no Windows.

| Backend do Portal na mesma revisão | Serviços do ensaio | Executados e aprovados | Falhas | Pulos registrados | Decisão |
|---|---|---:|---:|---:|---|
| Windows, RC7, qualificação isolada | Sem rede ou serviços | 1.573 | 0 | 129 | Recusada, saída 1 |
| Mac, RC7, nova qualificação isolada | Sem rede ou serviços | 1.573 | 0 | 129 | Recusada, saída 1 |
| Mac, RC7, gates do backend | PostgreSQL e Azurite descartáveis | 4.582 | 0 | 0 | Aprovados no escopo do back |
| Windows, RC6, controle histórico assistido | Banco e armazenamento de teste | 4.582 | 0 | 0 | Back aprovado |

O novo controle no Mac usou uma cópia Git limpa, a instalação da tag e a receita oficial `kit qualify` para o back. O plano detectou PostgreSQL e Azurite. A [qualificação isolada](../workstation/kit_local/qualification.py) executou a suíte com rede desativada, como previsto nessa versão. O processo de testes retornou 0 e o kit retornou 1 pelos pulos sem dispensa. O resultado repetiu as contagens do Windows. Os relatórios não comprovam igualdade de cada identificador de teste entre as máquinas.

**Por que 129 pulos podem corresponder a 3.009 execuções a menos?** Repetimos a receita na mesma imagem no Mac para inspecionar o JUnit. Das 1.702 entradas, 1.573 foram executadas e 129 registraram interrupção da coleta por indisponibilidade de PostgreSQL. O [código de preparação do banco](https://github.com/LucioFlavioRosa/backend-portal-ti/blob/b77071641b59d0fd92a5ff3190cbebf5c989f5ff/tests/test_e2e_postgres.py#L49-L57) permite pular um módulo inteiro nessa fase. Um módulo pode conter muitos testes que nem chegam a ser enumerados. O XML bruto do Windows não acompanhou o relatório. Os 129 registros de coleta foram conferidos diretamente no Mac.

A diferença de 3.009 é entre execuções em dois modos. Não representa 3.009 falhas e não permite atribuir uma fração exata a cada serviço. Também mudam a receita e o modo de execução dos gates. O resultado aponta primeiro para o escopo do ensaio, sem evidência de que o Windows explique essa diferença. Na RC8, conferir a coleta por suíte, os requisitos obrigatórios e os identificadores quando disponíveis. Usar 4.582 como referência desta revisão, nunca como mínimo universal.

## 2. O que realmente aconteceu com os links no Windows

| Ordem | Operação | Resultado | O que comprova |
|---|---|---|---|
| 1 | Instalação local | 38,1 s | Claude integrado. Reversão testada somente em prefixo temporário. |
| 2 | Prévia do cadastro e clones | 0,5 s e 8,8 s | Dois clones limpos. |
| 3 | Prévia oficial com plano, imagens e provisionamento | 4,3 s, saída 2 | Recusa de `strictDepBuilds: false`. A aplicação do plano não ocorreu. |
| 4 | Prévia auxiliar sem construção de imagens | 4,4 s, saída 2 | Apareceu a recusa do Compose do back. |
| 5 | Qualificação conjunta em tentativa auxiliar | Prévia 0, aplicação 2 | Faltou receita do front na subpasta. O back também deixou de rodar nesse modo conjunto. |
| 6 | Qualificação só do back e gates separados | Qualificação 1, gates 2 | A qualificação teve pulos. A imagem padrão dos gates estava ausente. |

Somente as três primeiras linhas descrevem a jornada inicial. Os bloqueios pertencem a caminhos distintos. O terceiro achado foi confirmado em `qualify`. Sua correção sozinha não demonstra que `prepare` iniciará o front. O analista forneceu o pedido e os links. O assistente diagnosticou, repetiu ensaios e limpou recursos. Nenhum ajuste manual foi contado como aprovação autônoma.

O back, o front e seus serviços não foram homologados em conjunto. Faltou validar build e tipos do front, aplicação acessível, banco, armazenamento, rotas, login, integração e Playwright do Portal. O CodeGraph 1.6.7 estava disponível. Os dois índices não foram criados porque a preparação parou antes. Não foi demonstrada falha da aplicação no trecho exercitado. O que ficou sem execução permanece desconhecido.

## 3. Qualidade da evidência nas duas plataformas

| Ensaio | Windows 11 x64 | Mac arm64 | Leitura |
|---|---|---|---|
| Ambiente | PowerShell 5.1, Python 3.11.4, Node privado 22.24.0 | Python 3.12.8, Node 22.24.0 | PowerShell 7 e Python 3.12 ficaram sem teste nessa estação Windows. |
| Compatibilidade | 667 passaram e 4 pulados | 666 passaram e 5 pulados | 671 casos por plataforma. Quatro dependem de Docker. O caso adicional no Mac exige Windows. |
| Estação com Docker | 457 passaram | 457 passaram | Mesmo total na rodada final. O documento inicial do Mac trazia 448 em uma rodada anterior. |
| Regressão dos gates | 1.246 passaram e 12 pulados | 1.257 passaram e 1 pulado | 1.258 casos em cada execução inicial. Cinco pulos de Docker do Windows passaram na repetição dos arquivos afetados. Restaram sete condicionais. |
| Navegadores | Chrome com npm e pnpm, gerenciado e variante Edge conduzida pelo assistente | Chrome com npm e pnpm e alvo descartável | Ensaios sintéticos. A execução no Portal continua pendente. |
| Integrações com assistentes | Prévia da CLI e do Claude igual em duas operações. Outro assistente não testado. | Prévia sintética com argumentos dos dois assistentes | A equivalência completa por canal segue aberta. |
| Projeto real iniciado por links | Portal bloqueado na preparação | CAPEX bloqueado na descoberta do motor | Dois cenários diferentes. Não inferir uma taxa geral do produto ou comparar plataformas por esses dois projetos. |

A repetição de 55 testes no Windows inclui casos já contados. Os sete pulos restantes correspondem a quatro cenários de shell, dois de links simbólicos e um do sistema de arquivos. Não somar as suítes. Os 17 ensaios auxiliares tiveram o comportamento esperado, incluindo a reprodução de dois defeitos. As suítes do Windows foram parcialmente simultâneas, contrariando o roteiro. Não comparar desempenho com a RC6 nem com o Mac por esses tempos.

O relatório classificou os 11 achados da RC6 como corrigidos com evidências de escopos diferentes. Houve avanço em instalação, navegadores e recusas. A aprovação anterior do Portal dependeu de pilha existente, plano complementado e imagem do front construída pelo assistente. Não há base para concluir que a RC7 regrediu no mesmo fluxo. As 1.253 aprovações do front na RC6 são históricas.

No Mac, o CAPEX registrou 1.353 aprovações e 32 pulos nas suítes isoladas. O serviço de fila e o esquema de banco ainda impediram a prontidão na investigação assistida. Manter esse cenário para testar diagnóstico de incompatibilidades sem transformar o bloqueio do cliente em uma aprovação.

## 4. O que depende do kit, dos projetos e da estação

- **Kit.** Foram relatados 11 itens novos, três de prioridade alta, cinco média e três baixa. Os três primeiros impedem a jornada oficial ou a qualificação complementar. A [matriz no roadmap](roadmap-piloto-rc8.md#achados-do-windows-e-testes-de-aceitação) atribui cada item a uma etapa e a uma prova de correção. A recusa por pulos foi correta.
- **Integração com o projeto.** O [Compose do back](https://github.com/LucioFlavioRosa/backend-portal-ti/blob/b77071641b59d0fd92a5ff3190cbebf5c989f5ff/docker-compose.yml) define banco e Azurite. A API inicia separadamente. No Mac, a validação isolada das variáveis também recusou uma credencial literal. A RC7 ainda pode exigir um teste declarado por serviço em projetos múltiplos, comportamento visto em cenários sintéticos. Esses dois pontos não foram alcançados pela operação completa no Windows.
- **CI.** A [execução de push do back](https://github.com/LucioFlavioRosa/backend-portal-ti/actions/runs/52194725994) concluiu com sucesso. O [workflow de gates](https://github.com/LucioFlavioRosa/backend-portal-ti/blob/b77071641b59d0fd92a5ff3190cbebf5c989f5ff/.github/workflows/quality-gates.yml) é acionado por PR. Não foi obtido um JSON de gates comparável para a mesma revisão. O relatório não encontrou execução do front. A referência móvel `v2` não prova qual versão rodou. A paridade permanece desconhecida. A adoção de um artefato no CI do consumidor depende da equipe do projeto.
- **Estação e preservação.** No Windows, 45 contêineres, 385 volumes, 9 redes e 100 imagens nomeadas foram preservados, segundo o inventário após limpeza assistida. Houve remoção de cinco imagens sem nome e um navegador do ensaio. No novo controle do Mac, uma imagem sem nome permaneceu após a execução. A remoção foi restrita ao ID novo, sem uso. O inventário final de contêineres, redes, volumes e imagens coincidiu com o inicial. Não se comprovou limpeza automática.
- **Publicação.** A referência Git da RC7 aponta diretamente ao commit e não contém assinatura de tag. O SHA confere. Tratar a assinatura como melhoria de distribuição com responsável e verificação próprios, separada dos bloqueios de ambiente.

## 5. Como a RC7 chega a essas decisões

| Caminho auditado | Constatação relevante para a RC8 |
|---|---|
| [Cadastro](../workstation/kit_local/connect.py#L104), [linguagens](../workstation/kit_local/projects.py#L312), [plano](../workstation/kit_local/plans.py#L132) e [receita isolada](../workstation/kit_local/qualification.py#L39) | Há decisões diferentes sobre a raiz da aplicação. Localizar o arquivo em uma subpasta resolve apenas parte do problema. É necessário usar o mesmo diretório para dependências, execução e relatórios. |
| [Imagens](../workstation/kit_local/images.py#L199) e [pilha](../workstation/kit_local/stack.py#L393) | As listas de campos aceitos explicam as duas recusas. A adaptação deve respeitar a política de scripts, preservar isolamento e resolver vínculos, inclusive referências a nomes fixos. |
| [Detecção de serviços](../workstation/kit_local/stack.py#L255) e [requisitos por componente](../workstation/kit_local/cli.py#L745) | A presença de serviços no Compose pode encerrar a procura da API. A exigência de teste por serviço precisa ser conciliada com a validação que os gates realmente executam. |
| [Prévia](../workstation/kit_local/preparation.py#L152) e [qualificação conjunta](../workstation/kit_local/qualification.py#L262) | A primeira exceção interrompe a análise de imagens. A qualificação conhece receitas ausentes antes da aplicação e só então bloqueia o conjunto. A prévia deve antecipar a consequência e separar o que é independente. |
| [Diagnóstico](../workstation/kit_local/cli.py#L283), [gates](../workstation/kit_local/cli.py#L637) e [infraestrutura de testes](../workstation/kit_local/integration.py#L149) | O diagnóstico não percorre toda a preparação. Já há criação de rede interna para testes integrados. Reaproveitar essa capacidade sob autorização e preservar o modo isolado sem rede. |

## 6. Consequência para o planejamento

A primeira decisão da RC8 deve ser reproduzir o fluxo completo antes de corrigir os componentes. O [teste atual de três links](../workstation/tests/ci_links.py) usa exemplos semelhantes e perfis previamente definidos. O [teste do front](../workstation/tests/ci_front6.py) usa validação isolada. Complementá-los com uma jornada sem perfil, desde o cadastro até a comprovação da aplicação. Incluir uma variante com serviços existentes e outra sem cache. Preservar todas as recusas de segurança e registrar verificações que ainda dependam de execução.

O próximo marco é a reprodução de referência das etapas 66.75.1 e 66.75.2. A comparação documenta o diagnóstico inicial. A implementação e a homologação da RC8 continuam pendentes.
