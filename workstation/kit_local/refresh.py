"""Atualização restrita às aplicações. A base e o encaminhador ficam fora do Compose de edição."""

from __future__ import annotations

import json
from pathlib import Path

from . import autonomy, draft, images, integration, own_stack, sandbox
from .core import Blocked, contained, load, write
from .platform_check import docker


def vite(service):
    """Manter o código da aplicação Vite montado em leitura na cópia privada."""
    app = Path(service["volumes"][0]["source"])
    if not (app / "src").is_dir():
        return
    service["volumes"].append(
        {
            "type": "bind",
            "source": str(app / "src"),
            "target": "/tmp/app/src",
            "read_only": True,
        }
    )
    service["environment"]["CHOKIDAR_USEPOLLING"] = "true"
    command = """node -e "const fs=require('fs'); for(const f of fs.readdirSync('/src')) if(f!=='src') fs.cpSync('/src/'+f,'/tmp/app/'+f,{recursive:true})" """
    service["command"][-1] = service["command"][-1].replace(
        "cp -R /src/. /tmp/app/", command
    )


def template(file, services, name):
    # Não persistir tokens do perfil local. Recuperar os valores do próprio processo verificado.
    write(
        file,
        {
            "services": {
                key: {**svc, "environment": sorted(svc.get("environment", {}))}
                for key, svc in services.items()
            },
            "networks": {"default": {"external": True, "name": name}},
        },
    )


def restore_environment(ticket, key, svc):
    ident = ticket["ids"][ticket["name"] + "-own-" + key][0]
    pairs = json.loads(docker(["inspect", "-f", "{{json .Config.Env}}", ident]).stdout)
    values = dict(pair.split("=", 1) for pair in pairs)
    if set(svc["environment"]) - set(values):
        raise Blocked("O perfil da aplicação mudou. Confira o ambiente da sessão.")
    svc["environment"] = {k: values[k].replace("$", "$$") for k in svc["environment"]}


def recover(ticket, current):
    ids = ticket["ids"]
    if ids.keys() != current.keys() or any(
        row[:2] != ids[key][:2] or row[2] not in {"running", "exited"}
        for key, row in current.items()
    ):
        raise Blocked(
            "Um recurso da sessão mudou ou está ausente. Preserve os dados e confira a identidade com a equipe técnica."
        )
    stopped = [v[0] for v in current.values() if v[2] == "exited"]
    if stopped:
        docker(
            ["start", *stopped],
            timeout=180,
            reason="Não consegui retomar os serviços locais. Confira o Docker.",
        )
    return len(stopped)


def hot_reload(folder, svc, delta):
    mounts = [
        entry["source"] for entry in svc["volumes"] if entry["target"] == "/tmp/app/src"
    ]
    return bool(mounts) and all(
        contained(folder, key).is_relative_to(Path(mounts[0]))
        for key in draft.changed(delta)
    )


def update(ticket, roots, folder, spec, report, updates, owned, marker):
    """Não adotar IDs inesperados. Conferir os novos IDs das imagens e todos os serviços não alterados."""
    file = contained(folder, "kit-compose.json")
    config = load(file)
    if not config or autonomy.digest(config) != ticket.get("template"):
        raise Blocked(
            "A receita privada mudou. Preserve o banco e confira a sessão antes de prosseguir."
        )
    name = ticket["name"]
    generated = spec["kind"] == "generated"
    base = ["compose", "-p", name, "-f"]
    refresh = {}
    modes = {}
    for alias, item in updates.items():
        key = item["service"]
        if key not in config["services"] or key not in draft.bindings(spec).values():
            raise Blocked(
                "Aplicação sem serviço exclusivo. Confira o plano de atualização."
            )
        path = contained(folder, alias if generated else roots[alias].name)
        svc = config["services"][key]
        draft.sync_files(roots[alias], path, item)
        if generated and key == "web0" and hot_reload(path, svc, item["changes"]):
            modes[key] = "vite"
            continue
        if generated:
            if "dependencies" in item["kinds"]:
                tag, _ = images.prepare(path, report["components"][alias]["build"])
                svc["image"] = integration.resolve(tag)
                sandbox.architecture(svc["image"])
            refresh[key] = svc["image"]
            modes[key] = "rebuild" if "dependencies" in item["kinds"] else "recreate"
        else:
            if not svc.get("build"):
                raise Blocked("Não há compilação segura para o serviço " + key + ".")
            own_stack.budget(config["services"], folder)
            docker(
                [*base, str(file), "build", "-q", key],
                timeout=1500,
                reason="A compilação de "
                + key
                + " falhou. Confira a alteração e repita.",
            )
            refresh[key] = integration.resolve(svc["image"])
            modes[key] = "rebuild"
    if not refresh:
        return modes
    if owned(name) != ticket["ids"]:
        raise Blocked("A identidade da sessão mudou durante a preparação.")
    runtime = contained(folder, "edit.json")
    if generated:
        config["services"] = {k: config["services"][k] for k in refresh}
        for key, svc in config["services"].items():
            restore_environment(ticket, key, svc)
    try:
        if generated:
            write(runtime, config)
        docker(
            [
                *base,
                str(runtime if generated else file),
                "up",
                "--no-deps",
                "--force-recreate",
                "--no-build",
                "-d",
                *refresh,
            ],
            timeout=600,
            reason="Não consegui atualizar as aplicações selecionadas. Confira a sessão antes de retomar.",
        )
    finally:
        if generated:
            runtime.unlink(missing_ok=True)
    current = owned(name)
    prior = ticket["ids"]
    expected = {name + "-own-" + key: image for key, image in refresh.items()}
    if (
        current.keys() != prior.keys()
        or not expected.keys() <= current.keys()
        or any(
            (row[1] != expected[key] or row[0] == prior[key][0])
            if key in expected
            else row != prior[key]
            for key, row in current.items()
        )
    ):
        raise Blocked(
            "Uma identidade inesperada apareceu durante a atualização. Preserve os recursos e confira o Docker."
        )
    if not generated:
        # Guardar IDs observados no serviço anterior. Uma etiqueta sozinha não prova a origem.
        retired = set(ticket.get("retired", []))
        retired.update(prior[k][1] for k in expected if prior[k][1] != current[k][1])
        ticket["retired"] = sorted(retired)
    ticket["ids"] = current
    if generated:
        stored = load(file)
        for key, image in refresh.items():
            stored["services"][key]["image"] = image
        write(file, stored)
        ticket["template"] = autonomy.digest(stored)
    write(marker, ticket)
    if not generated:
        plan = spec["plan"]
        web = plan.get("web", {}).get("service")
        if web and web not in refresh and plan["api"]["service"] in refresh:
            docker(["restart", current[name + "-own-" + web][0]], timeout=120)
            modes[web] = "restart_proxy"
    return modes
