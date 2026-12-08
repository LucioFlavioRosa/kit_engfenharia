"""A máscara cobre segredos de verdade e deixa a evidência legível."""
from __future__ import annotations

import pytest
from quality_gates.redaction import MASK, sanitize
from quality_gates.report import diagnostic


@pytest.mark.parametrize("name, value", [
    ("DEPLOY_TOKEN", "token-fixture-1"),
    ("DB_PWD", "hunter22"),
    ("NPM_CONFIG__AUTH", "dXNlcjpwYXNz"),
    ("ADMIN_PASSWORD", "1234"),
])
def test_masks_environment_secrets_by_name(monkeypatch, name, value):
    monkeypatch.setenv(name, value)
    output = sanitize(f"antes {value} depois")
    assert value not in output
    assert MASK in output


def test_keeps_the_working_directory(monkeypatch):
    monkeypatch.setenv("PWD", "/work/app")
    text = "FAILED /work/app/src/a.py:12 assert x"
    assert sanitize(text) == text


@pytest.mark.parametrize("name, value", [
    ("AUTH_ENABLED", "true"),
    ("TOKEN_CACHE", "False"),
    ("SECRET_MODE", "none"),
    ("CREDENTIALS_STATE", "disabled"),
])
def test_keeps_plain_configuration_words(monkeypatch, name, value):
    monkeypatch.setenv(name, value)
    text = f"5 passed, flag {value}, retorno {value}"
    assert sanitize(text) == text


def test_keeps_values_that_are_existing_directories(monkeypatch, tmp_path):
    monkeypatch.setenv("SSH_AUTH_SOCK_DIR", str(tmp_path))
    text = f"erro em {tmp_path}/src/a.py"
    assert sanitize(text) == text


def test_declared_names_are_masked_even_when_they_look_plain(monkeypatch):
    monkeypatch.setenv("QUALITY_GATES_REDACT_ENV", "FEATURE_FLAG")
    monkeypatch.setenv("FEATURE_FLAG", "true")
    assert "true" not in sanitize("flag true")


def test_finding_location_survives_when_the_working_directory_is_in_the_environment(monkeypatch, tmp_path):
    monkeypatch.setenv("PWD", str(tmp_path))
    finding = diagnostic("lint", sanitize(f"{tmp_path}/src/a.py:12:1 E501 linha longa"))
    assert finding["file"].endswith("src/a.py")
    assert finding["line"] == 12
    assert MASK not in finding["file"]
