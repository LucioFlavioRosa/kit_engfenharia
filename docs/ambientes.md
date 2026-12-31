# Ambientes de consultoria

**Piloto local para avaliação.** O pacote experimental `kit-consultoria 0.1.0rc5` oferece o comando `kit` e requer `quality-gates 2.1.1rc1`. Os gates podem ser instalados separadamente. Consulte a [homologação da dev11 no Windows](resultado-dev11.md) e a [matriz de evidências e pendências](roadmap-ambientes.md) antes de distribuir.

No macOS, o diagnóstico e a revisão procuram primeiro o comando `claude` no PATH. Se estiver ausente, o kit procura o CLI no diretório versionado do aplicativo Claude, começando pela versão mais recente. Para essa descoberta automática exige o binário executável, sem desvios por links simbólicos e com assinatura válida da Anthropic. Sem confirmação da assinatura, o kit ignora o candidato. Nenhum alias ou configuração de shell é criado. O login no app e a sessão do CLI podem ser diferentes. Confirme ambos os revisores com `quality-gates doctor --auth --json` em um projeto configurado para revisão cruzada.

A [homologação das etapas 29 a 66](homologacao-29-66.md) separa os testes locais das validações em campo. A distribuição experimental não altera o comportamento dos projetos que usam apenas os gates.

## O primeiro dia

Após instalar o pacote verificado, abra Claude Code ou Codex e peça o seguinte.

> Prepare meu ambiente de desenvolvimento com o kit de engenharia, suba os serviços e valide se estou pronto para começar a trabalhar.

Na primeira vez, envie só os links autorizados na mesma mensagem. O assistente propõe o nome do cadastro e prepara o destino. O agente tem um guia em `kit-ambiente` para executar a mesma CLI do terminal. Se necessário, indique a skill pelo nome. O cliente precisa autorizar a execução do código, a licença das ferramentas e eventuais acessos. Login, VPN e revisões que enviam código são decisões separadas.

### 1. Obtenha uma distribuição verificada

Escolha o ZIP correspondente à plataforma, arquitetura e versão menor do Python. Compare o SHA-256 do arquivo com uma referência confiável obtida separadamente, usando `shasum -a 256 kit.zip` ou `Get-FileHash .\kit.zip -Algorithm SHA256`. A soma fornecida ao lado do arquivo identifica corrupção. Para autenticar o fornecedor, confira a origem por um canal independente. Não há instalador remoto oficial desta versão.

Extraia o pacote e execute na pasta extraída. No macOS ou Linux use o bloco a seguir.

```sh
sh install.sh --dry-run
sh install.sh
```

No Windows, abra o PowerShell 7 ou superior (`pwsh`). O instalador detecta o Windows PowerShell 5.1 antes de alterar a máquina. Uma cópia portátil aprovada funciona sem instalação global. Se usar essa opção, inclua a pasta do `pwsh` no PATH apenas desta sessão para que os subprocessos também o encontrem.

```powershell
.\install.ps1 -DryRun
.\install.ps1
```

O perfil padrão e o prefixo explícito aceitam espaços e acentos. Para um destino personalizado com acentos no Windows, use `-Prefix` em vez de apontar `KIT_HOME` para uma pasta arbitrária. O lançador resolve a pasta a partir da sua própria localização. A saída de `kit ... --json` em um pipe usa UTF-8 mesmo quando o terminal usa outra página de código. Veja o [ensaio de compatibilidade da rc7](validacao-rc7.md).

Para uma instalação de avaliação em diretório separado, acrescente `--prefix "/pasta/absoluta"` ou `-Prefix "C:\Pasta de teste"` em todas as chamadas. Sem prefixo, o instalador cria versões isoladas em `~/.kit-engenharia`, o lançador em `~/.local/bin` e a mesma skill em `~/.agents/skills` e `~/.claude/skills`. Ele preserva skills personalizadas e recusa sobrescrever outro comando `kit`. O lançador fica em `.local/bin/kit` ou `.local\bin\kit.cmd` sob o destino. Se a pasta estiver fora do PATH, use o caminho completo. Reinicie o agente para atualizar a descoberta de skills.

