"""Plugin temporário para contagem antes da seleção e serviços por worker do pytest."""

import json
import os
from pathlib import Path

import pytest

destination = Path(os.environ["KIT_PROOFS"])
worker = os.environ.get("PYTEST_XDIST_WORKER", "main")
if worker != "main":
    number = int(worker.removeprefix("gw"))
    if number >= int(os.environ["KIT_GROUPS"]):
        raise pytest.UsageError("Worker sem ambiente reservado.")
    environments = json.loads(os.environ.get("KIT_TEST_SERVICES", "[]"))
    if environments:
        os.environ.update(environments[number])

deselected = 0


def pytest_deselected(items):
    global deselected
    deselected += len(items)


@pytest.hookimpl(trylast=True)
def pytest_collection_finish(session):
    (destination / (worker + ".json")).write_text(
        json.dumps({"total": len(session.items), "deselected": deselected}),
        encoding="utf-8",
    )
