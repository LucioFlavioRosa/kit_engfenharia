"""Verificações opcionais da preparação. Alvos pertencem à pilha inspecionada."""

from __future__ import annotations

import http.client
import json
import re
import shutil
from urllib.parse import urlencode

from quality_gates.executables import front_compatible, probe
from quality_gates.redaction import SECRET_NAME, TOKEN

from . import integration
from .core import Blocked, contained, load, run
from .native import native_env
from .platform_check import docker
from .stack import identifier

CONFIGS = tuple(
    "playwright.config." + ext for ext in ("ts", "js", "mts", "mjs", "cts", "cjs")
)
RUNNERS = ("node_modules/@playwright/test/cli.js", "node_modules/playwright/cli.js")
NEGATIVE = {400, 401, 403, 404, 405, 409, 415, 422}
SQL_NAME = r"[a-z_][a-z0-9_]{0,62}"


def require(condition):
    if not condition:
        raise Blocked(
            "Confira o plano local de validação, as portas internas e os parâmetros sintéticos. Não inclua credenciais ou URLs."
        )


def target(row, allowed):
    require(isinstance(row, dict) and not row.keys() - allowed - {"service", "port"})
    identifier(row.get("service"))
    require(type(row.get("port")) is int and 1 <= row["port"] <= 65535)


def query_key(key):
    return (
        isinstance(key, str)
        and re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,49}", key)
        and not SECRET_NAME.search(key.replace("-", "_"))
        and key.lower()
        not in {"key", "authorization", "cookie", "session", "jwt", "signature"}
    )


def validate(plan, roots):
    require(
        isinstance(plan, dict)
        and not plan.keys()
        - {"endpoints", "browser", "database", "gates", "compose_project", "projects"}
    )
    if "compose_project" in plan:
        identifier(plan["compose_project"])
    require(type(plan.get("gates", False)) is bool)
    if "projects" in plan:
        require(plan.get("gates") is True and isinstance(plan["projects"], dict))
        for alias, options in plan["projects"].items():
            require(alias in roots)
            integration.policy(options)
    routes = plan.get("endpoints", [])
    require(isinstance(routes, list) and len(routes) <= 100)
    for row in routes:
        target(row, {"path", "query", "required_query", "expect", "json"})
        path = row.get("path")
        require(
            isinstance(path, str)
            and re.fullmatch(r"/[a-zA-Z0-9_./~-]{0,511}", path)
            and "//" not in path
            and not set(path.split("/")) & {".", ".."}
            and not TOKEN.search(path)
        )
        status = row.get("expect", 200)
        require(type(status) is int and (200 <= status < 300 or status in NEGATIVE))
        require(type(row.get("json", False)) is bool)
        params = row.get("query", {})
        required = row.get("required_query", [])
        require(
            isinstance(params, dict)
            and len(params) <= 32
            and isinstance(required, list)
            and len(required) <= 32
        )
        require(all(query_key(k) for k in [*params, *required]))
        require(
            all(
                type(v) in (str, int)
                and re.fullmatch(r"[a-zA-Z0-9_. -]{1,80}", str(v))
                and not TOKEN.search(str(v))
                for v in params.values()
            )
        )
    if "browser" in plan:
        row = plan["browser"]
        target(
            row,
            {
                "project",
                "provision",
                "engine",
                "url_env",
                "dependencies",
                "allowed_skips",
            },
        )
        deps = row.get("dependencies", [])
        require(isinstance(deps, list) and len(deps) <= 8)
        seen = set()
        for address in [row, *deps]:
            if address is not row:
                target(address, {"url_env"})
            key = address.get("url_env", "E2E_URL" if address is row else "")
            require(
                isinstance(key, str)
                and re.fullmatch(
                    r"(?:E2E_URL_[A-Z][A-Z0-9_]{0,35}|(?:E2E|E2E_[A-Z][A-Z0-9_]{0,36}|[A-Z][A-Z0-9_]{0,36}_(?:BASE|E2E))_URL)",
                    key,
                )
                and not SECRET_NAME.search(key)
                and key not in seen | {"BASE_URL", "PLAYWRIGHT_BASE_URL"}
            )
            seen.add(key)
        integration.policy({"allowed_skips": row.get("allowed_skips", [])})
        require(type(row.get("provision", False)) is bool)
        require(
            row.get("engine", "chromium") in ("chromium", "firefox", "webkit", "system")
        )
        require("engine" not in row or row.get("provision") is True)
        require(isinstance(row.get("project"), str) and row["project"] in roots)
    if "database" in plan:
        row = plan["database"]
        require(
            isinstance(row, dict)
            and not row.keys() - {"service", "database", "table", "user"}
        )
        identifier(row.get("service"))
        for value in (row.get("database"), row.get("user", "postgres")):
            require(isinstance(value, str) and re.fullmatch(SQL_NAME, value))
        require(
            isinstance(row.get("table"), str)
            and re.fullmatch(SQL_NAME + r"\." + SQL_NAME, row["table"])
        )
    return plan