É necessário Python 3.11 ou superior com `venv`, compatível com as rodas do ZIP. Na ausência de Python, `sh install.sh --dependencies` tenta um gerenciador disponível e `.\install.ps1 -Dependencies` usa WinGet. Confira a política do cliente antes de autorizar. O kit não eleva privilégios, aceita licenças ou modifica o perfil do terminal automaticamente. O arquivo `python-version.txt` do ZIP offline indica a versão de Python necessária. Os instaladores procuram essa versão e orientam a seleção de um pacote compatível caso não a encontrem. Sem gerenciador ou permissão, a preparação para e pode ser repetida.

```sh
kit doctor
kit doctor --auth --json
kit dependencies git node docker codegraph
```

O primeiro diagnóstico verifica ferramentas sem enviar código. `--auth` consulta o estado das sessões locais, sem mostrar contas ou tokens. A prévia de `dependencies` mostra o canal proposto. Acrescente `--apply` apenas para as ferramentas aprovadas. Quando há npm, o kit prefere um Node 22 no diretório privado do usuário e instala o CodeGraph 1.6.7 nesse escopo. Projetos continuam com suas próprias dependências. O kit não substitui silenciosamente uma instalação incompatível.

### 2. Cadastre o cliente e confira a preparação

A equipe pode fornecer uma [ficha JSON](../examples/consultoria/equipe.exemplo.json) com apelido, modo e origens Git. Substitua as URLs de exemplo. A ficha não recebe senhas, diretórios, comandos nem permissões. Sem indicar a pasta, o kit usa uma subpasta com o apelido no diretório atual para clientes novos e reutiliza o cadastro dos demais.

```sh
kit init --workspace equipe.json --root "/projetos/loja"
kit init --workspace equipe.json --root "/projetos/loja" --apply
kit prepare --client loja
```

Uma interrupção após salvar o cadastro permite retomar com `kit init --client loja --apply`. O kit confere cada origem e preserva arquivos editados. Com `kit prepare --workspace equipe.json --apply`, a primeira etapa termina com os clones disponíveis para inspeção. Autorize a configuração separadamente. Em caso de conflito entre pasta e cliente ativo, confira `kit environments` antes de selecionar o destino.

Também é possível informar as origens diretamente. As URLs abaixo são ilustrativas.

```sh
kit init --client loja --root "/projetos/loja" --repo api=https://github.com/equipe/api.git --repo web=https://github.com/equipe/web.git
kit init --client loja --root "/projetos/loja" --repo api=https://github.com/equipe/api.git --repo web=https://github.com/equipe/web.git --apply
kit guide --client loja
kit prepare --client loja
```

Use um cliente por pasta, um apelido por clone e nomes distintos para os serviços. São aceitas URLs GitHub ou Azure DevOps sem credenciais. Para um repositório local de teste use `--local` e um caminho absoluto. Se faltar acesso a uma das origens, libere o acesso e repita `kit init --client loja --apply`. A operação reutiliza clones com a origem esperada e preserva branches, commits e edições.

Confira a prévia, `kit.toml`, Compose, Dockerfiles, scripts e imagens. Depois de aprovar a configuração, execute o comando abaixo.

```sh
kit prepare --client loja --apply --trust
```

Para origens que você já conferiu, `prepare` também aceita `--root` e `--repo` no mesmo comando. `--provision` inclui a preparação das dependências básicas ausentes. Confira o plano antes de aplicar. Na preparação autorizada, o CodeGraph é instalado e sincronizado por padrão, inclusive com pilha existente. Use `--no-index` somente por dispensa explícita da política ou do cliente. Não use `--trust` automaticamente em clones novos. A confirmação é associada à configuração e aos manifestos controlados. Ela não audita todas as linhas que um script, imagem, hook ou dependência pode executar.

O kit verifica os arquivos gerenciados, inicia os serviços, aguarda a saúde, executa as sondas de comunicação declaradas e exige as tarefas de validação da política, por padrão `test`. O diagnóstico de ferramentas, sozinho, não comprova que o projeto está pronto.

| Estado da preparação | O que fazer |
|---|---|
| Pronto | Os requisitos verificados passaram. Consulte as portas e o resultado dos testes. |
| Parcial | Os requisitos passaram e há recursos opcionais pendentes. Confira os avisos antes de depender deles. |
| Bloqueado | Uma verificação obrigatória falhou ou ficou sem evidência. Corrija a causa e repita a operação. |

