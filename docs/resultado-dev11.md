# Homologação final da dev11 no Windows

**Aprovada em 29/12/2026 no Windows 11 Pro x64**, com Python 3.11.4 e 3.12.10 na estação onde ocorreu o travamento F1. O laboratório usou o mesmo ZIP universal de `kit-consultoria 0.1.0.dev11` e `quality-gates 2.1.0` nas duas rodadas. A aprovação técnica permite preparar o piloto controlado. Os 30 dias de uso em projetos reais ainda precisam ser medidos.

[Revisão homologada 0023020](https://github.com/LucioFlavioRosa/kit_engfenharia/commit/0023020e6c8177c3c6c3fc9e91b698b562534be3) · [PR 65](https://github.com/LucioFlavioRosa/kit_engfenharia/pull/65) · [Resumos e hashes](evidencias/dev11-windows.json) · [Critérios das etapas 66.8 a 66.14](roadmap-dev11.md)

## Repetição do caso F1

O Windows encontrava primeiro o Python 3.11.4. O lançador original usava 3.14 por padrão e não localizava o 3.12 portátil. Mantida essa configuração, a prévia da dev10 ficou bloqueada até o encerramento pelo limite externo. A da dev11 terminou em **1,3 segundo** e deixou a pasta de destino vazia. O relatório do Claude Code registra instalação em 50,8 segundos e repetição em 3,2 segundos, com uma única versão no prefixo isolado. O analista não precisou digitar comandos, autorizar novas ferramentas ou fazer login.

## Rodadas completas

| Verificação | Python 3.11.4 | Python 3.12.10 |
| --- | --- | --- |
| Resultado e duração | Aprovada em 1.216,0 s | Aprovada em 1.086,8 s |
| Versão instalada no prefixo | 3.11.4 | 3.12.10 |
| Compatibilidade, incluindo o caso nativo de `codex.cmd` | 406 aprovados | 406 aprovados |
| Suíte Docker separada | 17 de 17 | 17 de 17 |
| Instalação offline, duas integrações e CodeGraph | Aprovados | Aprovados |
| Persistência após retomada e detecção da regressão | Aprovadas | Aprovadas |
| Três repositórios, três serviços e duas ligações | Aprovados | Aprovados |
| Chamadas a modelos pelo kit | 0 | 0 |

As duas rodadas terminaram com saída 0, `result=passed` e `phase=complete`. Os três casos reservados na suíte comum foram executados no Docker. As suítes compartilham testes, portanto seus totais não devem ser somados. A jornada de dois projetos exercitou 22 operações e cinco bloqueios esperados. Os 25 casos em duas rodadas foram apenas planejados, sem medir o desempenho de revisores de IA.

## Rastreabilidade e limites

Foram conferidos o ZIP de homologação, o instalador interno, as 366 entradas do manifesto e os 364 arquivos rastreados na revisão. O [registro de evidências](evidencias/dev11-windows.json) inclui os três JSONs de resultados e os hashes dos arquivos recebidos. As observações de uso e os tempos de instalação vêm do relatório de campo. Logs brutos, credenciais e arquivos pessoais ficam fora do repositório.

O Claude Code conduziu o ensaio com projetos sintéticos e ferramentas já disponíveis. Os arquivos de integração do Codex foram conferidos no Windows. Não se testaram uma sessão nova do Codex nessa máquina, a instalação do Python por WinGet, uma estação corporativa limpa ou a integração autenticada com o Painel Reputacional.

A equipe informou que nenhum processo, contêiner, volume ou rede de teste ficou ativo. A desinstalação preserva o cache de versões conforme o [guia de ambientes](ambientes.md). O laboratório removeu os prefixos temporários no fim do ensaio.
