# Registro de implementação e homologação das etapas 28 a 66

**Dev11** · A [homologação final no Windows](resultado-dev11.md) confirmou a correção de F1 e os cenários completos com Python 3.11 e 3.12. Veja o [roadmap 66.8 a 66.14](roadmap-dev11.md).

**Histórico da dev9 sobre a 2.1.0.** A [homologação no Windows](resultado-dev9.md) passou nos quatro cenários com Python 3.11.4 e no cenário completo com Python 3.12.10, Docker Desktop e CodeGraph. Consulte o [roadmap de estabilização 66.1 a 66.7](roadmap-dev9.md), a [matriz atual de automação e homologação](homologacao-29-66.md) e o [guia de uso](ambientes.md). Os registros abaixo são históricos.

**Situação na preparação da 2.1.0.** O [ensaio do Windows e o CI da rc7](resultado-rc7.md) passaram. A [avaliação real dos revisores](resultado-rc6.md) foi reproduzida sem novas chamadas. O pacote de ambientes `kit-consultoria 0.1.0.dev7` usa `quality-gates 2.1.0` e continua em piloto. Permanecem abertas as medições de uso em projetos autorizados e a avaliação com consultores em máquinas novas. A aprovação técnica da rc7 não encerra esses testes de uso.

As tabelas a seguir registram a situação nas datas dos ensaios anteriores. Consulte as [notas da versão](versao-2.1.0.md) e o [guia atual do consultor](ambientes.md) para a distribuição em preparação.

## Escopo e rastreabilidade

**Integração local de 28/12/2026.** A branch `integracao/etapa-27-ambientes`
une o piloto em `e34dccb` à [revisão progressiva](revisao-progressiva.md)
em `23d7978`. Apenas nesta integração, `kit-consultoria 0.1.0.dev2` exige
`quality-gates 2.1.0rc3`. O exemplo de consultoria segue a mesma versão.
A revisão progressiva permanece opcional e desligada. A matriz preserva
os testes do instalador e acrescenta as verificações offline da etapa 27.
As referências e os artefatos anteriores da rc2 abaixo são históricos.

O teste de instalação conjunta passou em macOS com Python 3.12, incluindo
`pip check`, adoção fora da árvore, instalação repetida, recusa de pacote
adulterado e preservação de arquivo personalizado na remoção. Os testes de
compatibilidade locais passaram em 224 casos. Os 17 testes da execução
com Docker passaram, incluindo os três cenários que a execução anterior
pulou. Esses cenários verificam isolamento de dois clientes, ambiente
híbrido e paridade dos gates entre o host e o container. Os dois totais
têm casos em comum. Restam o resolvedor nativo do Windows e a avaliação
com os dois provedores reais.

| Entrega | Referência local | Conteúdo |
|---|---|---|
| Etapa 28 | `feat/etapa-28-rc2` em `6ab50d4` | A [candidata](roadmap-v2-1.md) corrige os quatro achados no código. A Action está fixada em `b7fd918`. |
| Etapas 29 a 66 | `feat/ambientes-e-adocao`, sobre a candidata | Registro do piloto e projetos em `2b6cb34`, instalador em `08f7d14`, plano de serviços em `059b356`, manutenção em `7e5130a`, operação e testes em `aaa80fd`, ajustes de caminhos no Windows em `86cde2d` e limpeza de imagens temporárias em `63a78f3`. |
| Estável | `v2.0.0`, `v2` em `b408aa2` | A linha de produção não recebeu o piloto. `main` continua em `98ccc0c`. |

O [guia do consultor](ambientes.md) descreve a interface, os limites e a recuperação. Os estados abaixo diferenciam software exercitado localmente, integração parcial e evidência ambiental ou humana ausente.

