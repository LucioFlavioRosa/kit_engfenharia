# Homologação da v2.1.0rc7

**Decisão.** A etapa 28.18 passou no Mac, no Windows e na matriz do PR. O commit de implementação `fcce6fde4f865a3b80db6951c65c79d635eff13c` contém `quality-gates 2.1.0rc7` e `kit-consultoria 0.1.0.dev6`. Os testes da [preparação da 2.1.0](versao-2.1.0.md) têm registro próprio.

[Roadmap das etapas 28.12 a 28.18](roadmap-rc7.md) · [Roteiro do Windows](validacao-rc7.md) · [Benchmark anterior](resultado-rc6.md)

## O que foi corrigido

| Achado de Windows | Correção e evidência local |
|---|---|
| F3. O JSON de `kit doctor` continha o byte ANSI de “não consultada”. | A CLI escreve os bytes em UTF-8 e o lançador Windows pede o modo UTF-8 ao Python isolado. Testes com CP1252, CP850, ASCII e UTF-8 cobriram sucesso e bloqueio. O ensaio oficial continua usando `json.loads` diretamente sobre os bytes. |
| F1. O mesmo caminho com e sem `.git` era tratado como a mesma origem. | A equivalência de sufixo ficou restrita a endereços remotos aceitos pelo cadastro. Testes distinguem origens locais, unidades, caixa e barras em Windows e POSIX. O cadastro normal já recusava o exemplo POSIX sem unidade no Windows. O relatório anterior não constatou nenhum clone incorreto em projeto real. |
| F2. A pasta do perfil com acentos interferia no teste de atualização. | O ciclo de vida usa o perfil padrão com acentos. O prefixo explícito e a recusa de `KIT_HOME` arbitrário com caracteres não ASCII no lançador Windows têm testes próprios. Mantivemos a proteção contra um arquivo de comando com caminho ilegível. |
| B1. A máquina tinha Windows PowerShell 5.1 e o ensaio dependia de `pwsh`. | O script orienta usar PowerShell 7 antes da instalação. O ensaio informa como disponibilizar o executável portátil quando ele estiver ausente. A versão 7.7.1 foi executada no Mac. A condição de versão antiga foi simulada e há um passo para o 5.1 real no CI Windows. |

Na primeira distribuição para 3.11, o Mac também tinha Python 3.12 e o instalador selecionou a versão incompatível. O ZIP offline agora inclui `python-version.txt`. Repetimos a montagem e a instalação com as duas versões. Um teste adicional verifica que uma versão divergente ou um marcador inválido interrompe a operação antes da instalação.

## Resultados do Mac

| Verificação | Resultado |
|---|---|
| Gates completos com Python 3.12 | 1.220 aprovados e um teste exclusivo do Windows pulado. |
| Novos testes de compatibilidade | 43 aprovados, incluídos na matriz final. |
| Matriz final em Python 3.11.6 | 340 aprovados e quatro pulados, incluindo o teste de Windows e os três testes opcionais de Docker. Pacote offline aprovado. |
| Matriz final em Python 3.12.8, em fontes extraídos | 340 aprovados e os mesmos quatro pulados. Pacote offline aprovado. |
| Docker em Python 3.12 | Os três testes opcionais passaram em execução separada com a imagem local, incluindo dois clientes e a detecção de regressão. Essa execução coletou 343 testes antes da última regressão sobre a versão do Python. Foram 342 aprovados e um pulo de Windows. |
| Distribuição macOS arm64 | Os instaladores `install.sh` e `install.ps1` passaram com as versões 3.11 e 3.12. O pacote de 3.12 também passou pelo ensaio original da rc6 no Mac. |
| Ciclo de vida com Python 3.12 | Instalação da rc6, atualização para rc7, reinstalação, reversão para rc6 e remoção do comando em pasta acentuada. O diagnóstico permaneceu legível em cada versão e a personalização foi preservada. A adulteração simulada foi recusada pelo ensaio do pacote. |

Os totais se sobrepõem. A matriz final tem 344 testes, incluindo os 43 novos. No Windows, se apenas as três verificações opcionais de Docker forem puladas, o resultado esperado é de 341 aprovados. O roteiro rejeita um teste nativo de `codex.cmd` ausente, com falha ou pulado no Windows.

## Revisão e custo

A rc7 preserva o protocolo 3 de uso diário. O plano e a reprodução dos 25 casos, em duas rodadas, duas direções e cinco modos, coincidiram com a rc6. As 877 chamadas registradas são da execução anterior. A rc7 fez **zero chamadas adicionais**. O conjunto histórico de 125 casos também foi reproduzido sem mudança. A reprodução preserva a referência de 114 confirmações em 116 oportunidades no automático. Ela não mede a qualidade em casos inéditos.

## Homologação no Windows em 28/12/2026

O ensaio oficial foi concluído com código zero em Windows, Python 3.11.4, Node 22.24.0, Git 2.47.1.windows.2 e PowerShell 7.7.1 portátil. O ZIP do commit `0b6ac2cb7eab4b3e3610cc0e914090f8659abf8e` corresponde ao SHA-256 conferido no Mac. O [registro sanitizado](evidencias/rc7-windows.json) inclui o hash, o resumo e o plano de referência. O plano coincide integralmente com o do Mac.

| Critério | Evidência da execução nativa |
|---|---|
| Suíte | 344 coletados, 341 aprovados, zero falhas e três testes opcionais de Docker pulados por falta das imagens de prova. |
| Compatibilidade | Passaram o resolvedor nativo de `codex.cmd` e os 43 testes da rc7. A comparação de origens e o uso de perfil acentuado passaram sem adaptações. |
| Pacote offline | O construtor e o ZIP usaram Python 3.11. O leitor original aceitou o JSON de `kit.cmd`. O ensaio verificou repetição, rejeição de adulteração, preservação da versão ativa e da personalização. |
| Revisão | Protocolo 3 no uso diário. O plano experimental não iniciou chamadas aos modelos. |

As falhas F1, F2 e F3 da rc6 não voltaram a ocorrer nesse ambiente. O relatório de Windows registra o resultado individual dos testes. O XML, os logs e o pacote gerado ficaram no laboratório de origem.

## Matriz hospedada

O [PR #62](https://github.com/LucioFlavioRosa/kit_engfenharia/pull/62) passou nas 11 verificações para a revisão `b7fba54268832bd1386406f66377c2bff108f250`. A diferença em relação aos fontes homologados no Windows está restrita à documentação e às evidências. O [registro do CI](evidencias/ci-rc7.json) identifica cada execução.

| Execução | Resultado |
|---|---|
| [CI do kit](https://github.com/LucioFlavioRosa/kit_engfenharia/actions/runs/52429998700) | Sete verificações aprovadas. A suíte teve 1.220 aprovações e uma exclusão por plataforma. Passaram a validação dos workflows, os dois empacotamentos e os três cenários da Action em consumidores. |
| [Compatibilidade](https://github.com/LucioFlavioRosa/kit_engfenharia/actions/runs/52429998774) | Os quatro pacotes offline passaram. Windows com Python 3.11 e 3.12 teve 341 aprovações e três exclusões de Docker em cada execução. macOS e Linux com Python 3.12 tiveram 340 aprovações e quatro exclusões por plataforma ou Docker em cada execução. |
| Docker no Linux | Os 17 testes da execução separada passaram. A execução de Docker no Windows continua fora desta evidência. |

Os conjuntos têm testes em comum. Os totais indicam o resultado de cada ambiente e não devem ser somados.
