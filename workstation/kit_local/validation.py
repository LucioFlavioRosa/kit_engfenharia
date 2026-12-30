"""Verificação completa em cópia descartável e comparação com o relatório de CI."""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
from pathlib import Path
from uuid import uuid4

from quality_gates import VERSION

from . import integration
from .core import Blocked, contained, run
from .platform_check import docker
from .projects import describe, git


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


def isolated(root, base, image, options=None):
    options = dict(integration.policy(options or {}))
    image_id = integration.resolve(image)
    before = describe(root)
    base = git(root, "merge-base", "HEAD", base).stdout.strip()
    cap = integration.capacity(options)
    options["capacity"] = cap
    groups = cap if options.get("parallel") else 1
    with tempfile.TemporaryDirectory(prefix="kit-gates-") as tmp:
        folder = Path(tmp).resolve() / "project"
        snapshot(root, folder)
        adapter = folder.parent / "driver"
        adapter.mkdir()
        for name in ("gate_driver.py", "kit_worker.py"):
            shutil.copyfile(Path(__file__).with_name(name), adapter / name)
        key = "kit-check-" + uuid4().hex
        with integration.isolated_services(options, groups) as (network, services):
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
                        network,
                        "--cpus",
                        str(cap),
                        "--cap-drop",
                        "ALL",
                        "--security-opt",
                        "no-new-privileges",
                        "--mount",
                        "type=bind,src=" + str(folder) + ",dst=/source,readonly",
                        "--mount",
                        "type=bind,src=" + str(adapter) + ",dst=/kit-driver,readonly",
                        "-e",
                        "KIT_TEST_SERVICES="
                        + json.dumps(services, separators=(",", ":")),
                        "--entrypoint",
                        "python",
                        image_id,
                        "-I",
                        "/kit-driver/gate_driver.py",
                        "docker",
                        base,
                        json.dumps(options, separators=(",", ":")),
                    ],
                    timeout=3600,
                    check=False,
                )
            finally:
                owned = docker(
                    ["ps", "-aq", "--filter", "label=io.kit.local=" + key]
                ).stdout.split()
                if owned:
                    docker(["container", "rm", "--force", "-v", *owned])
        if not proc.stdout.strip():
            raise Blocked(
                "O contêiner não entregou o relatório. Confira a imagem, as dependências e as permissões do Docker."
            )
        report = checked(
            json.loads(proc.stdout), before["commit"], base, proc.returncode
        )
        report.update(
            image_id=image_id, capacity=cap, services=options.get("services", [])
        )
        return report


def host(root, base):
    before = describe(root)
    base = git(root, "merge-base", "HEAD", base).stdout.strip()
    proc = run(
        [
            sys.executable,
            "-I",
            str(Path(__file__).with_name("gate_driver.py")),
            "host",
            base,
            "{}",
        ],
        cwd=root,
        check=False,
        timeout=3600,
    )
    if not proc.stdout.strip():
        raise Blocked("A execução local não entregou evidências.")
    return checked(json.loads(proc.stdout), before["commit"], base, proc.returncode)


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
