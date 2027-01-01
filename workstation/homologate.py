"""Aceitação de um pacote offline em ambiente temporário, sem usar projetos reais."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
import venv
from pathlib import Path
from xml.etree import ElementTree
from zipfile import BadZipFile, ZipFile

ROOT = Path(__file__).resolve().parents[1]
CONTAINERS = {
    "test_daily_docker",
    "test_real_two_clients_and_regression",
    "test_container_gates",
    "test_real_hybrid_generated_image_and_host_to_container",
}


def extract(bundle, folder):
    with ZipFile(bundle) as archive:
        version = f"{sys.version_info.major}.{sys.version_info.minor}"
        if "plataformas.json" in archive.namelist():
            matrix = json.loads(archive.read("plataformas.json"))
            arch = platform.machine().lower()
            arch = {"amd64": "x64", "x86_64": "x64", "aarch64": "arm64"}.get(arch, arch)
            key = f"{platform.system().lower()}-{arch}-{version}"
            skill = archive.read("workstation/kit_local/SKILL.md")
            if (
                key not in matrix["targets"]
                or sys.maxsize <= 2**32
                or hashlib.sha256(skill).hexdigest() != matrix["skill_sha256"]
            ):
                raise ValueError("Pacote incompatível ou instruções divergentes.")
        elif archive.read("python-version.txt").decode().strip() != version:
            raise ValueError("Pacote de outra versão de Python.")
        manifest = json.loads(archive.read("wheels/sha256.json"))
        members = [
            n
            for n in archive.namelist()
            if n.startswith("wheels/") and n.endswith(".whl")
        ]
        if len(members) != len(manifest) or set(members) != {
            "wheels/" + n for n in manifest
        }:
            raise ValueError("Inventário de wheels inconsistente.")
        for filename, expected in manifest.items():
            if (
                Path(filename).name != filename
                or not filename.endswith(".whl")
                or "\\" in filename
            ):
                raise ValueError("Nome de pacote inválido.")
            data = archive.read("wheels/" + filename)
            if hashlib.sha256(data).hexdigest() != expected:
                raise ValueError("Integridade do pacote inválida.")
            (folder / filename).write_bytes(data)


def windows_shell():
    return shutil.which("pwsh") or shutil.which("powershell.exe")


def check_docker_report(xml):
    cases = ElementTree.parse(xml).findall(".//testcase")
    present = {t.attrib["name"] for t in cases if not len(t)}
    if not CONTAINERS <= present or any(
        t.find(s) is not None for t in cases for s in ("skipped", "error", "failure")
    ):
        raise ValueError("Ensaio Docker não exercitado por completo.")
    return {"status": "passed", "passed": len(cases), "scenarios": sorted(CONTAINERS)}


def include_partial(summary, out):
    path = out / "lab/resumo.json"
    if summary["phase"] == "compatibility" and path.is_file():
        try:
            partial = json.loads(path.read_bytes())
            if not isinstance(partial, dict):
                return
            summary["compatibility"] = partial
            reason = partial.get("journey", {}).get("reason")
            if reason:
                summary["reason"] = reason
        except (OSError, ValueError, AttributeError):
            return


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    parser.add_argument("output", type=Path, help="Pasta nova para as evidências")
    parser.add_argument(
        "--docker",
        action="store_true",
        help="Requer Docker local. O build pode baixar imagens e dependências.",
    )
    parser.add_argument(
        "--index", action="store_true", help="Exige CodeGraph 1.6.7 já instalado."
    )
    args = parser.parse_args()
    bundle = args.bundle.resolve()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    summary = {
        "result": "blocked",
        "system": platform.system(),
        "machine": platform.machine(),
        "python": platform.python_version(),
        "docker": {"status": "pending" if args.docker else "not_requested"},
        "calls": 0,
        "phase": "preflight",
    }
    start = time.monotonic()
    report = out / "resumo.json"

    def save(phase):
        summary.update(phase=phase, seconds=round(time.monotonic() - start, 1))
        report.write_text(
            json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        print(phase, flush=True)

    save("preflight")
    try:
        if sys.version_info < (3, 11) or not __debug__:
            raise ValueError("Use Python 3.11+ sem -O.")
        if os.name == "nt" and not windows_shell():
            raise ValueError(
                "Instale Windows PowerShell 5.1 ou PowerShell 7 e confira o PATH."
            )
        for required in [
            "git",
            *(["codegraph"] if args.index else []),
        ]:
            if not shutil.which(required):
                raise ValueError(f"Ferramenta ausente: {required}")
        summary["sha256"] = hashlib.sha256(bundle.read_bytes()).hexdigest()
        with (
            tempfile.TemporaryDirectory(prefix="kh-") as tmp,
            (out / "local.log").open("wb") as log,
        ):
            folder = Path(tmp).resolve()
            wheels = folder / "w"
            wheels.mkdir()
            save("integrity")
            extract(bundle, wheels)
            save("venv")
            prefix = folder / "v"
            venv.create(prefix, with_pip=True)
            python = prefix / (
                "Scripts/python.exe" if os.name == "nt" else "bin/python"
            )
            env = {
                k: v
                for k, v in os.environ.items()
                if not k.upper().startswith(
                    ("KIT_", "PYTHON", "PIP_", "GIT_", "PYTEST_")
                )
            }
            env.update(
                PYTHONUTF8="1",
                PYTHONDONTWRITEBYTECODE="1",
                PIP_NO_INDEX="1",
                PIP_DISABLE_PIP_VERSION_CHECK="1",
                KIT_HOME=str(folder / "private"),
                GIT_CONFIG_GLOBAL=os.devnull,
                GIT_CONFIG_NOSYSTEM="1",
                GIT_TERMINAL_PROMPT="0",
                PATH=str(python.parent) + os.pathsep + env.get("PATH", ""),
            )

            def run(*argv, timeout=1800):
                subprocess.run(
                    [str(python), *map(str, argv)],
                    cwd=ROOT,
                    env=env,
                    timeout=timeout,
                    check=True,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                )

            save("install")
            run(
                "-I",
                "-m",
                "pip",
                "--isolated",
                "--disable-pip-version-check",
                "install",
                "--no-index",
                "--no-cache-dir",
                "--only-binary=:all:",
                "--find-links",
                wheels,
                "kit-consultoria==0.1.0rc10",
                "quality-gates==2.1.1rc2",
            )
            save("compatibility")
            lab = out / "lab"
            run(
                "workstation/tests/ci_compatibility.py",
                lab,
                "--bundle",
                bundle,
                *(["--index"] if args.index else []),
            )
            summary["compatibility"] = json.loads((lab / "resumo.json").read_bytes())
            if args.docker:
                save("docker")
                context = folder / "image"
                context.mkdir()
                shutil.copy2(ROOT / "workstation/containers/Dockerfile", context)
                shutil.copy2(next(wheels.glob("quality_gates-*.whl")), context)
                tag = "kit-gates:local-" + uuid.uuid4().hex

                # O adaptador restringe o acesso ao daemon desta máquina.
                def docker(*cmd):
                    run(
                        "-I",
                        "-c",
                        "from kit_local.platform_check import docker; import sys; docker(sys.argv[1:],timeout=1200)",
                        *cmd,
                    )

                docker("build", "-t", tag, context)
                try:
                    env.update(
                        KIT_DOCKER_TESTS="1",
                        KIT_TEST_IMAGE=tag,
                        KIT_OFFLINE_TEST="0" if args.index else "1",
                    )
                    xml = out / "docker.xml"
                    run(
                        "-m",
                        "pytest",
                        "-q",
                        "-rs",
                        f"--junitxml={xml}",
                        "workstation/tests/test_runtime.py",
                        "workstation/tests/test_activity9.py::test_daily_docker",
                        "workstation/tests/test_gate_runtime.py",
                    )
                    summary["docker"] = check_docker_report(xml)
                finally:
                    docker("image", "rm", tag)
                for key, script in (
                    ("journey", "ci_consulting"),
                    ("links", "ci_links"),
                ):
                    save("docker_" + key)
                    task = subprocess.run(
                        [str(python), "-I", f"workstation/tests/{script}.py"],
                        cwd=ROOT,
                        env=env,
                        check=True,
                        timeout=1800,
                        stdout=subprocess.PIPE,
                        stderr=log,
                    )
                    summary["docker"][key] = json.loads(task.stdout)
        summary["result"] = "passed"
        save("complete")
    except (
        OSError,
        RuntimeError,
        ValueError,
        subprocess.SubprocessError,
        KeyError,
        ElementTree.ParseError,
        BadZipFile,
    ) as exc:
        summary["error_type"] = type(exc).__name__
        include_partial(summary, out)
        if summary["phase"].startswith("docker"):
            summary["docker"]["status"] = "failed"
        for xml in (out / "lab/pytest.xml", out / "docker.xml"):
            if xml.is_file():
                try:
                    cases = ElementTree.parse(xml).findall(".//testcase")
                except (OSError, ElementTree.ParseError):
                    continue
                if xml.name == "docker.xml":
                    summary["docker"]["passed"] = sum(
                        all(t.find(s) is None for s in ("failure", "error", "skipped"))
                        for t in cases
                    )
                    summary["docker"]["total"] = len(cases)
                summary.setdefault("failed_tests", []).extend(
                    t.attrib["name"].split("[", 1)[0]
                    for t in cases
                    if t.find("failure") is not None or t.find("error") is not None
                )
        if isinstance(exc, subprocess.CalledProcessError):
            summary["exit_code"] = exc.returncode
        save(summary["phase"])
        print(
            "Validação bloqueada. Consulte local.log somente nesta máquina.",
            file=sys.stderr,
        )
        return 2
    finally:
        print("Resumo para compartilhar:", report, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
