# Projetos por conversa no Claude Code e no Codex

A equipe envia o link de uma versão aprovada no GitHub. O [guia de duas mensagens](../COMECE-AQUI.md) explica como instalar e informar os repositórios. O assistente também pode usar o ZIP aprovado. Não é preciso clonar o kit, cadastrar repositórios um a um ou editar um arquivo de configuração manualmente.

## Entrega ao analista

- O aplicativo deve poder trabalhar na máquina local. Uma conversa em ambiente remoto prepara apenas o computador remoto. O analista pode precisar escolher uma pasta e autorizar acesso, execução ou login na interface oficial.
- A primeira mensagem pede a instalação. O agente lê `AGENTS.md` ou `CLAUDE.md` do pacote, seleciona o Python compatível e confere o resultado do instalador e a integração dos dois assistentes. A pessoa pode usar apenas um dos assistentes. Se o outro ainda não estiver instalado, a integração fica disponível no perfil do usuário.
- A segunda mensagem pode conter apenas os links dos repositórios. O kit sugere o nome a partir das origens e verifica cadastros existentes. O agente identifica as dependências nos arquivos dos projetos, independentemente da ordem dos links. Se houver ambiguidade, confirme qual cadastro usar. Não é preciso repetir os links no dia seguinte na mesma estação.
- A resposta deve dizer quais componentes foram validados, onde abrir a aplicação e o que ainda depende de uma decisão. Se o teste de integração falhar, a resposta deve identificar a ligação afetada. Nunca trate o sucesso do clone ou de uma porta aberta como validação funcional.

## O que o kit e o assistente fazem

| Momento | Operação técnica feita pelo assistente | Limite |
| --- | --- | --- |
| Instalar | O instalador cria o ambiente isolado, o lançador e a integração `kit-ambiente` de cada ferramenta. | Preserva personalizações. Se houver conflito, indica qual integração continua pendente. |
| Receber links | `connect` planeja o cadastro. Ao aplicar, confere origens, clona o que falta e lista guias, políticas, serviços e dependências. | Aceita URLs de raiz compatíveis do GitHub e Azure DevOps sem credenciais embutidas. Preserva alterações locais. |
| Configurar | O agente cruza as instruções, as versões e os testes com os arquivos do projeto. Se faltar `kit.toml`, pode propor um perfil local por clone com `profile`. | O perfil fica fora do código. A política versionada prevalece. Não grave segredos nos perfis. |
| Preparar | O agente revisa a prévia de `prepare` e, com autorização, executa as ações de instalação e validação necessárias. Docker local é a preferência inicial. | O cadastro não concede confiança para executar código. Uma mudança relevante na configuração exige nova conferência. |
| Conferir | O agente testa os serviços e as ligações reais entre componentes. Na retomada, usa o cadastro e `start` com validação. | Um serviço respondendo pode estar com testes pendentes. Dados e conexões de produção ficam fora desse fluxo. |
| Encerrar | O agente usa `finish` ou a parada correspondente da pilha local autorizada. | Preserva volumes, arquivos de trabalho e cadastro. |

A integração instalada em [SKILL.md](../workstation/kit_local/SKILL.md) coordena as operações. O assistente interpreta as instruções de cada projeto. O kit executa e verifica as operações suportadas. Projetos sem testes, sem referências de ambiente ou com serviços externos obrigatórios podem exigir informação da equipe. Quando a aplicação usa um Compose integrado que o adaptador não representa, o agente deve conferir a documentação, o isolamento e a autorização antes de usar a pilha existente. Deve distinguir as verificações feitas diretamente na aplicação das concluídas pelo kit.

## Validação integrada da RC6

O Compose pode ficar na raiz de um clone ou na pasta `ambiente-local` da raiz do cadastro, que integra os clones sem alterá-los. Nessa pasta, o kit só aceita builds dos clones cadastrados. Ao encontrar um Compose existente, o assistente verifica a origem e inclui a pilha na preparação com `prepare --existing`. Se a pilha pertence ao projeto, o kit preserva os contêineres e volumes e não assume a parada. O agente extrai o plano dos contratos reais, confere as portas internas e executa as sondagens autorizadas. A [integração da RC6](../workstation/kit_local/SKILL.md) contém os detalhes e um exemplo completo.