def host_port(row, services):
    info = services.get(row["service"], {})
    port = info.get("ports", {}).get(str(row["port"]))
    if (
        info.get("state") in ("healthy", "running")
        and str(port).isdigit()
        and 0 < int(port) < 65536
    ):
        return int(port)
    return None


def request(port, path):
    # Não seguir redirecionamentos, carregar cookies ou herdar proxy da estação.
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        conn.request("GET", path)
        response = conn.getresponse()
        content = response.getheader("Content-Type", "").split(";")[0].strip().lower()
        if content == "application/json" or content.endswith("+json"):
            # Validar sem gravar o conteúdo ou retornar trechos do cliente.
            data = response.read(1024 * 1024 + 1)
            if len(data) > 1024 * 1024:
                return response.status, "oversized_json"
            try:
                json.loads(data)
            except (ValueError, RecursionError):
                return response.status, "invalid_json"
        return response.status, content
    finally:
        conn.close()


def endpoint(row, services):
    port = host_port(row, services)
    params = row.get("query", {})
    missing = [
        k for k in row.get("required_query", []) if not str(params.get(k, "")).strip()
    ]
    expected = row.get("expect", 200)
    result = {"service": row["service"], "expected": expected, "available": False}
    if missing:
        return {**result, "status": "missing_parameters", "count": len(missing)}
    if not port:
        return {**result, "status": "unpublished"}
    try:
        code, content = request(
            port, row["path"] + ("?" + urlencode(params) if params else "")
        )
    except (OSError, http.client.HTTPException):
        return {**result, "status": "unreachable"}
    if code != expected:
        status = "unexpected_status"
    elif row.get("json") and content in ("oversized_json", "invalid_json"):
        status = content
    elif (
        row.get("json")
        and content != "application/json"
        and not content.endswith("+json")
    ):
        status = "unexpected_content_type"
    elif code >= 400:
        status = "expected_negative"
    else:
        status = "passed"
    return {**result, "http": code, "status": status, "available": status == "passed"}


def browser_root(root):
    from .discovery import application

    return application(root)


def browser_state(root):
    try:
        root = browser_root(root)
        package = load(contained(root, "package.json"), {})
        deps = set(package.get("devDependencies") or {}) | set(
            package.get("dependencies") or {}
        )
        scripts = package.get("scripts") or {}
        configured = any(contained(root, c).is_file() for c in CONFIGS)
        if not (
            configured
            or deps & {"@playwright/test", "playwright"}
            or any("playwright test" in str(s) for s in scripts.values())
        ):
            return "not_detected"
        if not configured:
            return "missing_config"
        if not any(contained(root, c).is_file() for c in RUNNERS):
            return "missing_runner"
        return "available"
    except (ValueError, OSError, TypeError, AttributeError):
        return "needs_review"


