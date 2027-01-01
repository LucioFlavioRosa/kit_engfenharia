"""Pilha descartável montada pela receita do próprio projeto.

O kit lê os Compose, Dockerfiles e guias dos repositórios, prepara o que falta no Docker e
prova o resultado pelas checagens de saúde da aplicação. Usa cópias, rede interna sem portas no
host e volumes temporários. Dados de negócio versionados nunca são carregados, nem mesmo para extrair o esquema.
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path

import psutil
import yaml

from . import discovery, indexing, integration, projects, resources, sandbox, validation
from .core import Blocked, contained, write
from .platform_check import docker

SAFE = {
    "image",
    "build",
    "command",
    "entrypoint",
    "working_dir",
    "ports",
    "expose",
    "environment",
    "volumes",
    "depends_on",
    "healthcheck",
    "restart",
    "user",
    "read_only",
    "init",
    "stop_grace_period",
    "networks",
    "container_name",
    "labels",
}
BUILD = {"context", "dockerfile", "args", "target"}
PROBE = "python:3.12-slim"
SCRIPT = """
import json,re,sys,time,urllib.request,urllib.error
spec=json.loads(sys.argv[1])
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args): return None
opener=urllib.request.build_opener(NoRedirect,urllib.request.ProxyHandler({}))
def get(base,path):
    try:
        r=opener.open(base+path,timeout=20)
    except urllib.error.HTTPError as e:
        r=e
    except Exception as e:
        return 0,'',b''
    return r.status if hasattr(r,'status') else r.code,(r.headers.get('content-type') or '').split(';')[0],r.read(4000000)
def body(raw):
    try: d=json.loads(raw)
    except Exception: return {"invalid":False}
    if not isinstance(d,dict): return {"invalid":False}
    out={}
    for k,v in d.items():
        if not re.fullmatch('[A-Za-z_][A-Za-z0-9_]{0,48}',k): continue
        if isinstance(v,bool): out[k]=v
        elif k.lower() in ('status','ready','health','state','ok','healthy','success'):
            out[k]=str(v).lower() in ('up','ready','healthy','ok','true','success','pass','passed')
        elif isinstance(v,list) and k.lower() in ("errors","missing","pendentes","pending","erros"): out[k]={'count':len(v)}
    return out
end=time.monotonic()+spec['seconds']
health={}
while True:
    health={p:get(spec['api'],p) for p in spec['health']}
    web=get(spec['web'],'/') if spec['web'] else (0,'',b'')
    ready=[p for p,(c,m,_) in health.items() if c==200]
    if (len(ready)==len(health) and ready and (web[0]==200 or not spec['web'])) or time.monotonic()>end: break
    time.sleep(3)
out={'health':{p:{'status':c,'checks':body(b)} for p,(c,m,b) in health.items()},
     'web':{'status':web[0],'media':web[1]}}
doc=None
for p in ('/openapi.json','/api/openapi.json'):
    c,m,b=get(spec['api'],p)
    if c==200 and m=='application/json': doc=json.loads(b); break
rows=[]
if doc and spec['routes']:
    base=spec['web'] or spec['api']
    for p,item in sorted(doc.get('paths',{}).items()):
        e=item.get('get')
        if p not in spec['routes'] or not e or "200" not in e.get("responses",{}) or '{' in p or any(w in p for w in ('login','logout','auth','token','callback')): continue
        if any(x.get('required') for x in e.get('parameters',[])+item.get('parameters',[])): continue
        if len(rows)>=200: break
        c,m,b=get(base,p)
        try:
            data=json.loads(b)
            if not isinstance(data,(list,dict)) or isinstance(data,dict) and (data.get("error") or data.get("success") is False or data.get("ok") is False):
                m="invalid"
        except Exception: m='invalid'
        rows.append([p,c,m]); time.sleep(0.12)
