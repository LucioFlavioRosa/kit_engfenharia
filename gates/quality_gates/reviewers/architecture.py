"""Limites definidos em decisões de arquitetura."""

from .specialist import specialist

ARCHITECTURE = specialist(
    name="architecture",
    responsibility="Conferir responsabilidades, direção de dependências e limites definidos por ADRs.",
    kind="standard",
    diagnostics=True,
    focus="""Extraia de spec a decisão de arquitetura aplicável e suas exceções. Identifique origem, destino
e direção da dependência introduzida ou a responsabilidade transferida. Compare a relação permitida com o
import, chamada ou construção efetivamente adicionada. Distinga contrato de implementação e dependência de
teste de dependência de execução. Aponte um ciclo apenas quando todas as ligações estiverem demonstradas.
Não imponha uma arquitetura, biblioteca ou divisão de pastas por preferência.""",
)
