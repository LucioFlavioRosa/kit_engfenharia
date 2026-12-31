# RC7 • evidências de homologação no macOS

[Roadmap](roadmap-piloto-rc7.md) · [Contrato](politica-validacao.md) · [Repetição no Windows](homologar-piloto-rc7-windows.md)

A candidata usa kit-consultoria 0.1.0rc7 e quality-gates 2.1.1rc2. O piloto com analistas sem acompanhamento permanece pendente. Os testes locais foram feitos em cópias independentes dos consumidores.

## O que ficou comprovado

| Ensaio | Resultado |
| --- | --- |
| Regressão do núcleo no Mac | 1.257 passaram. Um caso exige a resolução de processos do Windows. |
| Estação com Docker | 448 testes passaram na segunda rodada de desenvolvimento, inclusive PostgreSQL e Azurite. |
| Instalação limpa | Python 3.12.8 e Node 22.24.0. A compatibilidade registrou 666 aprovações e cinco casos condicionais. A jornada de dois repositórios, o índice, a instalação do pacote offline e as duas integrações passaram. O plano de 25 casos em duas rodadas foi conferido sem chamadas de revisão. Quatro exigem Docker e um é exclusivo do Windows. As contagens de suítes sobrepostas não devem ser somadas. |
| Proteção de versão | Uma cópia do ambiente virtual continha metadados duplicados da RC6 e da RC7. A repetição em ambiente novo confirmou a RC7. A rotina de compatibilidade passou a recusar a divergência antes dos testes. |
| Navegador | Chrome com npm e pnpm, em cópias sintéticas, um teste por gerenciador. Outro teste real passou em servidor Docker descartável gerado pelo kit. |
| Canais | Prévia de homologação sintética pela CLI e com argumentos produzidos por chamadas reais ao Claude Code e ao Codex, validados e executados pelo laboratório. Mesmo JSON, identificador começando em 07958c8c. O Codex explicitou a opção de prévia. O ensaio comparou a interpretação dessa instrução dirigida. Não atesta duas jornadas completas e autônomas. |
| Projeto de controle | Backend do Portal em b77071641b59d0fd92a5ff3190cbebf5c989f5ff. O planejador selecionou PostgreSQL, Azurite e imagem Python. Os gates completos executaram 4.582 testes sem pulo. A referência móvel do consumidor não comprova paridade com a estação. |

## CAPEX • três repositórios juntos

O kit cadastrou os três links, clonou as origens, criou os três índices CodeGraph e informou que estavam atualizados na segunda conferência. O provisionamento e os índices foram exercitados separadamente no laboratório. A prévia oficial de preparação foi bloqueada ao não conseguir inferir o comando de inicialização do otimizador. Não se declarou esse componente como biblioteca para conseguir passar.

| Repositório | Revisão | Passaram | Pulados sem dispensa | Resultado do ensaio isolado |
| --- | --- | ---: | ---: | --- |
| back | 5ad8dff828c8d1f420802bcc8f3e9d8f6f654e51 | 553 | 19 | Bloqueado |
| front-final-capex | 92ca07527af0e2f1b41fd3f45c2640da8a825886 | 606 | 0 | Aprovado no escopo da suíte |
| otimzador_capex | 1f299fb0fbbeba7e9354aa41d6857c5d1e4b315c | 194 | 13 | Bloqueado |

Os três processos dos testes de referência terminaram com código zero. O kit interpretou o JUnit e bloqueou a aprovação pelos 32 pulos não autorizados. Os três projetos não tinham a política de gates do kit nessas revisões. Os ensaios de referência não usaram a pilha de integração. Os motivos dos pulos incluem dependências e bancos de teste. Não foram criadas exceções para aumentar a taxa de aprovação.

## Diagnóstico complementar com intervenção técnica

A pilha foi montada separadamente para investigar o bloqueio. O laboratório criou uma cópia do front com o nome esperado pelo Compose, imagens da aplicação e portas exclusivas em loopback. Foi necessário preservar o tipo textual das opções do Compose e testar SQL Edge ARM no Mac. O laboratório restaurou o cadastro fornecido em banco exclusivamente descartável, confirmou 4.850 registros de referência e aplicou as migrações disponíveis de 013 a 026.

O contrato OpenAPI obtido localmente expôs 29 operações GET. A descoberta separou dois GETs sem parâmetros obrigatórios e manteve os demais fora da aprovação. As consultas a /api/regionais e /api/runs responderam 200 pelo front. Uma consulta do kit confirmou a tabela populada, sem registrar o conteúdo. Dois testes de Chrome escritos para o laboratório verificaram a tela inicial e a leitura de API pelo front. Eles não substituem a suíte de navegador do consumidor.

A prontidão permaneceu em HTTP 503. O emulador de Service Bus falhou sob a emulação x86, ainda que o Docker indicasse contêiner em execução. A API identificou três colunas ausentes em public.otim_obra. O arquivo ddl_resultado_migracao_02.sql solicitado pelo diagnóstico não foi localizado nessas revisões. Não se inventou uma migração nem se executou uma simulação real. A equipe mantenedora deve confirmar a versão do esquema, o pacote do motor e a configuração de inicialização.

A pilha de ensaio foi encerrada com seu próprio volume e rede. Todos os IDs de contêineres anteriores continuavam presentes. Imagens locais de teste podem permanecer em cache. Nenhum arquivo de projeto consumidor foi publicado ou alterado na origem.

## Pendências

Windows nativo, inclusive py.exe no PowerShell 5.1, Edge e os cenários com dois usuários. Confirmar o CI efetivo de cada consumidor, repetir a jornada completa por canal e validar dois projetos sem intervenção técnica. As etapas 66.74 e 66.75 têm evidência parcial até essa repetição.
