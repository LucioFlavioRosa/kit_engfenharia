"""Testes gerados por templates fixos e execução em contêiner efêmero por tentativa."""

from __future__ import annotations

import base64
import json
import re
import subprocess
from uuid import uuid4

IMAGES = {".py": "python:3.12-slim", ".ts": "node:22-slim", ".js": "node:22-slim", ".mjs": "node:22-slim"}
REPEATS = 3

PYTHON = '''"""Execute com python -I teste.py caminho/do/modulo.py."""
import hashlib
import json
import runpy
import sys

case = json.loads(CASE_DATA)
function = runpy.run_path(sys.argv[1])[case["function"]]
actual = function(*case["args"])


def validate(value):
    if type(value) is list:
        for child in value:
            validate(child)
    elif type(value) is dict and all(type(key) is str for key in value):
        for child in value.values():
            validate(child)
    elif type(value) not in (bool, str, int, float, type(None)):
        raise TypeError("Resultado fora do contrato JSON")


def normalized(value):
    validate(value)
    return json.dumps(value, sort_keys=True, allow_nan=False, separators=(",", ":"))


observed = normalized(actual)
if observed != normalized(case["expected"]):
    print("fail:" + hashlib.sha256(observed.encode()).hexdigest())
    sys.exit(1)
print("pass")
'''

NODE = """// Execute com node --experimental-strip-types teste.mjs caminho/do/modulo.mts
import { createHash } from "node:crypto";
import { pathToFileURL } from "node:url";
import { isDeepStrictEqual } from "node:util";

const example = JSON.parse(CASE_DATA);
const subject = await import(pathToFileURL(process.argv[2]).href);
const actual = await subject[example.function](...example.args);
function validate(value) {
  if (value === null || typeof value === "string" || typeof value === "boolean") return;
  if (typeof value === "number" && Number.isFinite(value)) return;
  if (Array.isArray(value)) { for (const child of value) validate(child); return; }
  if (typeof value !== "object" || Object.getPrototypeOf(value) !== Object.prototype)
    throw new Error("Resultado fora do contrato JSON");
  for (const child of Object.values(value)) validate(child);
}
validate(actual);
if (!isDeepStrictEqual(actual, example.expected)) {
  console.log("fail:" + createHash("sha256").update(JSON.stringify(actual)).digest("hex"));
  process.exitCode = 1;
} else console.log("pass");
"""


def render(suffix, function, args, expected):
    payload = json.dumps({"function": function, "args": args, "expected": expected}, allow_nan=False)
    return (PYTHON if suffix == ".py" else NODE).replace("CASE_DATA", json.dumps(payload))


def image_id(suffix):
    result = subprocess.run(
        ["docker", "image", "inspect", "--format", "{{.Id}}", IMAGES[suffix]],
        capture_output=True,
        check=True,
        timeout=10,
    )
    identity = result.stdout.decode().strip()
    if not re.fullmatch("sha256:[0-9a-f]{64}", identity):
        raise ValueError("Identidade de imagem inválida.")
    return identity


# Dados do projeto entram por stdin. A saída do código fica limitada ao tmpfs.
BOOT = """set -eu
read -r test64
read -r source64
printf '%s' "$test64" | base64 -d > "$1"
printf '%s' "$source64" | base64 -d > "$2"
shift 2
code=0
"$@" > /tmp/result 2>/dev/null || code=$?
head -c 90 /tmp/result
exit "$code"
"""


def command(image, suffix, name):
    module = "subject.mts" if suffix == ".ts" else "subject.mjs"
    program = ["node", "--experimental-strip-types", "test.mjs", module]
    if suffix == ".py":
        program = ["python", "-I", "-B", "test.py", "subject.py"]
    return [
        "docker",
        "run",
        "--rm",
        "--interactive",
        "--pull=never",
        "--name",
        name,
        "--network=none",
        "--read-only",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--user=65534:65534",
        "--memory=256m",
        "--cpus=1",
        "--pids-limit=32",
        "--log-driver=none",
        "--tmpfs=/tmp:rw,noexec,nosuid,nodev,size=8m,mode=1777",
        "--workdir=/tmp",
        "--entrypoint=/bin/sh",
        image,
        "-c",
        BOOT,
        "kit",
        *program[-2:],
        *program,
    ]


def execute(source, script, suffix, image):
    name = "kit-regression-" + uuid4().hex
    payload = b"".join(base64.b64encode(value.encode()) + b"\n" for value in (script, source))
    try:
        result = subprocess.run(
            command(image, suffix, name), input=payload, capture_output=True, timeout=15, check=False
        )
    except subprocess.TimeoutExpired:
        subprocess.run(["docker", "rm", "-f", name], capture_output=True, timeout=10, check=False)
        return "timeout"
    output = result.stdout.decode("ascii", errors="replace").strip()
    if result.returncode == 0 and output == "pass":
        return output
    if result.returncode == 1 and re.fullmatch("fail:[0-9a-f]{64}", output):
        return output
    return "error"


def observed(value):
    return value == "pass" or bool(re.fullmatch("fail:[0-9a-f]{64}", value))


def verdict(base, head):
    if len(base) != REPEATS or len(head) != REPEATS or not all(observed(v) for v in base + head):
        return "inconclusive"
    if len(set(base)) != 1 or len(set(head)) != 1:
        return "unstable"
    if base[0] != "pass":
        return "changed_as_expected" if head[0] == "pass" else "preexisting"
    return "not_reproduced" if head[0] == "pass" else "reproduced"


def run(before, after, script, suffix):
    image = image_id(suffix)

    def repeat(source):
        return [execute(source, script, suffix, image) for _ in range(REPEATS)]

    base = repeat(before)
    head = repeat(after)
    return {"status": verdict(base, head), "base": base, "head": head, "image": image}
