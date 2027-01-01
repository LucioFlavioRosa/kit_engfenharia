"""Ensaio sintético opt-in com Docker, npm, CodeGraph, Playwright e Chrome locais."""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from kit_local import cli, core, local_data, own_stack, projects, session


def fixture(base):
    sample = base / "samples"
    api = sample / "svc"
    web = sample / "ui"
    app = web / "ui-dist"
    deps = base / "wheels"
    deps.mkdir(exist_ok=True)
    if not (api / ".git").exists():
        (api / "migrations").mkdir(parents=True, exist_ok=True)
        (app / "src").mkdir(parents=True, exist_ok=True)
        (api / "migrations/001_init.sql").write_text(
            "CREATE TABLE regions (id INTEGER, title text);\n"
        )
        (api / "seed.sql").write_text(
            "INSERT INTO regions (id,title) VALUES (1,'demo');\n"
        )
        (api / "main.py").write_text("""async def app(scope,receive,send):
        if scope["type"]!="http":
            return
        await send({"type":"http.response.start","status":200,"headers":[[b"content-type",b"application/json"]]})
        await send({"type":"http.response.body","body":b'{"ready":true}' if scope["path"]=="/ready" else b'[{"id":42}]'})
    """)
        (api / "Dockerfile").write_text(
            'FROM python:3.12-slim\nHEALTHCHECK CMD curl http://localhost:8000/ready\nCMD ["uvicorn", "main:app"]\n'
        )
        (api / ".env.example").write_text(
            "AMBIENTE=local\nAUTH_MOCK=true\nAUTH_MOCK_PERFIL=reader\nBANCO_URL=postgresql+psycopg2://localhost/db\n"
        )
        (api / "compose.yml").write_text(
            'services:\n  store:\n    image: postgres:18-alpine\n    container_name: dev-store\n    volumes: ["./migrations:/docker-entrypoint-initdb.d:ro","original:/var/lib/postgresql"]\nvolumes:\n  original:\n    name: data-original\n'
        )
        subprocess.run(
            [
                sys.executable,
                "-m",
                "pip",
                "download",
                "--only-binary=:all:",
                "--no-deps",
                "-d",
                str(deps),
                "uvicorn==0.34.3",
                "click==8.1.8",
                "h11==0.16.0",
            ],
            check=True,
        )
        (api / "requirements-dev.txt").write_text(
            "\n".join(
                "==".join(p.name.split("-")[:2])
                + " --hash=sha256:"
                + hashlib.sha256(p.read_bytes()).hexdigest()
                for p in sorted(deps.glob("*.whl"))
            )
            + "\n"
        )
        (app / "index.html").write_text(
            '<html><body><div id="app"></div><script type="module" src="/src/main.js"></script></body></html>'
        )
        (app / "src/main.js").write_text(
            "fetch('/api/regions').then(r=>r.json()).then(row=>document.getElementById('app').textContent='ID '+row[0].id)"
        )
        (app / "vite.config.ts").write_text(
            "export default {server:{proxy:{'/api':process.env.API_PROXY_TARGET}}}"
        )
        (app / "package.json").write_text(
            json.dumps(
                {
                    "name": "regions",
                    "private": True,
                    "version": "1.0.0",
                    "scripts": {"dev": "vite"},
                    "devDependencies": {"vite": "6.4.1"},
                }
            )
        )
        subprocess.run(
            [
                shutil.which("npm") or "npm",
                "install",
                "--package-lock-only",
                "--ignore-scripts",
                "--no-audit",
                "--no-fund",
            ],
            check=True,
            cwd=app,
        )
        for r in (api, web):
            for cmd in [
                ["init", "-qb", "main"],
                ["add", "."],
                [
                    "-c",
                    "user.name=QA",
                    "-c",
                    "user.email=qa@example.invalid",
                    "commit",
                    "-qm",
                    "synthetic",
                ],
            ]:
                projects.git(r, *cmd)

    projects.register(
        "cycle",
        base / "client",
        ["svc=" + str(api), "ui=" + str(web)],
        local=True,
        apply=True,
        mode="docker",
    )
    return projects.verified(projects.select("cycle"))


