# Homologação da dev9 no Windows

**Aprovada em 29/12/2026 no Windows 11 x64.** A máquina de referência passou nos quatro cenários com Python 3.11.4 e no cenário completo com Python 3.12.10. Os dois problemas da dev8, na consulta ao CodeGraph e na localização do Docker Compose, não reapareceram. As cinco execuções terminaram com `result=passed`, `phase=complete` e zero chamadas de IA.

O laboratório usou projetos sintéticos, `kit-consultoria 0.1.0.dev9` e `quality-gates 2.1.0` do commit [e0a3232](https://github.com/LucioFlavioRosa/kit_engfenharia/commit/e0a3232f1a52dfd22540b4c97b67673108295fb1). A conferência do ZIP distribuído confirmou o SHA-256 externo, os 351 arquivos rastreados pelo Git e os hashes dos dois pacotes internos, com 26 distribuições Python em cada um. Cada resumo identifica o pacote da versão efetivamente usada.

[Cinco resumos e hashes](evidencias/dev9-windows.json) · [Roadmap 66.1 a 66.7](roadmap-dev9.md) · [Procedimento](homologacao-29-66.md)

## Matriz executada

O ambiente tinha PowerShell 7.7.1, Git 2.47.1, Node 22.24.0, CodeGraph 1.6.7, Docker Desktop com engine 29.9.3 em modo Linux e Compose 5.7.0. O auxiliar de distribuição `Matriz-Windows.ps1` chamou a [rotina de homologação](../homologar.ps1) nas quatro combinações de Python 3.11.4. Em Python 3.12.10, o laboratório repetiu somente o cenário completo.

| Python | Cenário | Índice | Docker | Duração |
|---|---|---|---|---|
| 3.11.4 | Básico | Dispensado | Dispensado | 502,3 s |
| 3.11.4 | Índice | Aprovado | Dispensado | 517,1 s |
| 3.11.4 | Docker | Dispensado | 17/17 aprovados | 1.044,6 s |
| 3.11.4 | Completo | Aprovado | 17/17 aprovados | 967,6 s |
| 3.12.10 | Completo | Aprovado | 17/17 aprovados | 1.292,6 s |

Cada execução aprovou 386 testes de compatibilidade e reservou três para a suíte Docker. Os três casos passaram em cada ensaio com Docker. As suítes têm testes em comum e seus totais não devem ser somados.

- **Instalação e índice** — a instalação offline e a jornada de 22 comandos em dois projetos passaram nas cinco execuções, com os cinco bloqueios previstos em cada jornada. O CodeGraph passou nas três execuções que exigiam o índice.
- **Docker Compose** — passaram os testes de isolamento entre clientes e de modo híbrido que falharam na dev8. Nas três execuções com Docker, a jornada de 11 comandos com quatro serviços confirmou persistência e detecção da regressão plantada.
- **Verificações nativas** — o laboratório confirmou a resolução de `codex.cmd` em ambas as versões do Python. Ao final, informou que não restaram contêineres, volumes ou redes dos ensaios.
- **Revisão** — o protocolo diário continuou em 3. O laboratório conferiu o plano de 25 casos em duas rodadas no protocolo 4, sem executar os modelos.

## Ensaio complementar

O laboratório extraiu o mesmo ZIP em uma pasta nova e usou Python 3.12.10 x64 isolado, sem alterar a instalação padrão do Windows. A execução terminou com código de saída 0. O hash do resumo coincide com o de `pacotes/kit-3.12.zip` no manifesto.

```powershell
pwsh -NoProfile -File .\homologar.ps1 -PythonVersion 3.12 -Docker -Index
```

Os dois resumos completos diferem apenas na versão do Python, no hash do pacote e na duração. A execução com 3.12 levou 5 min 25 s a mais (33,6%). Com uma execução completa por versão, não é possível atribuir essa diferença ao Python. Os tempos incluem instalação e testes de laboratório.

A homologação técnica local está concluída. O [piloto de adoção](homologacao-29-66.md) ainda prevê validação com provedores autenticados, máquinas corporativas limpas, sessões com novos consultores e 30 dias de observação de PRs.
