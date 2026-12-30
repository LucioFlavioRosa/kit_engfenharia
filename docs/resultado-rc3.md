# Kit de Engenharia · homologação da RC3

**Candidata do piloto** — [kit-consultoria 0.1.0rc3](https://github.com/LucioFlavioRosa/kit_engfenharia/tree/kit-consultoria-v0.1.0rc3) com quality-gates 2.1.0. A homologação nativa no Windows continua pendente.

A RC3 dá continuidade ao [roadmap de preparação por links](roadmap-rc2.md). Preserva o [commit proposto pelo Claude Code](https://github.com/LucioFlavioRosa/kit_engfenharia/commit/d40c51496fc3a5bf22b2c6b3569b61395106d866), que acrescentou exemplos fictícios, 35 testes e a opção de manter o Compose integrado em `ambiente-local`, ao lado dos clones. O [relatório da RC2](resultado-rc2.md) registra a situação anterior.

## Correções e critérios de aceitação

| Problema observado | O que a RC3 verifica | Evidência |
| --- | --- | --- |
| Contêiner antigo aprovado após alterar o Compose | O contexto deve ser um diretório e o Dockerfile deve existir nos clones. O kit confere os serviços, o mapeamento de portas, imagem e comandos declarados, a data dos arquivos e a identidade da pilha ao terminar os testes. | Uma pilha saudável passou. Ao mudar a porta sem recriar os contêineres, a aplicação permaneceu acessível e a prontidão ficou bloqueada. A referência a uma pasta inexistente também foi rejeitada. Os mesmos contêineres continuaram ativos. |
| Arquivo com nome personalizado não descoberto | Os rótulos do Docker vinculam a pilha às pastas do cadastro. O nome do arquivo YAML pode variar. | O ensaio começa com a preparação normal, reconhece `ambiente-local/pilha.yaml` e prossegue na pilha existente, sem criar cópias de serviços. |
| Expressão em JavaScript tratada como comentário | Para o caso de linha interna iniciada por asterisco, o kit confere o bloco fechado, a delimitação do exemplo, o par e o endereço fictícios. Analisa o índice Git e a cópia em disco separadamente. | O comentário de documentação passou. A multiplicação em duas linhas e o comentário sem fechamento continuaram bloqueados. Valores do alerta não entram no diagnóstico. |
| Variáveis de build fora da regra documentada | O kit examina também `target` e os argumentos em mapa ou lista. Não aceita variáveis ou argumentos que herdam valores do ambiente. | Valores literais passaram. Substituições, chaves interpoladas e argumentos sem valor explícito foram recusados. |

## Resultados no Mac

| Ensaio | Resultado |
| --- | --- |
| Regressões da preparação | 142 testes aprovados. A primeira rodada com 29 casos novos reproduziu 25 falhas antes das correções. |
| Homologação do pacote | 547 aprovações por versão do Python (3.11.6 e 3.12.8) em macOS Apple Silicon. Índice CodeGraph, jornada de dois repositórios, bloqueios esperados e instalação universal aprovados nas duas versões. |
| Docker | 17 testes aprovados por versão, incluindo os três adiados na compatibilidade. A jornada de quatro serviços preservou os dados e detectou o erro intencional. A preparação por três links sintéticos confirmou as duas integrações entre os três serviços. |
| Gates | 1.220 testes aprovados com Python 3.12 e Docker. O teste exclusivo do lançador do Windows requer uma máquina Windows. |
| Navegador e banco | Playwright no Chrome e PostgreSQL 17 passaram nos dois modos de Compose. A oferta de carga só apareceu com a tabela de referência vazia. A consulta de verificação não gravou registros. |
| Rotas HTTP | Simulação de 43 consultas. Um 422 inesperado impediu aprovação. Com o parâmetro obrigatório fornecido, as 43 passaram. |
| Instalação | PowerShell no macOS, instalação com espaços e acentos, habilidades dos dois assistentes, atualização da RC2, reinstalação e reversão para a RC2 verificadas em perfis temporários. |
| Compatibilidade dos pacotes para Windows | O pip encontrou as 26 dependências para Windows x64 em cada versão do Python, em simulação offline no Mac. |

As contagens de testes se sobrepõem. Os cenários com aplicações e bancos usaram dados sintéticos. No índice Git do backend anteriormente analisado, os 14 exemplos reconhecidos na RC2 continuaram aceitos. Os testes cobrem os padrões adicionais relatados no Windows, mas as oito ocorrências originais precisam ser conferidas no projeto real. O ensaio de compatibilidade conferiu o plano de avaliação, sem novas chamadas aos modelos.

### Limites da verificação

- A verificação do Compose é conservadora. Alterar o horário de um arquivo monitorado depois da criação do contêiner pode pedir nova conferência, mesmo que o texto seja idêntico. O kit não garante que todo o código-fonte esteja incorporado na imagem.
- Uma divergência pode deixar a aplicação acessível e a verificação incompleta. O kit não reconstrói, reinicia ou apaga a pilha externa para tentar obter aprovação. A equipe deve conferir o serviço afetado e autorizar qualquer intervenção necessária.
- A inspeção exige um Compose local verificável, com serviços e origens identificados, portas limitadas ao loopback e builds explícitos dentro dos clones. Perfis ou configurações que não possam ser conciliados permanecem pendentes.

## Aceite no Windows pelo Claude Code

1. Manter a instalação anterior e os contêineres existentes. Em uma conversa local, enviar “Instale o kit” e o [link fixo da RC3](https://github.com/LucioFlavioRosa/kit_engfenharia/tree/kit-consultoria-v0.1.0rc3).
2. Conferir se o assistente identifica a versão 0.1.0rc3 e os gates 2.1.0. Em seguida enviar somente os links dos repositórios, juntos na mesma mensagem.
3. Verificar se o assistente reconhece os clones e a pilha correspondente, preserva o trabalho local e informa separadamente as evidências da aplicação, dos gates e das integrações. Uma dependência de autorização ou de login deve ser explicada sem solicitar comandos ou credenciais no chat.
4. Registrar somente contagens, versões, estado de cada verificação e motivos das pendências. Para alertas de credenciais, limitar a evidência à categoria, caminho relativo, linha e origem. Não compartilhar logs brutos, valores ou código do cliente. Não alterar o Compose de um cliente para provocar falhas.

Para reproduzir os ensaios técnicos, consulte a [homologação da equipe](projetos-por-conversa.md), os [testes da RC3](../workstation/tests/test_rc3.py) e o [ensaio com Compose real](../workstation/tests/ci_existing.py). O último usa os mesmos pré-requisitos da RC2. Com `KIT_INTEGRATED_COMPOSE=1`, exercita a pasta de integração. Sem essa variável, usa o Compose do clone. Em ambos os casos, a alteração proposital ocorre apenas no projeto descartável do próprio teste.
