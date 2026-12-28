# Revisão progressiva e custo dos especialistas

[Etapas 27.1 a 27.6](roadmap-v2-1.md) · 28/12/2026 · pacote local `2.1.0rc3`

**Decisão da auditoria — preservar o padrão.** Nos 13 casos novos, o generalista
encontrou os nove defeitos com 31 chamadas. A seleção automática fez 57 e a
progressiva fez 49. Os três modos acertaram os dois casos críticos e deixaram
os quatro controles sem alertas. Esse conjunto pequeno, sintético e com até
um defeito por caso não mede o risco de dispensar uma segunda opinião num
PR com vários problemas.

## O que muda para quem usa o kit

Por padrão nada muda. Os gates continuam independentes. Na revisão elegível,
sem listas de especialistas, só o generalista gera achados. Projetos que
autorizaram a seleção automática continuam com a seleção v2. A opção nova
não adiciona etapas manuais, nem executa ensaios no desenvolvimento diário.

Para experimentar no checkout da rc3, **apenas em ambiente autorizado**,
acrescente `progressive = true` à tabela existente de `quality-gates.toml`.
O exemplo pressupõe que esses perfis já foram aprovados.

```toml
[cross_review]
judge = true
auto_specialists = ["logic", "contracts", "security"]
progressive = true
```