A RC3 reconhece arquivos YAML com nomes personalizados pelos rótulos do Docker. Os serviços ativos precisam corresponder à configuração efetiva, com portas compatíveis e arquivos de build presentes. A checagem de datas é conservadora. Se o Compose, o Dockerfile ou o arquivo local de ambiente tiver data posterior à criação do contêiner, a prontidão fica pendente até reconciliação. A verificação não garante que todo o código-fonte esteja refletido na imagem. Não há reconstrução automática do ambiente externo.

O relatório distingue serviços, disponibilidade da aplicação, testes obrigatórios, gates, consultas, navegador e dados. Em pilha externa é preciso confirmar uma rota positiva, a saúde dos serviços, as verificações solicitadas e os gates com testes por clone. Teste negativo esperado, login simulado e tabela vazia têm significado próprio. Nenhum deles comprova a integração positiva, o login real ou uma base nova. Consulte o [roadmap](roadmap-piloto-rc6.md) e os [resultados do piloto](resultado-piloto-rc6.md).

A RC6 prepara e verifica os índices locais ao receber os projetos. Cada clone pode declarar uma imagem de testes própria no plano elaborado pelo assistente. Os testes de integração usam serviços descartáveis. O kit separa a resposta da aplicação da comprovação da suíte e registra resultados por projeto. O [procedimento técnico](../workstation/kit_local/SKILL.md) descreve limites de paralelismo, credenciais temporárias e exceções documentadas.

## Operação da equipe

Veja o [roadmap e os critérios de homologação da dev11](roadmap-dev11.md) para o ensaio de seleção do Python e recuperação automática.

**Distribuição.** Para cada ambiente aprovado, `workstation/bundle.py` produz o pacote específico. Em seguida `workstation/bundle_agents.py` recebe o arquivo de saída e um par `--package PLATAFORMA ZIP` por combinação de plataforma e Python. Os identificadores são `windows-x64` e `darwin-arm64`, com Python 3.11 ou 3.12 de 64 bits. A montagem compara os guias e os componentes, valida os inventários e evita duplicar arquivos idênticos. Distribua o SHA-256 por canal confiável. O ZIP contém as dependências Python do kit. O interpretador, o Git, o Docker, imagens e dependências dos projetos podem exigir instalação ou rede.

**Homologação.** Use `workstation/homologate.py` da mesma revisão com o ZIP, uma pasta nova de resultados e as opções `--docker --index` quando disponíveis. Registre a plataforma, a versão, o hash e a fase final de `resumo.json`. Mantenha o log bruto na estação. No ensaio de três links, o Git clona origens sintéticas locais e o Docker executa três serviços. O teste verifica o caminho da interface até a API e da API ao otimizador, a retomada e a parada. Não há envio de código de clientes nem chamadas de IA. Para avaliar a experiência de conversa, valide separadamente os dois aplicativos reais e as permissões da estação.

**Piloto.** A instalação não ativa coleta de conversas, publicação de comentários ou revisão com outro provedor. Para um piloto autorizado, mantenha a data de início, vincule as revisões ao PR correto e consolide os resultados por repositório. Não deduza feedback ausente ou número de usuários a partir de execuções locais.

## Autonomia na RC6

O assistente confere a proposta local a partir do CI, revisa os serviços e os mínimos exigidos pelo projeto e usa imagens aprovadas ou receitas de build isoladas. A preparação guarda o plano por cliente para as próximas verificações, inclusive gates avulsos. Mudanças nas configurações monitoradas exigem revisar a prévia. O kit não altera o CI do cliente.

Os testes do front reservam capacidade para a coordenação. Se o paralelo de Python coletar testes diferentes sem executar nenhum caso, o kit registra o incidente e tenta uma vez em série. Uma falha funcional continua reprovada. Os motivos e as ações ficam no relatório local. A repetição de estabilidade é exclusiva da homologação.
