"""Ensaio de distribuição em prefixo vazio, sem tocar na instalação do usuário."""

import argparse
import json
import os
import platform
import shutil
import subprocess
import tempfile
from pathlib import Path
from zipfile import ZipFile


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("bundle", type=Path)
    parser.add_argument(
        "--powershell",
        action="store_true",
        help="exercitar install.ps1 também fora do Windows",
    )
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()

    def report(stage, **details):
        if args.report:
            args.report.write_text(
                json.dumps({"stage": stage, **details}), encoding="utf-8"
            )

    report("extraction")
    windows = os.name == "nt"
    powershell = windows or args.powershell
    pwsh = shutil.which("pwsh") if powershell else None
    if windows and not pwsh:
        pwsh = shutil.which("powershell.exe")
    if powershell and not pwsh:
        parser.error(
            "PowerShell 7 (pwsh) não encontrado. Inclua a pasta do pwsh no PATH "
            "desta sessão e repita o ensaio. Uma cópia portátil é suficiente."
        )
    print(platform.system(), platform.machine(), platform.python_version())
    with tempfile.TemporaryDirectory(prefix="kit-piloto-") as tmp:
        root = Path(tmp).resolve()
        target = root / "Área de teste"
        with ZipFile(args.bundle) as archive:
            if archive.testzip():
                raise ValueError("Arquivo de distribuição corrompido")
            archive.extractall(root)
        command = (
            [
                pwsh,
                "-NoProfile",
                "-NonInteractive",
                "-File",
                str(root / "install.ps1"),
                "-Prefix",
                str(target),
            ]
            if powershell
            else ["sh", str(root / "install.sh"), "--prefix", str(target)]
        )

        def call(stage, *extra, expected=0):
            report(stage)
            try:
                proc = subprocess.run(
                    [*command, *extra],
                    cwd=root,
                    timeout=300,
                    check=False,
                    stdin=subprocess.DEVNULL,
                    stderr=subprocess.PIPE,
                )
            except subprocess.TimeoutExpired:
                report(stage, reason="installer_timeout")
                raise
            if proc.returncode != expected:
                codes = (
                    "KIT_PACKAGE_INVALID",
                    "KIT_RUNTIME_MISSING",
                    "KIT_INSTALL_TIMEOUT",
                    "KIT_INSTALL_FAILED",
                    "KIT_RUNTIME_TIMEOUT",
                )
                reason = next(
                    (c for c in codes if c.encode() in proc.stderr), "installer_failed"
                )
                report(stage, reason=reason, exit_code=proc.returncode)
                raise RuntimeError(f"{stage}: {reason} ({proc.returncode})")

        call("preview", "-DryRun" if powershell else "--dry-run")
        assert not target.exists()
        call("install")
        state = target / ".kit-engenharia"
        version = (state / "current").read_bytes()
        call("reinstall")
        assert len(list((state / "versions").iterdir())) == 1
        exe = target / ".local/bin" / ("kit.cmd" if windows else "kit")
        assert (
            exe.exists() and (target / ".agents/skills/kit-ambiente/SKILL.md").is_file()
        )
        report("launcher")
        for agent in (".agents", ".claude"):
            skill = target / agent / "skills/kit-ambiente/SKILL.md"
            assert (
                skill.read_bytes()
                == (root / "workstation/kit_local/SKILL.md").read_bytes()
            )
        runtime = (
            state
            / "versions"
            / version.decode().strip()
            / ("Scripts/python.exe" if windows else "bin/python")
        )
        actual = (
            subprocess.check_output(
                [
                    str(runtime),
                    "-I",
                    "-c",
                    "import platform;print(platform.python_version())",
                ],
                stdin=subprocess.DEVNULL,
                timeout=15,
            )
            .decode()
            .strip()
        )
        result = subprocess.run(
            [str(exe), "doctor", "--mode", "native", "--json"],
            cwd=root,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=90,
            check=True,
        )
        assert json.loads(result.stdout)["previous_install"]
        # A adulteração deve falhar antes de ativar uma versão ou invalidar a anterior.
        wheel = next((root / "wheels").glob("kit_consultoria-*.whl"))
        with wheel.open("ab") as fp:
            fp.write(b"changed")
        call("tamper", expected=2)
        assert (state / "current").read_bytes() == version
        customized = target / ".claude/skills/kit-ambiente/SKILL.md"
        customized.write_text("local", encoding="utf-8")
        call("uninstall", "-Action" if powershell else "--action", "uninstall")
        assert not exe.exists() and customized.read_text(encoding="utf-8") == "local"
        report("complete", installed_python=actual, integrations=2)
        print("Python instalado no prefixo isolado", actual)


if __name__ == "__main__":
    main()
