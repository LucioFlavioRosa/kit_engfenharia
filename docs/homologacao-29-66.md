# Homologação do piloto de consultoria

**Dev11** · A [homologação final no Windows](resultado-dev11.md) confirmou a correção de F1 e os cenários completos com Python 3.11 e 3.12. Veja o [roadmap 66.8 a 66.14](roadmap-dev11.md).

Consulte o [roadmap 66.1 a 66.7](roadmap-dev9.md) para os bloqueios do Windows na dev8 e os critérios de revalidação da dev9. O resumo parcial inclui a subetapa da compatibilidade e diferencia uma validação não executada de um teste reprovado.

**Windows 11 x64** · A [homologação da dev9](resultado-dev9.md) passou nos quatro cenários com Python 3.11.4. O [cenário completo com Python 3.12.10](resultado-dev9.md#ensaio-complementar) também passou com Docker Desktop e CodeGraph na mesma máquina.

**Base de referência da dev9** · `quality-gates 2.1.0` em `36ac387`, com o piloto separado `kit-consultoria 0.1.0.dev9`. O fluxo diário de revisão mantém a política da versão estável. A configuração aprovada pela equipe determina quais serviços e validações são necessários.

## O que muda para quem desenvolve

A equipe fornece as origens em uma [ficha de exemplo](../examples/consultoria/equipe.exemplo.json) e mantém a configuração de cada projeto em `kit.toml`. Na primeira vez, o consultor pode pedir ao Claude Code ou ao Codex que use a ficha aprovada para clonar e validar o ambiente. Os agentes compartilham a mesma [instrução de operação](../workstation/kit_local/SKILL.md). Consulte os [passos de instalação](ambientes.md).

```sh
kit init --workspace equipe.json --root "/projetos/loja" --apply
kit prepare --client loja
```

Depois de verificar as imagens, os scripts e a política do cliente, autorize a execução no próprio projeto.

```sh
kit prepare --client loja --apply --trust
kit start --client loja --validate --apply
kit finish --client loja --apply
```

No dia a dia basta iniciar e encerrar. Um projeto pode tornar a validação automática no início do expediente. No exemplo, o CodeGraph passa a ser obrigatório. Retire a linha `tools` se o projeto dispensar o índice.

```toml
[kit]
mode = "docker"
validation = ["test"]
validate_on_start = true
tools = ["codegraph"]
```

- **Dependências.** O plano de `kit prepare --client loja --provision` inclui ferramentas básicas ausentes e o CodeGraph quando obrigatório nos clones cadastrados. Para aplicar a instalação, combine `--provision` com `--apply` após autorizar o plano e as licenças. Agentes, login, credenciais e permissões continuam sob controle do usuário. A aprovação de comandos não inclui envio de código.
- **Retomada.** O kit registra a intenção antes do primeiro clone. Repita `kit init --client loja --apply` após uma interrupção. Origens divergentes, atalhos inseguros e conflito entre a pasta e o cliente ativo interrompem a operação. A ficha aceita somente o cliente, o modo, as origens e o número de esquema.
- **Prontidão.** A preparação valida configuração, saúde e tarefas obrigatórias. Em um conjunto de repositórios, cada aplicação precisa declarar as próprias tarefas. Uma falha mantém o diagnóstico disponível. Uma verificação seletiva não confirma a validação do conjunto. Use `kit status`, `kit doctor` e `kit resume` para conferir o que falta.
- **Mudanças de configuração.** O kit volta a exigir autorização quando a configuração monitorada muda. Para investigar personalizações, use a prévia de `kit repair`. A parada preserva os volumes. Reset, carga e migração continuam exigindo confirmação do cliente.

## Etapa 29 · Como medir os PRs por 30 dias

Escolha um repositório e fixe a data inicial UTC do ciclo. Para obter o universo de PRs, autorize uma leitura no provedor ou importe uma lista local. O exemplo usa a data fictícia de 1º de dezembro. Substitua-a pela data do piloto. Execute novamente a sincronização perto do encerramento para incluir os PRs abertos depois da primeira carga.

```sh
kit pilot sync --client loja --project api --remote --since 2026-12-01
kit pilot sync --client loja --project api --remote --since 2026-12-01 --apply
kit pilot report --client loja --project api --since 2026-12-01
```

O parâmetro `--remote` consulta o provedor inclusive na prévia. A CLI usa `gh` ou `az` autenticado e solicita número e data de abertura. O GitHub filtra a janela na origem. No Azure, o filtro de datas ocorre localmente. Se a consulta retornar mais de 500 linhas, o kit interrompe a carga. Use `--input lista.json` no lugar de `--remote` para uma lista completa fornecida pela equipe. Uma lista inválida é recusada por inteiro.

```json
[
  {"pr": 42, "day": "2026-12-04"},
  {"pr": 43, "day": "2026-12-05", "eligible": false}
]
```

Por padrão, um PR novo é elegível e entra como não revisado. A ressincronização corrige a data, preserva resultados, exclusões e amostras e não remove linhas ausentes do arquivo. Para ajustar elegibilidade depois da importação, use `kit pilot add` com o resultado correto. Para excluir, use `--ineligible --outcome missed`. Os identificadores ficam resumidos por hash no banco local de cada clone. Não compartilhe o banco nem a lista de números entre clientes. O hash não garante anonimato.

Com autorização para revisão real, informe `--pr 42` no comando `kit review`, antes do separador `--`. Use o número que corresponde à alteração revisada. Essa associação é informada pelo operador e não comprova que o commit foi enviado. O registro aproveita o relatório local. Não há chamada adicional de IA nem coleta de conversas do Claude ou do Codex. Simulações são excluídas. O piloto separa alertas, revisões sem alerta, dispensas, falhas e conclusões incertas. Uma tentativa incompleta não apaga uma revisão concluída.

A cobertura divide os PRs com alertas ou conclusão sem alerta pelos elegíveis cadastrados. A taxa de omissão mede a proporção de PRs examinados sem alerta nos quais uma pessoa encontrou pelo menos uma omissão. Examine a amostra antes de informar zero. Sem amostra a taxa fica indefinida. O histórico de execuções e os PRs possuem denominadores diferentes. Sem inventário completo, a cobertura retrata apenas os registros presentes.

```sh
kit pilot add --client loja --project api --pr 42 --outcome silent --omissions 1 --apply
```

## Etapas 65 e 66 · Ensaio com pessoas

Use um código de sessão aleatório e obtenha o consentimento da pessoa. Com a CLI instalada, inicie o cronômetro antes do clone. O tempo de instalação anterior à abertura desse cronômetro precisa ser medido separadamente. O primeiro `test` aprovado do ambiente inteiro é capturado uma vez. A marca de PR é manual e só deve ser informada quando o PR de teste for realmente aberto. Lembrar um PR antigo em `kit remember` não marca o cronômetro.

```sh
kit metrics start --client loja --session t01 --apply
kit metrics draft --client loja --session t01
kit metrics pr --client loja --session t01 --apply
kit metrics --client loja --session t01 --input observacao.json --apply
kit audit --client loja
```

Ao concluir, preencha os campos humanos de acordo com a observação. O exemplo é fictício. O kit inclui plataforma e tempos medidos e recusa valores divergentes. Para desistir, use `kit metrics cancel --client loja --session t01 --apply`. Para carregar uma sessão feita fora do kit, inclua a plataforma e os tempos conhecidos no formulário. Campos de tempo não observados ficam nulos. A variável opcional `KIT_METRICS=1` registra tempos agregados dos comandos aplicados, independentemente do cronômetro.

```json
{"agent":"codex","version":"candidate","first":true,"installed":true,"support":false,"scenario":"onboarding","verified":false}
```

Compare grupos equivalentes da experiência anterior e da candidata, por agente, sistema, cenário e primeiro uso. Inclua abandonos. Registre pedidos de ajuda, tempos de acesso, bloqueios, perda de trabalho, mistura de dados e falsos sinais de prontidão. A falta de tempos essenciais em qualquer sessão do grupo impede classificá-lo como comparável. Um evento crítico bloqueia a recomendação. Nenhuma métrica promove versão automaticamente.

## Evidência e aceite

| Etapas | O que o ensaio local cobre | O que ainda depende do ambiente ou da equipe |
|---|---|---|
| 29 | Importação transacional, registro vinculado, duplicidade, amostra, elegibilidade, estados incompletos e janela UTC | Leitura autenticada dos provedores, inventário completo, 30 dias e classificação humana |
| 30 a 34 | Diagnóstico, versões, prévia, distribuição por Python, instalação repetida, adulteração e remoção preservando edições | Máquinas corporativas limpas, direitos de instalação e canal de distribuição aprovado |
| 35 a 37 | Configuração, índice por projeto, saúde, testes, retomada e recusa de configuração alterada | Aceite dos perfis e dados permitidos por cada cliente |
| 38 a 46 | Docker, nativo, híbrido, isolamento de clientes, banco sintético, falha plantada e paridade dos gates | Licenças, imagens privadas, migrações específicas e CI dos projetos reais |
| 47 a 54 | Recuperação, reversão, comandos, perfis, ensaios automáticos de compatibilidade e duas jornadas pela CLI | Execução da matriz remota, novos agentes em máquina limpa e aceite por projeto |
| 55 a 59 | Ficha, skills, clonagem, retomada, conflito de destino, serviços e contexto por cliente | Permissões de repositórios privados e verificação remota do PR |
| 60 a 64 | Orientação, retomada, prevenção de erros e mensagens de recuperação | Verificar se pessoas novas entendem as orientações sem ajuda |
| 65 e 66 | Cronômetro local opcional, comparação de grupos, sinais críticos e recusa de evidência incompleta | Sessões com consultores, revisão de resultados e decisão humana |

## Como repetir a homologação

Use uma cópia nova do laboratório com os pacotes em `pacotes/`. O script `homologar.ps1` seleciona Python 3.12 ou 3.11, verifica o hash do ZIP interno e inicia um ambiente virtual temporário. O fluxo base exige Git e PowerShell 7 no Windows. A opção `-Docker` requer Docker local com Compose v2, containers Linux e Node 22 com npm/npx. O build pode baixar dependências e imagens. A opção `-Index` requer o CodeGraph 1.6.7 no PATH. Use apenas em equipamento autorizado. Não há publicação, login automatizado ou chamadas a modelos.

```powershell
pwsh -NoProfile -File .\homologar.ps1 -Docker
```

Sem Docker, omita `-Docker` e registre a cobertura parcial. A saída `resumo.json` indica as fases, as versões e as exclusões. Um teste pulado na execução comum pode aparecer como aprovado na seção Docker separada. Não some os totais. O teste do shim `codex.cmd` é obrigatório em Windows. Guarde o log detalhado somente na máquina. Para repetir no Mac com o pacote adequado, use `python3 -I workstation/homologate.py PACOTE.zip PASTA_NOVA --docker --index`.

A matriz de compatibilidade existente também executa a nova jornada em `workstation/tests/ci_compatibility.py`. O script Linux `workstation/tests/ci_container.sh` acrescenta o exercício de quatro serviços. Em uma cópia de desenvolvimento é possível gerar o pacote local com `python workstation/bundle.py PACOTE.zip` antes de usar o laboratório.
