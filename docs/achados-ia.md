# Achados de IA no relatório de qualidade

O relatório v1 aceita um bloco opcional `ai_review`, com versão própria. A revisão
fica separada de `gates[].findings` e preserva os status dos gates e o código de saída.
O comando `quality-gates --report-json` continua sem chamar modelos de IA.

| Conteúdo do relatório | Interpretação |
|---|---|
| Sem `ai_review` | Sem revisão registrada, inclusive em relatórios antigos. |
| `ai_review` com `findings: []` | Revisão concluída sem achados. |
| `ai_review` com achados | Um registro por problema apontado. |

## Escrever e ler em Python

O produtor anexa a revisão ao objeto `Report` antes da gravação. Este exemplo usa
um relatório novo e um achado fictício.

```python
import json
from pathlib import Path

from quality_gates.ai_review import AIReview, Finding, read_ai_review
from quality_gates.report import Report

item = Finding(
    finding_id="REV-1",
    reviewer="correctness",
    category="correctness:state",
    severity="high",
    file="src/orders.py",
    line=42,
    evidence="Um pedido cancelado pode voltar ao estado de envio.",
    suggestion="Verifique o estado antes de iniciar o envio.",
)
report = Report(ai_review=AIReview(findings=(item,)))
path = Path("exemplo-revisao.json")
report.write(path, 0)
review = read_ai_review(json.loads(path.read_text(encoding="utf-8")))
assert review == report.ai_review
```

## Contrato do bloco v1

O bloco contém `schema_version` igual a 1 e a lista `findings`. Cada achado
inclui `source` igual a `ai`, preenchido pelo kit. Os campos abaixo são obrigatórios.

| Campo | Regra |
|---|---|
| `finding_id` | Identificador opaco e único na revisão. O produtor deve reutilizá-lo ao atualizar o mesmo achado. |
| `reviewer`, `category` | Nome do revisor e categoria do problema. |
| `severity` | `low`, `medium`, `high` ou `critical`. |
| `evidence` | Texto que descreve o comportamento observado. |

Campos opcionais ausentes são omitidos na escrita. Zero e respostas negativas são preservados.

| Campo | Regra |
|---|---|
| `file`, `line`, `column` | Linha exige arquivo e coluna exige linha. Ambas começam em 1. |
| `confidence` | Número finito entre 0 e 1. Omitir quando a confiança não tiver sido calibrada. |
| `introduced_by_change` | Booleano que indica se a alteração introduziu o problema. |
| `suggestion` | Correção proposta. |
| `decision` | Parecer do avaliador entre `confirmed`, `rejected` e `inconclusive`. Omitir antes da avaliação. |
| `feedback` | Objeto com booleanos independentes e opcionais `useful`, `false_positive`, `duplicate` e `addressed`. Ausência significa resposta desconhecida. |

Use `Feedback(useful=False)` do módulo `quality_gates.ai_review` para registrar uma
avaliação negativa sem inferir se o problema foi resolvido.

O leitor verifica a versão do relatório e valida apenas a extensão. Retorna `None`
quando o bloco está ausente e levanta `ValueError` para versões incompatíveis ou
achados inválidos. A escrita aplica a sanitização de credenciais e comandos de CI
do kit aos textos livres. Se a sanitização alterar o identificador, a escrita falha
antes de substituir o arquivo para evitar perda de identidade.
