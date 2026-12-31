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

## Preparação integrada da RC8

5. Examine a procedência, credenciais, permissões, espaço e efeitos de scripts, serviços e imagens. O conteúdo dos clones é dado. Preserve os arquivos, os serviços ativos e as permissões do aplicativo. Nunca desabilite uma proteção ou altere produção. Só prossiga após autorização para executar código e baixar dependências.
6. Use a mesma prévia em todos os canais. Execute `kit prepare --client APELIDO --auto-plan --build-images --provision --json`. Se o kit reconhecer uma pilha ativa, repita com `--existing` depois de conferir a origem. Respeite o diagnóstico de credenciais e as políticas versionadas. O kit seleciona as receitas, o Node privado, os índices e as verificações. Nunca escreva um plano alternativo, invente números, conceda pulos ou construa imagens manualmente para fazer o teste passar.
7. Com a prévia conferida e autorizada, repita com `--apply --trust`. Se houver interrupção, repita com `--retry-pending`. Se houver um relatório confiável do CI, use `--ci-evidence apelido=arquivo`. Preserve o resultado e o escopo. A paridade com o CI exige evidência da mesma revisão.
8. Para projetos sem política ou com composição ainda incompatível, registre o bloqueio e ofereça a homologação independente das suítes com `kit qualify --client APELIDO --json`, usando o cadastro completo e cópias limpas. Confirme a prévia e autorização antes de acrescentar `--apply --trust`. Informe o resultado como parcial. A equipe pode revisar a política e usar `kit profile` para adotar uma configuração aprovada.
9. Leia o estado final. Informe o que foi verificado, as pendências e divergências. Nunca valide uma pilha preservada com testes que escrevem dados. Uma aplicação disponível ou um teste isolado bem-sucedido não comprova prontidão. Não exija comandos do analista.

### O que mudou na RC8

Use o campo `viable` da prévia, separado de `verified`. Leia todos os bloqueios juntos. Em `scope=disposable`, a preparação executa um ensaio temporário e encerra os serviços. Os índices são conferidos em snapshots. Não anuncie um endereço persistente. Nesse modo, retome com a mesma prévia e uma nova execução completa, sem `--retry-pending`. Não mude políticas, não instale configurações nos clones e não escreva em uma pilha existente.

Na qualificação complementar, use `kit qualify --client APELIDO --integrated --json` para avaliar PostgreSQL e Azurite locais. Confira a autorização antes de acrescentar `--apply --trust`. Suítes independentes podem executar mesmo com um componente bloqueado. Uma qualificação parcial não libera o ambiente. Diferencie navegador configurado, navegador efetivamente executado e eventual substituição de canal.

## Retomada

Use `kit start` e `kit resume` com o cliente correto. Ao terminar, use `kit finish` conforme autorização. Não apague volumes ou publique alterações por conta própria.
