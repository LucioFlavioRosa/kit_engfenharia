"""Efeitos locais limitados à pasta indicada ou ao estado privado do usuário."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
from contextlib import contextmanager
from pathlib import Path


class Blocked(ValueError):
    """Falha com instruções que podem ser exibidas sem imprimir os argumentos."""


def home() -> Path:
    root = Path(
        os.environ.get("KIT_HOME", str(Path.home() / ".kit-engenharia"))
    ).expanduser()
    if not root.is_absolute() or root.is_symlink() or root == Path(root.anchor):
        raise Blocked("Use uma pasta absoluta exclusiva do kit, sem atalhos.")
    return root.resolve()


def name(value: str) -> str:
    if (
        not isinstance(value, str)
        or not re.fullmatch("[a-z][a-z0-9-]{0,39}", value)
        or set(value.split("-"))
        & {"production", "prod", "producao", "con", "nul", "aux", "prn"}
        or re.fullmatch("(com|lpt)[0-9]", value)
    ):
        raise Blocked(
            "Use um identificador local de até 40 caracteres com letras minúsculas, números e hífens. Produção é proibida."
        )
    return value


def contained(root: Path, *parts: str) -> Path:
    p = root
    for part in parts:
        if (
            not part
            or Path(part).anchor
            or ":" in part
            or "\\" in part
            or ".." in Path(part).parts
        ):
            raise Blocked("Destino inválido. Use um caminho dentro do ambiente.")
        for segment in Path(part).parts:
            p = p / segment
            if p.is_symlink() or not p.resolve().is_relative_to(root.resolve()):
                raise Blocked(
                    "O destino aponta para fora do ambiente. Confira os atalhos."
                )
    return p


def load(path: Path, default=None):
    if not path.exists():
        return default
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 2_000_000:
        raise Blocked("Metadados inválidos. Confira o arquivo local do kit.")
    try:
        return json.loads(path.read_bytes())
    except (ValueError, UnicodeError) as exc:
        raise Blocked(
            "Não foi possível ler o estado local. Restaure uma cópia antes de prosseguir."
        ) from exc


def write(path: Path, data):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if path.is_symlink():
        raise Blocked("Não é seguro substituir um link.")
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        f.write(
            data
            if isinstance(data, bytes)
            else (
                json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
            ).encode()
        )
    try:
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


@contextmanager
def exclusive():
    """Lock do sistema operacional. Um processo morto não deixa bloqueio permanente."""
    root = home()
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    with contained(root, "operations.lock").open("a+b") as fh:
        try:
            if os.name == "nt":
                import msvcrt

                fh.seek(0)
                msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise Blocked(
                "Outra operação do kit está ativa. Aguarde a conclusão."
            ) from exc
        yield


def run(args, *, cwd=None, timeout=45, env=None, check=True, reason=None):
    tool = shutil.which(args[0], path=env.get("PATH") if env is not None else None)
    if not tool:
        raise Blocked(
            "Ferramenta ausente no PATH. Execute kit doctor e confira as dependências."
        )
    try:
        result = subprocess.run(
            [tool, *args[1:]],
            cwd=cwd,
            timeout=timeout,
            shell=False,
            check=False,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            env=env,
        )
    except subprocess.TimeoutExpired as exc:
        raise Blocked(
            "Tempo de execução excedido. Confira os serviços e repita a operação."
        ) from exc
    if check and result.returncode:
        raise Blocked(
            reason
            or "Falha na ferramenta local. Confira o ambiente e execute kit doctor."
        )
    return result


@contextmanager
def workspace(prefix="kt-"):
    """Use uma raiz curta em Windows sem alterar TEMP ou habilitar caminhos longos."""
    base = None
    if os.name == "nt":
        options = [Path(tempfile.gettempdir()), Path.home()]
        base = min(
            (p for p in options if p.is_dir() and os.access(p, os.W_OK)),
            key=lambda p: len(str(p)),
            default=None,
        )
        if not base or len(str(base)) + len(prefix) > 100:
            raise Blocked(
                "Use uma pasta temporária curta para concluir a preparação no Windows."
            )
    try:
        with tempfile.TemporaryDirectory(prefix=prefix, dir=base) as temp:
            yield Path(temp).resolve()
    except OSError as exc:
        if getattr(exc, "winerror", None) == 206:
            raise Blocked(
                "Caminho longo no Windows. Retome em uma pasta de trabalho mais curta."
            ) from exc
        raise
