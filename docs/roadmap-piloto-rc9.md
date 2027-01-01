# O kit a serviço do projeto

**Roadmap de autonomia • revisão 2 após os testes do Windows • referência congelada para a RC9**
Base de decisão — [RC8 original, commit c2617b2](https://github.com/LucioFlavioRosa/kit_engfenharia/tree/c2617b2fa18c9e6b910f9153cdb953aa45e1fc3d), resultados do Mac e do Windows e análise separada do patch. Os critérios abaixo foram definidos antes da implementação. A evidência de aceite é separada da implementação. A numeração do primeiro plano foi preservada para facilitar a retomada.

## A decisão

**O projeto define de que ambiente precisa. A consultoria define como contribuir com qualidade, segurança e evidências. O kit conecta os dois.**

O fluxo anterior começou pela configuração que o kit sabia montar. Isso fazia a ausência de um arquivo do kit ou de uma combinação conhecida de tecnologias parecer um defeito do cliente. A próxima implementação começa pela atividade solicitada e pelas evidências do projeto.

| Quem decide | Responsabilidade |
|---|---|
| Equipe do projeto | Arquitetura, serviços, versões, topologia, formas de inicialização, migrações, dados de teste, perfis de acesso e contratos da aplicação. |
| Consultoria | Critérios mínimos de qualidade, isolamento por cliente, tratamento de dados, revisão independente, registro das verificações e autoridade para exceções. |
| Kit | Descobrir requisitos e fontes, selecionar ferramentas compatíveis, preparar o ambiente autorizado, comprovar operações, manter o estado e explicar pendências. |
| Consultor | Informar os links e o objetivo. Confirmar acesso ou escolhas legítimas. Encaminhar ao responsável o pedido técnico preparado pelo kit quando necessário. |
| Claude Code e Codex | Conduzir a conversa e chamar o mesmo executável. Durante o desenvolvimento, atuar como autor ou revisor conforme a política. Uma solução improvisada pelo assistente conta como intervenção. |

A configuração local respeita as regras obrigatórias do projeto e os mínimos da consultoria. Diante de conflito, registrar os dois requisitos e pedir uma decisão à autoridade adequada. Uma ferramenta ausente no kit é uma pendência da consultoria, sem obrigação de o cliente trocar sua tecnologia.

## A experiência do consultor

1. **Instalação.** O consultor fornece o link do kit. O assistente verifica a origem e instala a versão autorizada. A instalação não exige escolher a arquitetura do próximo cliente.
2. **Projeto.** O consultor envia um ou vários links. O kit identifica os componentes, lê as orientações e monta o plano de desenvolvimento local. Se a finalidade já for clara, começa sem formulário. Se a escolha mudar materialmente o ambiente, faz uma pergunta de negócio.
3. **Preparo.** O kit prepara serviços e ferramentas necessários, usa cópias isoladas para ensaios, preserva dados existentes e valida uma operação real. Docker é a preferência operacional quando compatível. Um projeto com execução nativa documentada pode usar esse caminho.
4. **Resposta.** O consultor recebe o que pode fazer agora, como acessar, o que falta, quem resolve e o pedido pronto para encaminhar. Não precisa operar o terminal. O envio a terceiros depende de autorização.
5. **Contribuição.** O assistente implementa a alteração autorizada, aplica os controles da consultoria e do cliente e apresenta o resultado da revisão. Ao retomar, o kit confere o que mudou e atualiza as provas afetadas.

### Exemplo de resposta esperada para uma nova sessão

> A interface abriu e consegui consultar a lista com o perfil de teste. Você pode trabalhar nos filtros. Ainda não validei a exportação, porque esse perfil não tem acesso. Preparei uma solicitação para a equipe confirmar como testar essa função. A homologação permanece pendente.

Esse exemplo pressupõe que a sessão segue ativa e a consulta foi comprovada. Uma pilha temporária encerrada não recebe esse comunicado.

## Como descobrir o ambiente

Para cada componente e atividade, guardar localmente o requisito, a fonte e revisão, a confiança, o modo de preparo permitido, a verificação necessária, o resultado e o responsável por uma lacuna. A ficha é gerada pelo kit, sem exigir um novo arquivo no repositório.

| Evidência encontrada | Decisão esperada |
|---|---|
| Guia de execução local, manifestos, lockfiles, scripts, Compose, Dockerfiles, exemplos de variáveis, testes e CI concordam | Reproduzir o caminho declarado e conferir versões, serviços e conectividade. Distinguir desenvolvimento, teste, CI e produção. |
| Biblioteca sugere um serviço ou o Compose inclui um componente auxiliar | Tratar como indício. Conferir perfil ativo, configuração, ligações e dependências indiretas antes de incluir ou dispensar o serviço. |
| Sobrou uma referência a outro repositório | Usar somente se houver correspondência comprovada. Uma origem ausente gera pedido de confirmação, sem troca automática por uma pasta de nome semelhante. |
| Há duas formas válidas de iniciar | Preferir a forma local documentada e compatível com o objetivo. Se escolher uma mudar permissões, dados ou integrações, pedir decisão. |
| O projeto não adotou o kit | Usar os comandos nativos revisados e os controles locais compatíveis. Manter a adoção formal, a cobertura de gates e a paridade com o CI identificadas separadamente. |
| Falta acesso, segredo, licença, perfil, migração ou massa autorizada | Interromper a parte afetada, continuar as verificações independentes e gerar pedido técnico. Nunca pedir a credencial no chat. |

Não executar automaticamente texto livre de documentação ou CI. Inspecionar procedência, contexto de build, imagens, dependências, dados, redes e permissões antes de executar. O preparo não altera código, arquivos de configuração, pipelines, branches ou regras de acesso dos clientes. Guardar configurações complementares, índices, dependências gerenciadas e evidências em área externa por cliente. Alterações de código solicitadas no desenvolvimento têm escopo próprio.

## Cinco decisões independentes

| Pergunta | Evidência mínima |
|---|---|
| O ambiente está montado? | Componentes necessários disponíveis com as versões e conexões declaradas. Informar se o ambiente é persistente ou já foi descartado. |
| Consigo executar a atividade pedida? | Prova da operação com o perfil correto. Consultar dados, gravar e executar um motor são capacidades diferentes. |
| A alteração atende ao padrão de engenharia? | Gates obrigatórios aplicáveis executados e aprovados, cobertura real da mudança e revisões exigidas concluídas. |
| A aplicação foi homologada? | Todos os cenários exigidos foram validados. Falhas, pulos sem dispensa, dependências ausentes e testes não coletados continuam visíveis. |
| O resultado equivale ao CI e permite publicar? | Comparação independente com artefato confiável da mesma revisão e política. A decisão de publicação continua com o responsável autorizado. |

O estado deve distinguir aprovado, falhou, bloqueado por pré-requisito, não executado e não aplicável com justificativa. Sem evidência, a resposta é “ainda não comprovado”. Se uma falha comprometer a tarefa, o isolamento ou a integridade dos dados, a atividade fica bloqueada. Uma falha independente permanece registrada mesmo quando outra atividade é liberada.

## Padrão de engenharia para qualquer projeto

**Antes da primeira alteração**, registrar a referência da revisão recebida, as falhas já presentes, os testes descobertos, os pulos e os controles aplicáveis. Usar uma cópia isolada quando a base de trabalho tiver alterações. Preservar o resultado inicial para distinguir regressão, defeito preexistente e instabilidade. Uma falha antiga não recebe dispensa automática.

| Momento | O que padronizar | Como respeitar o projeto |
|---|---|---|
| Pedido e análise de impacto | Critérios de aceite, risco, escopo e dependências. Atualizar CodeGraph quando aplicável e declarar limitações do índice. | Usar arquitetura, módulos, contratos e práticas do repositório. |
| Implementação | Teste de reprodução antes de corrigir um defeito, TDD quando aplicável, alterações mínimas e feedback rápido. | Usar o executor, linguagem e convenções existentes. |
| Gates determinísticos | Testes, cobertura da alteração, lint, duplicação, complexidade, código sem uso, dependências e limites arquiteturais conforme política. | Mapear ferramentas equivalentes e limites aplicáveis. Executar tipos, build, migrações, contratos e verificações de segurança conforme o risco e as exigências. Preservar regras mais restritivas. |
| Revisão cruzada | Claude Code revisa mudanças produzidas pelo Codex e vice-versa quando autorizado. Consolidar duplicatas, evidências e decisões. | Respeitar a política de dados do cliente. Se outro provedor for vedado, encaminhar ao revisor autorizado. Uma revisão obrigatória indisponível fica pendente. |
| Revisão aprofundada | Usar especialistas por risco e avaliação adicional para achados complexos ou conflitantes. Manter benchmark e calibração fora do fluxo diário. | Usar o contexto da mudança. Parecer de IA não substitui teste determinístico nem anula uma falha. |
| Entrega | Comparar base e alteração, repetir verificações afetadas e registrar evidências, riscos residuais e exceções com responsável. | Distinguir aprovação local, política do cliente, CI, homologação e publicação. |

A [RC8 documenta os gates e a revisão cruzada](https://github.com/LucioFlavioRosa/kit_engfenharia/blob/c2617b2fa18c9e6b910f9153cdb953aa45e1fc3d/README.md#os-gates). O quadro propõe como levá-los a projetos heterogêneos. Um controle obrigatório sem ferramenta equivalente gera uma lacuna a resolver pela engenharia do kit. Não marcar como aprovado nem forçar uma instalação permanente no cliente.

## Etapas e provas de aceite

Os números referenciam o plano inicial. A ordem de execução muda com as dependências. Começar pela matriz de 66.112 e pelas decisões de 66.96. Tratar os riscos de execução e aprovação indevida antes de ampliar o número de tecnologias. As etapas são trabalho proposto, sem compromisso de tag.

### 1 · Entender e explicar o projeto

| Etapa | Entrega e teste de aceite |
|---|---|
| 66.96 | Separar as cinco decisões, identificar a atividade pretendida e preservar a primeira tentativa. Um serviço ativo com a operação principal indisponível não libera essa operação. |
| 66.97 | Gerar a ficha externa de requisitos por cliente, origem, revisão e finalidade. Duas empresas com nomes de projeto idênticos ficam isoladas. Uma nova revisão invalida inferências obsoletas. |
| 66.98 | Integrar a qualificação independente à jornada oficial. Em projeto sem arquivos do kit, executar testes nativos autorizados e controles locais disponíveis. Repetir com uma política existente e provar que nenhum requisito desapareceu. |
| 66.99 | Unificar o formato da prévia em estação nova e preparada. Mostrar impedimentos independentes juntos, salvar progresso e gerar pedidos por responsável. Inverter a ordem dos links não muda decisões. |

### 2 · Construir pela arquitetura encontrada

| Etapa | Entrega e teste de aceite |
|---|---|
| 66.100 | Descrever componentes, ligações, perfis, dependências transitivas e ciclos. Exercitar biblioteca sem servidor, API isolada, múltiplos fronts, dois serviços de API, monorepo e motor sob demanda. |
| 66.101 | Priorizar o procedimento local do projeto. Usar adaptadores para traduzir os requisitos em operações verificáveis. Dois projetos sem nomes ou convenções em comum devem funcionar sem condicionais por cliente. |
| 66.102 | Validar a comunicação real. Uma API simulada comprova apenas o cenário simulado. Um vínculo de build ausente não pode ser substituído silenciosamente. |
| 66.103 | Distinguir ensaio descartável de ambiente diário persistente. Após a retomada, provar uma atividade útil sem recriar a pilha nem usar dados de outra equipe. |

### 3 · Provisionar dependências e comprovar uso

| Etapa | Entrega e teste de aceite |
|---|---|
| 66.104 | Resolver versões e imagens a partir das declarações do projeto, procedência e plataforma. Controlar CPU, memória e disco pelo custo estimado. Um limite fixo de memória ou uma etiqueta de versão não bastam. |
| 66.105 | Usar serviços e migrações oficiais em ambiente isolado. Falha de restauração, coluna obrigatória ausente ou migração parcial impedem declarar o banco pronto. Validar estrutura e operação mínima. |
| 66.106 | Usar dados sintéticos apenas com origem e autorização suficientes. Se faltar uma massa ou permissão, criar pedido preciso. Não usar cópia de dados reais por padrão, mesmo quando só se pretende extrair o esquema. |
| 66.107 | Verificar atividade, rota, perfil, tipo de resposta e significado da saúde da aplicação. Uma recusa esperada comprova a barreira de acesso. O conteúdo protegido continua sem validação. Executar navegador e tarefas de negócio somente nos cenários autorizados. |

### 4 · Recuperar o trabalho e padronizar a contribuição

| Etapa | Entrega e teste de aceite |
|---|---|
| 66.108 | Recuperar apenas falhas conhecidas, reversíveis e delimitadas. Salvar a etapa, o erro e a nova prova. Nenhuma gravação repetida às cegas. Teste instável permanece identificado. |
| 66.109 | Após atualização ou resposta do time técnico, conferir origem, revisão, políticas, imagens, índices e dependentes. Reexecutar o que mudou. Preservar o histórico e exigir nova prova de prontidão. |
| 66.110 | Verificar propriedade dos recursos em sucesso, falha ou interrupção. Provar preservação de clones, arquivos não rastreados, instalações, contêineres, volumes e redes com dois clientes simultâneos. |
| 66.111 | Usar a mesma decisão no Claude Code e no Codex. Para cada tecnologia, mapear gates da consultoria e do cliente, registrar lacunas, testar a revisão cruzada nos dois sentidos e a alternativa humana autorizada. |

### 5 · Provar generalização desde a primeira entrega

| Etapa | Entrega e teste de aceite |
|---|---|
| 66.112 | Congelar atividades e critérios antes do teste. Cada cenário deve incluir um caso saudável, um defeito realista, uma dependência ausente e um teste de controle que deve permanecer bloqueado. |
| 66.113 | Medir por projeto, atividade, sistema, canal e revisão. Separar somente links, perfil prévio, ajuda técnica e casos ainda sem suporte. Dois projetos da mesma categoria contam separadamente. |
| 66.114 | Repetir a mesma revisão no Mac e no Windows em série, com e sem cache, usando os dois assistentes reais. Incluir interrupção, retomada, envio simulado de uma solicitação e correção posterior. Preservar a primeira decisão mesmo se a segunda passar. |
| 66.115 | Declarar suporte por atividade e tecnologia após provas reais e avaliação independente. Se o projeto reservado orientar uma correção, separar outro para a próxima avaliação. Preservar os dez critérios de publicação da RC8. |

## Primeira entrega recomendada

1. **Corrigir o contrato de prévia e os falsos sinais de prontidão.** Fazer os casos adversos descritos na análise do patch falharem antes da correção e passarem depois. Repetir os controles antigos.
2. **Executar o que o projeto já permite e produzir o pedido do que falta.** Usar o Painel para testar falta de política e perfil restrito, o CAPEX para vínculo de repositório e banco incompatível e o Portal para separar teste falho, contrato de API e dados ausentes.
3. **Demonstrar contribuição em um projeto inédito.** O analista envia os links, inicia uma atividade comprovada, faz uma pequena mudança autorizada, recebe os gates e a revisão independente e retoma no dia seguinte. Avaliar esse fluxo antes de adicionar outro adaptador.

## Placar da consultoria

| Indicador | Regra de contagem |
|---|---|
| Cobertura | Projetos elegíveis sobre todos os apresentados. Declarar exclusões antes do ensaio e não retirar falhas do denominador. |
| Autonomia para trabalhar | Primeiras tentativas que comprovaram a atividade em ambiente utilizável apenas com os links sobre as tentativas elegíveis. Medir à parte os perfis preparados anteriormente e qualquer intervenção técnica do assistente. |
| Encaminhamento útil | Solicitações aceitas pelo time responsável sem nova investigação do consultor sobre solicitações enviadas. Medir tempo até o desbloqueio e retomadas automáticas bem-sucedidas. Uma boa solicitação não conta como ambiente pronto. |
| Conformidade da contribuição | Mudanças com todos os gates e revisões obrigatórios comprovados sobre mudanças elegíveis. Informar controles não executados e falhas anteriores separadamente. |
| Homologação integral | Projetos aprovados integralmente sem intervenção sobre os elegíveis da matriz original. Preservar esse histórico mesmo quando uma atividade local puder prosseguir. |
| Preservação e confiança | Zero aprovações indevidas, alterações não autorizadas, perda de trabalho ou mistura de dados entre clientes. Monitorar também recusas indevidas e tempo até a primeira operação útil. |

As metas anteriores de 9 em 10 primeiras preparações e 19 em 20 retomadas são propostas para um piloto, ainda sem amostra suficiente. Na RC8, o indicador de homologação integral do Mac foi 0 de 2 elegíveis. No Windows, os três casos examinados ficaram bloqueados. Não há medida comparável de prontidão persistente para uma atividade. Não somar os resultados das duas plataformas.

## Execução da candidata

Ver [escopo por etapa](escopo-piloto-rc9.md) e [roteiro da prova independente](homologar-piloto-rc9-windows.md).
