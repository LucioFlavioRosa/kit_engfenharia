"""Pecas compartilhadas pelo nucleo e pelos modulos de linguagem."""
from __future__ import annotations

import os
import re
import shlex
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path, PurePath
from types import ModuleType

CONFIG_FILE = "quality-gates.toml"

# Resultado de um gate: (status, linhas de detalhe).
Result = tuple[str, list[str]]


def repo_path(path: PurePath, root: PurePath) -> str:
    """Caminho relativo a raiz, com barra normal. O git e o resto do kit nao entendem a invertida."""
    return path.relative_to(root).as_posix()


def project_dir(config: dict) -> str:
    """Pasta do projeto dentro do repositorio (`project_dir`), sem barras; vazio se a raiz."""
    value = config.get("project_dir", "")
    if not isinstance(value, str):
        raise ConfigurationError(f"`project_dir` em {CONFIG_FILE} deve ser texto, ex.: \"frontend\".")
    return value.strip("/")


class SetupError(Exception):
    """O ambiente ou a configuracao nao permitem rodar os gates (codigo de saida 2)."""


class ConfigurationError(SetupError):
    """A configuração do projeto é inválida."""


@dataclass
class Context:
    """O que cada gate recebe."""

    root: Path
    config: dict
    profile: ModuleType | None
    merge_base: str
    changed: set[str]
    tmp: Path
    _added: dict[str, set[int]] = field(default_factory=dict)

    def in_source(self, path: str) -> bool:
        source = self.config["source"].strip("/")
        return source in ("", ".") or path.startswith(source + "/")

    def is_new_line(self, path: str, line: int | str | None) -> bool:
        """A linha foi adicionada ou alterada por esta branch?

        E o que deixa os gates de lint e sem-uso cobrarem so o que e novo: problema
        antigo em linha que a branch nao tocou nao bloqueia.
        """
        if path not in self._added:
            self._added[path] = added_lines(self.merge_base, path)
        return str(line).isdigit() and int(line) in self._added[path]


def run(cmd: list[str], *, check: bool = False, **kw) -> subprocess.CompletedProcess:
    # UTF-8 fixo: o padrao do Windows estragaria nomes de arquivo com acento
    return subprocess.run(cmd, check=check, capture_output=True, encoding="utf-8", errors="replace", **kw)


def show_real_paths_in_git() -> None:
    """Faz o git devolver os nomes de arquivo como eles sao.

    Por padrao ele poe entre aspas e escapa os nomes com acento, e o arquivo deixaria de
    ser reconhecido pelos gates. Vale tambem para as ferramentas que chamam o git.
    """
    count = int(os.environ.get("GIT_CONFIG_COUNT") or 0)
    os.environ[f"GIT_CONFIG_KEY_{count}"] = "core.quotepath"
    os.environ[f"GIT_CONFIG_VALUE_{count}"] = "off"
    os.environ["GIT_CONFIG_COUNT"] = str(count + 1)


def report_target(ctx: Context, key: str, command: str, default_name: str) -> Path:
    """Isola relatórios com placeholder e valida destinos fixos antes de executar."""
    declared = ctx.config.get(key)
    if declared is not None and (not isinstance(declared, str) or not Path(declared).name):
        raise SetupError(f"`{key}` deve indicar o caminho de um arquivo de relatório.")
    if not declared or "{" + key + "}" in command:
        return ctx.tmp / (Path(declared).name if declared else default_name)

    path = ctx.root / declared
    resolved = path.resolve()
    if not resolved.is_relative_to(ctx.root) or resolved != path.absolute():
        raise SetupError(f"`{key}` deve indicar um caminho dentro do projeto, sem links simbólicos.")
    relative = resolved.relative_to(ctx.root).as_posix()
    tracked = git("ls-files", "--", f":(literal){relative}")
    if tracked or (resolved.exists() and not resolved.is_file()):
        raise SetupError(f"`{key}` deve indicar um relatório gerado, fora dos arquivos versionados.")
    return resolved


def report_stamp(path: Path) -> tuple[int, int, int, int] | None:
    """Identifica um relatório já existente sem removê-lo."""
    try:
        stat = path.stat()
    except FileNotFoundError:
        return None
    return stat.st_ino, stat.st_mtime_ns, stat.st_ctime_ns, stat.st_size


