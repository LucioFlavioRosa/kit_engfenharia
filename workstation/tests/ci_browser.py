"""Homologação isolada de Playwright, com HTTP em loopback e repositório sintético."""

import json
import os
import subprocess
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

from kit_local import probes
from kit_local.core import workspace


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(b"<h1>RC7</h1>")


def journey(repo):
    web = repo / "frontend"
    web.mkdir()
    (repo / "quality-gates.toml").write_text('project_dir="frontend"\n')
    (web / "package.json").write_text(
        '{"name":"kit-browser","private":true,"devDependencies":{"@playwright/test":"1.66.1"}}'
    )
    system = os.getenv("KIT_TEST_CHROME") == "1"
    (web / "playwright.config.js").write_text(
        "module.exports={use:{channel:'chrome'}};" if system else "module.exports={};"
    )
    (
        web / "local.spec.js"
    ).write_text("""const {test,expect}=require('@playwright/test');
test('home',async ({page})=>{
await page.goto(process.env.E2E_URL);\nexpect(process.env.E2E_URL_SEGUNDO).toBe(process.env.E2E_URL);
await expect(page.locator('h1')).toHaveText('RC7');});
""")
    from kit_local.core import run

    pnpm = os.getenv("KIT_TEST_PNPM") == "1"
    run(
        [
            "npx",
            "--yes",
            "pnpm@10.34.11",
            "install",
            "--lockfile-only",
            "--ignore-scripts",
        ]
        if pnpm
        else [
            "npm",
            "install",
            "--package-lock-only",
            "--ignore-scripts",
            "--no-audit",
            "--no-fund",
        ],
        cwd=web,
        timeout=90,
    )
    # Simular o checkout de um lockfile com o padrão de fim de linha do Windows.
    lock = web / ("pnpm-lock.yaml" if pnpm else "package-lock.json")
    lock.write_bytes(lock.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
    for cmd in (
        ["init", "-q", "-b", "main"],
        ["config", "core.autocrlf", "true"],
        ["add", "."],
        [
            "-c",
            "user.name=Kit",
            "-c",
            "user.email=kit@example.invalid",
            "commit",
            "-qm",
            "base",
        ],
    ):
        subprocess.run(["git", *cmd], cwd=repo, check=True)
    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            spec = {
                "project": "front",
                "service": "web",
                "port": 80,
                "url_env": "E2E_URL",
                "dependencies": [
                    {"service": "web", "port": 80, "url_env": "E2E_URL_SEGUNDO"}
                ],
                "provision": True,
                "engine": "system" if system else "chromium",
            }
            services = {
                "web": {"ports": {"80": str(server.server_port)}, "state": "running"}
            }
            assert probes.browser_state(repo) == "missing_runner"
            result = probes.browser(spec, services, {"front": repo})
            print(json.dumps(result))
            assert result["status"] == "passed" and result["expected"] == 1
            assert not (web / "node_modules").exists()
            assert not subprocess.check_output(
                ["git", "status", "--porcelain"], cwd=repo
            )
        finally:
            server.shutdown()
            thread.join()


if __name__ == "__main__":
    with workspace() as root:
        journey(root)
