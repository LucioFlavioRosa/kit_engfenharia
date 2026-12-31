"""Preparo de navegador em clone temporário, após a autorização do plano."""

from __future__ import annotations

import json
import os
import shutil
from urllib.parse import urlsplit

from . import platform_check, validation
from .core import Blocked, contained, run, workspace
from .native import native_env


def allowed(item):
    if (
        not isinstance(item, dict)
        or item.get("link")
        or not isinstance(item.get("integrity"), str)
    ):
        return False
    uri = urlsplit(item.get("resolved") or "")
    return (
        uri.scheme == "https"
        and uri.netloc == "registry.npmjs.org"
        and not uri.query
        and not uri.fragment
        and item["integrity"].startswith(("sha512-", "sha384-", "sha256-"))
    )


def same_lock(original, copied):
    """O snapshot converte apenas os CRLF que o Git normalizaria."""
    return copied == original or copied == original.replace(b"\r\n", b"\n")


def provision(root, row, services, roots):
    from . import images, probes

    folder = probes.browser_root(root)
    lock = contained(folder, "package-lock.json")
    pnpm = contained(folder, "pnpm-lock.yaml")
    if pnpm.is_file() and lock.is_file():
        return {"status": "review_lock"}
    use_pnpm = pnpm.is_file()
    if use_pnpm:
        lock = pnpm
    if not lock.is_file():
        return {"status": "missing_lock"}
    try:
        if lock.stat().st_size > 32_000_000:
            return {"status": "review_lock"}
        if contained(folder, "npm-shrinkwrap.json").exists():
            return {"status": "review_lock"}
        original = lock.read_bytes()
        if use_pnpm:
            try:
                files, _ = images.inputs(folder, "pnpm")
            except Blocked:
                return {"status": "review_lock"}
        else:
            packages = json.loads(original).get("packages")
        if not use_pnpm and (
            not isinstance(packages, dict)
            or not any(
                name in packages
                for name in ("node_modules/@playwright/test", "node_modules/playwright")
            )
            or any(
                not name.startswith("node_modules/") or not allowed(item)
                for name, item in packages.items()
                if name
            )
        ):
            return {"status": "review_lock"}
        platform_check.ensure_node()
        with workspace("pw-") as tmp:
            project = tmp / "p"
            validation.snapshot(root, project)
            work = probes.browser_root(project)
            if (
                contained(work, "npm-shrinkwrap.json").exists()
                or lock.read_bytes() != original
                or not same_lock(original, contained(work, lock.name).read_bytes())
            ):
                return {"status": "review_lock"}
            # Instalar fora do projeto original e sem hooks de terceiros.
            env = {
                **native_env(tmp),
                "PATH": os.environ["PATH"],
                "CI": "1",
                "NPM_CONFIG_USERCONFIG": os.devnull,
                "NPM_CONFIG_GLOBALCONFIG": str(tmp / "empty.npmrc"),
            }
            if use_pnpm:
                # O bootstrap ocorre fora do checkout, sem .pnpmfile.cjs ou .npmrc.
                deps = tmp / "deps"
                deps.mkdir()
                for key, data in files.items():
                    (deps / key).write_bytes(data)
                tools = tmp / "tools"
                run(
                    [
                        "npm",
                        "install",
                        "--prefix",
                        str(tools),
                        "--no-audit",
                        "--no-fund",
                        "--ignore-scripts",
                        "--registry=https://registry.npmjs.org/",
                        "pnpm@10.34.11",
                    ],
                    cwd=tmp,
                    env=env,
                    timeout=180,
                )
                cli = tools / "node_modules/pnpm/bin/pnpm.cjs"
                run(
                    [
                        shutil.which("node"),
                        str(cli),
                        "install",
                        "--frozen-lockfile",
                        "--ignore-scripts",
                        "--ignore-pnpmfile",
                        "--config.node-linker=hoisted",
                        "--registry=https://registry.npmjs.org/",
                    ],
                    cwd=deps,
                    env=env,
                    timeout=600,
                )
                (deps / "node_modules").rename(contained(work, "node_modules"))
            else:
                run(
                    [
                        "npm",
                        "ci",
                        "--include=dev",
                        "--ignore-scripts",
                        "--no-audit",
                        "--no-fund",
                        "--registry=https://registry.npmjs.org/",
                    ],
                    cwd=work,
                    env=env,
                    timeout=600,
                )
            if probes.browser_state(project) != "available":
                return {"status": "missing_runner"}
            runner = next(
                contained(work, c)
                for c in probes.RUNNERS
                if contained(work, c).is_file()
            )
            engine = row.get("engine", "chromium")
            if engine != "system":
                run(
                    [shutil.which("node"), str(runner), "install", engine],
                    cwd=work,
                    env=env,
                    timeout=600,
                )
            result = probes.browser(
                {k: v for k, v in row.items() if k not in ("engine", "provision")},
                services,
                {**roots, row["project"]: project},
            )
            return {**result, "prepared": "isolated", "engine": engine}
    except (Blocked, OSError, ValueError, KeyError, AttributeError, TypeError):
        return {"status": "provision_failed"}
