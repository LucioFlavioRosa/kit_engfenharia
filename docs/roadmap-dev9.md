# Homologação da estação de consultoria · etapas 66.1 a 66.7

**Objetivo** — corrigir os bloqueios de Windows da dev8 sem mudar a revisão diária do `quality-gates 2.1.0`. A candidata da estação é `kit-consultoria 0.1.0.dev9`. A aprovação de campo continua separada do CI e da publicação.

## Origem

No Windows 11 x64 com Python 3.11.4 a dev8 passou na jornada básica (361 testes, três casos Docker separados, 22 comandos em dois repositórios). Com índice obrigatório a consulta passou de cinco segundos em três de doze medições. A jornada falhou quatro vezes. Na cópia de diagnóstico com 30 segundos passou três vezes. Sem índice, o Docker aprovou 15 de 17 testes. Repassar `ProgramFiles` permitiu localizar o Compose 5.7.0. Os três resumos referem-se ao pacote interno de Python 3.11. O ZIP externo daquele ensaio confere com a referência do commit `e67ff56`, SHA-256 `217d7f9bcb08628debaf84aeeaec1988493d5ee686eedbafd2b9f7ab43ac7b84`.

## Entregas e critérios de aceite

| Etapa | Entrega | Como conferir |
|---|---|---|
| 66.1 | Separar o prazo da consulta de prontidão do índice do prazo das revisões | Resposta válida após cinco segundos é aceita. Expiração ou índice inválido bloqueia quando obrigatório. Preservar a verificação do repositório e do commit. |
| 66.2 | Permitir que Docker Desktop encontre o Compose | Repassar apenas o diretório necessário no Windows. Recusar destinos remotos e não herdar variáveis arbitrárias. |
| 66.3 | Explicar o bloqueio na CLI e no resumo do laboratório | Distinguir índice lento, desatualizado ou indisponível. Registrar a etapa antes de executar e diferenciar teste ausente de reprovação. O resumo compartilhável omite logs, caminhos e credenciais. |
| 66.4 | Testar regressões sem depender de lentidão real | Simular atraso, expiração e ambiente filtrado. Provar que os controles de confiança continuam ativos. |
| 66.5 | Ampliar a matriz do GitHub | Exercitar o índice real no Windows e os testes de regressão na matriz, manter Docker real no Linux e repetir Docker Desktop no laboratório Windows. |
| 66.6 | Repetir a homologação no Mac | Validar pacotes instalados com Python 3.11 e 3.12, executar a jornada indexada três vezes, conferir quatro serviços, isolamento, persistência, falha plantada e recuperação. |
| 66.7 | Preparar o laboratório Windows x64 | Gerar pacotes offline para 3.11 e 3.12, conferir hashes e dependências, fornecer roteiro e referência externa do ZIP. |

## Decisão

Em 29/12/2026, a [homologação técnica da dev9 no Windows](resultado-dev9.md) foi concluída na máquina de referência. Passaram os quatro cenários com Python 3.11.4 e o cenário completo com Python 3.12.10, Docker Desktop e CodeGraph. Os dois bloqueios da dev8 foram encerrados nessa configuração. Os [cinco resumos](evidencias/dev9-windows.json) confirmam a fase final e a execução de todas as opções solicitadas.

O laboratório validou o plano de 25 casos sem chamadas de IA. A avaliação com novos consultores em máquinas corporativas limpas, a medição de 30 dias e a validação com provedores autenticados continuam no [plano de adoção](homologacao-29-66.md).