def work(action, *authorization):
    args = ["work", action, "auto", "--client", "cycle", "--json"]
    if action == "start":
        args += [
            "--develop",
            "--access-profile",
            "simulated",
            "--read-route",
            "/api/regions",
            "--required-column",
            "regions.id",
        ]
    preview = session.run(cli.parse(args))
    proof = session.run(
        cli.parse(
            args
            + [
                "--apply",
                "--trust",
                "--approved-plan",
                preview["plan_id"],
                *authorization,
            ]
        )
    )
    if action != "stop":
        assert proof["can_work"] and not proof["verified"] and proof["draft"]
        assert proof["decisions"]["homologation"] == "pending"
    return proof


def ticket():
    (marker,) = list((core.home() / "sessions").glob("*.json"))
    return core.load(marker)


def live(roots):
    from playwright.sync_api import sync_playwright

    path = roots["ui"] / "ui-dist/src/main.js"
    old = path.read_bytes()
    path.write_bytes(old + b" ")
    start = work("start")
    original = ticket()
    database = local_data.database(original)
    assert start["samples"] == 1 and set(start["indexes"]) == set(roots)
    assert (
        own_stack.sql(
            *database, "psql", "-XAtc", "select count(*) from regions"
        ).stdout.strip()
        == "0"
    )
    work("seed")
    with sync_playwright() as browser:
        chrome = browser.chromium.launch(channel="chrome", headless=True)
        page = chrome.new_page(service_workers="block")
        page.route(
            "**/*",
            lambda route: (
                route.continue_()
                if route.request.url.startswith(start["url"] + "/")
                else route.abort()
            ),
        )
        page.goto(start["url"])
        page.get_by_text("ID 42", exact=True).wait_for()
        path.write_bytes(old.replace(b"'ID '", b"'Editado '"))
        edit = work("sync")
        assert edit["refreshed"] == {"web0": "vite"} and set(edit["indexes"]) == {"ui"}
        page.get_by_text("Editado 42", exact=True).wait_for()
        assert original["ids"] == ticket()["ids"]
        path.write_bytes(old)
        assert work("resume")["url"] == start["url"]
        page.get_by_text("ID 42", exact=True).wait_for()
        chrome.close()
    session.validate_live(original)
    ident = original["ids"][original["name"] + "-own-api0"][0]
    session.docker(["stop", "-t", "5", ident])
    assert work("resume")["recovered"] == 1
    package = roots["ui"] / "ui-dist/package.json"
    package.write_bytes(package.read_bytes() + b" ")
    assert work("sync")["refreshed"] == {"web0": "rebuild"}
    (roots["svc"] / "migrations/002_color.sql").write_text(
        "ALTER TABLE regions ADD COLUMN color text;"
    )
    verified = work("sync", "--approve-migration")
    assert verified["database_action"]["status"] == "applied"
    assert local_data.database(ticket()) == database and verified["url"] == start["url"]
    assert (
        own_stack.sql(
            *database, "psql", "-XAtc", "select title from regions where color is null"
        ).stdout.strip()
        == "demo"
    )
    return {
        "session": "passed",
        "vite": "visible",
        "recovery": "passed",
        "database": "preserved",
        "approval": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--execute", action="store_true", required=True)
    base = parser.parse_args().output.resolve()
    if not __debug__:
        raise SystemExit("Execute sem otimização.")
    base.mkdir(mode=0o700, exist_ok=False)
    os.environ["KIT_HOME"] = str(base / "state")
    roots = fixture(base)
    try:
        result = live(roots)
    finally:
        if list((core.home() / "sessions").glob("*.json")):
            work("stop")
    core.write(base / "summary.json", result)
    print(json.dumps(result))


if __name__ == "__main__":
    main()
