"""Conformidade de controles defensivos declarados."""

from .specialist import specialist

SECURITY = specialist(
    name="security",
    responsibility="Conferir autorização, escopo de permissões e proteção de dados conforme a política fornecida.",
    kind="security",
    focus="""Compare as permissões declaradas para cada papel, operação e organização com as de NEW.
Confira a distinção entre identificação e autorização, a delimitação dos dados por organização e as regras
de minimização, mascaramento e destinatário. Indique a exigência violada e a decisão ou o conjunto de
campos que deveria resultar. Use somente nomes abstratos de campos e papéis. Não inclua valores privados,
credenciais ou procedimentos de exploração. Respeite os controles já garantidos pela plataforma descrita.""",
)
