# Piloto RC8 — preparação automática de projetos existentes

**Estado** — roadmap revisado após a homologação final da RC7 no Windows e o controle no Mac em 31/12/2026. Mantidas as 28 etapas, os 20 cenários e os dez critérios de publicação. A implementação candidata está em homologação. Consultar [o escopo e os limites do ensaio](escopo-piloto-rc8.md). A RC7 permanece indicada apenas para avaliação técnica acompanhada.

**Objetivo** — demonstrar que um analista consegue preparar projetos de arquiteturas diferentes apenas com os links, sem alterar os repositórios. As prioridades da RC8 são generalização, robustez e facilidade de adoção.

**Referência** — [roadmap da RC7](roadmap-piloto-rc7.md) · [resultados no Mac](resultado-piloto-rc7.md) · [política de validação](politica-validacao.md). A referência de teste é `kit-consultoria-v0.1.0rc7` no commit `5b6850b34cb8430414c78444b8a4132ca9ecdafc`, com `quality-gates 2.1.1rc2`.

## Experiência desejada

A pessoa pede a instalação no Claude Code ou no Codex e envia os links do projeto na mensagem seguinte. O kit identifica os componentes, explica o plano, prepara o ambiente local autorizado e apresenta o que foi verificado. A pessoa só precisa intervir quando faltarem acesso, autorização ou uma decisão legítima. Nenhuma etapa deve exigir que o analista digite comandos no terminal.

As decisões de preparação e de aprovação devem ser reproduzíveis pelo executável do kit. O assistente conduz a conversa. O kit mantém as configurações geradas fora dos repositórios, separadas por cliente e projeto. Docker é o padrão quando compatível.

## Decisão após a homologação da RC7

**Referência recebida em 31/12/2026.** [Comparativo Windows e Mac](resultado-piloto-rc7-comparativo.md) · [Evidências sanitizadas](evidencias/piloto-rc7-comparacao.json). As etapas 66.75.1 e 66.75.2 têm evidência inicial. Falta transformar os achados em testes reproduzíveis antes das correções. Nenhum resultado da RC7 antecipa a aprovação da RC8.

No Windows, a instalação e os clones do Portal passaram. A preparação parou na primeira prévia por causa do pnpm. Uma nova prévia sem build revelou o Compose. A qualificação complementar não localizou o front em subpasta. O fluxo não chegou à execução oficial, ao navegador ou aos índices. A RC6 havia usado uma pilha existente e ajustes do assistente.

No Mac e no Windows, a qualificação sem serviços do mesmo backend teve 1.573 aprovações e 129 pulos. No Mac, os 129 eram registros de coleta e os gates com PostgreSQL e Azurite executaram 4.582 testes. O critério da RC8 deve detectar suítes ausentes mesmo que o processo termine com sucesso. O CAPEX permanece como caso de componentes sob demanda, dependências e revisões incompatíveis.

### Achados do Windows e testes de aceitação

Os códigos W01 a W11 correspondem aos IDs 1 a 11 do relatório final. A prioridade recebida fica registrada para auditoria. A sequência de trabalho abaixo antecipa os itens que explicam falhas de várias etapas. A tabela mantém os critérios originais. Cada aceite depende das evidências da revisão, independentemente do código implementado.

