"""Contrato local versionado. Nunca importa código da aplicação ou comandos do CI."""

from __future__ import annotations

import json
import re
import tomllib

import yaml

from . import probes
from .core import Blocked, contained

CONTRACTS = ("openapi.json", "openapi.yaml", "openapi.yml")


def policy(root):
    path = contained(root, "kit.validation.toml")
    if not path.is_file():
        return {}
    if path.stat().st_size > 512000:
        raise Blocked("Política de validação grande demais.")
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8-sig"))
    except (ValueError, RecursionError) as exc:
        raise Blocked("Revise kit.validation.toml.") from exc
    probes.require(
        type(data.get("schema")) is int
        and data["schema"] == 1
        and not data.keys()
        - {"schema", "endpoints", "api", "database", "browser", "ci_required"}
    )
    probes.require(type(data.get("ci_required", False)) is bool)
    for section in ("browser", "database", "api"):
        if section in data:
            probes.require(isinstance(data[section], dict))
    probes.require(isinstance(data.get("endpoints", []), list))
    return data


def discover(root):
    files = [p for n in CONTRACTS if (p := contained(root, n)).is_file()]
    if not files:
        return None
    if len(files) != 1 or files[0].stat().st_size > 2000000:
        raise Blocked("Exige um único contrato OpenAPI local de até 2 MB.")
    path = files[0]
    try:
        text = path.read_text(encoding="utf-8-sig")
        if path.suffix == ".json":
            data = json.loads(text)
        else:
            if any(
                isinstance(
                    t,
                    (
                        yaml.tokens.AnchorToken,
                        yaml.tokens.AliasToken,
                        yaml.tokens.TagToken,
                    ),
                )
                for t in yaml.scan(text)
            ):
                raise Blocked("Use OpenAPI local sem âncoras ou tags YAML.")
            data = yaml.safe_load(text)
    except (ValueError, RecursionError, yaml.YAMLError) as exc:
        raise Blocked("Contrato OpenAPI local inválido.") from exc
    probes.require(
        isinstance(data, dict)
        and str(data.get("openapi", "")).startswith("3.")
        and isinstance(data.get("paths"), dict)
    )
    routes = {}
    for path, entry in data["paths"].items():
        probes.require(isinstance(path, str) and isinstance(entry, dict))
        if "get" not in entry and "$ref" not in entry:
            continue
        operation = entry.get("get", {})
        probes.require(isinstance(operation, dict))
        params = entry.get("parameters", []) + operation.get("parameters", [])
        probes.require(
            isinstance(params, list) and all(isinstance(p, dict) for p in params)
        )
        codes = operation.get("responses", {})
        probes.require(isinstance(codes, dict))
        expected = next(
            (c for c in (200, 204, 202) if str(c) in codes or c in codes), None
        )
        if (
            not expected
            or not re.fullmatch(r"/[A-Za-z0-9_./~-]*", path)
            or operation.get("security", data.get("security"))
            or operation.get("requestBody")
            or "$ref" in entry
            or "$ref" in operation
            or any(p.get("required") or "$ref" in p for p in params)
        ):
            routes[path] = None
        else:
            routes[path] = expected
    return routes


def enrich(roots, plan):
    gaps = []
    endpoints = list(plan.get("endpoints", []))
    for alias, root in sorted(roots.items()):
        spec = policy(root)
        routes = discover(root)
        if "api" in spec:
            target = spec["api"]
            probes.target(target, {"prefix", "paths"})
            selected = target.get("paths")
            if selected is not None:
                probes.require(
                    isinstance(selected, list)
                    and 0 < len(selected) <= 100
                    and all(isinstance(p, str) for p in selected)
                    and len(set(selected)) == len(selected)
                )
                routes = {path: (routes or {}).get(path) for path in selected}
            prefix = target.get("prefix", "")
            probes.require(
                isinstance(prefix, str)
                and (not prefix or prefix.startswith("/") and not prefix.endswith("/"))
            )
            missing = not routes
            for path, status in sorted((routes or {}).items()):
                if any(
                    isinstance(row, dict)
                    and row.get("path") == prefix + path
                    and row.get("service") == target["service"]
                    and row.get("port") == target["port"]
                    and type(row.get("expect", 200)) is int
                    and 200 <= row.get("expect", 200) < 300
                    for row in spec.get("endpoints", [])
                ):
                    if not status:
                        missing = True
                    continue
                if not status:
                    missing = True
                    continue
                endpoints.append(
                    {
                        "service": target["service"],
                        "port": target["port"],
                        "path": prefix + path,
                        "expect": status,
                    }
                )
            if missing:
                gaps.append(alias + ":contract")
        elif routes and not spec.get("endpoints"):
            gaps.append(alias + ":contract")
        endpoints.extend(spec.get("endpoints", []))
        for key in ("browser", "database"):
            if key in spec:
                if key in plan:
                    raise Blocked(
                        "Mais de uma declaração de "
                        + key
                        + ". Revise o escopo da pilha."
                    )
                plan[key] = dict(spec[key])
                if key == "browser":
                    probes.require(not plan[key].keys() & {"project", "provision"})
                    plan[key].update(project=alias, provision=True)
    if endpoints:
        plan["endpoints"] = endpoints
    return probes.validate(plan, roots), gaps


def enforce(roots, plan):
    """Um --input ou plano legado não pode retirar verificações da política."""
    required, _ = enrich(roots, {})
    for k in ("database", "browser"):
        if k in required and required[k] != plan.get(k):
            raise Blocked("O plano diverge da política de " + k + ".")
    if any(
        row not in plan.get("endpoints", []) for row in required.get("endpoints", [])
    ):
        raise Blocked("O plano não inclui as rotas obrigatórias.")
    for alias, root in roots.items():
        path = contained(root, "quality-gates.toml")
        test = (
            tomllib.loads(path.read_text(encoding="utf-8-sig")).get("test_evidence", {})
            if path.is_file()
            else {}
        )
        probes.require(isinstance(test, dict))
        if policy(root) or test:
            opts = plan.get("projects", {}).get(alias, {})
            if (
                not plan.get("gates")
                or opts.get("min_tests", 1) < test.get("min_tests", 1)
                or not set(test.get("required_suites", []))
                <= set(opts.get("required_suites", []))
                or not set(opts.get("allowed_skips", []))
                <= set(test.get("allowed_skips", []))
            ):
                raise Blocked("O plano reduz os requisitos da política de testes.")
