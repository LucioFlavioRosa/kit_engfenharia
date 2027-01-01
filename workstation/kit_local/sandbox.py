"""Ensaio descartável para API ASGI, PostgreSQL e Vite. Nenhum comando vem dos guias."""

from __future__ import annotations

import http.client
import json
import re
import secrets
import time

from . import discovery, integration, plans, probes, resources, validation
from .core import Blocked, contained, write
from .platform_check import docker


def architecture(tag):
    arch = docker(
        ["image", "inspect", tag, "--format", "{{.Os}}/{{.Architecture}}"]
    ).stdout.strip()
    host = docker(["info", "--format", "{{.Architecture}}"]).stdout.strip().lower()
    expected = {
        "x86_64": "amd64",
        "amd64": "amd64",
        "aarch64": "arm64",
        "arm64": "arm64",
    }.get(host)
    if not expected or arch != "linux/" + expected:
        raise Blocked(
            "Imagem incompatível com a arquitetura do Docker local. Emulação não autorizada."
        )
    return arch


def pacing(example):
    """Usar parte da rajada permitida. Nenhuma escrita é repetida."""
    fields = dict(
        re.findall(
            r"(?m)^LIMITE_POR_USUARIO_(CAPACIDADE|POR_SEGUNDO)=([0-9]{1,5})\s*$",
            example,
        )
    )
    rate = int(fields.get("POR_SEGUNDO", 0))
    capacity = int(fields.get("CAPACIDADE", 0))
    if not rate or not capacity:
        return None
    return [rate, max(1, min(48, capacity // 3))]


def limiter(image, key, i, limits):
    # Alvo fixo na rede de teste. Não encaminha para hosts recebidos do navegador.
    source = """const http=require('http');
const [target,rate,cap]=process.argv.slice(1);
let tokens=Number(cap),last=Date.now();
const queue=[];
function pump(){
  const t=Date.now();
  tokens=Math.min(Number(cap),tokens+(t-last)*Number(rate)/1000);last=t;
  while(queue.length && tokens>=1){tokens--;queue.shift()();}
}
setInterval(pump,25);
http.createServer((req,res)=>{
  if(queue.length>=256 || !req.url.startsWith('/')){res.writeHead(503).end();return;}
  queue.push(()=>{
    if(res.destroyed)return;
    const call=http.request({host:target,port:8000,method:req.method,path:req.url,
      headers:{...req.headers,host:target+':8000'}},r=>{
        res.writeHead(r.statusCode,r.headers);r.pipe(res);
    });
    call.on('error',()=>res.writeHead(502).end());req.pipe(call);
  });
  pump();
}).listen(8080,'0.0.0.0');"""
    return {
        "image": image,
        "pull_policy": "never",
        "read_only": True,
        "labels": {"io.kit.local": key},
        "cap_drop": ["ALL"],
        "security_opt": ["no-new-privileges"],
        "command": ["node", "-e", source, f"api{i}", *map(str, limits)],
    }


def fixture_contract(app):
    # Não executar nem importar os specs. Os nomes servem apenas para diagnóstico.
    folder = contained(app, "e2e")
    missing = set()
    clean = []
    if folder.is_dir():
        for path in sorted(folder.glob("*.spec.ts")):
            spec = discovery.text(app, path.relative_to(app).as_posix())
            missing.update(re.findall(r"\bprocess\.env\.(E2E_[A-Z0-9_]+)\b", spec))
            if "process.env.REPRO_BANCO" in spec:
                if not re.fullmatch(r"[\w-]+\.spec\.ts", path.name):
                    raise Blocked("Nome de suíte do banco não suportado.")
                clean.append(path.name)
    return {
        "clean_database": clean,
        "unresolved": sorted(missing - {"E2E_URL", "E2E_URL_SEGUNDO"}),
    }


def response_valid(entry, expected, code, media):
    if code != expected:
        return False
    declared = entry.get("responses", {}).get(str(code), {}).get("content", {})
    return media in (declared or {"application/json": {}}) and media in {
        "application/json",
        "text/csv",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    }


def blueprint(roots, report):
    items = report["components"]
    apis = [k for k, r in items.items() if r["role"] == "api"]
    webs = [k for k, r in items.items() if r["role"] == "web"]
    if len(apis) != 1 or len(webs) != 1 or len(items) != 2:
        others = sorted(set(items) - set(apis) - set(webs))
        found = "; ".join(
            label + ": " + (", ".join(sorted(names)) or "nenhum")
            for label, names in (("API", apis), ("front", webs), ("outros", others))
        )
        raise Blocked(
            "A pilha integrada exige exatamente uma API e um front. Encontrados · "
            + found
            + "."
        )
    api, web = apis[0], webs[0]
    back, front = items[api], items[web]
    if (
        back.get("entrypoint") != "main:app"
        or front.get("entrypoint") != "vite"
        or not back["migrations"]
        or back.get("directory") != "."
        or back.get("build") != "python"
        or front.get("build") not in ("npm", "pnpm")
    ):
        raise Blocked(
            "Receita de aplicação, migrações ou dependências ainda sem comprovação."
        )
    roles = [s["role"] for s in back["services"].values()]
    pg = [s["image"] for s in back["services"].values() if s["role"] == "postgres"]
    if (
        len(pg) != 1
        or not integration.postgres_image(pg[0])
        or set(roles) - {"postgres", "azurite"}
        or not set(back["requirements"]) <= set(roles)
        or front["services"]
    ):
        raise Blocked(
            "Conferir versões e dependências do Compose antes de gerar a pilha."
        )
    app = discovery.application(roots[web])
    guide = discovery.text(app, "e2e/README.md")
    example = discovery.text(roots[api], ".env.example")
    server = discovery.text(roots[api], "Dockerfile")
    proxy = discovery.text(app, "vite.config.ts")
    health = re.search(r"http://(?:localhost|127\.0\.0\.1):8000(/[\w/-]+)", server)
    if (
        not health
        or "BANCO_URL=postgresql+psycopg2://" not in example
        or "AUTH_MOCK=true" not in example
        or "AMBIENTE=" not in example
    ):
        raise Blocked(
            "Falta contrato de saúde, conexão local ou autenticação simulada."
        )
    dual = "E2E_URL_SEGUNDO" in guide and "E2E_URL_SEGUNDO" in discovery.text(
        app, "playwright.config.ts"
    )
    profiles = re.findall(r"AUTH_MOCK_PERFIL=([a-z_]+)", guide if dual else example)
    profiles = list(dict.fromkeys(profiles))
    if len(profiles) != (2 if dual else 1) or (
        dual and "API_PROXY_TARGET" not in proxy
    ):
        raise Blocked(
            "Confirmar perfis de teste e integração entre o navegador e a API."
        )
    runtime = {
        "api": api,
        "web": web,
        "postgres": pg[0],
        "services": sorted(roles),
        "profiles": profiles,
        "health": health[1],
        "pacing": pacing(example),
        "proxy": "API_PROXY_TARGET" in proxy,
        "browser": "two_profiles" if dual else "project",
        "flags": {
            k: v
            for k, v in (
                ("LEITURAS_CACHE_SEGUNDOS", "0"),
                ("LEITURAS_PISO_SEGUNDOS", "0"),
                ("DIRETORIO_MOCK", "true"),
            )
            if k + "=" + v in guide
        },
        "fixture": "synthetic",
        "fixture_contract": fixture_contract(app),
        "database": plans.inspect_ci(roots[api])["suggested"].get(
            "database", "kit_test"
        ),
        "full_menu": "VITE_MENU_MVP=false" in guide,
    }
    if not runtime["proxy"]:
        raise Blocked(
            "Falta comprovar o encaminhamento da API no front. Testes com API simulada são complementares."
        )
    return runtime


def migrate(container, folder, scripts, database="kit_test"):
    # psql respeita o primeiro erro. Não confiar em contagem de arquivos como prova de banco.
    dest = folder.parent / "sql"
    dest.mkdir()
    for i, relative in enumerate(scripts):
        path = contained(folder, relative)
        if not path.is_file() or path.suffix != ".sql":
            raise Blocked("Migração ausente no snapshot.")
        (dest / f"{i:05}.sql").write_bytes(path.read_bytes())
    docker(["cp", str(dest), container + ":/tmp/kit-sql"], timeout=90)
    cmd = 'for f in /tmp/kit-sql/*.sql; do psql -X -q -v ON_ERROR_STOP=1 -U postgres -d "$POSTGRES_DB" -f "$f" || exit 1; done'
    docker(
        ["exec", container, "sh", "-ec", cmd],
        timeout=300,
        reason="Migração SQL interrompida no banco descartável.",
    )
    sql = "SELECT count(*) FROM information_schema.tables WHERE table_schema NOT IN ('pg_catalog','information_schema') AND table_type='BASE TABLE'"
    count = docker(
        [
            "exec",
            container,
            "psql",
            "-XAt",
            "-U",
            "postgres",
            "-d",
            database,
            "-c",
            sql,
        ]
    ).stdout.strip()
    if not count.isdigit() or not int(count):
        raise Blocked("Nenhuma tabela criada pelas migrações.")
    return {"applied": len(scripts), "tables": int(count)}


def port(key, name, internal):
    end = time.monotonic() + 60
    while time.monotonic() < end:
        ids = docker(
            [
                "ps",
                "-q",
                "--filter",
                "label=io.kit.local=" + key,
                "--filter",
                "label=io.kit.forward=" + key,
            ]
        ).stdout.split()
        if len(ids) == 1:
            addr = docker(["port", ids[0], str(internal)], check=False).stdout.strip()
            if re.fullmatch(r"127\.0\.0\.1:\d+", addr):
                return int(addr.split(":")[1])
        time.sleep(1)
    raise Blocked("Sem porta local exclusiva para " + name + ".")


def wait(port, path, media):
    end = time.monotonic() + 100
    while time.monotonic() < end:
        try:
            if media == "application/json":
                from .activity import read

                if read(port, path, "simulated", health=True)["status"] == "passed":
                    return
            elif probes.request(port, path) == (200, media):
                return
        except (OSError, http.client.HTTPException):
            pass
        time.sleep(1)
    raise Blocked("Aplicação sem resposta válida em " + path + ".")


def routes(port):
    client = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        client.request("GET", "/api/openapi.json")
        resp = client.getresponse()
        if resp.status != 200:
            return {"status": "missing_contract"}
        doc = json.loads(resp.read(4_000_000))
    finally:
        client.close()
    counts = {"positive": 0, "negative": 0, "failed": 0, "excluded": 0}
    mismatches = []
    for path, item in sorted(doc["paths"].items()):
        entry = item.get("get")
        if not entry:
            continue
        if (
            not re.fullmatch(r"/api/[\w/-]+", path)
            or re.search(r"/(?:auth|login|logout|token|export|download)(?:/|$)", path)
            or sum(counts.values()) >= 250
        ):
            counts["excluded"] += 1
            continue
        required = any(
            p.get("required")
            for p in entry.get("parameters", []) + item.get("parameters", [])
        )
        expected = 422 if required else 200
        if str(expected) not in entry.get("responses", {}):
            counts["excluded"] += 1
            continue
        code, media = probes.request(port, path)
        if response_valid(entry, expected, code, media):
            counts["negative" if required else "positive"] += 1
        else:
            counts["failed"] += 1
            mismatches.append(
                {
                    "route": path,
                    "expected": expected,
                    "status": code,
                    "cause": "status" if code != expected else "media_type",
                }
            )
    return {
        **counts,
        "differences": mismatches,
        "status": "passed" if counts["positive"] and not counts["failed"] else "failed",
    }


def service(image, source, port, env, command, key):
    return {
        "image": image,
        "pull_policy": "never",
        "labels": {"io.kit.local": key},
        "security_opt": ["no-new-privileges"],
        "cap_drop": ["ALL"],
        "volumes": [
            {"type": "bind", "source": str(source), "target": "/src", "read_only": True}
        ],
        "environment": env,
        "command": [
            "sh",
            "-ec",
            "mkdir /tmp/app && cp -R /src/. /tmp/app/ && cd /tmp/app && " + command,
        ],
    }


def applications(plan, built, tmp, config, key):
    """Mesmos processos e ligação entre API e interface nos dois ciclos de vida."""
    api, web = plan["api"], plan["web"]
    ui = discovery.application(tmp / web)
    web_image = built[web][0]
    services = {}
    for i, profile in enumerate(plan["profiles"]):
        env = {
            "AMBIENTE": "local",
            "AUTH_MOCK": "true",
            "AUTH_MOCK_PERFIL": profile,
            "AUTH_MOCK_NOME": f"Pessoa Teste {i}",
            "DOCS_PUBLICOS": "true",
            "SESSAO_SECRETA": secrets.token_hex(48),
            "BANCO_URL": config["DATABASE_URL"].replace(
                "postgresql:", "postgresql+psycopg2:"
            ),
            **plan["flags"],
        }
        if "BLOB_URL_TESTE" in config:
            env["BLOB_URL"] = config["BLOB_URL_TESTE"]
        services[f"api{i}"] = service(
            built[api][0],
            tmp / api,
            8000,
            env,
            "exec python -m uvicorn main:app --host 0.0.0.0 --port 8000 --no-access-log",
            key,
        )
        settings = {"API_PROXY_TARGET": f"http://api{i}:8000"} if plan["proxy"] else {}
        if plan["pacing"]:
            services[f"pace{i}"] = limiter(web_image, key, i, plan["pacing"])
            settings["API_PROXY_TARGET"] = f"http://pace{i}:8080"
        if plan["full_menu"]:
            settings["VITE_MENU_MVP"] = "false"
        services[f"web{i}"] = service(
            web_image,
            ui,
            5173,
            settings,
            "cp -a /opt/kit-js/node_modules . && exec node_modules/.bin/vite --host 0.0.0.0 --port 5173 --strictPort",
            key,
        )
    return services


def exercise(roots, analysis, plan, built, *, clean=False):
    api, web = plan["api"], plan["web"]
    proof = {}
    with (
        resources.lease() as (operation, lease),
        integration.isolated_services(
            integration.policy(
                {"services": plan["services"], "database": plan["database"]}
            ),
            1,
            operation,
            postgres=plan["postgres"],
        ) as (key, configs),
    ):
        tmp = lease / "project"
        tmp.mkdir()
        config = configs[0]
        for k in (api, web):
            validation.snapshot(roots[k], tmp / k)
        ui = discovery.application(tmp / web)
        proof["database"] = migrate(
            key + "-postgres0",
            tmp / api,
            analysis["components"][api]["migrations"],
            plan["database"],
        )
        web_image = built[web][0]
        # Os scripts de lifecycle ficam desabilitados. O compilador vem da imagem verificada.
        script = "cp -a /opt/kit-js/node_modules . && node_modules/.bin/tsc -b && node_modules/.bin/vite build"
        docker(
            [
                "run",
                "--rm",
                "--network",
                "none",
                "--label",
                "io.kit.local=" + key,
                "--cap-drop",
                "ALL",
                "-v",
                str(ui) + ":/src:ro",
                web_image,
                "sh",
                "-ec",
                "cp -R /src/. /work/ && " + script,
            ],
            timeout=600,
            reason="Falha nos tipos ou no build do front.",
        )
        proof["build"] = "passed"
        resources.measure(1, tmp)
        services = applications(plan, built, tmp, config, key)
        file = tmp / "kit-compose.json"
        write(
            file,
            {
                "services": services,
                "networks": {"default": {"external": True, "name": key}},
            },
        )
        args = ["compose", "-p", key, "-f", str(file)]
        docker([*args, "config", "--quiet"], reason="Plano Compose gerado inválido.")
        docker(
            [*args, "up", "--no-build", "-d"],
            timeout=180,
            reason="Não foi possível iniciar a pilha de ensaio.",
        )
        # A rede interna impede publicação direta em algumas versões do Docker.
        # Somente um encaminhador fixo, sem fontes nem credenciais, recebe duas redes.
        targets = {}
        forward = """const net=require('net');for(const n of process.argv.slice(1)){
        const [local,host,port]=n.split(':');net.createServer(s=>{
        const t=net.connect(+port,host);s.on('error',()=>t.destroy());
        t.on('error',()=>s.destroy());s.pipe(t).pipe(s)}).listen(+local,'0.0.0.0')}"""
        routespec = []
        publish = []
        for i in range(len(plan["profiles"])):
            for prefix, base in (("api", 8000), ("web", 5173)):
                publish.extend(["-p", f"127.0.0.1::{base + i}"])
                routespec.append(f"{base + i}:{prefix}{i}:{base}")
        edge = key + "-edge"
        docker(["network", "create", "--label", "io.kit.local=" + key, edge])
        proxy = docker(
            [
                "run",
                "-d",
                "--name",
                edge,
                "--network",
                edge,
                "--cap-drop",
                "ALL",
                "--read-only",
                "--security-opt",
                "no-new-privileges",
                "--label",
                "io.kit.local=" + key,
                "--label",
                "io.kit.forward=" + key,
                *publish,
                web_image,
                "node",
                "-e",
                forward,
                *routespec,
            ]
        ).stdout.strip()
        docker(["network", "connect", key, proxy])

        for i in range(len(plan["profiles"])):
            a = port(key, "edge", 8000 + i)
            w = port(key, "edge", 5173 + i)
            wait(a, plan["health"], "application/json")
            wait(w, "/", "text/html")
            if plan["proxy"]:
                wait(w, plan["health"], "application/json")
            targets[f"web{i}"] = {"state": "healthy", "ports": {"5173": w}}
            if i == 0:
                proof["routes"] = routes(w if plan["proxy"] else a)
        proof["profiles"] = len(targets)
        resources.measure(1, tmp)
        browser = {
            "project": web,
            "service": "web0",
            "port": 5173,
            "engine": "system",
            "provision": True,
        }
        if len(targets) == 2:
            browser["dependencies"] = [
                {"service": "web1", "port": 5173, "url_env": "E2E_URL_SEGUNDO"}
            ]
        isolated = {}
        if clean:
            tests = plan["fixture_contract"]["clean_database"]
            if not tests:
                raise Blocked("Nenhuma suíte de banco exclusivo declarada.")
            isolated = {"database_target": key + "-postgres0", "specs": tests}
        proof["browser"] = probes.browser(browser, targets, roots, **isolated)
    return proof