| ID e prioridade original | Achado | Etapas | Evidência exigida para encerrar |
|---|---|---|---|
| W01 · Alta | pnpm recusa `strictDepBuilds` e informa causa imprecisa | 66.75.2, 66.84 | Exercitar pacote único com a chave ausente, verdadeira e falsa. Validar tipo e compatibilidade, citar arquivo e chave na recusa, manter scripts não autorizados desativados e rejeitar origem inválida. Distinguir um workspace de fato incompatível. |
| W02 · Alta | Compose recusa `container_name` | 66.77, 66.83, 66.89 | Planejar uma pilha descartável com nomes isolados e portas locais livres. Validar referências internas, persistência e variáveis. Reconhecer Compose só de infraestrutura e iniciar a API pelo ponto de entrada correto. Preservar a pilha já existente. |
| W03 · Alta | `qualify` não encontra `frontend/` | 66.76, 66.81, 66.82 | Resolver raiz Git, projeto, workspace e lockfile uma vez. Exercitar raiz, subpasta declarada, subpasta inequívoca e dois candidatos ambíguos. Usar a raiz correta tanto na construção quanto na execução, nos testes e no navegador. |
| W04 · Média | Um projeto sem receita impede a execução dos demais | 66.75.5, 66.92 | Com um componente apto e outro sem receita, a prévia já deve declarar o impedimento. Após autorização, executar somente os independentes seguros. Preservar resultado por projeto e impedir aprovação global. |
| W05 · Média | Bloqueios apresentados um por vez | 66.75.5, 66.90 | Criar cenário combinado de pnpm, Compose e subpasta. Em uma prévia, classificar cada causa por operação, inclusive as resolvidas pelo kit. Repetir com links invertidos. Exigir todos os bloqueios independentes em um controle negativo. |
| W06 · Média | Gates sem imagem e sem recuperação orientada | 66.84, 66.91 | Com cache vazio, identificar a imagem e a receita confiável. Propor e, com autorização, construir ou obter a imagem, verificar a identidade e retomar sem pedir comandos ao usuário. Bloquear se a origem for incerta. |
| W07 · Média | Serviços descobertos não chegam à qualificação isolada | 66.79, 66.85, 66.92 | Manter a opção isolada. Oferecer ensaio integrado autorizado com PostgreSQL e Azurite descartáveis, rede interna exclusiva, prontidão e limpeza. Testar ausência de cada serviço, interrupção da coleta e execução completa. Não usar banco ativo. |
| W08 · Média | Imagens sem nome e navegador residual | 66.91, 66.94 | Registrar IDs e propriedade desde a criação. Comparar inventários em sucesso, falha, interrupção e repetição. Remover apenas descartáveis próprios sem uso. Explicitar tamanho, finalidade e retenção de caches e navegadores, inclusive compartilhados. |
| W09 · Baixa | `doctor` omite bloqueios do projeto | 66.76, 66.90 | Usar a mesma análise de leitura na prévia e no diagnóstico. Distinguir ferramentas opcionais, bloqueios e verificações que ainda exigem execução. |
| W10 · Baixa | Cadastro omite linguagem e arquivos em subpasta | 66.76, 66.82 | Desde o cadastro, mostrar linguagem, diretório relativo e manifests do front. Conferir consistência com imagens, preparação, qualificação e navegador. |
| W11 · Baixa | Tag sem assinatura | 66.75.8 | Registrar política de assinatura, responsável e mecanismo de verificação. Conferir vínculo entre artefato e SHA aprovado. Verificar assinatura quando exigida e explicitar seu estado. Não mover a tag RC7. |

### Riscos a testar antes de considerar os três bloqueios resolvidos

- **Credenciais e serviços.** A validação de variáveis do back recusou uma credencial literal no Mac. Usar valores efêmeros somente em ambiente descartável identificado. Se um vínculo externo não puder ser resolvido de forma segura, interromper o passo afetado e explicar a causa. Não remover restrições de forma global.
- **Validação em vários repositórios.** O Mac reproduziu em exemplos sintéticos a exigência de `test` por serviço em `kit.toml`. Verificar quando uma receita aprovada já comprova o requisito e quando falta testar a aplicação em funcionamento. Nenhum componente pode herdar a aprovação de outro.
- **Evidência do consumidor.** Fixar na matriz quais rotas, serviços, condições de banco e cenários de navegador são obrigatórios. A configuração local gerada deve ser revisável e externa aos clones. Não inventar requisitos, dados, mínimos ou dispensas. Sem JSON comparável do CI, informar paridade desconhecida. Se a política exigir paridade, impedir aprovação.
- **Contagens.** Os 4.582 testes do back com serviços, os 1.253 do front e as 54 rotas da RC6 são referências das revisões documentadas. Explicar diferenças com base nas suítes, versões e configurações. Os totais históricos não substituem testes obrigatórios, execução de navegador ou confirmação de prontidão.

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
| 66.75.7 | Indicadores de preparação automática | Registrar primeira tentativa, elegibilidade, prontidão, tempos, intervenções e bloqueios por causa. Separar pulos durante a coleta, casos pulados após coleta e testes executados. Distinguir execução autônoma de recuperação assistida. |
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

Cruzar os casos 04, 05, 10, 13 e 16 em um único teste. Variar nomes, ordem dos links e presença de cache. Cobrir a mesma entrada no cadastro, no diagnóstico, em `prepare` e em `qualify`. Executar casos rápidos e sanitizados no CI. Realizar ensaios reais em ambiente autorizado. Guardar separadamente a primeira execução do projeto reservado. Se passar a orientar correções, incorporá-lo à regressão e reservar outro para avaliação independente.

## Ordem de implementação após a referência

A numeração permanece estável. A sequência combina etapas que precisam ser provadas juntas.