| Etapa | Resultado demonstrado | O que ainda falta |
|---|---|---|
| 28 | O diagnóstico e a chamada usam o mesmo executável. A leitura cega associa os resultados às entradas. O plano de impacto informa a regra e o diagnóstico confere as opções exigidas. | Shim real no Windows, exemplo original sanitizado, controle sem defeito e dois sentidos com Claude e Codex autenticados usando a rc2 intacta. |
| 29 | Registro local por PR, atualização idempotente, amostra de PRs sem alerta e histórico de revisão em janela de 30 dias. | Registrar todos os elegíveis, inclusive os não revisados. Observar 30 dias autorizados. |
| 30–31 | Pré-voo por plataforma, arquitetura, versões, capacidade, permissões, Docker, ferramentas e login opcional. | Medir em máquina limpa, inclusive Windows. Repetir com quem nunca usou o kit. |
| 32–34 | Prévia e instalação assistida, isolamento do pacote e runtimes, scripts de shell e PowerShell e geração de ZIP com manifesto SHA-256. A recusa e a retomada do gerenciador foram simuladas. | Validar instalações administrativas, primeiro uso sem Python ou Node e versões disponíveis em cada catálogo. Definir origem oficial e autenticação da distribuição. |
| 35–37 | Perfis, origens, skills, MCP, diagnóstico, CodeGraph, prévia e preparação que exige saúde e testes declarados. | Repetir a revisão cruzada autenticada, validar configurações personalizadas e observar o primeiro uso por consultores. |
| 38–40 | Verificação do contexto Docker local. Leitura de um subconjunto de Compose, inferência limitada de aplicações, Dockerfile temporário e plano por dependências. | Confirmar licenças, arquiteturas e projetos de clientes. Compose com interpolação, redes externas, âncoras ou segredos requer perfil de desenvolvimento próprio. |
| 41–43 | Docker por padrão. Execução nativa, híbrida e com dois clientes, portas dinâmicas, teste HTTP, ordem de inicialização e colisão de portas sem encerrar o outro serviço. | Exercitar recarga e depuradores de cada stack e a troca em máquina Windows. |
| 44–45 | PostgreSQL local, carga sintética repetível, teste de persistência e projetos descartáveis. Gates em container sem rede conferidos no mesmo commit do host. | Homologar migrations de cada produto em bases sintéticas. Confirmar runtimes e dependências privadas em imagens aprovadas. |
| 46 | Comparador de relatórios, matriz GitHub Actions e exemplo de [Azure Pipelines](../examples/consultoria/azure-ambientes.yml). | Executar os pipelines externos em commit autorizado. A comparação local com Docker ainda não mede o CI hospedado. |
| 47–49 | Reinstalação e rollback do comando global e das skills. Diário de alterações por clone. Retomada de interrupção, reparo, detecção de edição e reversão. | Repetir a migração real v0, v1 e v2 com projetos representativos. O cache e os backups são preservados na remoção. |
| 50 | Consumo por container, memória do processo nativo, limites no Compose, parada solicitada por tempo sem observação e confirmação para volumes. | Medir CPU, RAM e disco sob carga. A verificação de tempo parado não mede requisições nem cria um agendador. |
| 51–52 | CLI, JSON, níveis de orientação e skill compartilhada. Seis intenções avaliadas com o Codex em uma chamada. | Testar a descoberta e a execução completa pelos dois agentes, a partir de pasta vazia, em instalações reais. |
| 53–54 | Matriz de testes preparada para três sistemas. Ensaios locais em macOS e container Linux. Auditoria e roteiro de piloto. | Conferir os executores hospedados, instalação limpa, dispositivos adicionais e critérios institucionais. |
| 55–56 | Instalação da skill nas duas pastas de usuário. Clones múltiplos, origem, bloqueio parcial, reuso e retomada. | Exercitar URL real autorizada com SSO, VPN e políticas GitHub e Azure. Não foram enviados códigos de clientes. |
| 57–59 | Seleção por cliente, início, encerramento, resumo e reconciliação com Git. Leitura de PR por CLI com validação do commit. | Confirmar integrações remotas. Respostas de CI testadas por simulação. Um PR por ambiente no resumo atual. |
| 60–64 | Orientação retomável, mensagens, confirmação específica, detecção de credencial fictícia, bloqueio por branch, versão ou hash. Três níveis com as mesmas permissões. | Repetir com duas máquinas físicas, política aprovada e participantes. O teste de divergência usou dois clones locais. |
| 65 | Contagens, tempos, amostra, apoio, recuperação, falsos bloqueios, satisfação e eventos impeditivos, por grupo. | Obter observações humanas comparáveis e confirmar critérios de aceite. Não há ganho de produtividade comprovado. |
| 66 | Roteiro, formulário de observação e classificação de risco. O relatório nunca autoriza a liberação automaticamente. | Executar o estudo com pessoas novas e repetir os cenários afetados após os ajustes. |

## Arquivos locais para avaliação

O diretório `dist/piloto-2.1.0rc2/` na cópia de trabalho da entrega contém os artefatos abaixo e os relatórios sintéticos. São arquivos de avaliação local, fora do controle de versão. Para construir novamente, use os passos de laboratório. As somas identificam esta construção.

