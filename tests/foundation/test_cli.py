import subprocess

import pytest

from scripts import cli
from scripts.environments import target_for


def test_distinct_environments(monkeypatch):
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    a, b = target_for("ci-small"), target_for("release-full")
    assert a.project != b.project
    assert a.database != b.database
    assert a.port != b.port
    assert a.scale != b.scale


@pytest.mark.parametrize("name", ["production", "postgres", "../release-full", ""])
def test_reject_target(name):
    with pytest.raises(ValueError):
        target_for(name)


def test_ci_cannot_select_release(monkeypatch):
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    with pytest.raises(ValueError):
        target_for("release-full")


def test_required_environment():
    with pytest.raises(SystemExit) as exc:
        cli.main(["test"])
    assert exc.value.code == 2


def test_help():
    with pytest.raises(SystemExit) as exc:
        cli.main(["--help"])
    assert exc.value.code == 0


@pytest.mark.parametrize("name", ["generate", "load", "build", "analyze", "all"])
def test_pending(name):
    assert cli.main([name, "--environment", "ci-small"]) == 3


def test_native_failure(monkeypatch):
    def fail(*args, **kwargs):
        raise subprocess.CalledProcessError(7, "pytest")

    monkeypatch.setattr(cli.subprocess, "run", fail)
    assert cli.main(["test", "--environment", "ci-small"]) == 7
