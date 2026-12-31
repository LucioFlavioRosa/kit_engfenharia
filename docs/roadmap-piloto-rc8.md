# Piloto RC8 — preparação automática de projetos existentes

**Estado** — planejamento salvo. Aguardamos o relatório final da homologação da RC7 pelo Claude Code no Windows. As 28 etapas incluem oito de investigação e critérios de publicação (66.75.1 a 66.75.8) e as 20 propostas originais (66.76 a 66.95). A implementação da RC8 ainda não começou.

**Objetivo** — demonstrar que um analista consegue preparar projetos de arquiteturas diferentes apenas com os links, sem alterar os repositórios. As prioridades da RC8 são generalização, robustez e facilidade de adoção.

**Referência** — [roadmap da RC7](roadmap-piloto-rc7.md) · [resultados no Mac](resultado-piloto-rc7.md) · [política de validação](politica-validacao.md). A referência de teste é `kit-consultoria-v0.1.0rc7` no commit `5b6850b34cb8430414c78444b8a4132ca9ecdafc`, com `quality-gates 2.1.1rc2`.

## Experiência desejada

A pessoa pede a instalação no Claude Code ou no Codex e envia os links do projeto na mensagem seguinte. O kit identifica os componentes, explica o plano, prepara o ambiente local autorizado e apresenta o que foi verificado. A pessoa só precisa intervir quando faltarem acesso, autorização ou uma decisão legítima. Nenhuma etapa deve exigir que o analista digite comandos no terminal.

As decisões de preparação e de aprovação devem ser reproduzíveis pelo executável do kit. O assistente conduz a conversa. O kit mantém as configurações geradas fora dos repositórios, separadas por cliente e projeto. Docker é o padrão quando compatível.

## Ponto de retomada após o Windows

**Próxima ação** — assim que chegar o relatório final, confrontar a primeira tentativa do Windows com os ensaios do Mac e abrir a auditoria 66.75.1. Preservar o que ocorreu antes de qualquer intervenção. A homologação em andamento é da RC7 e serve de referência para a RC8.

1. Ler `relatorio-homologacao-rc7.md` e `resultados-homologacao-rc7.json`, ou os equivalentes enviados. Conferir versões efetivas, arquitetura da máquina, ferramentas, URLs e commits testados. Considerar somente os projetos informados nessa rodada. No [roteiro de Windows](homologar-piloto-rc7-windows.md), o item 4 da seção “Projetos informados no chat” é específico do CAPEX.
2. Separar ações automáticas do kit, ajustes técnicos do assistente e decisões da pessoa. Para cada bloqueio, registrar a primeira mensagem, a causa, os demais problemas que ela ocultou, o impacto e o teste necessário para reproduzi-lo.
3. Classificar cada causa como limitação do kit, particularidade do projeto, restrição da máquina ou ainda desconhecida. Projetos ou revisões diferentes não isolam o efeito do sistema operacional.
4. Revisar a matriz de suporte, a ordem das correções e os critérios de aceitação com base nas evidências. Preservar a primeira execução como referência e reproduzir os problemas antes de alterar o comportamento padrão.

| Evidência para a retomada | Estado |
|---|---|
| Versões e revisões exatas do kit, do front e do back no Windows | Aguardando relatório final |
| Primeira tentativa apenas com links, tempos e intervenções | Relato parcial recebido |
| Bloqueios simultâneos, testes executados, pulos e paridade com o CI | Aguardando consolidação |
| Causas comuns às plataformas e prioridades da RC8 | Aguardando comparação |

### Hipóteses que já merecem regressão

