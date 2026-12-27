"""Consistência das alterações persistidas."""

from .specialist import specialist

DATA_INTEGRITY = specialist(
    name="data_integrity",
    responsibility="Verificar transações, concorrência e idempotência das gravações.",
    focus="""Identifique a invariante persistente e o ponto de confirmação de cada escrita. Confira o estado
após falha intermediária e rollback. Para reentrega da mesma operação, acompanhe a chave de idempotência,
a deduplicação e o efeito final. Em concorrência, dê uma ordem concreta das leituras e escritas que perde
uma atualização ou duplica um efeito. Respeite garantias de atomicidade, restrições e isolamento declaradas.
Não presuma que uma garantia inexiste só porque está fora do trecho. Compare o estado final esperado e real.""",
)
