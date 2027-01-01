import json
import socket
from pathlib import Path

import pytest
from kit_local import stack
from kit_local.core import Blocked


def test_existing_compose_preserved(env):
    root = Path(env["root"]) / "api"
    content = "services:\n  api:\n    image: python:3.12-slim\n    ports: ['8081:80']\n    volumes: ['data:/data']\nvolumes:\n  data: {}\n"
    (root / "compose.yaml").write_text(content)
    plan = stack.plan(env)
    assert plan.compose["services"]["api"]["ports"] == ["127.0.0.1:8081:80"]
    assert (root / "compose.yaml").read_text() == content
    assert plan.compose["networks"]["default"]["internal"]
    assert plan.project != stack.plan(env, testing=True).project
    assert not stack.plan(env, testing=True).compose["services"]["api"].get("ports")


@pytest.mark.parametrize(
    "unsafe",
    [
        {"privileged": True},
        {"network_mode": "host"},
        {"volumes": ["/etc:/data"]},
        {"volumes": ["../other:/data"]},
        {"volumes": ["./data:/var/run/docker.sock"]},
        {"container_name": "${EXTERNAL_NAME}"},
        {"pid": "host"},
        {"ports": ["0.0.0.0:8080:80"]},
        {"environment": {"DATABASE_URL": "postgres://example.com/common"}},
        {"env_file": "../secret"},
        {"cap_add": ["SYS_ADMIN"]},
        {"build": {"context": "../other"}},
    ],
)
def test_reject_unsafe_compose(env, unsafe):
    root = Path(env["root"]) / "api"
    config = {"services": {"api": {"image": "python:3.12-slim", **unsafe}}}
    (root / "compose.yaml").write_text(json.dumps(config))
    with pytest.raises(Blocked):
        stack.plan(env)


def test_generated_services_and_trust(env):
    root = Path(env["root"]) / "api"
    (root / "kit.toml").write_text(
        '[services.api]\nimage="python:3.12-slim"\ncommand=["python","-m","http.server"]\nport=8000\n'
    )
    config = stack.plan(env)
    assert config.compose["services"]["api"]["ports"] == ["127.0.0.1::8000"]
    with pytest.raises(Blocked):
        config.authorize(False)
    config.authorize(True)
    stack.plan(env).authorize(False)
    (root / "kit.toml").write_text(
        '[services.api]\nimage="python:3.12-slim"\ncommand=["python","-V"]\n'
    )
    with pytest.raises(Blocked):
        stack.plan(env).authorize(False)


def test_port_conflict_does_not_kill_process(env):
    root = Path(env["root"]) / "api"
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        port = listener.getsockname()[1]
        (root / "kit.toml").write_text(
            f'[services.api]\nimage="python:3.12-slim"\nport=8080\nhost_port={port}\n'
        )
        config = stack.plan(env)
        with pytest.raises(Blocked):
            config.check_ports(set())
        assert listener.getsockname()[1] == port


def test_generated_dockerfile_and_no_overwrite(env):
    root = Path(env["root"]) / "api"
    (root / "kit.toml").write_text(
        '[services.api]\ncommand=["python","-m","http.server"]\nruntime="python"\n'
    )
    plan = stack.plan(env)
    assert "Dockerfile" in plan.files["api"]
    assert not (root / "Dockerfile").exists()
    assert "python:3.12-slim" in plan.files["api"]["Dockerfile"]


def test_stack_names_and_external_data(env):
    root = Path(env["root"]) / "api"
    (root / "compose.yaml").write_text(
        "services:\n  db:\n    image: postgres:17-alpine\nvolumes:\n  share:\n    external: true"
    )
    with pytest.raises(Blocked):
        stack.plan(env)
