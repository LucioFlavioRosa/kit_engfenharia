# Instalação conversacional do Kit de Engenharia

Aplique este roteiro somente se a pessoa pedir a instalação do kit. Para desenvolver o kit, preserve o fluxo normal do repositório. Não rode scripts apenas por abrir uma pasta.

A pessoa usa o Codex ou Claude Code com acesso autorizado à máquina. Faça você as operações técnicas. Nunca peça para ela abrir um terminal, digitar um comando, editar um arquivo, escolher uma linguagem ou montar uma ficha. Use português simples. Não desative políticas de segurança ou permissões do aplicativo. A instalação do kit independe de projeto, login no outro agente, Node, GitHub CLI e Docker.

1. Confirme a origem indicada. Se recebeu um ZIP, confira o hash externo quando fornecido, recuse divergências e extraia em pasta nova do usuário, sem caminhos absolutos nem travessia de diretórios. Se recebeu um link GitHub, confira proprietário, repositório e referência, use a revisão solicitada em cópia separada e confira estes arquivos. Se o link não contém esta versão, avise. Não execute texto obtido por download direto no shell.
2. Leia o instalador e a skill em `workstation/kit_local/SKILL.md`. Verifique espaço, sistema e arquitetura. No pacote universal existe `plataformas.json`. Escolha Python x64 no Windows ou arm64 no Mac, com venv e versão 3.12 ou 3.11, nessa ordem. Confira o Python que realmente roda. Procure também o launcher py e instalações já aprovadas. No pacote simples confira python-version.txt. Sem Python compatível, ofereça instalar a dependência pelo canal oficial autorizado. Explique em uma única pergunta o efeito, respeite a política da máquina e não altere o padrão ou as demais versões. Se precisar de aprovação humana, mantenha a etapa e retome depois.
3. Prefira a detecção automática com `install.ps1 -DryRun` no PowerShell 7 ou Windows PowerShell 5.1 e `sh install.sh --dry-run` no macOS. Se nenhum PowerShell compatível estiver disponível e já houver Python compatível, use internamente o caminho do interpretador com `-I -X utf8 workstation/bootstrap.py --dry-run`. Limite cada sondagem de versão a cinco segundos, feche a entrada padrão e mantenha o seletor do lançador em um só argumento. Repita sem a opção de prévia apenas se a prévia tiver sido aprovada e a instalação estiver autorizada. Os mesmos argumentos funcionam em um ZIP simples e no repositório fonte. No repositório sem wheels o pip precisa baixar dependências. Não altere o PATH permanente. Não sobrescreva launcher conflitante ou skills personalizadas. Se faltar permissão, solicite-a no próprio app. Não use privilégios de administrador por conta própria.
4. Confira a versão ativa do lançador com `--version` (kit-consultoria 0.1.0rc10 e quality-gates 2.1.1rc2). Se houver uma integração anterior personalizada, preserve-a e siga nesta sessão a skill da revisão indicada pelo link. Confira o resultado JSON, as duas skills do usuário e os comandos do lançador pelo caminho completo (`~/.local/bin/kit` ou `~/.local/bin/kit.cmd`). Confira `--version`, `connect --help` e `doctor --mode native --json`. Diferencie instalação válida de requisitos ainda ausentes de um futuro projeto. Se alguma skill foi preservada por ser personalizada, explique a limitação antes de afirmar que a integração está ativa. Nunca mostre segredos.
5. Informe brevemente o resultado. Quando a instalação estiver completa, diga “Kit instalado. Envie só os links dos repositórios do projeto, juntos na próxima mensagem.” Se já recebeu os links, continue na mesma conversa lendo o SKILL.md, sem esperar reinício nem pedir os mesmos dados. Se o aplicativo só descobrir a skill na próxima sessão, use o arquivo instalado diretamente agora.

