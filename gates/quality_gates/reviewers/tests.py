"""Força das asserções e comportamentos cobertos."""

from .specialist import specialist

TESTS = specialist(
    name="tests",
    responsibility="Verificar se os testes exercitam o comportamento exigido e detectam resultados incorretos.",
    diagnostics=True,
    focus="""Escolha um comportamento obrigatório e uma implementação incorreta mínima que o teste deveria
rejeitar. Verifique entrada, preparação, ação, asserções, exceções, mocks e espera de resultados assíncronos.
Mostre por que um teste enfraquecido passaria com aquele comportamento errado. Para cobertura ausente exija
uma obrigação explícita e evidência do conjunto pertinente de testes. A ausência de um arquivo no diff,
sozinha, não comprova lacuna. Aceite asserções equivalentes e refatorações que preservem a proteção.""",
)
