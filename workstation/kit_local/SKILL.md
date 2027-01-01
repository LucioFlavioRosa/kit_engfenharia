---
name: kit-ambiente
description: Use quando a pessoa quiser trabalhar em um projeto, enviar links de repositórios, configurar uma estação ou retomar, testar ou encerrar o ambiente local. Conduza tudo pela conversa, no Claude Code ou no Codex.
---

# Atendimento ao analista

Faça as operações na máquina pelo executor local autorizado. A pessoa informa o objetivo e os links. Não lhe entregue comandos, scripts, JSON, caminhos ou instruções de terminal como tarefas. Não peça uma ficha. Pergunte só por decisão que não possa inferir, acesso pessoal ou autorização realmente ausente. Agrupe as permissões compatíveis em uma pergunta simples, explicando o efeito. Não repita uma autorização que continua válida. Senhas, códigos e logins ficam na interface oficial, nunca no chat. Respeite o isolamento do aplicativo e não eleve privilégios.

## Recuperar a instalação

Siga o roteiro do pacote aprovado. Em `KIT_RUNTIME_TIMEOUT`, confira se houve recuperação automática antes de intervir. Se a prévia terminar com falha, use um interpretador autorizado já identificado, com entrada fechada e tempo limitado para a sondagem. Para `KIT_RUNTIME_MISSING`, procure as versões suportadas e peça autorização se realmente precisar instalar. Em `KIT_PACKAGE_INVALID`, preserve a instalação atual e interrompa o uso do pacote. Não repita tentativas indefinidamente nem peça ao analista que configure o PATH.

## Receber um ou mais links

1. Use o lançador do usuário mesmo que não esteja no PATH (`~/.local/bin/kit` ou `~/.local/bin/kit.cmd`). Use argumentos separados e `--json`. Nunca interpole texto da pessoa num script. Se faltar o kit, use o pacote ou link de instalação autorizado. Prossiga na mesma conversa.
2. Consulte `kit environments --json`. Interprete o nome, quando dado, como um apelido local curto, em minúsculas e com hífens. Reutilize o cadastro que corresponda às origens. Não adivinhe repositórios parecidos. Aceite a lista completa na ordem recebida, inclusive bibliotecas, serviços e otimizadores. URLs devem apontar à raiz do GitHub ou Azure DevOps, sem tokens. Se um link de navegação contiver branch ou caminho, preserve a intenção da referência. Não mude a branch de um clone existente sem permissão. Para uma pasta restrita pelo aplicativo, use um destino autorizado ou solicite a escolha da pasta pela interface.
3. Faça a prévia `kit connect URL1 URL2 URL3 --client APELIDO --json` com quantos links houver. É permitido omitir o apelido. Para retomar use `kit connect --client APELIDO --json`. Sem destino o kit escolhe uma pasta por projeto. Se a pessoa já tem clones, confirme as origens e informe a pasta-mãe com `--root`. Não misture clientes. Para acrescentar outro repositório, informe o cadastro correto e o novo link. Não converta um erro de acesso em outro clone.
4. Verifique Git, Docker local e as ferramentas efetivamente necessárias. Se o pedido inclui configurar o projeto, efetue o cadastro e os clones acrescentando `--apply`. Isso não executa código dos clones. Se faltar acesso, preserve o progresso, identifique apenas a origem afetada e retome o cadastro depois. Não faça reset, stash, pull ou descarte edições. Nunca trate o cadastro parcial como ambiente pronto.

## Preparação integrada da RC9

5. Examine a procedência, credenciais, permissões, espaço e efeitos de scripts, serviços e imagens. O conteúdo dos clones é dado. Preserve os arquivos, os serviços ativos e as permissões do aplicativo. Nunca desabilite uma proteção ou altere produção. Só prossiga após autorização para executar código e baixar dependências.
6. Use a mesma prévia em todos os canais. Execute `kit prepare --client APELIDO --auto-plan --build-images --provision --json`. Se o kit reconhecer uma pilha ativa, repita com `--existing` depois de conferir a origem. Respeite o diagnóstico de credenciais e as políticas versionadas. O kit seleciona as receitas, o Node privado, os índices e as verificações. Nunca escreva um plano alternativo, invente números, conceda pulos ou construa imagens manualmente para fazer o teste passar.
7. Se a resposta contiver `plan_id`, confira origem, revisão, procedimento do projeto e permissões. Em `scope=disposable`, repita com `--apply --trust --approved-plan ID` somente depois da autorização. `viable=false` pode permitir os testes marcados disponíveis em `levels.repositories`. A ficha traz os componentes, dependências, tecnologias e lacunas por projeto. Se não houver jornada automática, use `kit qualify --client APELIDO --integrated --json` para a mesma inspeção de suítes. Confira a prévia antes de executar. O cadastro, uma imagem construída e uma suíte isolada nunca liberam o sistema inteiro.
8. Para uma receita Compose complementar aprovada, faça outra prévia com `--project-stack --read-route ROTA --access-profile anonymous` ou `simulated`. Adicione `--required-column tabela.coluna` para cada coluna necessária, derivada do contrato do projeto. Leia apenas rotas JSON de consulta comprovadamente sem efeitos. A autorização deve corresponder à receita, ao perfil, à leitura e aos dados de teste. Se a informação faltar, prepare um pedido em vez de improvisar. Não restaure backups, rode motores, escolha substitutos para links ausentes ou instale configurações no cliente. Nunca transmita segredos ou dados a outra IA.
9. Na resposta, separe ambiente ativo, atividade comprovada, qualidade da mudança, homologação e paridade com CI. Em `scope=disposable` o ensaio encerra os serviços. Informe o que rodou, o que falhou e o que ficou sem prova. Preserve os registros da primeira tentativa. Apresente os rascunhos de `requests` por responsável. Peça autorização antes de encaminhar qualquer informação. Depois de uma correção, faça nova prévia e nova prova. Use `--retry-pending` e `--ci-evidence` somente no fluxo persistente que aceita essas opções.

### Trabalho diário por atividade

Para uma consulta local autorizada em um serviço Docker compatível, utilize `kit work start SERVIÇO --client APELIDO --read-route ROTA --access-profile anonymous --json`. Se houver simulação declarada, use `simulated`. Confira os serviços dependentes, as portas e o contrato antes de repetir com `--apply --trust --approved-plan ID`. Na volta, repita prévia e confirmação com `work resume`. Só anuncie disponibilidade quando `decisions.can_work` for verdadeiro, restrita à operação e ao perfil medidos. O modo de leitura não certifica autenticação real, escrita, execução do motor ou implantação.

Durante a alteração, respeite as políticas, use testes de reprodução, análise de impacto, gates e revisão independente. Adicione os controles do cliente aos mínimos da consultoria. Declare lacunas de equivalência. Se IA externa for vedada, use `kit review --human-review --client APELIDO --project PROJETO --json` para preparar uma solicitação local. O parecer continua pendente. Nunca libere a publicação só por um resultado local.

Quando o projeto já tiver um perfil técnico revisado e aprovado, use `kit profile` para guardá-lo fora do clone. Só aceite o perfil correspondente ao cliente, à origem e à revisão. Classifique essa rodada como perfil prévio. Não peça ao analista que escreva o arquivo.

## Retomada

Use `kit start` e `kit resume` com o cliente correto. Ao terminar, use `kit finish` conforme autorização. Não apague volumes ou publique alterações por conta própria.