`--level guided`, `--level summary` e `--level direct` alteram o detalhamento. `--json` entrega dados para automação. Os códigos 0, 1 e 2 indicam respectivamente comando concluído ou prévia válida, tarefa reprovada e bloqueio ou erro de uso. Na automação, também confira `state`, `ready`, `validations` e `issues`. Um código 0 de uma prévia não atesta prontidão.

## Um dia típico

| Intenção | Comando |
|---|---|
| Conferir cliente ativo, serviços e consumo | `kit environments --details` |
| Selecionar o cliente sem mudar credenciais | `kit use loja --apply` |
| Pular ou retomar a orientação | `kit guide --client loja --skip --apply` ou `kit guide --client loja --resume --apply` |
| Iniciar e executar as verificações do projeto | `kit start --client loja --validate --apply` |
| Começar e conferir o contexto | `kit start --client loja --apply` e `kit resume --client loja` |
| Iniciar só a API e suas dependências | `kit up --service api --client loja --apply` |
| Acompanhar saúde e consumo | `kit status --client loja` e `kit stats --client loja` |
| Inspecionar as últimas linhas de log | `kit logs --client loja --service api` |
| Testar uma mudança | `kit quick --client loja --apply` e `kit test --client loja --apply` |
| Executar a tarefa de verificação do projeto | `kit check --client loja --apply` |
| Registrar um PR e uma decisão pendente | `kit remember --client loja --pr 42 --decision review --apply` |
| Conferir o CI no provedor autorizado | `kit resume --client loja --project api --pr 42 --refresh-ci` |
| Encerrar sem apagar volumes | `kit finish --client loja --apply` |

O estado local de PR é uma observação. Para consultar o provedor com `--refresh-ci`, use `gh` ou `az` já autenticados. Uma diferença de commit, edição local ou ausência de verificações impede interpretar o resultado remoto como aprovação local. O resumo acompanha um PR por ambiente. Em ambientes com vários repositórios, indique o projeto e o PR explicitamente. O kit não faz pull, push ou merge. A opção `down --idle-minutes N --apply` verifica a última observação local e se o trabalho está limpo. Não é um monitor de tráfego. Use somente após conferir se os serviços podem parar.

## Política e serviços

Parta do [exemplo sintético de quatro serviços](../examples/consultoria/kit.toml) e do [Compose complementar](../examples/consultoria/compose.yaml). O exemplo usa dados fictícios. Copie a pasta para um repositório Git de laboratório com uma referência base e origens próprias. Execute o cadastro contra esse repositório. As tarefas `quick` e `check` do exemplo são propositalmente pequenas.

```toml
[kit]
version = "2.1.1rc1"
mode = "docker"
language = "python"
source = "app"
forbid = "app.domain:app.ui"
tier = "recomendado"
agent = "both"
validation = ["test"]
base = "origin/main"
```

- Fixe a política após revisão da equipe. Os perfis são `essencial`, `recomendado` e `completo`. `tools` exige ferramentas adicionais e `hashes` associa caminhos relativos a SHA-256. `branch` restringe a branch de operação. Para habilitar a revisão em um projeto novo use `review = true` e confira a política gerada. `ci` requer `ref` aprovada. Não aponte para uma referência ainda não publicada.
- O plano lê um Compose local e complementos `[services.nome]`. Prefere uma imagem ou Dockerfile existente. Na ausência deles, `runtime = "python"` usa `requirements.txt` quando presente e `runtime = "node"` exige `package-lock.json` quando existe `package.json`. A geração ocorre em pasta temporária. O checkout original mantém Dockerfile e Compose. Estruturas complexas, interpolação, âncoras, segredos, redes externas e configurações privilegiadas exigem um perfil local compatível, indicado por `kit.compose`.
- Use `command`, `health`, `test`, `check`, `quick` e `smoke` em listas de argumentos. O kit usa `depends_on`, `port` e `host_port`. Prefira portas dinâmicas. Publicações ficam em 127.0.0.1. Configure limites com `cpus` e `mem_limit`. O banco do exemplo é privado, sem porta no host. A rede adicional para publicar aplicações pode permitir saída. Não habilite dados de produção. Docker não substitui isolamento por máquina quando a política do cliente o exige.
- Para depuração use `--mode hybrid` ou `--mode native` no cadastro e alinhe `kit.mode`. Em modo híbrido declare `native = true` no serviço do host e indique dependências Docker. A aplicação recebe, por exemplo, `KIT_API_8090=127.0.0.1:PORTA`. Para processos nativos, prepare o ambiente virtual e as dependências locais do projeto. Use `command` e `health` explícitos. O kit não deduz o procedimento de depuração de cada framework.
- Para mudanças no banco, declare `migrate` ou `seed` no serviço do banco e use `kit seed --service db --client loja --confirm loja --apply`. Confira o SQL antes de autorizar. Exija scripts idempotentes. A autorização vale apenas para o banco local do ambiente. Testes em Docker usam um projeto separado com volumes temporários e sem portas publicadas.
- Credenciais reais nunca devem entrar no Compose ou no Git. O controle de arquivos rastreados reconhece alguns formatos comuns. Não cobre todos os segredos. Logs e relatórios precisam de revisão antes de compartilhamento.

