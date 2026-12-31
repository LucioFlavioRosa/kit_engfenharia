"""Somente retomada explícita de uma rodada de gates interrompida no mesmo cliente."""

import hashlib
import json
import time

from . import integration, maintenance, plans, projects
from .core import Blocked, contained, home, load, name, write


def identity(root, roots, options, image):
    info = projects.describe(root)
    if info["dirty"]:
        return None
    ref = maintenance.policy(root).get("kit", {}).get("base", "origin/main")
    base = projects.git(root, "merge-base", "HEAD", ref).stdout.strip()
    return {
        "head": info["commit"],
        "base": base,
        "signature": plans.fingerprint(roots),
        "options": options,
        "image": integration.resolve(image),
        "dependencies": {
            key: integration.resolve(integration.CATALOG[key])
            for key in options.get("services", [])
        },
    }


class Round:
    def __init__(self, client, roots, plan, retry):
        self.roots = roots
        self.path = contained(home(), "recovery", name(client) + ".json")
        digest = hashlib.sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest()
        self.data = {"schema": 1, "created": time.time(), "plan": digest, "passed": {}}
        old = load(self.path) if retry else None
        if (
            isinstance(old, dict)
            and old.get("schema") == 1
            and old.get("plan") == digest
            and isinstance(old.get("passed"), dict)
            and type(old.get("created")) in (int, float)
            and 0 <= time.time() - old["created"] < 3600
        ):
            self.data = old
        write(self.path, self.data)

    def start(self, alias, options, image):
        stamp = identity(self.roots[alias], self.roots, options, image)
        previous = self.data["passed"].get(alias, {})
        check = previous.get("result", {})
        if (
            stamp
            and previous.get("identity") == stamp
            and check.get("status") == "passed"
            and check.get("tests") == "passed"
            and check.get("checks", {}).get("testes") in ("PASSOU", "OK")
        ):
            return stamp, {**check, "resumed": True}
        return stamp, None

    def save(self, alias, stamp, options, image, report, result):
        if stamp and result["status"] == "passed":
            if (
                identity(self.roots[alias], self.roots, options, image) != stamp
                or report.get("image_id") != stamp["image"]
                or report.get("head_sha") != stamp["head"]
                or report.get("base_sha") != stamp["base"]
            ):
                raise Blocked("Projeto, base ou imagem mudou. Repita a verificação.")
            self.data["passed"][alias] = {"identity": stamp, "result": result}
            write(self.path, self.data)

    def finish(self):
        self.path.unlink(missing_ok=True)