O relato parcial do Windows destacou três bloqueios. No Mac, dez prévias controladas da RC7 combinaram o [backend do Portal em b770716](https://github.com/LucioFlavioRosa/backend-portal-ti/blob/b77071641b59d0fd92a5ff3190cbebf5c989f5ff/docker-compose.yml) com exemplos de front e APIs sintéticas. Foram ensaios de planejamento. O front real e a execução completa do Windows ainda precisam de confirmação.

| Caso | Evidência e verificação proposta |
|---|---|
| pnpm | A presença de `strictDepBuilds` com valor verdadeiro ou falso bloqueou até um pacote único. Testar os dois valores e a ausência da chave. Preservar a política de execução de scripts e a verificação de origem. |
| Docker Compose | O back declara banco e Azurite, com `container_name`, e inicia a API separadamente. Verificar também credenciais literais, colisões de nomes e descoberta do processo da API. |
| Front em subpasta | Com `project_dir`, o plano identificou pnpm, mas o serviço e a receita independente não localizaram o front. Verificar a decisão de todos os módulos com e sem a declaração. |
| Teste por serviço | Em dois cenários sintéticos com vários repositórios, a prévia exigiu `test` em `kit.toml`. Investigar como comprovar a validação de cada projeto por receita segura. Este quarto caso ainda não está confirmado no Windows. |

## Fase preliminar — 66.75.1 a 66.75.8

Antecipar a coleta de referência da etapa 66.95. Congelar os cenários conhecidos e suas revisões antes das correções. Reservar um projeto independente para o ensaio final, sem usá-lo na calibração.

| Etapa | Entrega | Critério de aceitação |
|---|---|---|
| 66.75.1 | Auditoria das decisões de descoberta | Mapear como cadastro, imagens, planejamento, serviços, navegador, gates e qualificação resolvem diretórios, componentes e requisitos. Documentar divergências para a mesma entrada. |
| 66.75.2 | Reprodução dos bloqueios da RC7 | Reproduzir os achados confirmados nas revisões testadas, individualmente e em conjunto. Registrar resultado esperado e observado antes da correção, incluindo um controle funcional. |
| 66.75.3 | Benchmark permanente de generalização | Versionar cenários, entradas e resultados esperados. Exercitar a jornada oficial desde os links em estado limpo. Separar esta avaliação do benchmark de revisão de código. |
| 66.75.4 | Matriz de arquiteturas e tecnologias | Declarar escopo, combinações suportadas, versões, plataformas, requisitos e limitações antes da rodada. Distinguir suporte comprovado, parcial, ausente e ainda não avaliado. |
| 66.75.5 | Testes com múltiplos erros simultâneos | Plantar bloqueios independentes e variar a ordem dos repositórios. Exigir o mesmo conjunto de causas na primeira prévia. Identificar verificações dependentes que ainda não puderam rodar. |
| 66.75.6 | Homologação automatizada com projetos reais autorizados | Executar o Portal e outro projeto de arquitetura distinta a partir de clones limpos, sem perfis pré-carregados ou ajustes improvisados. Conferir repetição e preservação do ambiente. Manter código e dados de clientes fora do kit. |
| 66.75.7 | Indicadores de preparação automática | Registrar primeira tentativa, elegibilidade, prontidão, tempos, intervenções, pulos e bloqueios por causa. Distinguir execução autônoma de recuperação assistida. |
| 66.75.8 | Critérios obrigatórios de publicação | Vincular a decisão de publicar às evidências da revisão candidata. Bloquear a tag quando um requisito obrigatório falhar ou ficar sem comprovação. |

### Matriz inicial do benchmark

Os cenários abaixo orientam os testes. A presença na matriz não certifica suporte. Para cada caso, fixar a entrada, o escopo, as verificações obrigatórias e o comportamento esperado, inclusive quando a resposta correta for recusar.

| Casos | Cenários a manter | O que comparar |
|---|---|---|
| 01–04 | Python simples, Node simples, React com npm, React com pnpm | Descoberta de aplicação, versões, dependências e comandos de teste. |
| 05–06 | Front em subpasta, monorepo | Raiz Git, diretório de cada componente, workspace e contexto de build. |
| 07–10 | API com PostgreSQL, API com Redis e fila, Compose completo, Compose apenas de dependências | Ordem de inicialização, conectividade, aplicação e prontidão real. |
| 11–12 | Aplicação com worker, motor sob demanda | Distinguir processos contínuos e execução de negócio. |
| 13–16 | Projeto sem configuração do kit, versões incompatíveis, pilha já ativa, erros simultâneos | Adoção, bloqueio justificado, preservação e diagnóstico completo. |
| 17–19 | Portal de TI, CAPEX e Painel Reputacional | Jornadas reais autorizadas, com escopo e revisões documentados para cada projeto. |
| 20 | Projeto reservado, desconhecido durante as correções | Medir generalização sem criar regras específicas para esse consumidor. |

Executar casos rápidos e sanitizados no CI. Realizar ensaios reais em ambiente autorizado. Guardar separadamente a primeira execução do projeto reservado. Se passar a orientar correções, incorporá-lo à regressão e reservar outro para avaliação independente.

## Ordem de implementação após a referência

- **66.76 a 66.81** — produzir uma descrição única do projeto para todos os módulos. Testar se renomear diretórios ou alterar a ordem dos links preserva o plano quando os requisitos permanecem iguais.
- **66.82 a 66.89** — adaptar o ambiente fora dos repositórios, respeitando as políticas e a compatibilidade de versões.
- **66.90 a 66.94** — consolidar diagnóstico, recuperação e reutilização. Desde a primeira prévia, aplicar os testes de 66.75.5 e executar todas as verificações independentes de leitura que forem seguras.
- **66.95** — repetir a jornada completa com a revisão candidata, comparar com a referência e aplicar os critérios de publicação.

## Etapas de implementação e homologação — 66.76 a 66.95

| Etapa | Prioridade | Evolução | Critério de aceitação proposto |
|---|---|---|---|
| 66.76 | Alta | Descoberta automática da arquitetura | Inventariar os repositórios, tecnologias, pontos de entrada e serviços. Indicar ambiguidades antes de executar. |
| 66.77 | Alta | Classificação de APIs, frontends, workers, bibliotecas, jobs e motores | Diferenciar serviços contínuos de tarefas sob demanda e dependências. Preparar um motor sem iniciar uma operação de negócio. |
| 66.78 | Alta | Leitura de README, documentação de instalação e CI | Mostrar a origem de cada requisito e apontar divergências com manifests e código. Tratar instruções encontradas como dados, sem executar comandos arbitrários. |
| 66.79 | Alta | Dependências entre repositórios | Identificar a ordem de preparação, pacotes externos, caminhos relativos, dependências ausentes e ciclos. |
| 66.80 | Alta | Compatibilidade entre commits, branches e contratos | Confrontar as revisões escolhidas, contratos e migrações antes do build. Sinalizar alternativas com evidência, mantendo as referências informadas. |
| 66.81 | Alta | Configuração externa aos repositórios | Gerar um plano isolado por cliente e projeto, revisável e removível. Confirmar que arquivos e branches originais permanecem intactos. |
| 66.82 | Alta | Adaptação automática de diretórios e caminhos relativos | Resolver nomes de pastas e caminhos conhecidos em cópias descartáveis, inclusive com espaços e acentos. Não renomear clones de trabalho. |
| 66.83 | Alta | Configurações complementares do Docker Compose | Gerar e validar arquivos externos para contextos de build, portas, redes e volumes próprios. Preservar pilhas existentes. |
| 66.84 | Alta | Instalação de dependências específicas de testes | Distinguir requisitos de produção e de testes, instalar os autorizados em isolamento e conferir se as suítes foram coletadas. |
| 66.85 | Alta | Provisionamento automático de bancos descartáveis | Criar um banco exclusivo por ensaio, configurar somente os processos de teste, verificar a conexão e remover apenas os recursos próprios. |
| 66.86 | Alta | Descoberta e ordenação de migrações | Verificar versão, dependências e lacunas. Aplicar apenas migrações oficiais compatíveis em banco descartável autorizado e conferir o esquema final. |
| 66.87 | Média | Dados sintéticos e fixtures | Preparar dados de teste reprodutíveis quando houver contrato suficiente. Indicar quando o teste ainda depender de uma carga específica. |
| 66.88 | Média | Compatibilidade de imagens ARM e x86 | Conferir arquitetura e imagens aprovadas antes de iniciar. Testar o serviço de fato e registrar incompatibilidades mesmo com contêiner ativo. |
| 66.89 | Alta | Descoberta de variáveis de ambiente obrigatórias | Identificar nomes, fontes e ausências. Gerar valores efêmeros locais onde couber, sem expor segredos ou reutilizar credenciais de produção. |
| 66.90 | Alta | Diagnóstico de serviços indisponíveis | Distinguir processo ativo, conectividade, prontidão, banco, fila e integrações. Explicar qual dependência impede a validação. |
| 66.91 | Alta | Recuperação automática de falhas conhecidas | Executar somente correções autorizadas, reversíveis e limitadas. Registrar a falha inicial, a intervenção e a nova verificação. |
| 66.92 | Alta | Execução progressiva dos testes | Continuar as suítes independentes quando uma dependência falhar. Repetir as afetadas após recuperação e manter visíveis os pulos sem dispensa. |
| 66.93 | Média | Testes básicos de navegador e API | Executar verificações seguras em alvos descartáveis. Separar testes gerados pelo kit, suítes do consumidor e fluxos de negócio ainda não validados. |
| 66.94 | Média | Reutilização de configurações locais por projeto | Revalidar a configuração antes de reutilizá-la. Invalidar dados obsoletos quando mudarem origens, revisões, contratos, imagens ou plataforma. Não reutilizar aprovações automaticamente. |
| 66.95 | Alta | Homologação em projetos de arquiteturas distintas | Repetir o fluxo a partir dos links em projetos distintos, registrar intervenções e comparar os canais. Repetir a mesma revisão nos dois sistemas quando for necessário isolar o efeito da plataforma. |

## Limites da automação

| Condição | Conduta do kit |
|---|---|
| Ambiente local descartável e operações já autorizadas | Preparar dependências, diretórios temporários, portas livres, imagens aprovadas, bancos, migrações compatíveis e fixtures. Reiniciar apenas serviços próprios. |
| Branch alternativa, migração de outra revisão ou mudança de escopo | Apresentar evidências e solicitar autorização específica antes de usar a alternativa em uma cópia isolada. |
| Migração desconhecida, credencial ausente ou dependência incompatível | Registrar a pendência e prosseguir somente com verificações independentes. Não inventar SQL, desativar proteções, alterar código do cliente, conceder dispensas ou acessar produção. |

## O que motivou a proposta

Na RC7, o CAPEX evidenciou um motor sob demanda, um executor que espera um pacote em layout específico, caminhos entre repositórios, testes dependentes de banco e um emulador de fila sem prontidão no Mac. A preparação oficial ficou incompleta. Nos ensaios isolados, 1.353 testes passaram e 32 foram pulados sem dispensa. A classificação inicial indicou 28 relacionados a banco, dois a dependências e dois a outros motivos.

O backend testado exigia três colunas ausentes na revisão do otimizador. A [migração correspondente](https://github.com/LucioFlavioRosa/otimzador_capex/blob/c7588ce64409c2ba813312a9b50519b87224e8e9/otimizador/infraestrutura/sql/ddl_resultado_migracao_02.sql) entrou pelo [PR 26](https://github.com/LucioFlavioRosa/otimzador_capex/pull/26) em outra branch. Essa descoberta orienta o teste de compatibilidade entre revisões. Os nomes, caminhos e serviços do CAPEX são exemplos de diagnóstico e não devem virar padrões para os próximos clientes.

## Como medir a preparação autônoma

**Taxa de preparação autônoma na primeira tentativa** = 100 × projetos elegíveis prontos na primeira tentativa ÷ total de projetos elegíveis testados.

Fixar a elegibilidade antes da rodada com a matriz de suporte. Contar cada projeto uma vez por combinação de plataforma, canal e revisão, mesmo que tenha vários repositórios. Informar numerador, denominador e taxa por combinação. Se o denominador for zero, registrar “sem amostra”. Registrar à parte os projetos fora do escopo e os motivos. Nenhuma falha pode ser retirada do denominador depois do teste.

A primeira tentativa começa com os links, em cadastro novo, e termina com a primeira decisão do fluxo oficial. O provisionamento e as recuperações automáticas previstas no fluxo são permitidos e devem ser registrados. Login, consentimento e escolhas legítimas de negócio ficam separados dos ajustes técnicos. Um perfil preparado à mão, uma imagem improvisada, uma alteração manual no projeto ou um comando alternativo do assistente caracterizam intervenção técnica.

Registrar também duração até a prontidão ou bloqueio, quantidade de intervenções, causas detectadas na primeira prévia, regressões e aprovações indevidas. Contabilizar como pronto apenas o escopo comprovado. Uma aplicação acessível ou uma suíte isolada aprovada não comprova a jornada completa.

## Critérios obrigatórios para publicar a RC8

**Decisão atual — pendente.** O relatório final da RC7 permitirá planejar as correções. A decisão de publicação exige uma nova rodada sobre o commit exato da RC8. Para homologar antes da tag, usar o SHA imutável da branch de teste. Se o código mudar, renovar as evidências para a nova revisão.

| Critério | Meta e comprovação | Estado da RC8 |
|---|---|---|
| Testes automatizados obrigatórios | 100% aprovados. Conferir coleta, execução, contagens e pulos. Teste obrigatório omitido impede aprovação. | Pendente |
| Aprovações indevidas | Zero nos controles negativos, incluindo ausência de evidências, configurações inseguras e pulos sem dispensa. | Pendente |
| Diagnóstico na primeira prévia | 100% dos bloqueios conhecidos e independentes, verificáveis com segurança na prévia. Registrar separadamente os que exigem execução. | Pendente |
| Preservação dos projetos | Zero alterações não autorizadas. Comparar arquivos, branches, serviços, redes e volumes antes e depois. Repetir sem duplicar a pilha. | Pendente |
| Intervenções técnicas improvisadas | Zero nas jornadas homologadas como autônomas, inclusive ajustes feitos pelo assistente. | Pendente |
| Regressões | Zero em cenários anteriormente suportados, conforme a referência registrada. | Pendente |
| Portal de TI | Obrigatório passar só com os links, em clones limpos. Comprovar front, API, dependências e validações exigidas pelo projeto, incluindo navegador quando aplicável. | Pendente |
| Segundo projeto de arquitetura distinta | Obrigatório comprovar a jornada autônoma em outro projeto real autorizado. Registrar qual foi escolhido e por quê. | Pendente |
| macOS e Windows | Obrigatório demonstrar compatibilidade da mesma revisão nos dois sistemas. Comparar resultados equivalentes com as mesmas entradas e registrar o que cada canal executou. | Pendente |
| Projeto reservado para avaliação independente | Obrigatório avaliar antes da publicação e cumprir o resultado previsto na matriz. Registrar limitações e recusas justificadas. Uma recusa não conta como preparação autônoma. | Pendente |

Para cada linha, anexar evidência sanitizada, revisão, escopo e resultado. Comparar o plano da CLI, do Claude Code e do Codex para entradas equivalentes. Identificar explicitamente ensaios sintéticos, assistidos e autônomos. Distinguir o CI do kit, o CI do consumidor e a prontidão do ambiente local. O registro da primeira tentativa deve permanecer mesmo quando uma repetição posterior passar.

**Publicar somente quando todos os critérios obrigatórios estiverem comprovados para o mesmo commit.** Uma falha ou ausência de evidência mantém a publicação bloqueada.
