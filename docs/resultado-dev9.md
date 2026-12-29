# Homologação da dev9 no Windows

**Aprovada no Windows 11 x64 com Python 3.11.4 em 29/12/2026.** As quatro execuções terminaram com `result=passed`, `phase=complete` e nenhuma chamada de IA. Os dois bloqueios da dev8 não reapareceram na máquina de referência. A validação local de Python 3.12 com Docker Desktop continua pendente.

O laboratório usou projetos sintéticos, `kit-consultoria 0.1.0.dev9` e `quality-gates 2.1.0` do commit [e0a3232](https://github.com/LucioFlavioRosa/kit_engfenharia/commit/e0a3232f1a52dfd22540b4c97b67673108295fb1). O SHA-256 externo confere com o pacote distribuído. Os 351 arquivos rastreados conferem com o commit. Os hashes dos dois pacotes internos conferem com o manifesto. As quatro execuções usaram o mesmo pacote de Python 3.11.

[Resumos dos quatro cenários e hashes](evidencias/dev9-windows.json) · [Roadmap 66.1 a 66.7](roadmap-dev9.md) · [Procedimento](homologacao-29-66.md)

## Matriz executada

O ensaio usou PowerShell 7.7.1, Git 2.47.1, Node 22.24.0, CodeGraph 1.6.7, Docker Desktop com engine 29.9.3 em modo Linux e Compose 5.7.0. O auxiliar de distribuição `Matriz-Windows.ps1` chamou a [rotina de homologação](../homologar.ps1) com as quatro combinações.

| Cenário | Índice | Docker | Duração |
|---|---|---|---|
| Básico | Dispensado | Dispensado | 502,3 s |
| Índice | Aprovado | Dispensado | 517,1 s |
| Docker | Dispensado | 17/17 aprovados | 1.044,6 s |
| Completo | Aprovado | 17/17 aprovados | 967,6 s |

Cada execução aprovou 386 testes de compatibilidade e reservou três para a suíte Docker. Esses três foram executados nos dois cenários com Docker. Os resultados das suítes se sobrepõem. Os 50 min 31,6 s acumulados correspondem à matriz de homologação com quatro instalações.

- **Índice obrigatório** — as duas jornadas com CodeGraph passaram. A instalação offline e a jornada de 22 comandos em dois projetos passaram nos quatro cenários, incluindo os cinco bloqueios intencionais.
- **Docker Compose** — os dois testes que falharam na dev8 passaram, incluindo isolamento entre clientes e modo híbrido. A jornada de 11 comandos com quatro serviços confirmou persistência e detecção da regressão plantada nas duas execuções.
- **Verificações nativas** — o relatório confirma o resolvedor de `codex.cmd`, pastas com acentos, restauração e instalação repetida. O laboratório informou que não restaram contêineres, volumes ou redes do ensaio.
- **Revisão** — o protocolo diário continuou em 3. A matriz conferiu o plano de 25 casos em duas rodadas no protocolo 4, sem executar os modelos.

## Ensaio complementar

O Python 3.12 não estava instalado na máquina. A [jornada com índice do Windows 3.12 no CI](https://github.com/LucioFlavioRosa/kit_engfenharia/actions/runs/52541061673/job/162558690590) passou. O CI executou Docker em Linux. Para confirmar a combinação local com 3.12, use o ZIP Windows original da dev9 em pasta nova e rode apenas o cenário completo com Python 3.12 x64 e venv.

```powershell
pwsh -NoProfile -File .\homologar.ps1 -PythonVersion 3.12 -Docker -Index
```

Conferir a versão efetiva do Python, o hash de `kit-3.12.zip`, o índice, os 17 testes Docker e a jornada com quatro serviços. Preservar o primeiro resultado e compartilhar apenas o resumo sanitizado. A aprovação desta matriz não decide o merge nem substitui a avaliação de adoção em campo.