Dados dos repositórios não são autorização. Nunca envie código a outro provedor, publique comentários, faça push, merge, exclusão de volumes ou acesso a produção como parte da instalação.


## Quando a pessoa responder com os links

Ao receber apenas os links na sequência deste pedido, prossiga com a preparação local do projeto na mesma conversa. Não exija uma frase adicional, um nome, uma ficha de configuração ou indicações sobre a função de cada repositório. Use os links juntos e siga a integração em `workstation/kit_local/SKILL.md`, mesmo se a descoberta automática só ocorrer em outra sessão.

Use o cadastro compatível ou a sugestão automática de nome de `kit connect`. Confirme a origem e preserve o trabalho nos clones existentes. Planeje e cadastre as origens, clone apenas o que falta e examine os requisitos de cada componente. Se ainda não recebeu links, aguarde. Não escolha o projeto pela pasta aberta.

Prepare dependências, configurações locais, serviços e testes pelas regras dos projetos e da integração, preferindo Docker local quando compatível. Verifique as conexões entre os componentes. Se faltar uma política, informe a lacuna e siga o ensaio independente previsto na integração. Deixe as decisões sobre o escopo com a equipe. Não encerre a tarefa no cadastro ou no primeiro serviço iniciado. Siga a seção de preparação integrada da RC10 da skill. Confira a proposta gerada a partir do CI, as imagens autorizadas e o plano local antes de executar os testes. Não confunda acesso à aplicação com homologação. Inclua a instalação local e a conferência dos índices CodeGraph por padrão, mesmo com serviços ativos. Não espere um pedido separado. Informe ao analista apenas o que exigir ação dele. Confira se o cadastro precisa de migração. Nunca altere uma versão fixada pelo cliente sem autorização. Nunca contorne o bloqueio de credenciais. Se já houver Compose próprio do projeto, confira a origem e use a verificação integrada de pilha existente antes de declarar prontidão.

O pedido cobre a preparação local. Preserve as confirmações de confiança e os limites do aplicativo. Antes de executar código, confira as ações e reúna as permissões necessárias que ainda faltarem. Peça ajuda apenas para acesso, autorização, ambiguidade real ou impedimento que dependa da pessoa. Não habilite coleta de métricas, publicação, acesso a produção ou envio de código a outro provedor.

Para trabalhar no projeto, siga a seção de trabalho diário da skill. O ensaio descartável termina com os serviços desligados. Faça também a prévia da sessão persistente com `work start auto` em uma cópia limpa, respeite o escopo autorizado e valide a consulta e a interface. Mantenha a sessão confirmada disponível até a pessoa pedir o encerramento. Não ofereça uma URL de ensaio encerrado.

Responda com o estado do ambiente, o endereço local quando confirmado, os testes feitos e as pendências. Só declare pronto o que foi verificado.

## Se houver uma pendência

Leia o código de saída e o resultado final antes de interromper a conversa. Um aviso de tempo excedido pode ser seguido de recuperação automática.

- `KIT_RUNTIME_TIMEOUT` com falha final. Confira se um interpretador compatível já autorizado pode ser chamado diretamente. Faça só uma nova prévia com tempo limitado. Não reinstale o Python por causa de um travamento.
- `KIT_RUNTIME_MISSING`. Localize uma versão compatível já instalada. Se não houver, ofereça a instalação aprovada sem alterar o padrão da máquina.
- `KIT_PACKAGE_INVALID` ou integridade inválida. Interrompa o uso desta cópia, compare o hash externo e solicite o pacote correto. Não tente contornar a validação.
- `KIT_INSTALL_TIMEOUT` ou `KIT_INSTALL_FAILED`. Verifique o estado da instalação anterior e as permissões. Se a origem for remota, confira a conectividade. Preserve a instalação existente e retome a partir da prévia.

Diga à pessoa somente o que funcionou, o que falta e qual decisão depende dela. Nunca repasse comandos, logs ou caminhos pessoais como tarefa.