def browser_urls(row, services):
    urls = {}
    for entry in [row, *row.get("dependencies", [])]:
        port = host_port(entry, services)
        if not port:
            return {}
        urls[entry.get("url_env", "E2E_URL")] = f"http://127.0.0.1:{port}"
    return urls


def approved_skips(report, allowed, total):
    stack = list(report.get("suites", []))
    skipped = []
    while stack:
        suite = stack.pop()
        stack.extend(suite.get("suites", []))
        for spec in suite.get("specs", []):
            for case in spec.get("tests", []):
                if case.get("status") == "skipped":
                    skipped.append(f"{spec.get('file')}:{spec.get('title')}")
    return (
        len(skipped) == total
        and len(set(skipped)) == total
        and set(skipped) <= set(allowed)
    )


def failure_detail(report):
    """Somente categoria, linha e nome simples da especificação. Sem logs e caminhos."""

    def entries(value):
        return value if isinstance(value, list) else []

    errors = []
    stack = list(entries(report.get("suites")))
    while stack:
        suite = stack.pop()
        if not isinstance(suite, dict):
            continue
        stack.extend(entries(suite.get("suites")))
        for spec in entries(suite.get("specs")):
            if not isinstance(spec, dict):
                continue
            for test in entries(spec.get("tests")):
                if not isinstance(test, dict) or test.get("status") == "expected":
                    continue
                for run_result in entries(test.get("results")):
                    if not isinstance(run_result, dict) or run_result.get(
                        "status"
                    ) not in ("timedOut", "failed", "interrupted"):
                        continue
                    if run_result.get("error"):
                        errors.append(run_result["error"])
                    errors.extend(entries(run_result.get("errors")))
                    if run_result.get("status") == "timedOut":
                        errors.append("Timeout")
    errors.extend(entries(report.get("errors")))
    detail = {"reason": "test_failure"}
    for error in errors:
        message = error.get("message") if isinstance(error, dict) else error
        if not isinstance(message, str):
            continue
        raw = message.lower()
        reason = next(
            (
                code
                for marker, code in (
                    ("executable doesn't exist", "missing_browser"),
                    ("distribution 'chrome'", "missing_browser"),
                    ("distribution 'msedge'", "missing_browser"),
                    ("browser was not found", "missing_browser"),
                    ("err_connection_refused", "unreachable"),
                    ("typeerror:", "type_error"),
                    ("expect(", "assertion"),
                    ("timeout", "timeout"),
                    ("timed out", "timeout"),
                )
                if marker in raw
            ),
            "test_failure",
        )
        location = error.get("location") if isinstance(error, dict) else None
        line = location.get("line") if isinstance(location, dict) else None
        detail = {"reason": reason}
        if type(line) is int and 0 < line < 10000000:
            detail["line"] = line
        if isinstance(location, dict):
            filename = str(location.get("file", "")).replace("\\", "/").split("/")[-1]
            if re.fullmatch(
                r"[\w.-]{1,100}\.spec\.[jt]sx?", filename
            ) and not TOKEN.search(filename):
                detail["file"] = filename
        if reason != "test_failure":
            break
    return detail


