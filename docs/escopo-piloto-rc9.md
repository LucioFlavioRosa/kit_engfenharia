# RC9 • escopo e provas de autonomia

A estação 0.1.0rc9 usa os gates 2.1.1rc2. É uma candidata de branch. A homologação do Windows, o projeto reservado e a decisão de publicação são etapas independentes. A [matriz congelada](roadmap-piloto-rc9.md) mantém as metas originais. Implementação de um mecanismo e homologação do uso em um cliente têm evidências distintas.

## O que a equipe pode esperar

O consultor informa os links e a atividade. O assistente inspeciona a origem e o procedimento documentado, consulta a mesma CLI nos dois canais e trabalha em cópias isoladas. Uma aprovação de leitura permite somente aquela consulta no perfil e na sessão observados. Testes executados em cópias temporárias não deixam um ambiente aberto. Sem suporte, o kit explica a dependência e gera um pedido para encaminhamento humano. Uma resposta do time exige nova prova. Nunca se envia um pedido automaticamente.

| Etapa | Mecanismo entregue | Evidência ou limite |
|---|---|---|
| 66.96 | `decisions` separa ambiente, operação, contribuição, homologação e CI com decisão de publicação explícita. | `test_scoped_decisions` e `test_operation`. Uma recusa não libera uma consulta. |
| 66.97 | `activities` em KIT_HOME usa cliente, origens, revisão, política e finalidade. | `test_external_history_isolation_and_first_decision`. Plano anterior não vale como prova. |
| 66.98 | `prepare` tenta a qualificação independente elegível. `qualify` oferece a opção isolada. | Pytest e Vitest com receitas verificadas. Limites de teste existentes continuam válidos. Sem política, adoção e gates ficam pendentes. |
| 66.99 | Prévia única em estação fria e já preparada. Bloqueios, progresso e rascunhos em `requests`. | `test_new_station_preview_keeps_full_contract`. Só o modo aplicado guarda histórico. |
| 66.100 | Inventário de aplicações, serviços, perfis, dependências transitivas, ausências e ciclos. | `test_multi_app_inventory` e `test_graph_and_disconnected_cycles`. Descobrir um monorepo não habilita executar cada componente. |
| 66.101 | A receita de Compose do projeto é um adaptador adicional, com contexto e permissão explícitos. | Aceita uma API com front opcional. Para várias APIs use o perfil local compatível e escolha o serviço da atividade. Sem escolha inequívoca a receita fica pendente. |
| 66.102 | Origem, diretório irmão e serviço devem coincidir. Leituras limitadas ao contrato aprovado. | Não troca repositórios por semelhança. A simulação comprova apenas o cenário simulado. |
| 66.103 | `work start` e `work resume` medem uma leitura útil no ambiente diário. | `test_daily_docker` verifica identidade dos contêineres e das imagens. Exige perfil Docker verificável, saúde e uma porta local. Não cobre escritas, autenticação real ou filas. |
| 66.104 | Conferência de imagens, identidade local, arquitetura, orçamento estimado de CPU, memória e disco. | PostgreSQL com versão explícita e Azurite do catálogo no ensaio isolado. Outros provedores pedem adaptador. A identidade local não atesta assinatura de terceiros. |
| 66.105 | Migrações do projeto e leitura de colunas obrigatórias com consulta limitada. | Zero tabelas, estrutura parcial e erro SQL não aprovam. Sem contrato, a contagem é observação. |
| 66.106 | Cópia de testes sem histórico Git nem backups reconhecidos. Não restaura dumps. | Massa, segredos e permissões ausentes ficam pendentes. A equipe deve verificar a origem das migrações e dados antes de autorizar. |
| 66.107 | Leitura JSON explícita, resposta, saúde semântica e perfil observado. | Sem redirecionamento ou autenticação implícita. Playwright continua restrito a receitas de navegador aprovadas. |
| 66.108 | Uma nova leitura em erro transitório identificável. O registro inclui ambas as tentativas. | Sem repetir escritas. Coleta paralela interrompida antes de executar testes conserva a recuperação sequencial já existente. |
| 66.109 | O plano identifica alterações, componentes dependentes e pedidos a reconferir. | Repetição conservadora dos ensaios aplicáveis e validação dos índices. Não reutiliza aprovação. |
| 66.110 | Isolamento, rótulos próprios, registro de execução e inventário do ensaio. | Provas de dois clientes, interrupção e cópia limpa. Volumes de uso diário ficam preservados por padrão. |
| 66.111 | Mapa local de controles e lacunas, mesma política nos dois canais e `review --human-review`. | Rascunho não equivale a parecer. A validação dos assistentes usa dados sintéticos. CI e gates da mudança exigem prova própria. |
| 66.112 | Referência da RC8 congelada, reprodução antes da correção e controles positivos e negativos. | Os testes de descoberta e simulação não contam como homologação real de uma tecnologia. |
| 66.113 | `trial.py` diferencia projeto, atividade, plataforma, canal, SHA e grupos de intervenção. | Preserva primeira observação. Não agregar rodadas com critérios diferentes. |
| 66.114 | Ensaio em série, comparação entre canais, repetição de prévia e opção de repetir execução bloqueada. | A origem da chamada é metadado. Apenas invocações reais dos CLIs contam como teste com IA. A matriz Windows continua pendente. |
| 66.115 | Os dez critérios `trial.CHECKS` permanecem obrigatórios, inclusive avaliação independente. | Exige evidência da mesma revisão e avaliação humana. A ferramenta não cria tags. |

## Matriz de validação

| Caso | Prova positiva | Defeito ou ausência | Controle que permanece fechado |
|---|---|---|---|
| Leitura em sessão | Serviço saudável, JSON válido e retomada | Perfil recusado, contrato ausente ou saúde falsa | Outra atividade e acesso real |
| Receita do projeto | Vínculo exato e dependências permitidas | Repositório irmão ausente ou montagem externa | Substituição por outro front |
| Banco | Migração oficial e coluna consultável | Coluna ausente ou nenhuma tabela | Restauração automática de dados reais |
| Qualificação | Suíte nativa com dependências locais | Comando incompatível ou pulos sem justificativa | Adoção, paridade e publicação |
| Atualização | Segunda prova com revisão nova | Política divergente ou vínculo obsoleto | Reuso da aprovação anterior |
| Contribuição | Gates aplicáveis e parecer independente | Controle sem equivalência ou provedor não permitido | Autoaprovação e publicação |

O êxito do Docker sintético é uma prova do mecanismo. O suporte de um cliente depende da atividade avaliada no projeto real. Projetos inéditos usados para corrigir a implementação passam para a matriz de regressão.
