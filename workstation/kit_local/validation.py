"""Verificação completa em cópia descartável e comparação com o relatório de CI."""

from __future__ import annotations

import json
import re
import shutil
import sys
import tempfile
from pathlib import Path
from uuid import uuid4

from quality_gates import VERSION

from .core import Blocked, contained, load, run
from .platform_check import docker
from .projects import describe, git

SCRIPT = """
import os,pathlib,shutil,subprocess,sys
shutil.copytree('/source','/work/project',symlinks=True)
os.chdir('/work/project')
report = pathlib.Path('/tmp/kit-gates.json')
proc = subprocess.run([sys.executable,'-I','-m','quality_gates.cli','--base',sys.argv[1],'--report-json',str(report)],stdout=subprocess.DEVNULL)
if report.is_file():
    print(report.read_text(encoding='utf-8'))
raise SystemExit(proc.returncode)
"""


def linux_text(info, automatic):
    """Indica se o Git gravaria o arquivo com LF. `info` vem de ls-files --eol."""
    index, _, rest = info.partition(" ")
    work, _, attributes = rest.strip().partition(" ")
    attributes = attributes.strip().removeprefix("attr/").split()
    if work not in ("w/crlf", "w/mixed") or {"-text", "eol=crlf"} & set(attributes):
        return False
    if "text" in attributes:
        return True
    # Na detecção automática o Git preserva o CRLF que já está no índice.
    return (automatic or "text=auto" in attributes) and index not in (
        "i/crlf",
        "i/mixed",
    )


def snapshot(root, folder):
    files = git(
        root, "ls-files", "--cached", "--others", "--exclude-standard", "--eol", "-z"
    ).stdout.split("\0")
    setting = git(root, "config", "--get", "core.autocrlf", check=False).stdout
    automatic = setting.strip().lower() in ("true", "yes", "on", "1", "input")
    paths = []
    for row in files:
        if not row:
            continue
        info, _, key = row.partition("\t")
        path = contained(root, key)
        if (
            path.name in (".env", ".npmrc", ".netrc", ".pypirc")
            or path.name.startswith(".env.")
            and path.name not in (".env.example", ".env.sample")
            or path.suffix in (".pem", ".key", ".p12", ".pfx")
        ):
            raise Blocked(
                "Exclua arquivos de credenciais da cópia de testes. Nenhum arquivo foi enviado ao Docker."
            )
        if not path.exists():
            continue
        if not path.is_file() or ".git" in Path(key).parts:
            raise Blocked(
                "Use checkout sem submódulos nem atalhos para os gates descartáveis."
            )
        paths.append((path, contained(folder, key), linux_text(info, automatic)))
    git(
        root,
        "clone",
        "--no-hardlinks",
        "--no-checkout",
        "--no-recurse-submodules",
        "--",
        str(root),
        str(folder),
        timeout=240,
    )
    git(folder, "config", "remote.origin.url", ".")
    git(folder, "read-tree", "HEAD")
    for path, target, text in paths:
        target.parent.mkdir(parents=True, exist_ok=True)
        if text:
            # O contêiner não herda core.autocrlf e veria o arquivo inteiro alterado.
            target.write_bytes(path.read_bytes().replace(b"\r\n", b"\n"))
            shutil.copystat(path, target)
        else:
            shutil.copy2(path, target)


def checked(report, head, base, code):
    if (
        not isinstance(report, dict)
        or report.get("schema_version") != 1
        or report.get("kit_version") != VERSION
        or report.get("exit_code") != code
        or report.get("head_sha") != head
        or report.get("base_sha") != base
    ):
        raise Blocked(
            "O ambiente não gerou um relatório compatível com o commit e a versão do kit. Confira a base e a imagem."
        )
    return report


def isolated(root, base, image):
    if not isinstance(image, str) or not re.fullmatch(
        r"[a-z0-9][a-z0-9./_-]*(?::[\w.-]+|@sha256:[a-f0-9]{64})", image
    ):
        raise Blocked(
            "Indique uma imagem de gates local com versão explícita em --image."
        )
    image_id = docker(
        ["image", "inspect", image, "--format", "{{.Id}}"],
        reason="Construa ou instale a imagem de gates aprovada antes de continuar.",
    ).stdout.strip()
    if not re.fullmatch(r"sha256:[a-f0-9]{64}", image_id):
        raise Blocked("Não foi possível fixar a imagem local.")
    before = describe(root)
    base = git(root, "merge-base", "HEAD", base).stdout.strip()
    with tempfile.TemporaryDirectory(prefix="kit-gates-") as tmp:
        folder = Path(tmp).resolve() / "project"
        snapshot(root, folder)
        key = "kit-check-" + uuid4().hex
        try:
            proc = docker(
                [
                    "run",
                    "--rm",
                    "--name",
                    key,
                    "--label",
                    "io.kit.local=" + key,
                    "--network",
                    "none",
                    "--cap-drop",
                    "ALL",
                    "--security-opt",
                    "no-new-privileges",
                    "--mount",
                    "type=bind,src=" + str(folder) + ",dst=/source,readonly",
                    "--entrypoint",
                    "python",
                    image_id,
                    "-I",
                    "-c",
                    SCRIPT,
                    base,
                ],
                timeout=3600,
                check=False,
            )
        finally:
            owned = docker(
                ["ps", "-aq", "--filter", "label=io.kit.local=" + key]
            ).stdout.split()
            if owned:
                docker(["container", "rm", "--force", *owned])
        if not proc.stdout.strip():
            raise Blocked(
                "O container não entregou o relatório. Confira a imagem, as dependências e as permissões do Docker."
            )
        return checked(json.loads(proc.stdout), before["commit"], base, proc.returncode)


def host(root, base):
    before = describe(root)
    base = git(root, "merge-base", "HEAD", base).stdout.strip()
    with tempfile.TemporaryDirectory(prefix="kit-report-") as tmp:
        path = Path(tmp) / "gates.json"
        proc = run(
            [
                sys.executable,
                "-I",
                "-m",
                "quality_gates.cli",
                "--base",
                base,
                "--report-json",
                str(path),
            ],
            cwd=root,
            check=False,
            timeout=3600,
        )
        return checked(load(path), before["commit"], base, proc.returncode)


def compare(local, ci):
    def checks(report):
        return {row["gate"]: row["status"] for row in report["gates"]}

    left, right = checks(local), checks(ci)
    fields = ("schema_version", "head_sha", "base_sha", "profile", "kit_version")
    differences = [k for k in fields if not local.get(k) or local[k] != ci.get(k)]
    if any(rep.get("worktree_dirty") is not False for rep in [local, ci]):
        differences.append("worktree_dirty")
    if any(rep.get("exit_code") != 0 or rep.get("error") for rep in [local, ci]):
        differences.append("exit_code")
    for rep, states in ((local, left), (ci, right)):
        if (
            not states
            or len(states) != len(rep["gates"])
            or not any(
                status in ("OK", "PASSOU", "AVISO") for status in states.values()
            )
            or any(
                status not in ("OK", "PASSOU", "AVISO", "DESLIGADO")
                for status in states.values()
            )
            or "--skip" in (rep.get("reproduce") or [])
        ):
            differences.append("incomplete")
    changes = sorted(
        k for k in left.keys() | right.keys() if left.get(k) != right.get(k)
    )
    return {
        "ok": not differences and not changes,
        "differences": sorted(set(differences)),
        "different_gates": changes,
        "optional_disabled": sorted(
            key
            for key in left.keys() & right.keys()
            if left[key] == right[key] == "DESLIGADO"
        ),
    }
