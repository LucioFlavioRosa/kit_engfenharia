# Piloto RC8 — adaptação a projetos existentes sem alterar os repositórios

**Estado** — proposta de 20 etapas, de 66.76 a 66.95. A implementação aguarda o relatório da homologação da RC7 no Windows com **outros repositórios**, a serem informados na conversa. As prioridades são iniciais.

**Referência** — [roadmap da RC7](roadmap-piloto-rc7.md) · [resultados no Mac](resultado-piloto-rc7.md) · [política de validação](politica-validacao.md). A referência de teste é `kit-consultoria-v0.1.0rc7` no commit `5b6850b34cb8430414c78444b8a4132ca9ecdafc`, com `quality-gates 2.1.1rc2`.

## Experiência desejada

A pessoa pede a instalação no Claude Code ou no Codex e envia os links do projeto na mensagem seguinte. O kit identifica os componentes, explica o plano, prepara o ambiente local autorizado e apresenta o que foi verificado. A pessoa só precisa intervir quando faltarem acesso, autorização ou uma decisão legítima. Nenhuma etapa deve exigir que o analista digite comandos no terminal.

As decisões de preparação e de aprovação devem ser reproduzíveis pelo executável do kit. O assistente conduz a conversa. O kit mantém as configurações geradas fora dos repositórios, separadas por cliente e projeto. Docker é o padrão quando compatível.

## Ponto de retomada após o Windows

1. Ler o relatório Markdown e o JSON sanitizado da RC7. Conferir versões efetivas, revisões, plataformas, arquitetura, ferramentas e condições da primeira tentativa. No [roteiro de Windows](homologar-piloto-rc7-windows.md), usar os ensaios gerais e ignorar o item 4 de “Projetos informados no chat”, exclusivo do CAPEX.
2. Para cada ocorrência, distinguir ações do kit, intervenções técnicas do assistente e decisões da pessoa. Registrar causa provável, evidência, efeito, etapa relacionada e teste de regressão necessário. Uma recuperação assistida preserva o resultado da tentativa original.
3. Separar limitações do kit, particularidades do projeto, restrições da máquina e causas ainda desconhecidas. Comparar padrões com o Mac. Projetos diferentes não permitem atribuir uma diferença apenas ao sistema operacional.
4. Revisar as prioridades abaixo com base em bloqueios, risco de aprovação indevida e recorrência entre projetos. Começar pelos testes que reproduzam os problemas confirmados antes de alterar o comportamento padrão.

| Evidência a completar | Situação atual |
|---|---|
| Instalação efetiva e primeira preparação com os novos links | Aguardando Windows |
| Ações autônomas, intervenções, duração e causa de cada bloqueio | Aguardando Windows |
| Testes executados, pulos por motivo, verificações ausentes e paridade com o CI dos consumidores | Aguardando Windows |
| Regressões comuns ao Mac e ao Windows, prioridades revistas e decisão sobre a RC8 | Aguardando comparação |

## Etapas propostas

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

## Critério de decisão para uso autônomo

Registrar separadamente instalação, preparação, prontidão dos serviços, testes do consumidor, verificações auxiliares e equivalência com o CI. Uma etapa obrigatória sem evidência mantém a homologação incompleta. A avaliação deve responder se o analista conseguiu começar apenas com os links, quais ações técnicas ainda dependeram do assistente e se os projetos e ambientes anteriores foram preservados.
