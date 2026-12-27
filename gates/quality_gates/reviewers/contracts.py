"""Compatibilidade de interfaces externas."""

from .specialist import specialist

CONTRACTS = specialist(
    name="contracts",
    responsibility="Verificar contratos de APIs, eventos e integrações para os consumidores declarados.",
    kind="contract",
    focus="""Identifique a direção da interface, a versão e um consumidor ainda suportado. Confira campos,
tipos, obrigatoriedade, ausência versus nulo, enumerações, unidades e códigos de retorno. Dê uma mensagem ou
entrada mínima permitida e a diferença observável na leitura ou escrita. Considere aliases, adaptadores,
opcionais e transições de versão explícitas. Uma mudança interna com a representação externa intacta ou uma
evolução autorizada para consumidores compatíveis não caracteriza quebra.""",
)
