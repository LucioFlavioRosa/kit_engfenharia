"""Serviços locais explicitamente autorizados, sem reutilizar PID de outro processo."""

from __future__ import annotations

import os
import shutil
import subprocess

import psutil

from .core import Blocked, contained, home, load, run, write


def path_for(config, key):
    return contained(home(), "native", config.client, key + ".json")


def child(config, key):
    record = load(path_for(config, key))
    if not record:
        return None
    try:
        process = psutil.Process(record["pid"])
        if (
            process.create_time() != record["created"]
            or process.status() == psutil.STATUS_ZOMBIE
        ):
            return None
        return process
    except psutil.NoSuchProcess:
        return None


def native_env(root):
    env = {
        k: v
        for k, v in os.environ.items()
        if k.upper()
        in {
            "PATH",
            "HOME",
            "USERPROFILE",
            "APPDATA",
            "LOCALAPPDATA",
            "SYSTEMROOT",
            "PROGRAMFILES",
            "PROGRAMFILES(X86)",
            "PROGRAMW6432",
            "TMP",
            "TEMP",
            "LANG",
            "PATHEXT",
            "COMSPEC",
        }
    }
    venv = root / ".venv"
    folders = [root / "node_modules/.bin"]
    if venv.is_dir():
        env["VIRTUAL_ENV"] = str(venv)
        folders.append(venv / ("Scripts" if os.name == "nt" else "bin"))
    env["PATH"] = os.pathsep.join(map(str, folders)) + os.pathsep + env["PATH"]
    return env


def start(config, key, links=None):
    if child(config, key):
        return
    root = config.paths[key]
    env = {**native_env(root), **(links or {})}
    args = config.native[key]
    tool = shutil.which(args[0], path=env["PATH"])
    if not tool:
        raise Blocked("Comando local ausente. Verifique o ambiente virtual do projeto.")
    proc = subprocess.Popen(
        [tool, *args[1:]],
        cwd=root,
        env=env,
        start_new_session=True,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        write(
            path_for(config, key),
            {
                "pid": proc.pid,
                "created": psutil.Process(proc.pid).create_time(),
                "links": links or {},
                "configuration": config.fingerprint(),
            },
        )
    except BaseException:
        if proc.poll() is None:
            proc.terminate()
        raise


def status(config, key, links=None):
    proc = child(config, key)
    if not proc:
        return {"state": "stopped", "ports": {}}
    state = load(path_for(config, key), {})
    if state.get("configuration") != config.fingerprint() or (
        links is not None and links != state.get("links", {})
    ):
        return {"state": "stale", "ports": {}}
    health = config.meta[key].get("health")
    ok = (
        not health
        or run(
            health,
            cwd=config.paths[key],
            env={**native_env(config.paths[key]), **(links or state.get("links", {}))},
            timeout=6,
            check=False,
        ).returncode
        == 0
    )
    return {
        "state": ("healthy" if health else "running") if ok else "starting",
        "ports": {},
        "rss": proc.memory_info().rss,
    }


def stop(config, key):
    proc = child(config, key)
    if proc:
        children = proc.children(recursive=True)
        for member in [*children, proc]:
            try:
                member.terminate()
            except psutil.NoSuchProcess:
                pass
        _, alive = psutil.wait_procs([proc, *children], timeout=8)
        if alive:
            raise Blocked(
                "O processo não encerrou. Confira-o manualmente antes de repetir."
            )
    path_for(config, key).unlink(missing_ok=True)
