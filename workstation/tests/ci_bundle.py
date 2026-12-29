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
    args = parser.parse_args()
    windows = os.name == "nt"
    powershell = windows or args.powershell
    pwsh = shutil.which("pwsh") if powershell else None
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

        def call(*extra, expected=0):
            proc = subprocess.run(
                [*command, *extra], cwd=root, timeout=300, check=False
            )
            assert proc.returncode == expected

        call("-DryRun" if powershell else "--dry-run")
        assert not target.exists()
        call()
        state = target / ".kit-engenharia"
        version = (state / "current").read_bytes()
        call()
        assert len(list((state / "versions").iterdir())) == 1
        exe = target / ".local/bin" / ("kit.cmd" if windows else "kit")
        assert (
            exe.exists() and (target / ".agents/skills/kit-ambiente/SKILL.md").is_file()
        )
        result = subprocess.run(
            [str(exe), "doctor", "--mode", "native", "--json"],
            cwd=root,
            capture_output=True,
            timeout=90,
            check=True,
        )
        assert json.loads(result.stdout)["previous_install"]
        # A adulteração deve falhar antes de ativar uma versão ou invalidar a anterior.
        wheel = next((root / "wheels").glob("kit_consultoria-*.whl"))
        with wheel.open("ab") as fp:
            fp.write(b"changed")
        call(expected=2)
        assert (state / "current").read_bytes() == version
        customized = target / ".claude/skills/kit-ambiente/SKILL.md"
        customized.write_text("local", encoding="utf-8")
        call("-Action" if powershell else "--action", "uninstall")
        assert not exe.exists() and customized.read_text(encoding="utf-8") == "local"


if __name__ == "__main__":
    main()
