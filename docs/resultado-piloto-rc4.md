# Resultado do piloto • kit-consultoria 0.1.0rc4

[Candidata por link](https://github.com/LucioFlavioRosa/kit_engfenharia/tree/kit-consultoria-v0.1.0rc4) · [Roadmap](roadmap-piloto-rc4.md) · [Homologação no Windows](homologar-piloto-rc4-windows.md)

**Escopo.** A candidata incorpora a correção [a3ecce1](https://github.com/LucioFlavioRosa/kit_engfenharia/commit/a3ecce1de9d82f6d1ec37020abce3851f137d602) na história da branch. A estação executa o pacote `quality-gates 2.1.0` com um adaptador próprio para os relatórios e a confirmação de testes. A verificação adicional de completude se aplica a `kit prepare` com gates e a `kit gates`. O pacote estável usado diretamente pelos projetos e seus fluxos de CI permanecem na revisão anterior.

## Evidências no Mac

Os cenários usaram Git local, Docker Desktop e aplicações sintéticas. Consolidei os XMLs da regressão e da homologação de Python 3.12 por repositório de testes, módulo e caso. O último resultado de cada caso soma **1.625 aprovados** (405 da estação e 1.220 dos gates) e **um pendente**, exclusivo do Windows. As contagens abaixo se sobrepõem.

A primeira execução ampla teve 1.616 aprovações, um pulo e uma falha no aviso de tempo esgotado do índice. O diagnóstico de Docker passou a aceitar um relatório parcial de ferramentas. O caso foi aprovado no reteste isolado e nas duas homologações. As rodadas finais da estação também incluem oito novos testes de regressão. Conferi o conteúdo dos dois pacotes com os arquivos da candidata. As jornadas com dois repositórios e índice e a instalação dos pacotes offline passaram nas duas versões de Python.

| Cenário | Resultado observado |
| --- | --- |
| Python 3.11.6 | 577 testes passaram. Quatro cenários Docker ficaram para a rodada com Python 3.12 e um caso exige o Windows. |
| Python 3.12.8 | 581 testes passaram, incluindo os quatro cenários de contêiner. Um caso de resolução do executável no Windows foi pulado. |
| Fins de linha | No ensaio de 482 arquivos do commit incorporado, o clone limpo passou de 482 mudanças falsas para zero. Após uma edição, somente o arquivo editado foi apontado. |
| Instalação | Em perfil com espaço e acento, instalação da RC3, prévia PowerShell da RC4, atualização, reinstalação, retorno à RC3 e nova ativação da RC4. Conferência das integrações de Claude Code e Codex. |
| Preparação por links | Três origens Git simuladas, três serviços Docker e treze operações internas. Sem CodeGraph no PATH inicial, a preparação local instalou a ferramenta e verificou os três índices. |
| Falso resultado positivo | Sem o banco, um teste passou e um módulo com dez casos foi pulado. A RC4 recusou a aprovação. Com PostgreSQL e Azurite, os onze passaram em série e em dois processos. |
| Recuperação integrada | A primeira preparação contra uma pilha existente ficou bloqueada por omissão de módulo. A segunda usou imagem própria e serviços isolados, reaproveitou o índice e passou. Houve escrita e leitura em tabela e blob temporários. O banco de referência continuou vazio e os IDs dos contêineres da aplicação foram preservados. |
| Frontend | Vitest em subpasta via npm, com cobertura e três processos permitidos. Três rodadas de dois casos aprovadas. Playwright encontrou a configuração em `frontend/` e testou uma página local no Chrome. |
| Compose | Pilhas de teste na raiz e em pasta integrada. Alterações de configuração produziram bloqueio e os serviços existentes foram preservados. |
| Compatibilidade Windows | Resolução simulada de wheels para Python 3.11 e 3.12 x64. A homologação nativa no Windows permanece pendente. |

## Como interpretar o resultado

- A instalação inicial do kit independe de projeto. A preparação dos índices começa quando chegam os repositórios. Exige autorização para os efeitos locais. A política pode dispensar um índice opcional. O kit não modifica o PATH permanente.
- Contagens de pulos descrevem registros, inclusive módulos inteiros. A ausência de um módulo que nem chegou a ser coletado só pode ser detectada com uma referência do projeto. O assistente deve extrair do CI as suítes obrigatórias e o mínimo de testes quando disponíveis. As exceções precisam de justificativa independente da falha.
- Pytest e Vitest têm integração para JUnit. Para outro executor, a equipe precisa conferir se é possível produzir JUnit. Uma tarefa comum do serviço com código de saída zero não comprova a execução dos gates. O relatório de cada projeto fica na estação.
- Os serviços prontos para integração são PostgreSQL e o emulador de blobs Azurite. A imagem e a política de cada projeto precisam ser compatíveis. O assistente monta o plano a partir dos contratos reais. Testes com outros serviços continuam dependendo das definições do cliente.
- A concorrência do pytest é autorizada por projeto. Os limites são ajustados à capacidade do Docker. Não há promessa de redução de tempo para outro projeto ou máquina. Não houve envio de código de cliente a modelos, testes com login corporativo nem validação do Portal de TI no Windows nesta rodada.

## Ensaios reproduzíveis pela equipe técnica

A orientação para o analista está no [roteiro de conversa](homologar-piloto-rc4-windows.md). Abaixo estão os pontos de entrada para manutenção da candidata.

- `workstation/tests/ci_compatibility.py` executa as verificações da estação, adoção, planejamento e pacote offline. Use ambiente isolado com o kit instalado, uma pasta nova como destino e `--index` para verificar a jornada com índice.
- `workstation/tests/ci_links.py` usa Git com origens redirecionadas para repositórios de teste. Com Docker autorizado, a ausência de CodeGraph no PATH permite testar o provisionamento. O ensaio offline sem índice deve usar `KIT_OFFLINE_TEST=1`.
- `workstation/tests/test_pilot_rc4.py` cobre as regressões da RC4. O caso com serviços exige `KIT_RC4_SERVICES=1`, `KIT_TEST_IMAGE` apontando à imagem construída com o Dockerfile da RC4 e as imagens locais indicadas na [integração](../workstation/kit_local/SKILL.md).
- `workstation/tests/ci_existing.py` com `KIT_DOCKER_TESTS=1` e `KIT_TEST_IMAGE` verifica a pilha de referência. `KIT_INTEGRATED_COMPOSE=1` ativa o Compose em pasta separada. `KIT_PLAYWRIGHT_MODULES` indica a pasta dos pacotes locais do navegador. Para validar a recuperação com gravação e leitura reais em serviços efêmeros, defina `KIT_RC4_CLIENT_IMAGE` com uma imagem derivada da base da RC4 incluindo `psycopg[binary]==3.2.9` e `azure-storage-blob==12.25.1`. O ensaio usa somente dados sintéticos.
