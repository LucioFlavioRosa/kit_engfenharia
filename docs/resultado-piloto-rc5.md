# Candidata 0.1.0rc5 • validação no Mac

[Roadmap](roadmap-piloto-rc5.md) · [Roteiro do Windows](homologar-piloto-rc5-windows.md) · [Versão por link](https://github.com/LucioFlavioRosa/kit_engfenharia/tree/kit-consultoria-v0.1.0rc5)

O pacote do piloto usa quality-gates 2.1.1rc1. As correções no núcleo também chegam à Action reutilizável desta revisão, fixada pelo SHA. As versões estáveis não mudaram. Testes realizados em projetos sintéticos no macOS arm64, sem código de cliente ou chamadas de revisão por IA.

| Ensaio | Resultado |
| --- | --- |
| Estação de trabalho | 411 testes aprovados na primeira rodada e mais um caso de regressão de CRLF incluído e aprovado depois. A suíte inclui execução com PostgreSQL e Azurite descartáveis em série e em paralelo e bloqueio do módulo pulado. |
| Gates completos em Python 3.12.8 e Node 22 | 1.244 aprovações e um pulo exclusivo do Windows. Inclui os cenários Docker. |
| Cobertura, comandos e evidências em Python 3.11.6 | 33 verificações focadas aprovadas na rodada de correção. |
| Paridade por caso | Mesmos 38 casos aprovados. Dois processos levaram 31,96 s e um processo 46,24 s. Uma medição local, sem promessa para outra máquina. |
| Node sem instalação no PATH | Nova pasta privada com acento. O kit verificou a distribuição 22.24.0, npm e npx 10.9.9 e reutilizou o runtime em nova verificação. |
| Atualização pelos fontes | RC4 → prévia da RC5 em PowerShell → RC5 → retorno à RC4 → RC5. Lançador e integrações conferidos em pasta com espaço e acento. |
| Distribuição universal | Instalação em prefixo descartável com Python 3.11.6 e 3.12.8. Duas integrações em cada uma. |
| PowerShell 7 e shell do Mac | Seleção, tempo limite, candidato ausente e pacote divergente em laboratório. O PowerShell 5.1 requer Windows. |
| Playwright | Front em subpasta sem executor, com lockfile LF e depois CRLF. O kit preparou a cópia, executou um teste HTTP local com Chrome, sem pulos ou instabilidade, e preservou o clone original. |
| CodeGraph 1.6.7 | Criou o índice e reutilizou sem mudanças. Após pull, edição local e troca de branch com conteúdo diferente, a rotina de preparação atualizou o índice e confirmou seu estado. |
| Jornada com três links | Três clones, três serviços, índices, validação e encerramento em 13 operações da estação, sem chamadas de IA. |
| Docker existente | Em Compose na raiz e na pasta integrada, as verificações passaram, uma divergência induzida bloqueou a confirmação e os serviços do projeto foram preservados. |

## Como interpretar a evidência

O kit verifica a atualidade do grafo na preparação. Não instala um monitor contínuo ou hooks Git para sincronização. Se o cálculo de impacto precisar de um índice que não esteja confiável, o modo rápido recorre à validação completa. Ao retomar o trabalho com novos commits, o assistente deve verificar o índice antes de depender dele.

O ensaio sintético não homologa a infraestrutura, a autenticação corporativa ou os testes de um projeto consumidor específico. A homologação nativa da estação do analista continua pendente. Uma configuração explícita de versão do projeto permanece obrigatória.