def browser(
    row,
    services,
    roots,
    *,
    browser_cache=None,
    override=None,
    database_target=None,
    specs=(),
):
    validate({"browser": row}, roots)
    urls = browser_urls(row, services)
    if row.get("dependencies") and not urls:
        return {"status": "missing_service"}
    root = roots[row["project"]]
    state = browser_state(root)
    if state not in ("available", "missing_runner"):
        return {"status": state}
    port = host_port(row, services)
    if not port:
        return {"status": "unpublished"}
    if row.get("provision"):
        from .browser_setup import provision

        return provision(
            root,
            row,
            services,
            roots,
            **(
                {"database_target": database_target, "specs": specs}
                if database_target
                else {}
            ),
        )
    if state != "available":
        return {"status": state}
    root = browser_root(root)
    # Usar instalação local, sem npx, downloads ou comandos npm arbitrários.
    node = shutil.which("node")
    if not node:
        return {"status": "missing_node"}
    if not front_compatible(probe(node, "--version")):
        return {"status": "incompatible_node"}
    runner = next(contained(root, c) for c in RUNNERS if contained(root, c).is_file())
    url = f"http://127.0.0.1:{port}"
    env = {
        **native_env(root),
        **urls,
        "PLAYWRIGHT_BASE_URL": url,
        "BASE_URL": url,
        "CI": "1",
    }
    if database_target:
        if (
            not re.fullmatch("kit-test-[0-9a-f]{32}-postgres0", database_target)
            or not specs
            or any(not re.fullmatch(r"[\w-]+\.spec\.ts", s) for s in specs)
        ):
            raise Blocked("Suíte isolada sem banco de teste próprio.")
        env["REPRO_BANCO"] = database_target
    elif specs:
        raise Blocked("Seleção de testes sem autorização.")
    if browser_cache:
        env["PLAYWRIGHT_BROWSERS_PATH"] = str(browser_cache)
    try:
        proc = run(
            [
                node,
                str(runner),
                "test",
                "--reporter=json",
                "--forbid-only",
                *[re.escape(s) + "$" for s in specs],
                *([f"--config={override}"] if override else []),
            ],
            cwd=root,
            env=env,
            timeout=1800,
            check=False,
        )
        report = json.loads(proc.stdout)
        stats = report["stats"]
        counts = {k: stats[k] for k in ("expected", "unexpected", "skipped", "flaky")}
        if not all(type(n) is int and n >= 0 for n in counts.values()):
            return {"status": "invalid_report"}
    except Blocked:
        return {"status": "runner_unavailable"}
    except (KeyError, ValueError, TypeError, OSError):
        return {"status": "invalid_report"}
    if proc.returncode or counts["unexpected"] or report.get("errors"):
        status = "failed"
    elif counts["flaky"]:
        status = "flaky"
    elif counts["expected"] == 0:
        status = "no_tests"
    elif counts["skipped"]:
        try:
            accepted = approved_skips(
                report, row.get("allowed_skips", []), counts["skipped"]
            )
        except (AttributeError, TypeError):
            return {"status": "invalid_report"}
        status = "passed" if accepted else "skipped"
    else:
        status = "passed"
    result = {"status": status, **counts}
    if status == "failed":
        result.update(failure_detail(report))
    return result


def database(row, services):
    """Somente leitura. Nunca executar semeadores, iniciar transações de escrita ou retornar dados."""
    unknown = {"status": "unknown", "offer_seed": False}
    validate({"database": row}, {})
    db = services.get(row["service"], {})
    if (
        db.get("state") != "healthy"
        or not re.fullmatch(r"[a-f0-9]{64}", db.get("id", ""))
        or not re.fullmatch(
            r"(?:docker\.io/library/)?postgres:[\w.-]+", db.get("image", "")
        )
    ):
        return unknown
    table = ".".join('"' + n + '"' for n in row["table"].split("."))
    sql = f"BEGIN READ ONLY; SET LOCAL statement_timeout='3s'; SELECT NOT EXISTS (SELECT 1 FROM {table} LIMIT 1); ROLLBACK;"
    try:
        p = docker(
            [
                "exec",
                "--user",
                "postgres",
                db["id"],
                "psql",
                "-X",
                "-w",
                "-qAt",
                "-v",
                "ON_ERROR_STOP=1",
                "-h",
                "/var/run/postgresql",
                "-U",
                row.get("user", "postgres"),
                "-d",
                row["database"],
                "-c",
                sql,
            ],
            check=False,
            timeout=10,
        )
    except Blocked:
        return unknown
    flag = p.stdout.strip()
    if p.returncode or flag not in ("t", "f"):
        return unknown
    return {
        "status": "empty_reference" if flag == "t" else "populated",
        "offer_seed": flag == "t",
    }