Use a [prévia local](selecao-por-risco.md#prever-as-chamadas) com `--plan`.
A versão 3 mostra em `selection.conditional` o perfil que poderá ser
dispensado. A prévia conta o máximo de chamadas de geração. O relatório
ajusta `planned_calls` depois da decisão. A lista `calls` registra também
julgamentos e verificações. Para reverter, retire apenas `progressive` ou
use `false`. Versões anteriores exigem remover a chave.

### Quando economizar uma segunda opinião

1. Aplicar as mesmas regras de risco, permissões e indicação manual da v2.
   O risco da revisão continua sendo o do plano aprovado.
2. Considerar apenas uma substituição de linha no mesmo trecho, com especificação,
   Judge ligado e um único especialista automático ativo entre lógica, testes,
   desempenho, observabilidade e engenharia de IA. Manter o plano original com
   contestações, diagnósticos dos gates, dados mascarados no diff ou na
   especificação, ou deduplicação em observação. Sinais de segurança, integridade
   de dados, arquitetura ou contratos impedem o atalho, mesmo com o perfil fora
   da lista autorizada. O kit não ativa um perfil sem permissão.
3. Exigir um único achado funcional médio ou alto, sem referência a uma regra
   de gate e sem evidência mascarada. O Judge tem que confirmar o defeito e
   a leitura independente precisa reproduzir o resultado. Só então o módulo
   automático recebe `skipped` e o motivo `confirmed_general`.
4. Ausência de achados, rejeição, dúvida ou resultado crítico preservam a
   análise prevista. O voto antecipado vale apenas para aquela ocorrência
   na mesma revisão. Cada hipótese distinta continua com sua decisão.
   Uma falha do provedor deixa a revisão incompleta e sinaliza erro.

Uma mesma linha pode introduzir dois defeitos. Mesmo com essas salvaguardas,
uma confirmação não prova que o especialista só repetiria o generalista.
Por isso o modo permanece experimental.

## Como reproduzir a medição

Na raiz de uma cópia completa do kit, com Python 3.11 ou 3.12, execute os
comandos abaixo. O primeiro usa somente capturas locais. O segundo limita a
execução aos 112 casos históricos. Ambos deixam os projetos intactos.

```bash
python evals/progressive/compare.py
python evals/progressive/compare.py --history
```

O [comparador](../evals/progressive/compare.py) separa protocolos e valida
o conjunto de casos e as versões. Cada condição usa a mesma resposta para
uma requisição idêntica do mesmo caso, provedor e ocorrência. A segunda
revisão geral usa outra ocorrência sem ver a primeira. Um arquivo ausente
ou incompatível interrompe a reprodução. Os 27 casos da reserva entram
uma vez. Só há registros suficientes para os cinco modos nos 13 casos novos.

Os [13 cenários](../benchmarks/progressive/cases.json) incluem nove defeitos nos
nove domínios, entre eles autorização entre organizações e nova tentativa de
cobrança, e quatro controles. Foram registradas [89 respostas do Codex](../benchmarks/progressive/codex.json),
incluindo as comparações auxiliares para deduplicação. O Codex CLI
`0.180.0-alpha.5.1` atuou nos dois papéis em sessões independentes. O modelo
exato não foi informado pelo CLI. Os totais abaixo representam o trabalho
de cada configuração isolada. Somá-los contaria várias vezes as mesmas chamadas.

### Resultado dos 13 casos novos

| Estratégia | Defeitos | Alertas extras | Confirmações repetidas | Chamadas | Mediana por caso |
|---|---:|---:|---:|---:|---:|
| Generalista | 9/9 | 0 | 0 | 31 | 19,2 s |
| Automática | 9/9 | 0 | 9 | 57 | 34,7 s |
| Progressiva | 9/9 | 0 | 5 | 49 | 23,0 s |
| Duas revisões gerais independentes | 9/9 | 0 | 9 | 62 | 37,9 s |
| Progressiva com deduplicação semântica | 9/9 | 0 | 4 | 49 | 23,0 s |

Com a seleção progressiva, as chamadas caíram 14,0%, a mediana caiu 33,7% e as
repetições caíram 44,4%. Os tokens de entrada passaram de 548.809 para 471.091
e os de saída de 5.449 para 4.549. A deduplicação semântica eliminou mais uma
repetição sem reduzir o total de chamadas. Continua desligada por padrão.

### Comparação com o histórico

Cada linha compara automática → progressiva com o mesmo protocolo e risco
crítico. O total de defeitos confirmados e de extras foi igual nos dois modos
em cada amostra. As durações são medianas da soma dos tempos registrados por
caso. O tempo real de um PR depende também da máquina, da fila e dos provedores.

| Amostra | Protocolo | Defeitos | Extras | Chamadas | Repetições | Mediana por caso |
|---|---:|---:|---:|---:|---:|---:|
| Regressão, 46 casos | 1 | 20/24 | 0 | 167 → 134 | 13 → 2 | 18,0 → 16,4 s |
| Desenvolvimento, 27 casos | 1 | 18/23 | 1 | 136 → 124 | 12 → 10 | 36,5 → 29,6 s |
| Reserva conhecida, 27 casos | 2 | 23/23 | 4 | 140 → 132 | 21 → 17 | 34,4 → 32,0 s |
| Casos da rc1, 12 casos | 2 | 8/8 | 1 | 53 → 44 | 7 → 3 | 30,7 → 19,9 s |

Nos 12 casos da rc1, ambos os modos mantiveram precisão de 88,9%. O
generalista sozinho também atingiu 88,9% com 30 chamadas e 17,4 s.
As duas omissões críticas em desenvolvimento, `v2-052` e `v2-070`, já
existiam com a seleção automática no protocolo antigo. Não houve nova perda
de detecção frente ao automático em nenhuma amostra.

### Contribuição e critérios de decisão

O placar usa localização e termos do gabarito. Conta só uma confirmação
por defeito. As demais contam como repetições. Divide os acertos pelos
acertos mais os alertas extras para calcular precisão. O campo
`specialists` separa os achados adicionais frente ao generalista dos
exclusivos de um perfil frente a todos os outros, além de omissões entre
os casos em que o perfil foi chamado, alertas extras e consumo. O custo de
Judge e leitura independente fica separado em `by_role`.

Na seleção automática, apenas os registros do protocolo 1 mostraram ganhos
exclusivos de especialistas. Contratos encontrou `sample-09`, arquitetura
`sample-18`, desempenho `sample-22` e segurança `v2-056`. As duas amostras
do protocolo 2 e o piloto não mostraram contribuição exclusiva. Os dados
ainda não justificam retirar nenhum perfil.

A meta é reduzir chamadas em 30–40%, mediana em 25–40% e confirmações
repetidas em pelo menos 70%, sem diminuir a precisão, perder defeitos antes
encontrados, omitir críticos ou exigir novos passos diários. O campo
`audit.meets_targets` testa os mínimos numéricos por amostra. Falta de
denominador impede aprovação. **Nenhuma amostra cumpriu todos os mínimos.**
O resultado nunca altera políticas. Antes de reconsiderar o padrão, medir
outra amostra com mudanças maiores e múltiplos defeitos, validar ambos os
sentidos reais e conferir o impacto no uso diário.

### Verificações da implementação

No macOS, a suíte final, incluindo Docker, aprovou 1.148 testes. Apenas o
teste do resolvedor nativo do Windows ficou de fora. As oito verificações
locais do Promptfoo passaram. Em instalações limpas com Python 3.11 e 3.12
o wheel passou em `pip check` e em `ci_adoption.py`, e o relatório offline
foi idêntico. As três partições v2 e o comparativo de 39 casos da v2.1
reproduziram os relatórios anteriores byte a byte. A matriz de compatibilidade
inclui os novos testes offline, sem acionar serviços de IA.

## Validar com Claude e Codex

**Ensaio da rc3 concluído no Windows.** A execução real nos dois sentidos confirmou a necessidade de manter a política atual. A [análise da rc4](roadmap-refinamento.md) separa detecção e confirmação. Para validar o protocolo 4, use o [novo roteiro](validacao-rc4.md). Os comandos a seguir reproduzem o ensaio anterior com protocolo 3.

No Windows, extraia o kit em uma pasta sem código de clientes. No PowerShell
com ambos os CLIs autenticados, execute a partir da raiz extraída. Use uma
pasta de trabalho exclusiva. A execução real consome a cota dos dois
provedores e só deve ser iniciada com autorização para esse consumo.

```powershell
$env:PYTHONUTF8 = "1"
py -3.12 -m venv ..\venv-kit27
$python = "..\venv-kit27\Scripts\python.exe"
& $python -m pip install .\gates
& $python -m pip check
& $python -m pytest -q gates/tests/test_windows28.py gates/tests/test_progressive.py gates/tests/test_efficiency.py
& $python evals/progressive/compare.py --live cross --work ..\capturas-27 --save ..\resultado-27.json
```

Pare diante de falhas. O comando real verifica compatibilidade e autenticação
antes de enviar os exemplos. Em caso de interrupção, repita a última linha
com a mesma pasta e arquivo de saída ainda inexistente. O processo não
substitui resultado anterior. Mantenha as capturas em ambiente privado.

O arquivo final deve conter `codex_reviews_claude` (Codex revisa e Claude
julga) e `claude_reviews_codex` (Claude revisa e Codex julga), com 13 casos
por direção. Confira `providers_by_role`, as confirmações, os controles,
os inconclusivos, o consumo e `audit` de cada modo progressivo. Registre
as versões dos CLIs. Compartilhe apenas as métricas agregadas necessárias,
sem credenciais, saídas brutas ou arquivos do cliente.
