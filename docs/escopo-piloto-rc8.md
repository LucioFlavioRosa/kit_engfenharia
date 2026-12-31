# Estação 0.1.0rc8 · escopo da avaliação

**A decisão de publicação continua bloqueada.** O ensaio local usa os gates 2.1.1rc2. O resultado descreve uma pilha de teste descartável. A disponibilidade permanente para o consultor e a paridade com o CI do consumidor exigem evidências próprias.

## Referência e método

| Etapa | Entrega verificável | Limite |
|---|---|---|
| 66.75.1 e 66.75.2 | [Comparação Mac e Windows](resultado-piloto-rc7-comparativo.md) e regressões em `tests/test_pilot8.py`. Na repetição local da RC7, a prévia com build recusou pnpm, a prévia sem build recusou Compose e a qualificação omitiu a receita do front. Os cinco testes iniciais falharam antes das correções. | A primeira tentativa de clone precisou retomar o acesso Git. Resultados de desenvolvimento são auxiliares. |
| 66.75.3 a 66.75.5 | Matriz abaixo, cenários sintéticos em `tests/test_generalization.py` e teste de bloqueios simultâneos com ordem invertida. | Descoberta e execução são provas distintas. |
| 66.75.6 e 66.75.7 | `workstation/trial.py` usa o pacote instalado, valida o conteúdo contra o checkout limpo, recebe os links, cria cadastro único, compara prévias, registra decisão, tempo, intervenções e inventários. | O parâmetro de canal testa a mesma CLI. A conversa real em cada assistente é uma prova adicional. |
| 66.75.8 e 66.95 | Dez critérios do [roadmap](roadmap-piloto-rc8.md), revisão única, verificação documental e [roteiro pré-tag](homologar-piloto-rc8-windows.md). | A verificação documental não autoriza automaticamente uma publicação. A assinatura e o aceite do mantenedor são externos. |
| 66.76 a 66.78 | `discovery.py` classifica componentes, entradas, guias, ambientes, serviços e referências de CI. | O texto de um guia não fornece comandos executáveis. Monorepo ambíguo precisa de diretório declarado. |
| 66.79 e 66.80 | Ordenação, ciclos, arquivos, revisão e relações de build. Um contrato opcional `kit.dependencies.toml` com seção `[requires.apelido]`, `commit` completo e `files` relativos declara um vínculo verificável. | Sem contrato não há prova de compatibilidade de esquema entre repositórios. Um nome de pasta semelhante não justifica trocar a origem. |
| 66.81 e 66.82 | Plano por cliente e identificação de conteúdo fora do repositório. A execução usa snapshots do Git e caminhos relativos conferidos. | Caminhos externos desconhecidos exigem revisão. |
| 66.83 a 66.85 | Compose de ensaio gerado, rede interna exclusiva, portas dinâmicas locais por encaminhador, scripts de instalação JS desabilitados e versões verificadas. Qualificação sem rede separada da opção integrada. | PostgreSQL e Azurite locais. Filas e provedores externos não são simulados por aproximação. |
| 66.86 a 66.89 | Aplicação lexical dos arquivos SQL declarados na montagem de inicialização, interrupção no primeiro erro, conferência de tabelas e testes, perfis sintéticos, imagens nativas e valores locais efêmeros. | Lacunas e prefixos repetidos são registrados. A presença de tabelas não prova todas as colunas. Sem contrato não há carga de dados de negócio. |
| 66.90 a 66.92 | Diagnóstico compartilhado, recuperação de imagens por receita e identidade, evidência JUnit e continuidade de componentes independentes. | Falha de coleta, serviço obrigatório ausente ou teste sem prova mantém o resultado incompleto. |
| 66.93 e 66.94 | Verificação de saúde, GETs sem parâmetros de caminho pelo contrato da instância e Playwright em snapshot. O plano é refeito antes do reúso. As aprovações não são reutilizadas. | Login externo, rotas não elegíveis, uso real e efeitos de negócio não são certificados. Caches de imagens ficam locais. O navegador instalado não é removido. |