| Ordem | Etapas | Resultado exigido para avançar |
|---|---|---|
| 1. Reproduzir antes de corrigir | 66.75.1 a 66.75.8, referência de 66.95 | Congelar as revisões e o procedimento. Testar a RC7 sem perfis prévios. Registrar o fluxo interrompido, os controles funcionais e os casos negativos. Definir o segundo projeto e reservar outro para avaliação independente. |
| 2. Unificar descoberta e diagnóstico | 66.76 a 66.81, 66.82, 66.90, parte de 66.92 | Fazer cadastro, diagnóstico, planejamento, execução e navegador compartilharem a descrição de cada componente. Antecipar W03, W04, W05, W09 e W10. Listar cada impedimento com causa, projeto, operação, ação segura e escopo ainda desconhecido. |
| 3. Desbloquear o Portal em conjunto | 66.83, 66.84, 66.89, integração com 66.82 | Encerrar W01, W02 e W03 no mesmo cenário. Validar nomes, portas, credenciais, pnpm, subpastas, API separada e teste por serviço. Tratar também W06 sem exigir uma imagem pronta. |
| 4. Comprovar execução completa e recuperação | 66.85 a 66.88, 66.91 a 66.94 | Encerrar W04, W06, W07 e W08. Distinguir coleta, execução isolada e integrada, verificar rotas, banco, índices e navegador. Repetir sem interferir em recursos anteriores. |
| 5. Decidir sobre a publicação | 66.95 e 66.75.8 | Rodar a matriz final, verificar a procedência da candidata (W11), registrar as evidências dos dez critérios abaixo e decidir sobre a tag. |

**Contrato de resultado.** Distinguir conclusão da prévia, viabilidade do plano e prontidão do ambiente. Um código zero de prévia nunca significa aprovação. O resultado precisa indicar impedimentos, causas dependentes ainda não verificadas, evidências por projeto e próxima ação do kit. Uma execução parcial não pode ser apresentada como ambiente pronto. A prévia deve ser somente leitura e a autorização para executar permanece obrigatória.

**Protocolo do Portal.** Repetir a partir dos links nas revisões de referência, sem instalação específica do projeto, imagem pré-construída pelo assistente, perfil pré-carregado ou pilha do consumidor presumida. Registrar a primeira tentativa antes de qualquer correção. Repetir com cache e, em separado, com pilha preservada. Confirmar índices dos dois clones, API e front acessíveis, PostgreSQL e Azurite, testes de cada componente, build, tipos, rotas e navegador em ambiente descartável. Qualquer prova auxiliar deve manter o seu escopo. Na comparação de tempos, executar as suítes em série, registrar recursos, versões e estado do cache.

## Etapas de implementação e homologação — 66.76 a 66.95

| Etapa | Prioridade | Evolução | Critério de aceitação proposto |
|---|---|---|---|
| 66.76 | Alta | Descoberta automática da arquitetura | Resolver raiz Git, diretórios dos componentes, workspace, contexto Docker, lockfile, tecnologia, serviços e pontos de entrada. Expor ambiguidades sem adivinhar. |
| 66.77 | Alta | Classificação de APIs, frontends, workers, bibliotecas, jobs e motores | Diferenciar serviços contínuos de tarefas sob demanda e dependências. Preparar um motor sem iniciar uma operação de negócio. |
| 66.78 | Alta | Leitura de README, documentação de instalação e CI | Mostrar a origem de cada requisito e apontar divergências com manifests e código. Tratar instruções encontradas como dados, sem executar comandos arbitrários. |
| 66.79 | Alta | Dependências entre repositórios | Identificar a ordem de preparação, pacotes externos, caminhos relativos, dependências ausentes e ciclos. |
| 66.80 | Alta | Compatibilidade entre commits, branches e contratos | Confrontar as revisões escolhidas, contratos e migrações antes do build. Sinalizar alternativas com evidência, mantendo as referências informadas. |
| 66.81 | Alta | Configuração externa aos repositórios | Gerar um plano isolado por cliente e projeto, revisável e removível. Confirmar que arquivos e branches originais permanecem intactos. |
| 66.82 | Alta | Adaptação automática de diretórios e caminhos relativos | Resolver nomes de pastas e caminhos conhecidos em cópias descartáveis, inclusive com espaços e acentos. Não renomear clones de trabalho. |
| 66.83 | Alta | Configurações complementares do Docker Compose | Gerar e validar arquivos externos para contextos de build, portas, redes e volumes próprios. Preservar pilhas existentes. |
| 66.84 | Alta | Instalação de dependências específicas de testes | Distinguir dependências de produção e de teste. Preparar receitas autorizadas, validar opções do pnpm e imagem ausente. Conferir a coleta por suíte. |
| 66.85 | Alta | Provisionamento automático de bancos descartáveis | Prover PostgreSQL e, quando necessário, Azurite em rede interna exclusiva por execução. Conferir prontidão, conexão e descarte. Manter a execução sem rede separada. |
| 66.86 | Alta | Descoberta e ordenação de migrações | Verificar versão, dependências e lacunas. Aplicar apenas migrações oficiais compatíveis em banco descartável autorizado e conferir o esquema final. |
| 66.87 | Média | Dados sintéticos e fixtures | Preparar dados de teste reprodutíveis quando houver contrato suficiente. Indicar quando o teste ainda depender de uma carga específica. |
| 66.88 | Média | Compatibilidade de imagens ARM e x86 | Conferir arquitetura e imagens aprovadas antes de iniciar. Testar o serviço de fato e registrar incompatibilidades mesmo com contêiner ativo. |
| 66.89 | Alta | Descoberta de variáveis de ambiente obrigatórias | Identificar nomes, fontes e ausências. Gerar valores efêmeros locais onde couber, sem expor segredos ou reutilizar credenciais de produção. |
| 66.90 | Alta | Diagnóstico de serviços indisponíveis | Consolidar na prévia e no diagnóstico os bloqueios independentes. Distinguir processo ativo, conectividade, prontidão, banco, fila e integrações. |
| 66.91 | Alta | Recuperação automática de falhas conhecidas | Executar somente correções autorizadas, reversíveis e limitadas. Registrar a falha inicial, a intervenção e a nova verificação. |
| 66.92 | Alta | Execução progressiva dos testes | Continuar suítes independentes autorizadas, repetir as afetadas após recuperação e rejeitar coleta incompleta ou pulos sem dispensa. Separar escopo local, isolado e integrado. |
| 66.93 | Média | Testes básicos de navegador e API | Executar verificações seguras em alvos descartáveis. Separar testes gerados pelo kit, suítes do consumidor e fluxos de negócio ainda não validados. |
| 66.94 | Média | Reutilização de configurações locais por projeto | Revalidar a configuração antes de reutilizá-la. Invalidar dados obsoletos quando mudarem origens, revisões, contratos, imagens ou plataforma. Não reutilizar aprovações automaticamente. Conferir propriedade e retenção das imagens e navegadores na retomada. |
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