## Gates, revisão e CI

`quick`, `test` e `check` do comando `kit` executam tarefas declaradas pelo projeto. Para seleção por impacto use o `quality-gates quick --plan` existente no ambiente do projeto. Para a suíte completa, use `kit gates` ou o fluxo existente de `quality-gates` no CI. O benchmark continua separado da revisão diária.

A imagem de referência contém as dependências de gates para o exemplo Python. Acrescente as dependências específicas do seu projeto durante o build aprovado. Em uma pasta de build vazia, coloque apenas o wheel verificado da candidata e o [Dockerfile](../workstation/containers/Dockerfile).

```sh
docker build -t kit-gates:2.1.1rc1 .
kit gates --client loja --project api --apply --trust --output local.json
kit compare --input local.json --against ci.json --json
```

A imagem é resolvida localmente por ID. O container roda sem rede e recebe uma cópia somente de leitura do checkout, com histórico Git e arquivos não ignorados. Submódulos, links e alguns arquivos privados são recusados. A cópia ainda pode conter material sensível. Use somente uma imagem confiável e aprovada. `--image` escolhe outra imagem local. `--host` executa no próprio checkout e pode criar caches e relatórios dos testes. Escolha um arquivo novo fora do checkout para o resultado.

Compare o mesmo commit, base, versão, perfil e gates com a árvore limpa. Um gate omitido, uma falha ou um relatório de outro commit impede aprovação. As diferenças dos ambientes de execução ainda devem ser revisadas pela equipe.

Para revisar, guarde relatório e especificação em caminhos locais autorizados dentro do repositório. A prévia abaixo não envia dados. Somente com política aprovada, acrescente `--apply --allow-ai --trust` **antes** de `--`. A revisão usa o outro agente e segue as regras seletivas do projeto.

```sh
kit review --client loja --project api -- relatorio.json --author codex --risk normal --spec requisito.md
kit benchmark --client loja --project api --apply
```

## Manutenção e recuperação

1. Confira `kit doctor --client loja --json`. Se houver arquivo gerenciado ausente, consulte `kit repair --client loja`. Aplique com `--apply` e confira o novo diagnóstico. Para criar o índice use `kit install --index`. Para sincronizar um índice existente use `kit repair --index`. Em ambos os casos confira a prévia antes de aplicar.
2. Use `kit update` para os arquivos de projeto. Para mudar o perfil, confira `kit install`. Para atualizar o comando global, execute o instalador do novo pacote verificado com o mesmo destino. Imagens são atualizadas pela política do projeto, sem baixar versões novas automaticamente.
3. Para recuperar arquivos gerenciados use `kit rollback --client loja --apply`. Para remover os gerenciados pelo kit, examine `kit uninstall --client loja` e confirme com `--apply --confirm loja`. Um arquivo editado impede a reversão automática conflitante. A operação preserva os clones e os volumes.
4. Confira `kit clean --client loja` antes de parar e remover os containers do ambiente. A exclusão de volumes persistentes exige `kit env reset --client loja --apply --confirm loja`. Este comando apaga os dados locais do cliente indicado. Não o use para encerrar o dia.
5. Para restaurar o lançador e as skills da versão anterior, use `sh install.sh --action rollback` ou `.\install.ps1 -Action rollback`. Para retirar os atalhos gerenciados use `uninstall` no lugar de `rollback`. O cache de versões, backups, índices e dados locais permanecem para inspeção e recuperação. Se usou um prefixo, repita o mesmo prefixo.