def tool(name: str) -> str:
    """Executavel instalado junto com os gates, mesmo com o venv nao ativado."""
    search = str(Path(sys.executable).parent) + os.pathsep + os.environ.get("PATH", "")
    found = shutil.which(name, path=search)
    if not found:
        raise SetupError(f"'{name}' nao encontrado. Instale os gates no ambiente do projeto.")
    return found


def npx(packages: list[str], binary: str, *args: str) -> list[str]:
    """Comando npx com as versoes fixadas pelo kit, sem depender do node_modules do projeto."""
    executable = shutil.which("npx")  # caminho completo: no Windows o npx e um .cmd
    if not executable:
        raise SetupError("npx nao encontrado: este gate precisa do Node.js.")
    command = [executable, "--yes"]
    for package in packages:
        command += ["-p", package]
    return [*command, binary, *args]


def quote(value: str) -> str:
    """Protege um valor para uso em um comando de shell declarado pelo projeto."""
    return subprocess.list2cmdline([value]) if os.name == "nt" else shlex.quote(value)


def git(*args: str) -> str:
    proc = run(["git", *args])
    if proc.returncode != 0:
        raise SetupError(f"git {' '.join(args)}: {proc.stderr.strip()}")
    return proc.stdout


def resolve_base(cli_base: str | None) -> str:
    """Devolve o commit em que a branch atual saiu da base."""
    base = cli_base
    if not base and os.environ.get("GITHUB_BASE_REF"):
        base = "origin/" + os.environ["GITHUB_BASE_REF"]
    if not base and os.environ.get("SYSTEM_PULLREQUEST_TARGETBRANCH"):
        base = "origin/" + os.environ["SYSTEM_PULLREQUEST_TARGETBRANCH"].removeprefix("refs/heads/")
    base = base or "origin/main"
    if run(["git", "rev-parse", "--verify", "--quiet", base]).returncode != 0:
        if base.startswith("origin/"):
            branch = base.removeprefix("origin/")
            run(["git", "fetch", "--no-tags", "origin", f"{branch}:refs/remotes/origin/{branch}"])
        if run(["git", "rev-parse", "--verify", "--quiet", base]).returncode != 0:
            raise SetupError(f"base '{base}' nao encontrada. O checkout precisa do historico "
                             "completo (fetch-depth: 0) ou informe --base.")
    proc = run(["git", "merge-base", base, "HEAD"])
    if proc.returncode != 0:
        raise SetupError(f"sem ancestral comum entre '{base}' e HEAD. O checkout precisa do "
                         "historico completo (fetch-depth: 0).")
    return proc.stdout.strip()


def changed_files(merge_base: str) -> set[str]:
    tracked = git("diff", "--name-only", "-z", "--diff-filter=ACMR", merge_base)
    untracked = git("ls-files", "-z", "--others", "--exclude-standard")
    return set(filter(None, (tracked + untracked).split("\0")))


def added_lines(merge_base: str, path: str) -> set[int]:
    """Numeros das linhas do arquivo que a branch adicionou ou alterou em relacao a base."""
    if run(["git", "ls-files", "--error-unmatch", path]).returncode != 0:
        try:  # arquivo novo ainda nao rastreado: todas as linhas sao novas
            return set(range(1, len(Path(path).read_text(encoding="utf-8", errors="replace").splitlines()) + 1))
        except OSError:
            return set()
    lines: set[int] = set()
    diff = git("diff", "-U0", merge_base, "--", path)
    for start, count in re.findall(r"^@@ -\S+ \+(\d+)(?:,(\d+))? @@", diff, re.MULTILINE):
        lines.update(range(int(start), int(start) + (int(count) if count else 1)))
    return lines


def file_at(ref: str, path: str) -> str | None:
    """Conteudo de um arquivo em um commit, ou None se ele nao existia."""
    proc = run(["git", "show", f"{ref}:{path}"])
    return proc.stdout if proc.returncode == 0 else None


def git_blob(sha: str, path: str) -> str:
    """Lê somente blobs regulares pequenos do commit, sem abrir a árvore de trabalho."""
    entry = git("--literal-pathspecs", "ls-tree", sha, "--", path).split("\t", 1)[0].split()
    if len(entry) != 3 or entry[0] not in ("100644", "100755") or entry[1] != "blob":
        raise ValueError("O arquivo regular precisa existir no commit.")
    if int(git("cat-file", "-s", entry[2])) > 131072:
        raise ValueError("Módulo acima de 128 KiB.")
    return subprocess.run(
        ["git", "cat-file", "blob", entry[2]], capture_output=True, check=True
    ).stdout.decode("utf-8")