out['routes']=rows; out['contract']=bool(doc)
print(json.dumps(out))
"""


def compose_files(root):
    """Todos os Compose da raiz. O principal sozinho nem sempre descreve o sistema."""
    found = {}
    for path in sorted([*root.glob("*compose*.yml"), *root.glob("*compose*.yaml")]):
        try:
            spec = yaml.safe_load(discovery.text(root, path.name))
            services = spec["services"]
            if (
                isinstance(services, dict)
                and all(
                    isinstance(k, str)
                    and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,62}", k)
                    for k in services
                )
                and all(isinstance(s, dict) for s in services.values())
            ):
                found[path.name] = services
        except (ValueError, OSError, KeyError, TypeError, yaml.YAMLError):
            continue
    return found


def contexts(services):
    """Contextos de build por serviço, relativos à pasta do Compose."""
    rows = {}
    for name, svc in services.items():
        build = svc.get("build")
        if build:
            rows[name] = (
                build.get("context", ".") if isinstance(build, dict) else str(build)
            )
    return rows


def sibling(context):
    match = re.fullmatch(r"\.\./([\w.-]+)/?", context)
    return match[1] if match else None


def choose(roots, components):
    """Escolher a menor combinação de Compose do projeto que levanta a API e o front."""
    apis = [k for k in sorted(roots) if components[k]["role"] == "api"]
    webs = [k for k in sorted(roots) if components[k]["role"] == "web"]
    if len(apis) != 1 or len(webs) > 1:
        raise Blocked(
            "Informe um único back e um único front atual. Encontrados · API: "
            + (", ".join(apis) or "nenhuma")
            + "; front: "
            + (", ".join(webs) or "nenhum")
            + "."
        )
    api, web = apis[0], webs[0] if webs else None
    files = compose_files(roots[api])
    main = next((f for f in discovery.COMPOSE if f in files), None)
    names = {r.name: k for k, r in roots.items()}
    if len(names) != len(roots):
        raise Blocked("Nomes de diretório ambíguos. Confirme as origens.")
    options = []
    for file in files:
        for chosen in ([file], [main, file] if main and main != file else None):
            if not chosen:
                continue
            merged = {}
            for f in chosen:
                for name, svc in files[f].items():
                    merged[name] = {**merged.get(name, {}), **svc}
            if any(not (s.get("image") or s.get("build")) for s in merged.values()):
                continue
            built = contexts(merged)
            if any(not isinstance(c, str) for c in built.values()):
                raise Blocked("Confirme os contextos locais de build.")
            own = [n for n, c in built.items() if c.rstrip("/") in (".", "./")]
            fronts = {n: sibling(c) for n, c in built.items() if sibling(c)}
            if len(own) != 1:
                continue
            options.append((not fronts, len(chosen), chosen, own[0], fronts))
    if not options:
        raise Blocked(
            "Nenhum Compose compatível para a API. Conferir o procedimento local e o adaptador do kit."
        )
    options.sort(key=lambda o: o[:2])
    if len(options) > 1 and options[0][:2] == options[1][:2]:
        raise Blocked(
            "Mais de uma receita possível. Confirme os arquivos do perfil local."
        )
    _, _, chosen, service, fronts = options[0]
    plan = {
        "api": {"project": api, "service": service},
        "files": chosen,
        "links": {},
        "inferred": [],
    }
    for name, folder in fronts.items():
        target = names.get(folder)
        if (
            not target
            or (roots[api].parent / folder).resolve() != roots[target].resolve()
        ):
            raise Blocked(
                "Falta o repositório "
                + folder
                + " citado no Compose. Confirme a origem."
            )
        plan["links"][folder] = target
        if target == web:
            plan["web"] = {"project": web, "service": name}
    if web and "web" not in plan:
        raise Blocked("Nenhuma receita do projeto liga o front à API.")
    return plan


def dossier(roots, analysis):
    """Ficha do projeto. Descreve o que o código usa, como sobe e o que o kit fará."""
    components = analysis["components"]
    rows = {}
    for alias, root in sorted(roots.items()):
        tracked = projects.git(root, "ls-files", "-z").stdout.split("\0")
        files = compose_files(root)
        rows[alias] = {
            "role": components[alias]["role"],
            "lifecycle": components[alias].get("lifecycle"),
            "uses": components[alias].get("uses", {}),
            "compose": {f: sorted(s) for f, s in files.items()},
            "sql": sum(f.endswith(".sql") for f in tracked),
            "backups_excluded": sum(f.endswith((".dump", ".backup")) for f in tracked),
            "tests": sum(
                bool(re.search(r"(?:^|/)test_[^/]*\.py$|\.(?:test|spec)\.[jt]sx?$", f))
                for f in tracked
            ),
        }
    try:
        stack = {"status": "available", **choose(roots, components)}
    except (Blocked, ValueError, OSError) as exc:
        stack = {
            "status": "blocked",
            "reason": str(exc) if isinstance(exc, Blocked) else "Receita inválida.",
        }
    return {"projects": rows, "stack": stack}


def transform(config, name, folder):
    """Isolar a definição resolvida. Sem portas, nomes fixos, volumes ou redes do cliente."""
    services = dict(config["services"])
    result = {}
    images = []
    for key, source in services.items():
        if set(source) - SAFE or not re.fullmatch(
            r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,62}", key
        ):
            raise Blocked("Permissão ou campo sem suporte na receita.")
        svc = {
            k: v
            for k, v in source.items()
            if k
            not in (
                "ports",
                "container_name",
                "restart",
                "labels",
                "networks",
                "deploy",
                "expose",
            )
        }
        mounts = []
        for item in svc.pop("volumes", None) or []:
            if item.get("type") == "bind":
                path = Path(item["source"]).resolve()
                if not path.is_relative_to(folder.resolve()) or not path.exists():
                    raise Blocked(
                        "O serviço " + key + " monta um arquivo fora dos repositórios."
                    )
                mounts.append({**item, "source": str(path), "read_only": True})
            elif item.get("type") in ("volume", "tmpfs"):
                mounts.append({"type": item["type"], "target": item["target"]})
            else:
                raise Blocked("Tipo de volume sem suporte em " + key + ".")
        if mounts:
            svc["volumes"] = mounts
        svc["container_name"] = f"{name}-own-{key}"
        svc["labels"] = {"io.kit.local": name}
        svc["security_opt"] = ["no-new-privileges"]
        if set(source.get("networks") or {}) - {"default"}:
            raise Blocked("Não unir redes com perfis distintos.")
        aliases = []
        for net in (source.get("networks") or {}).values():
            aliases.extend((net or {}).get("aliases") or [])
        svc["networks"] = {"default": {"aliases": sorted({key, *aliases})}}
        if svc.get("build"):
            path = Path(svc["build"]["context"]).resolve()
            if (
                set(svc["build"]) - BUILD
                or not path.is_relative_to(folder.resolve())
                or not contained(
                    path, svc["build"].get("dockerfile", "Dockerfile")
                ).is_file()
            ):
                raise Blocked("Build fora dos repositórios em " + key + ".")
            svc["image"] = f"kit-own:{name[-32:]}-{key}"
            svc["build"] = {**svc["build"], "labels": {"io.kit.local": name}}
            images.append(svc["image"])
        else:
            img = svc.get("image")
            if img == integration.CATALOG["azurite"].split(":")[0] + ":latest":
                img = svc["image"] = integration.CATALOG["azurite"]
            if not (
                integration.postgres_image(img) or img == integration.CATALOG["azurite"]
            ):
                raise Blocked("Imagem sem procedência aprovada em " + key + ".")
            svc["pull_policy"] = "never"
        depends = svc.get("depends_on")
        if depends and set(depends) - services.keys():
            raise Blocked("Dependência não fornecida.")
        result[key] = svc
    return {
        "services": result,
        "networks": {"default": {"external": True, "name": name}},
    }, images


def required_columns(items):
    if len(items) > 64 or not all(
        re.fullmatch(r"[a-z_][a-z0-9_]{0,62}\.[a-z_][a-z0-9_]{0,62}", item)
        for item in items
    ):
        raise Blocked("Confira o contrato de leitura da estrutura.")
    return [item.split(".") for item in sorted(set(items))]


def reads(paths):
    if len(paths) > 20 or any(
        not re.fullmatch(r"/[a-zA-Z0-9_-]+(?:/[a-zA-Z0-9_-]+)*(?:[.]json)?", p)
        or re.search(
            r"/(?:login|logout|token|reset|seed|auth|admin|callback|delete|export|run|execute|job|start|migrate|import)(?:/|$)",
            p,
            re.IGNORECASE,
        )
        for p in paths
    ):
        raise Blocked("Selecione uma rota GET de consulta sem parâmetros nem efeitos.")
    return sorted(set(paths))


def private_volume(value):
    # Descartar nome fixo. Não importar configurações de outro volume.
    return (
        isinstance(value, dict)
        and set(value) == {"name"}
        and isinstance(value["name"], str)
        and bool(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,127}", value["name"]))
    )


def guard(file):
    try:
        raw = discovery.text(file.parent, file.name)
        if any(
            isinstance(
                t,
                (yaml.tokens.AliasToken, yaml.tokens.AnchorToken, yaml.tokens.TagToken),
            )
            for t in yaml.scan(raw)
        ):
            raise Blocked("Confira referências do Compose.")
        data = yaml.safe_load(raw)
        if set(data) - {"name", "services", "volumes", "version"} or any(
            value and not private_volume(value)
            for value in (data.get("volumes") or {}).values()
        ):
            raise Blocked("Recursos externos ou adicionais no Compose.")
        for svc in data["services"].values():
            if set(svc) - SAFE or "networks" in svc:
                raise Blocked(
                    "Campo, rede ou acesso externo não autorizado no Compose."
                )
            build = svc.get("build", {})
            context = build.get("context", ".") if isinstance(build, dict) else build
            if context not in (".", "./") and not sibling(context):
                raise Blocked("Contexto não mapeado.")
            if isinstance(build, dict) and set(build) - BUILD:
                raise Blocked("Build com opções não autorizadas.")
            env = svc.get("environment", {})
            if not isinstance(env, dict) or None in env.values():
                raise Blocked("Não herdar variáveis do host.")
            for volume in svc.get("volumes", []):
                if not isinstance(volume, str) or not re.fullmatch(
                    r"(?:[\w-]+|\./[\w/-]+):/[\w/.-]+(?::ro)?", volume
                ):
                    raise Blocked("Montagem sem isolamento.")
        if "$" in re.sub(r"\$\{[A-Z][A-Z0-9_]*:-[0-9]{1,5}\}", "", raw):
            raise Blocked("Variável sem valor local verificável.")
    except (KeyError, TypeError, AttributeError, yaml.YAMLError, RecursionError) as e:
        raise Blocked("Receita inválida.") from e


def service_limits(allocation):
    """O contrato do Compose JSON exige um número em cpus."""
    return {"cpus": allocation["cpu_limit"], "mem_limit": "1536m", "pids_limit": 384}


def budget(services, folder):
    n = sum(bool(s.get("build")) for s in services.values())
    needed = 0.5 + 0.25 * len(services) + 0.5 * bool(n)
    disk = 0.5 + 0.75 * n + 0.25 * len(services)
    current = resources.measure(2, folder)
    if (
        min(current["docker_memory_gib"], current["available_gib"]) < needed
        or current["disk_gib"] < disk
    ):
        raise Blocked(
            f"Orçamento insuficiente. Estimativa de {needed:g} GiB de memória e {disk:g} GiB de disco."
        )
    return {**current, "estimated_memory_gib": needed, "estimated_disk_gib": disk}


def verified_image(ref):
    if docker(["image", "inspect", ref], check=False).returncode:
        docker(["pull", ref], timeout=600)
    identity = integration.resolve(ref)
    refs = json.loads(
        docker(
            ["image", "inspect", identity, "--format", "{{json .RepoDigests}}"]
        ).stdout
    )
    base, _, pinned = ref.partition("@")
    repo = base.rsplit(":", 1)[0]
    names = (
        {"postgres", "docker.io/postgres", "docker.io/library/postgres"}
        if integration.postgres_image(ref)
        else {repo, "docker.io/" + repo, "docker.io/library/" + repo}
    )
    valid = sorted(
        d
        for d in refs or []
        if isinstance(d, str)
        and d.partition("@")[0] in names
        and (not pinned or d.partition("@")[2] == pinned)
        and re.fullmatch("sha256:[a-f0-9]{64}", d.partition("@")[2])
    )
    if not valid:
        raise Blocked(
            "Imagem local sem referência de origem verificável. Confira a imagem autorizada."
        )
    return {
        "ref": ref,
        "digest": valid[0],
        "id": identity,
        "architecture": sandbox.architecture(identity),
    }


def render(files, empty):
    args = ["compose", "--env-file", str(empty)]
    for f in files:
        guard(f)
        args.extend(["-f", str(f)])
    data = docker(
        [*args, "config", "--format", "json"],
        reason="O Compose do projeto depende de variável ou arquivo local ausente.",
    ).stdout
    return json.loads(data)


def exposed(folder, fallback):
    rows = re.findall(r"(?mi)^EXPOSE\s+(\d+)", discovery.text(folder, "Dockerfile"))
    return int(rows[-1]) if rows else fallback


def health_paths(root):
    found = re.findall(
        r"https?://(?:localhost|127\.0\.0\.1)(?::\d+)?(/[\w/.-]+)",
        discovery.text(root, "Dockerfile"),
    )
    required = sorted(
        {
            p
            for p in found
            if re.fullmatch(r"/(?:api/)?(?:health|ready|readyz|healthz|saude)", p)
        }
    )
    if required:
        return required
    code = projects.git(
        root,
        "grep",
        "-hoE",
        r"[\"'](/api)?/(readyz|healthz|health|ready|saude)[\"']",
        "--",
        "*.py",
        check=False,
    ).stdout
    found.extend(s.strip("\"' ") for s in code.splitlines())
    return sorted(
        {
            p
            for p in found
            if re.fullmatch(r"/(?:api/)?(?:health|ready|readyz|healthz|saude)", p)
        }
    )[:6]


def sql(container, user, database, *args, check=True, timeout=120):
    return docker(
        ["exec", container, *args[:1], "-U", user, "-d", database, *args[1:]],
        check=check,
        timeout=timeout,
        reason="Falha ao preparar a estrutura do banco descartável.",
    )


def tables(container, user, database):
    query = (
        "select count(*) from information_schema.tables where table_type='BASE TABLE'"
        " and table_schema not in ('pg_catalog','information_schema')"
    )
    out = sql(container, user, database, "psql", "-XAtc", query).stdout.strip()
    return int(out) if out.isdigit() else 0


def schema(config, name, root, columns=()):
    """Somente observar a receita oficial e testar o contrato autorizado de leitura."""
    pg = [
        (k, s)
        for k, s in config["services"].items()
        if integration.postgres_image(s.get("image"))
    ]
    if len(pg) > 1:
        return {"status": "ambiguous"}
    if not pg:
        return {"status": "not_applicable"}
    key, svc = pg[0]
    env = svc.get("environment") or {}
    user = env.get("POSTGRES_USER") or "postgres"
    database = env.get("POSTGRES_DB") or user
    container = f"{name}-own-{key}"
    return check_schema(container, user, database, columns)


def check_schema(container, user, database, columns):
    end = time.monotonic() + 180
    while sql(
        container,
        user,
        database,
        "psql",
        "-h",
        "127.0.0.1",
        "-c",
        "select 1",
        check=False,
    ).returncode:
        if time.monotonic() > end:
            raise Blocked("O banco descartável não ficou disponível.")
        time.sleep(2)
    count = tables(container, user, database)
    observation = {"source": "compose", "tables": count}
    if not count or not columns:
        return {**observation, "status": "observed" if count else "missing"}
    for table, column in columns:
        if not all(re.fullmatch("[a-z_][a-z_0-9]*", part) for part in (table, column)):
            raise Blocked("Contrato de estrutura inválido.")
        query = f'SELECT "{column}" FROM "{table}" LIMIT 0'
        if sql(
            container,
            user,
            database,
            "psql",
            "-X",
            "-v",
            "ON_ERROR_STOP=1",
            "-c",
            query,
            check=False,
        ).returncode:
            return {**observation, "status": "failed", "missing": [f"{table}.{column}"]}
    return {**observation, "status": "structure_verified", "columns": len(columns)}


def health_signals(d):
    if not isinstance(d, dict):
        return {"invalid": False}
    out = {}
    for k, v in d.items():
        if not re.fullmatch("[A-Za-z_][A-Za-z0-9_]{0,48}", k):
            continue
        if isinstance(v, bool):
            out[k] = v
        elif k.lower() in (
            "status",
            "ready",
            "health",
            "state",
            "ok",
            "healthy",
            "success",
        ):
            out[k] = str(v).lower() in (
                "up",
                "ready",
                "healthy",
                "ok",
                "true",
                "success",
                "pass",
                "passed",
            )
        elif isinstance(v, list) and k.lower() in (
            "errors",
            "missing",
            "pendentes",
            "pending",
            "erros",
        ):
            out[k] = {"count": len(v)}
    return out


def healthy(checks):
    return all(
        v is True
        or isinstance(v, str)
        and v.lower() in ("ok", "healthy", "up", "ready", "true", "pass", "passed")
        or isinstance(v, dict)
        and v.get("count") == 0
        for v in checks.values()
    )


def verdict(proof, web, expected=None):
    health = proof["health"]
    routes = proof["routes"]
    expected = expected or {}
    broken = []
    for p, code, media in routes:
        ok = (
            code in (401, 403) and code == expected[p]
            if p in expected
            else code == 200
            and (media == "application/json" or media.endswith("+json"))
        )
        if not ok:
            broken.append([p, code])
    checks = {
        "health": bool(health)
        and all(
            h["status"] == 200 and bool(h.get("checks")) and healthy(h["checks"])
            for h in health.values()
        ),
        "web": not web
        or proof["web"]["status"] == 200
        and proof["web"]["media"] == "text/html",
        "routes": any(p not in expected and c == 200 for p, c, _ in routes)
        and set(expected).issubset({p for p, _, _ in routes})
        and not broken,
    }
    return {
        "status": "passed" if all(checks.values()) else "failed",
        "checks": checks,
        "health": health,
        "routes": {
            "tested": len(routes),
            "ok": sum(200 <= c < 300 for _, c, _ in routes),
            "refused": sum(400 <= c < 500 for _, c, _ in routes),
            "failed": broken,
            # Recusa por permissão difere de limite de uso ou rota inexistente.
            "refused_routes": {
                str(code): [p for p, c, _ in routes if c == code]
                for code in sorted({c for _, c, _ in routes if 400 <= c < 500})
            },
        },
    }


def room(minimum):
    """Parar antes de esgotar a estação, com a causa visível."""
    free = psutil.virtual_memory().available / resources.GIB
    if free < minimum:
        raise Blocked(
            f"Memória livre insuficiente ({free:.1f} GB de {minimum} GB). Feche programas e repita."
        )


def start_compose(roots, plan, places, folder, name, profile, result, images):
    """Normalização, plano de recursos e imagens comuns à sessão e ao ensaio."""
    api = places[plan["api"]["project"]]
    label = "io.kit.local=" + name
    file = folder / "kit-compose.json"
    empty = folder / "kit.env"
    empty.write_text("", encoding="utf-8")
    args = ["compose", "-p", name, "-f", str(file)]
    indexing.progress("Montando a pilha pela receita do projeto")
    config = render([api / f for f in plan["files"]], empty)
    web = plan.get("web")
    spec, built_images = transform(config, name, folder)
    images.extend(built_images)
    permitted = {plan["api"]["service"]}
    if web:
        permitted.add(web["service"])
    if {k for k, v in spec["services"].items() if v.get("build")} != permitted:
        raise Blocked("Não iniciar processos sem papel verificado.")
    result["budget"] = budget(spec["services"], folder)
    result["profile"] = profile
    result["images"] = {}
    probe = verified_image(PROBE)
    mocked = False
    for key_name, svc in spec["services"].items():
        svc.update(service_limits(result["budget"]))
        if not svc.get("build"):
            result["images"][key_name] = verified_image(svc["image"])
            svc["image"] = result["images"][key_name]["digest"]
        mock = str((svc.get("environment") or {}).get("AUTH_MOCK", "")).lower() in {
            "true",
            "1",
            "yes",
        }
        mocked |= mock
        if mock and profile != "simulated":
            raise Blocked("Confirme o perfil simulado declarado no projeto.")
    if not mocked and profile == "simulated":
        raise Blocked("Perfil simulado sem declaração da aplicação.")
    write(file, spec)
    docker([*args, "config", "--quiet"], reason="Pilha isolada inválida.")
    docker(["network", "create", "--internal", "--label", label, name])
    indexing.progress("Construindo as imagens do projeto")
    # Uma imagem por vez. Em paralelo, npm e pip somam o pico de memória.
    for service in sorted(k for k, v in spec["services"].items() if v.get("build")):
        budget(spec["services"], folder)
        docker(
            [*args, "build", "-q", service],
            timeout=1500,
            reason="Falha ao construir a imagem de " + service + ".",
        )
        tag = spec["services"][service]["image"]
        identity = integration.resolve(tag)
        result["images"][service] = {
            "id": identity,
            "architecture": sandbox.architecture(identity),
        }
    result["build"] = "passed"
    budget(spec["services"], folder)
    indexing.progress("Iniciando os serviços: " + ", ".join(spec["services"]))
    docker(
        [*args, "up", "--no-build", "-d"],
        timeout=900,
        reason="Um serviço do projeto não iniciou no Docker.",
    )
    result["services"] = sorted(spec["services"])
    return spec, config, probe


def execute(
    roots, analysis, seconds=240, *, routes=(), profile="anonymous", columns=()
):
    """Montar, provar e encerrar. Só remove recursos com o rótulo desta chamada."""
    plan = choose(roots, analysis["components"])
    if any(x.get("lifecycle") == "on_demand" for x in analysis["components"].values()):
        raise Blocked(
            "Tarefa sob demanda requer um cenário de negócio explicitamente autorizado."
        )
    if not reads(routes):
        raise Blocked("Confirme uma leitura local autorizada e o perfil de teste.")
    if analysis.get("blockers"):
        raise Blocked("Receita com bloqueios de segurança ou configuração.")
    start = time.monotonic()
    result = {"plan": plan, "status": "failed", "recovered": resources.recover()}
    with resources.lease() as (key, lease):
        name = "kit-test-" + key
        label = "io.kit.local=" + name
        folder = lease / "project"
        folder.mkdir()
        places = {}
        for alias in {plan["api"]["project"], *plan["links"].values()} | (
            {plan["web"]["project"]} if "web" in plan else set()
        ):
            places[alias] = folder / roots[alias].name
            if any(
                f.lower().endswith((".dump", ".backup", ".bak", ".sql.gz"))
                for f in projects.git(roots[alias], "ls-files", "-z").stdout.split("\0")
            ):
                raise Blocked("Backup excluído. Solicite uma receita sem dados reais.")
            validation.snapshot(roots[alias], places[alias], working_only=True)
        api = places[plan["api"]["project"]]
        images = []
        try:
            spec, config, probe = start_compose(
                roots, plan, places, folder, name, profile, result, images
            )
            web = plan.get("web")
            result["database"] = schema(
                spec, name, roots[plan["api"]["project"]], columns
            )
            if columns and result["database"]["status"] != "structure_verified":
                raise Blocked("A estrutura exigida para a consulta não foi comprovada.")
            host = plan["api"]["service"]
            target = {
                "api": f"http://{host}:{exposed(api, 8000)}",
                "web": f"http://{web['service']}:{exposed(places[web['project']], 80)}"
                if web
                else None,
                "health": health_paths(roots[plan["api"]["project"]]),
                "routes": reads(routes),
                "seconds": seconds,
            }
            if web:
                ports = config["services"][web["service"]].get("ports") or []
                if len(ports) == 1:
                    target["web"] = f"http://{web['service']}:{ports[0]['target']}"
            indexing.progress("Conferindo saúde, front e rotas da aplicação")
            proof = docker(
                [
                    "run",
                    "--rm",
                    "--label",
                    label,
                    "--network",
                    name,
                    "--cap-drop",
                    "ALL",
                    probe["id"],
                    "python",
                    "-c",
                    SCRIPT,
                    json.dumps(target),
                ],
                timeout=seconds + 400,
                reason="Não foi possível conferir a aplicação.",
            ).stdout
            evidence = json.loads(proof)
            result.update(verdict(evidence, bool(web)))
            if set(routes) != {r[0] for r in evidence["routes"]} or result["database"][
                "status"
            ] not in ("structure_verified", "not_applicable"):
                result.update(
                    status="failed",
                    reason="Operação ou estrutura obrigatória sem prova completa.",
                )
        except (Blocked, ValueError, OSError, KeyError) as exc:
            result["reason"] = (
                str(exc) if isinstance(exc, Blocked) else "Receita sem suporte."
            )
        finally:
            states = docker(
                [
                    "ps",
                    "-a",
                    "--filter",
                    "label=" + label,
                    "--format",
                    "{{.Names}}|{{.State}}|{{.Status}}",
                ],
                check=False,
            ).stdout
            result["containers"] = {
                n.removeprefix(name + "-own-"): (s if s != "running" else d)
                for n, s, d in (r.split("|", 2) for r in states.splitlines())
            }
            ids = docker(
                ["ps", "-aq", "--no-trunc", "--filter", "label=" + label], check=False
            ).stdout.split()
            if ids:
                docker(["container", "rm", "--force", "-v", *ids], timeout=180)
            if (
                name
                in docker(
                    [
                        "network",
                        "ls",
                        "--filter",
                        "label=" + label,
                        "--format",
                        "{{.Name}}",
                    ],
                    check=False,
                ).stdout.split()
            ):
                docker(["network", "rm", name], check=False)
            for image in images:
                owned = docker(
                    [
                        "image",
                        "inspect",
                        image,
                        "--format",
                        '{{index .Config.Labels "io.kit.local"}}',
                    ],
                    check=False,
                )
                if owned.stdout.strip() == name:
                    docker(["image", "rm", image], check=False, timeout=90)
    result["seconds"] = round(time.monotonic() - start, 2)
    return result
