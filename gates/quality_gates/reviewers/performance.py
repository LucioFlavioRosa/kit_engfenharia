"""Consumo mensurável de recursos."""

from .specialist import specialist

PERFORMANCE = specialist(
    name="performance",
    responsibility="Verificar regressões no volume de consultas, processamento, memória e chamadas externas.",
    focus="""Escolha uma cardinalidade permitida. Conte chamadas, consultas, elementos materializados ou
iterações antes e depois. Considere lotes, cache, paginação, limites e avaliação preguiçosa. Para N+1,
identifique a operação repetida e o número de execuções com a entrada de exemplo. Compare com o orçamento
ou escala especificada e demonstre o acréscimo. Não invente latência, índices, custo financeiro ou uma
medição. Descarte micro-otimizações sem consequência comprovada.""",
)
