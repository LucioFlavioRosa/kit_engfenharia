"""Verificação completa em cópia descartável e comparação com o relatório de CI."""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

from quality_gates import VERSION

from . import integration, resources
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


def snapshot(root, folder, *, working_only=False, exclude_data=False):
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
        if (working_only or exclude_data) and key.lower().endswith(
            (".dump", ".backup", ".bak", ".sql.gz", ".sqlite", ".sqlite3", ".db")
        ):
            continue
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
    if working_only:
        folder.mkdir(parents=True, exist_ok=False)
    else:
        checkout_snapshot(root, folder)
    for path, target, text in paths:
        target.parent.mkdir(parents=True, exist_ok=True)
        if text:
            target.write_bytes(path.read_bytes().replace(b"\r\n", b"\n"))
            shutil.copystat(path, target)
        else:
            shutil.copy2(path, target)


def checkout_snapshot(root, folder):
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
    report = attempt(root, base, image, options)
    data = report.get("tests") or {}
    if (
        options.get("parallel")
        and data.get("reason") == "parallel_collection"
        and data.get("worker_errors")
        and data.get("workers", 0) > 1
        and data.get("skipped") == data.get("executed") == data.get("failed") == 0
        and report.get("exit_code") == 1
        and any(
            item.get("gate") == "testes" and item.get("status") == "FALHOU"
            for item in report.get("gates", [])
        )
        and not report.get("error")
        and all(
            row.get("gate") == "testes"
            or row.get("status") in ("PASSOU", "OK", "AVISO", "DESLIGADO")
            for row in report.get("gates", [])
        )
    ):
        second = attempt(root, base, image, {**options, "parallel": False})
        second["attempts"] = [
            {"mode": "parallel", "tests": data, "code": report["exit_code"]},
            {
                "mode": "serial",
                "tests": second.get("tests"),
                "code": second["exit_code"],
            },
        ]
        if any(
            report.get(key) != second.get(key)
            for key in ("head_sha", "base_sha", "image_id")
        ):
            raise Blocked(
                "Commit, base ou imagem mudou durante a recuperação. Repita a verificação."
            )
        return second
    return report


def attempt(root, base, image, options):
    options = dict(options)
    cleaned = resources.recover()
    with resources.lease() as (operation, tmp):
        allocation = resources.measure(options.get("workers", 4), tmp)
        state = "provided"
        if "build" in options:
            from .images import prepare

            image, state = prepare(root, options.pop("build"))
        image_id = integration.resolve(image)
        before = describe(root)
        base = git(root, "merge-base", "HEAD", base).stdout.strip()
        cap = allocation["cpu_limit"]
        options["capacity"] = cap
        groups = cap if options.get("parallel") else 1
        folder = Path(tmp).resolve() / "project"
        snapshot(root, folder)
        adapter = folder.parent / "driver"
        adapter.mkdir()
        shutil.copyfile(
            Path(__file__).with_name("gate_driver.py"), adapter / "gate_driver.py"
        )
        key = "kit-check-" + operation
        with integration.isolated_services(options, groups, operation) as (
            network,
            services,
        ):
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
        if proc.returncode in (137, 143):
            raise Blocked(
                "Contêiner interrompido. Verifique a memória disponível e o registro do Docker antes de repetir."
            )
        if not proc.stdout.strip():
            raise Blocked(
                "O contêiner não entregou o relatório. Confira a imagem, as dependências e as permissões do Docker."
            )
        report = checked(
            json.loads(proc.stdout), before["commit"], base, proc.returncode
        )
        report.update(
            image_id=image_id,
            image=image,
            image_state=state,
            resources=allocation,
            recovered=cleaned,
            capacity=cap,
            services=options.get("services", []),
        )
        return report


def host(root, base, options=None):
    before = describe(root)
    base = git(root, "merge-base", "HEAD", base).stdout.strip()
    proc = run(
        [
            sys.executable,
            "-I",
            str(Path(__file__).with_name("gate_driver.py")),
            "host",
            base,
            json.dumps(integration.policy(options or {})),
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
        if not all(
            isinstance(row, dict)
            and isinstance(row.get("gate"), str)
            and isinstance(row.get("status"), str)
            for row in report["gates"]
        ):
            raise Blocked("Formato de evidência inválido.")
        return {row["gate"]: row["status"] for row in report["gates"]}

    if any(
        not isinstance(r, dict) or not isinstance(r.get("gates"), list)
        for r in (local, ci)
    ):
        raise Blocked("Relatório de CI inválido.")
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
    if (
        "testes" in left
        or "testes" in right
        or any(r.get("tests") is not None for r in (local, ci))
    ):
        tests = [r.get("tests") or {} for r in (local, ci)]
        if any(
            not isinstance(t, dict)
            or t.get("complete") is not True
            or t.get("reason")
            or t.get("missing_suites")
            or t.get("failed") != 0
            or type(t.get("executed")) is not int
            or t["executed"] <= 0
            or t.get("passed") != t["executed"]
            for t in tests
        ):
            differences.append("test_evidence")
        elif any(
            tests[0].get(k) != tests[1].get(k)
            for k in (
                "executed",
                "passed",
                "skipped",
                "minimum",
                "skips",
                "required_suites",
            )
        ):
            differences.append("test_scope")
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


def stability(root, number, execute):
    """Nunca repetir até passar. Interromper no primeiro erro e registrar cada rodada."""
    history = []
    original = describe(root)
    signature = None
    if original["dirty"]:
        raise Blocked(
            "Use uma cópia limpa para comparar rodadas sem alterar seu trabalho."
        )
    for i in range(number):
        report = execute()
        data = report.get("tests") or {}
        current = (
            report.get("head_sha"),
            report.get("base_sha"),
            report.get("image_id"),
            data.get("executed"),
            data.get("skipped"),
        )
        signature = signature or current
        ok = (
            not report["exit_code"]
            and not report.get("error")
            and data.get("complete") is True
            and data.get("executed", 0) > 0
            and not data.get("failed")
            and current == signature
            and describe(root) == original
            and current[0] == original["commit"]
        )
        history.append(
            {
                "round": i + 1,
                "passed": ok,
                "executed": data.get("executed"),
                "skipped": data.get("skipped"),
                "workers": data.get("workers"),
                "reason": data.get("reason"),
                "attempts": report.get("attempts", []),
            }
        )
        if not ok:
            report["exit_code"] = report["exit_code"] or 1
            if not data.get("reason"):
                report["stability_issue"] = "changed_or_incomplete"
            break
    report["stability"] = {
        "requested": number,
        "rounds": history,
        "stable": len(history) == number and all(r["passed"] for r in history),
    }
    return report
