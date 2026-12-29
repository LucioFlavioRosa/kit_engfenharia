from types import SimpleNamespace

import pytest
from kit_local import ci, experience, platform_check, projects
from kit_local.core import Blocked


def test_github_read_only_and_commit_match(env, monkeypatch):
    previous = experience.snapshot(env)["api"]["commit"]
    repo = projects.verified(env)["api"]
    env["repos"]["api"] = "git@github.com:example/checkout.git"
    monkeypatch.setattr(ci, "verified", lambda *_: {"api": repo})
    calls = []

    def fake(argv, **kw):
        calls.append(argv)
        return {
            "headRefOid": previous,
            "statusCheckRollup": [{"conclusion": "SUCCESS"}],
        }

    monkeypatch.setattr(ci, "fetch", fake)
    assert ci.refresh(env, None, 1) == "passed"
    assert calls[0][:4] == ["gh", "pr", "view", "1"] and "example/checkout" in calls[0]
    previous = "7" * 40
    assert ci.refresh(env, None, 1) == "unknown"


def test_ci_invalid_target(env, monkeypatch):
    monkeypatch.setattr(ci, "fetch", lambda *a: pytest.fail("origem indevida"))
    with pytest.raises(Blocked):
        ci.refresh(env, None, 7)
    with pytest.raises(Blocked):
        ci.refresh(env, None, None)


def test_azure_policy_is_not_equivalent_to_successful_build(env, monkeypatch):
    repo = projects.verified(env)["api"]
    sha = experience.snapshot(env)["api"]["commit"]
    env["repos"]["api"] = "https://dev.azure.com/example/project/_git/checkout"
    monkeypatch.setattr(ci, "verified", lambda *_: {"api": repo})
    responses = iter(
        [
            {
                "lastMergeSourceCommit": {"commitId": sha},
                "repository": {"name": "checkout", "project": {"name": "project"}},
            },
            [
                {
                    "status": "approved",
                    "configuration": {"type": {"displayName": "Approvers"}},
                }
            ],
        ]
    )
    monkeypatch.setattr(ci, "fetch", lambda *_: next(responses))
    assert ci.refresh(env, None, 1) == "unknown"


@pytest.mark.parametrize(
    ("checks", "expected"),
    [
        ([], "unknown"),
        (["pending", "success"], "pending"),
        (["failure", "pending"], "failed"),
        (["skipped"], "unknown"),
        (["success", "success"], "passed"),
    ],
)
def test_no_false_green(checks, expected):
    assert ci.conclusion(checks) == expected


def test_authentication_never_prints_credentials(monkeypatch):
    monkeypatch.setattr(platform_check, "locate", lambda x: x)

    def fake(argv, **kw):
        return SimpleNamespace(
            stdout='{"loggedIn":false,"name":"secret-marker"}', returncode=0
        )

    monkeypatch.setattr(platform_check, "run", fake)
    assert platform_check.authentication() == {
        "codex": "active",
        "claude": "login_required",
    }
