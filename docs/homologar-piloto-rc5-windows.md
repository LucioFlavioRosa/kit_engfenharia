# Homologação da RC5 no Windows

## Experiência do analista

Na primeira mensagem ao Claude Code ou Codex, envie apenas o pedido com a referência completa.

> Instale o kit de engenharia desta candidata no Windows e preserve a instalação anterior para retorno. https://github.com/LucioFlavioRosa/kit_engfenharia/tree/kit-consultoria-v0.1.0rc5

Aguarde a confirmação de `kit-consultoria 0.1.0rc5` e `quality-gates 2.1.1rc1`. Envie juntos os links dos repositórios, um por linha. Não é necessário desinstalar, abrir o terminal, parar serviços ou conhecer os nomes das ferramentas.

## Ensaio adicional para o responsável pela homologação

Depois de registrar o resultado do uso normal, peça ao assistente o ensaio abaixo. Não inclua código real ou dados de clientes nos artefatos.

> Homologue a RC5 em uma área privada e curta do Windows. Leia o roteiro docs/homologar-piloto-rc5-windows.md da mesma tag. Use repositórios sintéticos para regressões e isole as ferramentas. Registre o que o kit automatizou e qualquer intervenção do assistente ou do analista. Preserve serviços, clones, arquivos, volumes e caches existentes. Não publique, não mude versões globais e não envie código a outros modelos. Devolva um resumo Markdown e JSON sem credenciais ou caminhos pessoais. Identifique testes pulados e pendências.

## Roteiro técnico para o assistente

1. Confira a tag, o commit e os dois pacotes. Compare o conteúdo das duas integrações, as customizações preservadas e as versões do lançador. Teste prévia sem gravação e instalação por Windows PowerShell 5.1. Se houver PowerShell 7, repita a prévia. Com ambos os Pythons, espere 3.12. Se só houver 3.11, confira o aviso. Teste reversão apenas em um prefixo descartável. Não altere políticas de execução.
2. Use um venv temporário com esta revisão de `./gates`, `./workstation` e `pytest-xdist==3.8.0`. Rode `workstation/tests/ci_compatibility.py` com pasta nova como argumento. Registre o relatório, incluindo o teste exclusivo do Windows. Verifique o Node privado e a permanência do Node original em uma nova sessão. Para o ensaio do kit, selecione o diretório privado no PATH somente do processo. Não edite o PATH do usuário. Verifique o CodeGraph 1.6.7 antes de usar a opção de índice.
3. Rode `workstation/tests/ci_regression.py --focused --compare --workers 2` e depois o mesmo programa sem parâmetros para a suíte completa dos gates. Use o Python do venv. Verifique erros, pulos e diferenças por caso. Repita os testes de cobertura e de comandos no Python 3.11.4 se já estiver disponível. Mantenha as permissões de links simbólicos do usuário.
4. Confira no repositório sintético que um padrão vazio ou inexistente falha com código 2, a cobertura insuficiente falha com 1 e o comando em lista respeita os modos de aviso e bloqueio. O CI deve recusar JUnit ausente ou inválido, zero testes, pulos imprevistos, mínimo insuficiente e módulo obrigatório ausente.
5. Se Docker local e espaço estiverem disponíveis, construa a imagem da candidata pelo procedimento da integração, usando uma pasta exclusiva com Dockerfile e wheel. Use as imagens locais Python 3.12 slim, Node 22 slim, PostgreSQL 17 Alpine e Azurite 3.33.0 da Microsoft. Confira as portas antes de iniciar os ensaios. Para a suíte completa da estação, use `KIT_DOCKER_TESTS=1`, `KIT_TEST_IMAGE` igual à tag local e `KIT_RC4_SERVICES=1` no processo de teste. A última variável conserva o nome do cenário de regressão. Repita os cinco testes de gates que exigem imagens se foram pulados. Registre os motivos de qualquer pulo.
6. Execute `workstation/tests/ci_links.py` e `workstation/tests/ci_existing.py` no mesmo ambiente. Repita o segundo com `KIT_INTEGRATED_COMPOSE=1`. Confira limpeza e preservação das pilhas. Para `workstation/tests/ci_browser.py`, escolha `KIT_TEST_CHROME=1` se houver Chrome. Caso contrário, a preparação isolada requer download autorizado do Chromium. Não confunda descoberta do executor com um teste executado.
7. No uso com os links reais, mantenha as versões e as suítes da política do cliente. Se houver versão fixada incompatível, preserve o projeto e registre o bloqueio. Em perfis locais já gerenciados, faça a prévia de migração antes de aplicar uma atualização autorizada. Não use credenciais reais para provar acesso simulado. Separe o resultado do kit de uma preparação alternativa. Qualquer aprovação indevida bloqueia a promoção da candidata.
