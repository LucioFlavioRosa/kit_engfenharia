"""Evidência operacional de eventos e falhas."""

from .specialist import specialist

OBSERVABILITY = specialist(
    name="observability",
    responsibility="Verificar a emissão e a correlação de logs, métricas e traces exigidos.",
    focus="""Siga uma execução concreta de sucesso, falha ou cancelamento. Confira qual evento, identificador
de correlação, estado do span, contador ou unidade deveria ser emitido, quantas vezes e em que condição.
Mostre o sinal ausente, duplicado ou enganoso e o impacto no diagnóstico. Considere instrumentação automática
e convenções de agregação declaradas. Só aponte cardinalidade excessiva com dimensão variável e limite
demonstrado. Não recomende logs genéricos, nem exponha conteúdo privado.""",
)