| Arquivo | SHA-256 |
|---|---|
| `quality_gates-2.1.0rc2-py3-none-any.whl` | `6cfe602cd3a6fb2e605fbdcbc4d71bbc278e127c150519d7ee09c71899890d3d` |
| `kit-consultoria-macos-arm64-py312.zip` | `d07637fe81ef8b9be0bfe4a8b6778a1ee7f620f0dc002ac1cac8f1cae42824f0` |

O ZIP é específico para macOS ARM64 com Python 3.12. O wheel isolado contém somente o pacote de gates e requer as dependências declaradas. A conferência comparou os 77 arquivos internos do wheel autônomo e do wheel do ZIP, as 25 rodas do manifesto, os arquivos do módulo de ambientes e os instaladores.

## Evidência local

- A suíte de gates da candidata passou em 1.106 testes no macOS. O shim nativo depende de Windows e foi pulado. O [registro da etapa 28](roadmap-v2-1.md) separa a evidência do modelo, os controles sintéticos e os dados recebidos do Windows.
- O laboratório usou macOS ARM64, Python 3.12.8, Node 22.24.0, Git 2.50.1, CodeGraph 1.6.7, Docker Engine 20.10.13 e Compose 2.3.3. O diagnóstico autenticado encontrou Codex 0.180.0 ativo e Claude Code 2.1.358 com login pendente. A versão declarada pelo CLI não constitui requisito mínimo.
- No macOS, os 122 testes da suíte de ambientes passaram com Docker local e a imagem dos gates. No Linux ARM64 em container, 119 testes passaram e três foram pulados por exigirem Docker do host. A suíte no Mac inclui esses três casos. Não se devem somar as duas plataformas como se fossem testes diferentes.
- Os testes do instalador cobriram prefixo com acento e espaço, repetição, troca de versão e restauração das skills, rejeição de um wheel adulterado, preservação de arquivo customizado e desinstalação. Não houve instalação no perfil pessoal do operador.
- Com a mesma base sintética `9596e5eb` e a mesma alteração de uma linha em `77a419e3`, os pacotes 0.7.14, 2.0.0 e 2.1.0rc2 em três ambientes separados passaram nos sete gates TypeScript com Node 22.24.0. O Vitest registrou 100% de cobertura das linhas alteradas. O checkout ficou limpo nos três casos. Não se pode extrapolar esse resultado para o frontend original do cliente.
- Os ambientes sintéticos usaram Python 3.12, TypeScript com Node 22, worker e PostgreSQL 17. O ensaio verificou portas distintas, comunicação real, carga repetida, falha intencional no Python com controle Node aprovado, persistência e desligamento independente. Um segundo ensaio verificou um worker nativo acessando a porta dinâmica de um serviço gerado em Docker.
- O Compose 2.3.3 deixou tags de imagem em cache mesmo após encerrar os containers de teste. A limpeza passou a conferir o rótulo de propriedade do build e o nome exato da tag. O teste de integração agora verifica a ausência dessas tags depois de encerrar o ambiente híbrido.
- No teste de paridade o mesmo commit foi verificado em cópias separadas no host e em container sem rede. Depois a alteração de uma multiplicação fez o gate falhar. Os serviços de CI externos não participaram.
- O Promptfoo executou três casos de associação de resultados, cinco da referência v2.1 e sete verificações textuais da skill. O Codex autenticado também escolheu corretamente os seis subcomandos a partir de pedidos sintéticos. A avaliação de intenção não executou ferramentas.
- O pacote do piloto indicou estado **parcial** no perfil sem Claude. Os requisitos de serviços e testes passaram. A indisponibilidade opcional permaneceu visível.

### Como reproduzir no laboratório

Use um ambiente Python isolado com Node 22 e Docker local. A construção da imagem baixa dependências públicas. O ensaio tem dados sintéticos e remove apenas os recursos de teste.

```sh
python -m pip install ./gates ./workstation
python -m pip check
python -m pytest -q gates/tests workstation/tests
sh workstation/tests/ci_container.sh
python workstation/bundle.py kit.zip
python workstation/tests/ci_bundle.py kit.zip
```

O primeiro pytest roda os casos comuns. Para incluir a regressão Docker do núcleo, defina `KIT_DOCKER_TESTS=1` e disponibilize as imagens de referência. A suíte de ambientes em Docker também usa `KIT_TEST_IMAGE`. O script `ci_container.sh` monta essa imagem e habilita as duas variáveis para os testes de runtime e de gates. Confira a [matriz](../.github/workflows/compatibility.yml). Os testes de regras escritos para Promptfoo ficam em [evals/v21](../evals/v21) e [evals/ambientes](../evals/ambientes). O caminho com modelos reais exige autorização e sessão ativa.