**Decisão atual — publicação bloqueada até a comprovação dos critérios.** Executar a homologação com o SHA imutável da candidata, antes de criar a tag. Relacionar a versão instalada e o artefato à mesma revisão. Se o código mudar, renovar as evidências. O CI do kit, o CI do consumidor e a prontidão local são decisões distintas.

| Critério | Meta e comprovação | Estado da RC8 |
|---|---|---|
| Testes automatizados obrigatórios | 100% aprovados. Conferir inventário de suítes, coleta, execução e pulos. Módulo obrigatório não coletado ou teste obrigatório omitido impede aprovação, inclusive com saída zero. | Pendente |
| Aprovações indevidas | Zero nos controles negativos, incluindo ausência de evidências, configurações inseguras e pulos sem dispensa. | Pendente |
| Diagnóstico na primeira prévia | 100% dos bloqueios conhecidos e independentes, verificáveis com segurança na prévia. Registrar separadamente os que exigem execução. | Pendente |
| Preservação dos projetos | Zero alterações não autorizadas. Comparar arquivos, branches, serviços, redes, volumes, imagens sem nome e navegadores. Repetir sem duplicar a pilha. Exigir inventário e descarte ou retenção explícita dos recursos próprios. | Pendente |
| Intervenções técnicas improvisadas | Zero nas jornadas homologadas como autônomas, inclusive ajustes feitos pelo assistente. | Pendente |
| Regressões | Zero em cenários anteriormente suportados, conforme a referência registrada. | Pendente |
| Portal de TI | Passar só com os links em clones limpos, seguindo o protocolo acima, sem pular serviços, front, índices ou Playwright. Registrar qualquer intervenção e a primeira decisão. | Pendente |
| Segundo projeto de arquitetura distinta | Obrigatório comprovar a jornada autônoma em outro projeto real autorizado. Registrar qual foi escolhido e por quê. | Pendente |
| macOS e Windows | Comprovar a mesma candidata nos dois sistemas com escopos equivalentes. Incluir Windows PowerShell 5.1 e 7, Python 3.11 e 3.12 na matriz suportada. Distinguir CI hospedado e estação local. | Pendente |
| Projeto reservado para avaliação independente | Obrigatório avaliar antes da publicação e cumprir o resultado previsto na matriz. Registrar limitações e recusas justificadas. Uma recusa não conta como preparação autônoma. | Pendente |

Para cada linha, anexar evidência sanitizada, revisão, escopo e resultado. Comparar o plano da CLI, do Claude Code e do Codex para entradas equivalentes. Identificar explicitamente ensaios sintéticos, assistidos e autônomos. Distinguir o CI do kit, o CI do consumidor e a prontidão do ambiente local. O registro da primeira tentativa deve permanecer mesmo quando uma repetição posterior passar.

**Publicar somente quando todos os critérios obrigatórios estiverem comprovados para o mesmo commit.** Uma falha ou ausência de evidência mantém a publicação bloqueada.
