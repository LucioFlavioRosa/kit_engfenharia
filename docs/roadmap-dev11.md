# Estação de consultoria · etapas 66.8 a 66.14

O objetivo da dev11 é instalar o kit por conversa mesmo quando o computador já tem várias versões do Python. A distribuição mantém os gates em 2.1.0. Este ciclo não muda o protocolo de revisão nem autoriza troca do Python padrão da máquina.

## Evidência de origem

No ensaio da dev10 com Windows 11 x64, o ZIP universal de SHA-256 `b8795464b85a0325f30d7b2565bc98cbdac376494d916ec43780586120f1e416` veio da revisão [104df64](https://github.com/LucioFlavioRosa/kit_engfenharia/commit/104df6458dd1e6d29da6656b72592d2e4d463a35). Os dois resumos registraram 404 testes comuns aprovados, a jornada de dois repositórios e o índice. Com Python 3.12.10 passaram a instalação offline, os 17 testes Docker e a integração dos três componentes. Com Python 3.11.4 a prévia do instalador atingiu 300 segundos e impediu o início do Docker.

O inicializador `py` recebeu o seletor de versão separado em cinco caracteres. O primeiro deles, um hífen, pôde colocar o interpretador em espera por entrada. A verificação antiga do CI gerava apenas uma distribuição específica para o Python da máquina. A sequência que falhou dependia de o instalador universal tentar outra versão primeiro.

## Mudanças e verificação

| Etapa | Mudança | Critério de aceite |
| --- | --- | --- |
| 66.8 | Seletores de versão como lista explícita no PowerShell | `-3.12`, `-3.11` e `-3` chegam individualmente ao lançador, inclusive na chamada final. |
| 66.9 | Fechamento da entrada das sondagens e dos processos de validação | Um candidato que tenta ler o teclado encontra fim de entrada. |
| 66.10 | Limite de cinco segundos por sondagem, com tentativa da opção seguinte | O primeiro candidato pode travar e o próximo assumir. Uma falha de integridade interrompe a instalação. |
| 66.11 | Cenários com Python padrão incompatível, versões ausentes e múltiplos intérpretes | A regressão de PowerShell roda com lançadores controlados em POSIX. O instalador real roda também em Windows. |
| 66.12 | Montagem do ZIP universal e teste em duas instalações isoladas no CI | A mesma distribuição Windows instala, reinstala, valida as duas integrações, recusa uma wheel adulterada e preserva uma personalização na remoção. |
| 66.13 | Diagnóstico para o agente e evidências da etapa exata | `compatibility.installer` informa a etapa e, quando disponível, o motivo ou a versão efetivamente instalada. Não registrar logs brutos no resumo. |
| 66.14 | Homologação do pacote final na estação e experiência pelo Codex | Conferir as duas versões, Docker, índice, fluxo de três links e retomada. Registrar separadamente os resultados do Mac, do CI e da estação Windows. |

## Homologação de campo

O [guia de primeiro uso](../COMECE-AQUI.md) atende o analista. O laboratório usa o [verificador de homologação](../workstation/homologate.py) da mesma revisão e o ZIP interno sem extrair. O [ensaio de duas versões](../workstation/tests/ci_universal.py) aceita o pacote já montado por meio de `--bundle` e uma saída nova em `--report`. Esse ensaio restringe o PATH apenas dos processos filhos para comprovar que cada interpretador consegue assumir a instalação. A versão usada para conduzir o laboratório e a versão escolhida pelo instalador automático podem diferir quando ambas estão disponíveis.

Em cada rodada completa conferir o hash, a fase final, a instalação, o índice, a regressão sintética, a preservação dos dados e a comunicação entre três serviços por duas ligações. O plano de 25 casos em duas rodadas não executa modelos. A verificação de uma integração em disco não comprova a descoberta automática em uma sessão nova do aplicativo.

A [homologação de campo da dev11](resultado-dev11.md) passou nas duas versões do Python na estação Windows de origem. Consulte os [resultados e limites verificados](evidencias/dev11-windows.json) antes de preparar o piloto. A aprovação não inicia a janela de 30 dias.