## Matriz fixada antes da decisão da candidata

| Casos | Escopo de teste | Critério |
|---|---|---|
| 01 a 04 | Python, Node, React npm e pnpm | Descoberta, manifesto, receita ou recusa explícita. |
| 05 e 06 | Subdiretórios e monorepo | Descobrir caminho único, bloquear ambiguidades. |
| 07 a 10 | Serviços, Redis, Compose completo e parcial | Identificar funções. Aceitar somente a receita conhecida. Redis e fila sem receita de execução permanecem parciais. |
| 11 e 12 | Worker e motor | Reconhecer o ciclo de vida e não executar o job. |
| 13 a 16 | Sem política, revisão incompatível, pilha existente e múltiplas causas | Exigir comprovação, preservar a pilha e listar bloqueios independentes. |
| 17 · Portal | Dupla ASGI e Vite, projeto aninhado, pnpm, PostgreSQL 17, Azurite, dois perfis. Elegível. | Clones limpos, suítes integrais, índices, SQL, tipos, build, rotas, Playwright e descarte. |
| 18 · CAPEX | Três componentes, motor sob demanda, dependências externas. Diagnóstico. | Expor as limitações sem iniciar o motor, escolher outra branch ou aprovar parcialmente. |
| 19 · Painel Reputacional | Segundo consumidor. npm na raiz, PostgreSQL 18, API simulada no Playwright. Elegível para a medição. | Sem prova de conexão real ou política suficiente, manter o bloqueio e contar a tentativa no denominador. |
| 20 · Reservado | Arquitetura desconhecida durante o desenvolvimento. | Registrar expectativa antes dos testes. A recusa justificada não conta como prontidão. |

A plataforma alvo é Docker local Linux em ARM64 ou AMD64 nativos, Compose v2, Git, Python 3.11 ou 3.12 e Node 22 para o piloto. Não há certificação automática de toda combinação. No Mac sem Edge, a cópia de ensaio registra o uso do Chrome quando o projeto configura Edge. O Windows precisa testar o Edge. A taxa de preparação usa a primeira decisão por consumidor, sistema, canal e revisão do kit. Com amostra vazia o percentual é indefinido.

Dados dos projetos, arquivos de ambiente e logs brutos ficam fora do Git. Os resultados devem acompanhar o SHA testado em artefato separado, sem modificar a revisão aprovada.

## Conferência antes de qualquer tag

O responsável prepara, em pasta externa, um par `NOME.json` e `NOME.evidence` para cada chave em `workstation/trial.py` (`CHECKS`). O JSON inclui `commit` com SHA completo, `passed` booleano e `digest` com SHA-256 do arquivo de evidência sanitizado. Rodar `python workstation/check_release.py PASTA` na revisão candidata. A saída 2 impede liberação. A saída 0 habilita a revisão do conteúdo pelo responsável e a conferência de assinatura. Não há alteração de proteção remota ou criação de tag por esse verificador.

## Casos adicionais surgidos no Mac

O controle anterior ao aceite encontrou três comportamentos que precisam ficar visíveis em toda repetição.

- A verificação de mídia deve aceitar planilhas XLSX e CSV declarados na resposta OpenAPI. Uma rota com HTTP 200 e tipo diferente do contrato continua com divergência.
- Para API com limites declarados por usuário, o ensaio espaça as requisições no encaminhador privado. Não altera o limite no servidor e não repete escritas.
- O inventário do navegador enumera variáveis de fixtures encontradas nos specs. A suíte que solicita `REPRO_BANCO` requer confirmação do acesso ao Docker e roda também em outra pilha com banco exclusivo. A execução geral continua íntegra. No Portal, a sugestão do cenário CA-457 requer um ativo sintético previamente cadastrado e vínculo de varredura. O kit não fabrica identificadores de negócio e não concede dispensa por falta dessa carga. Os cenários exclusivos não podem ser somados aos contadores gerais como novos casos distintos.
