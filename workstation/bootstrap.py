"""Instalador por usuário. Só a biblioteca padrão é usada antes da instalação."""

import argparse
import hashlib
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import venv
from pathlib import Path
from uuid import uuid4

SOURCE = Path(__file__).resolve().parents[1]
WIN = os.name == "nt"


def root():
    p = Path(os.environ.get("KIT_HOME", Path.home() / ".kit-engenharia")).expanduser()
    if p.is_symlink() or not p.is_absolute() or p == Path.home() or p == Path(p.anchor):
        raise ValueError("Selecione uma pasta exclusiva do usuário.")
    return p.resolve()


def launcher():
    return Path.home() / ".local" / "bin" / ("kit.cmd" if WIN else "kit")


def hash_bytes(data):
    return hashlib.sha256(data).hexdigest()


def manifest(wheels):
    files = sorted(wheels.glob("*.whl"))
    if not files or any(p.is_symlink() or not p.is_file() for p in files):
        raise ValueError("Pacote local sem wheels válidos.")
    return {p.name: hash_bytes(p.read_bytes()) for p in files}


def fingerprint(wheels):
    sha = hashlib.sha256()
    sha.update(str(sys.version_info[:2]).encode())
    if wheels:
        hashes = manifest(wheels)
        if hashes != json.loads((wheels / "sha256.json").read_bytes()):
            raise ValueError(
                "Integridade do pacote inválida. Obtenha novamente o pacote aprovado."
            )
        sha.update(json.dumps(hashes, sort_keys=True).encode())
    else:
        for name in (
            "gates/quality_gates",
            "gates/pyproject.toml",
            "gates/setup.py",
            "workstation/kit_local",
            "workstation/pyproject.toml",
            "benchmarks",
            "skills/kit",
            "skills/mattpocock",
            "examples",
            "evals",
        ):
            path = SOURCE / name
            for f in sorted(path.rglob("*") if path.is_dir() else [path]):
                if f.is_file() and f.suffix in {
                    ".py",
                    ".md",
                    ".toml",
                    ".yml",
                    ".json",
                    ".yaml",
                }:
                    sha.update(str(f.relative_to(SOURCE)).encode())
                    sha.update(f.read_bytes())
    return sha.hexdigest()[:24]


def interpreter(directory):
    return directory / ("Scripts/python.exe" if WIN else "bin/python")


def build(directory, wheels):
    directory.mkdir(parents=True, exist_ok=True)
    (directory / ".incomplete").touch()
    venv.create(directory, with_pip=True)
    cmd = [
        str(interpreter(directory)),
        "-I",
        "-m",
        "pip",
        "install",
        "--disable-pip-version-check",
    ]
    if wheels:
        cmd.extend(
            [
                "--no-index",
                "--only-binary=:all:",
                "--find-links",
                str(wheels),
                "kit-consultoria",
                "quality-gates",
            ]
        )
    else:
        cmd.extend([str(SOURCE / "gates"), str(SOURCE / "workstation")])
    subprocess.run(cmd, check=True, timeout=1200)


def validate(directory):
    python = str(interpreter(directory))
    if not Path(python).exists():
        return False
    return all(
        subprocess.run(
            [python, "-I", "-m", *args], capture_output=True, check=False, timeout=60
        ).returncode
        == 0
        for args in (
            ["pip", "check"],
            ["kit_local.cli", "--help"],
            ["quality_gates.cli", "--help"],
        )
    )


def atomic(path, blob, exe=False):
    if path.is_symlink():
        raise ValueError("Há um atalho no destino. Confira a instalação.")
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as fp:
        fp.write(blob)
        temp = Path(fp.name)
    if exe:
        temp.chmod(0o755)
    os.replace(temp, path)


def files_for(directory):
    python = str(interpreter(directory))
    if WIN:
        body = (
            '@echo off\r\n"'
            + python.replace("%", "%%")
            + '" -I -m kit_local.cli %*\r\n'
        )
    else:
        body = "#!/bin/sh\nexec " + shlex.quote(python) + ' -I -m kit_local.cli "$@"\n'
    result = {launcher(): body.encode()}
    for agent in (".agents", ".claude"):
        dest = Path.home() / agent / "skills/kit-ambiente/SKILL.md"
        result[dest] = (SOURCE / "workstation/kit_local/SKILL.md").read_bytes()
    return result