## Medição de qualidade em 30 dias

Defina o início da janela UTC, o que é um PR elegível e como selecionar aleatoriamente a amostra de PRs silenciosos. Registre um número por repositório, incluindo os elegíveis que ficaram sem revisão. Repetir a entrada atualiza o mesmo PR. O número é resumido por hash no banco local. Não publique esse banco. Substitua os números e a data abaixo por valores do piloto autorizado.

```sh
kit pilot add --client loja --project api --pr 42 --outcome alerts --apply
kit pilot add --client loja --project api --pr 43 --outcome silent --omissions 0 --apply
kit pilot add --client loja --project api --pr 44 --outcome missed --apply
kit pilot add --client loja --project api --pr 45 --outcome failed --apply
kit pilot report --client loja --project api --since 2026-12-01 --json
```

Use `--day AAAA-MM-DD` ao retroagir uma observação. Use `--ineligible` com `missed` para uma exclusão prevista na política. Omitir `--omissions` significa que o caso silencioso ainda não foi examinado. `--omissions 0` requer exame concluído. `coverage` usa os elegíveis como denominador. `omission_rate` considera apenas os silenciosos examinados e mede a fração com ao menos uma omissão. `reviews` consulta o histórico do kit na mesma janela, com denominadores próprios. Sem registro completo de reviews e feedback, utilidade, resolução e custo permanecem inconclusivos. Uma janela cronológica completa não garante uma amostra completa.

## Estudo de usabilidade e decisão

1. Selecione voluntários novos no kit e projetos de laboratório com acessos equivalentes. Separe fluxo anterior e candidato, agente, plataforma, cenário e primeiro uso. Não use dados de cliente.
2. Dê apenas o objetivo e as URLs. Observe instalação, clone, preparação, leitura do diagnóstico e primeiro teste aprovado. Cronometre separadamente downloads, interrupções e acessos.
3. Peça uma mudança simples, uma correção de defeito e a recuperação de uma falha reversível. Registre pedidos de ajuda, intervenções, decisões e bloqueios indevidos após conferência.
4. Confira os gates, a interpretação da revisão e o primeiro PR em rascunho em um repositório explicitamente autorizado. Encerre e retome o ambiente. Verifique a preservação do trabalho e a separação dos clientes.
5. Pergunte “Quão fácil foi concluir a tarefa?” e “Onde você ficou em dúvida?”. Conserve apenas a nota de 1 a 5 e a categoria. Repita cenários alterados com novos participantes.

Salve uma observação por sessão em JSON. O exemplo é fictício e não deve ser importado como evidência real. Em `installed` registre apenas sucesso na primeira tentativa. Use `recovered_installs` para sucesso posterior e `verified` após conferência humana. `null` indica tempo desconhecido. Tempos de teste e de PR partem do início do roteiro.

```json
{
  "agent": "codex", "platform": "macos", "version": "candidate",
  "scenario": "onboarding", "first": true, "installed": false,
  "recovered_installs": 1, "support": true, "help_at": "services",
  "difficulty": "config", "rating": 4, "verified": true,
  "pr_s": null, "first_test_s": 480, "download_s": 75,
  "configuration_errors": 1, "interventions": 1, "logins": 1,
  "repairable": 1, "recovered": 1, "checked_blocks": 1,
  "false_blocks": 0, "lost_work": 0, "mixed_data": 0, "false_ready": 0
}
```

```sh
kit metrics --client loja --session ensaio-001 --input sessao.json --apply
kit metrics --client loja --json
kit audit --client loja --json
```

Os dados permanecem no computador. O histórico de durações de comandos é opcional com `KIT_METRICS=1`. O formulário aceita categorias controladas e rejeita texto livre. O identificador anônimo evita duplicação. Não use nomes, e-mails ou IDs pessoais. O relatório geral de auditoria contém contexto técnico local. Para compartilhar com a gestão, extraia somente os agregados sem identificadores.

O resultado é `insufficient` quando faltam observações comparáveis, `blocked` se um participante perdeu trabalho, misturou dados de clientes ou recebeu falsa indicação de prontidão, e `manual_review` quando cabe avaliação humana. Antes de liberar, confira amostra, tarefas, diferenças de ambiente, falhas e repetições. Nenhum resultado autoriza publicação.