def checked_version(value):
    if not re.fullmatch("[a-f0-9]{24}", value):
        raise ValueError("Referência de versão inválida.")
    return value


def manage(action, apply, wheels):
    base = root()
    file = base / "install.json"
    saved = json.loads(file.read_bytes()) if file.is_file() else {}
    current = saved.get("active")
    digest = fingerprint(wheels) if action == "install" else saved.get("previous")
    uninstall = action == "uninstall"
    if not digest and not uninstall:
        raise ValueError("Não há instalação anterior para restaurar.")
    folder = base / "versions" / checked_version(digest or current or "0" * 24)
    if folder.is_symlink() or folder.parent.is_symlink():
        raise ValueError("Versão não gerenciada.")
    outputs = files_for(folder)
    old = saved.get("files", {})
    preserved = []
    for dest in list(outputs):
        if dest.is_symlink() or (
            dest.exists() and hash_bytes(dest.read_bytes()) != old.get(str(dest))
        ):
            if dest == launcher() and not uninstall:
                raise ValueError(
                    "Já existe outro comando kit. Confira a instalação sem sobrescrevê-lo."
                )
            preserved.append(str(dest))
            del outputs[dest]
    summary = {
        "preview": not apply,
        "action": action,
        "preserved": preserved,
        "launcher": str(launcher()),
        "version": digest,
    }
    if not apply:
        return summary
    if uninstall:
        for dest in outputs:
            if str(dest) in old:
                dest.unlink(missing_ok=True)
        (base / "current").unlink(missing_ok=True)
        file.unlink(missing_ok=True)
        return summary
    if not folder.exists() or not validate(folder):
        if action != "install" or (
            folder.exists() and not (folder / ".incomplete").is_file()
        ):
            raise ValueError(
                "Versão incompleta ou modificada. Preserve o ambiente e verifique a origem."
            )
        if folder.exists():
            folder.rename(folder.with_name("interrupted-" + uuid4().hex))
        folder.parent.mkdir(exist_ok=True, parents=True, mode=0o700)
        # A marca pertence ao instalador. Uma interrupção não ativa uma versão parcial.
        try:
            build(folder, wheels)
            if not validate(folder):
                raise ValueError("Pacote reprovado na autovalidação.")
        except BaseException:
            if folder.exists():
                (folder / ".incomplete").touch()
            raise
    (folder / ".incomplete").unlink(missing_ok=True)
    prior = saved.get("previous") if current == digest else current
    journal = {
        p: p.read_bytes() if p.exists() else None
        for p in [*outputs, file, base / "current"]
    }
    try:
        for dest, blob in outputs.items():
            atomic(dest, blob, dest == launcher())
        atomic(
            file,
            json.dumps(
                {
                    "active": digest,
                    "previous": prior,
                    "files": {str(k): hash_bytes(v) for k, v in outputs.items()},
                }
            ).encode(),
        )
        atomic(base / "current", digest.encode())
    except BaseException:
        for dest, data in journal.items():
            if data is None:
                dest.unlink(missing_ok=True)
            else:
                atomic(dest, data, dest == launcher())
        raise
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--action", choices=("install", "rollback", "uninstall"), default="install"
    )
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--wheelhouse", type=Path)
    args = parser.parse_args()
    try:
        wheels = args.wheelhouse or (
            SOURCE / "wheels" if (SOURCE / "wheels").is_dir() else None
        )
        print(
            json.dumps(
                manage(args.action, not args.dry_run, wheels), ensure_ascii=False
            )
        )
        if not args.dry_run and args.action == "install":
            print(
                "Confirme com kit doctor. Se necessário adicione ao PATH do usuário:",
                launcher().parent,
            )
    except (ValueError, OSError, subprocess.SubprocessError) as e:
        parser.exit(
            2,
            (
                str(e)
                if isinstance(e, ValueError)
                else "Instalação interrompida. Confira o Python, a origem e as permissões e repita o comando."
            )
            + "\n",
        )


if __name__ == "__main__":
    main()
