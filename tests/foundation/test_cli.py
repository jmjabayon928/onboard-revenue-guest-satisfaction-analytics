import json
import subprocess
import sys
from types import ModuleType
from dataclasses import replace

import pytest

from scripts import cli, database, environments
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


@pytest.mark.parametrize("name", ["generate", "analyze", "all"])
def test_pending(name):
    assert cli.main([name, "--environment", "ci-small"]) == 3


def test_native_failure(monkeypatch):
    def fail(*args, **kwargs):
        raise subprocess.CalledProcessError(7, "pytest")

    monkeypatch.setattr(cli.subprocess, "run", fail)
    assert cli.main(["test", "--environment", "ci-small"]) == 7


def test_reject_forged_target():
    target = target_for("ci-small")
    with pytest.raises(ValueError):
        environments.validate_target(replace(target, database="postgres"))


def test_reject_modified_config(monkeypatch, tmp_path):
    monkeypatch.setattr(environments, "ROOT", tmp_path)
    folder = tmp_path / "config" / "environments"
    folder.mkdir(parents=True)
    config = dict(environment="ci-small", project="aurelia-ci-small", database="postgres",
                  port=55432, scale="small")
    (folder / "ci-small.json").write_text(json.dumps(config))
    with pytest.raises(ValueError):
        target_for("ci-small")


def test_compose_ignores_connection_overrides(monkeypatch):
    target = target_for("ci-small")
    monkeypatch.setenv("COMPOSE_PROJECT_NAME", "aurelia-release-full")
    monkeypatch.setenv("DOCKER_HOST", "tcp://unrelated.invalid:2375")
    monkeypatch.setenv("AURELIA_DATABASE", "postgres")
    monkeypatch.setenv("AURELIA_PORT", "55433")
    calls = []
    monkeypatch.setattr(environments.subprocess, "run",
                        lambda args, **kwargs: calls.append((args, kwargs)))
    environments.compose(target, {"admin": "placeholder"}, "up", "-d")
    args, kwargs = calls[0]
    assert args[:4] == ["docker", "--context", "default", "compose"]
    assert args[args.index("--project-name") + 1] == target.project
    assert kwargs["env"]["AURELIA_DATABASE"] == target.database
    assert kwargs["env"]["AURELIA_PORT"] == str(target.port)
    assert "DOCKER_HOST" not in kwargs["env"]
    assert "COMPOSE_PROJECT_NAME" not in kwargs["env"]


def test_credentials_independent(monkeypatch, tmp_path):
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    a, b = target_for("ci-small"), target_for("release-full")
    monkeypatch.setattr(environments, "ROOT", tmp_path)
    folder = tmp_path / "config" / "environments"
    folder.mkdir(parents=True)
    for target in (a, b):
        (folder / f"{target.environment}.json").write_text(json.dumps(vars(target)))
    first = environments.credentials(a, create=True)
    second = environments.credentials(b, create=True)
    assert not set(first.values()) & set(second.values())
    assert environments.credentials(a) == first


def test_reject_unowned_volume(monkeypatch):
    target = target_for("ci-small")

    def docker(*args):
        if args[:2] == ("volume", "ls") and "--filter" not in args:
            return target.project + "_postgres-data\n"
        if args[:2] == ("volume", "inspect"):
            return '[{"Labels": {}}]'
        return ""

    monkeypatch.setattr(environments, "docker_output", docker)
    with pytest.raises(ValueError, match="not owned"):
        environments.inspect_resources(target)


@pytest.mark.parametrize("command", cli.COMMANDS)
def test_command_help(command):
    with pytest.raises(SystemExit) as exc:
        cli.main([command, "--help"])
    assert exc.value.code == 0


def test_unsupported_cli_environment():
    with pytest.raises(SystemExit) as exc:
        cli.main(["setup", "--environment", "postgres"])
    assert exc.value.code == 2


def test_scenario_validation_delegates(monkeypatch, tmp_path):
    # Verify the integration contract without implementing scenario validation.
    module = ModuleType("generator.validation.scenario")
    received = []
    result = {"normalized": True}

    def validate(mapping):
        received.append(mapping)
        return result

    module.validate_scenario = validate
    monkeypatch.setitem(sys.modules, module.__name__, module)
    path = tmp_path / "scenario.yaml"
    path.write_text("seed: 42\n", encoding="utf-8")
    assert cli.validate_scenario_file(str(path)) is result
    assert received == [{"seed": 42}]


@pytest.mark.parametrize("path", [
    ".env", ".secrets/ci-small.json", "data/raw/full.csv",
    "powerbi/Report/.pbi/cache.abf", "PROJECT_PLAN_V2.1.md",
])
def test_private_artifacts_ignored(path):
    result = subprocess.run(["git", "check-ignore", "--quiet", path], cwd=environments.ROOT)
    assert result.returncode == 0


def test_fresh_setup_forwarded(monkeypatch):
    calls = []
    monkeypatch.setattr(cli, "setup", lambda target, **kwargs: calls.append((target, kwargs)))
    assert cli.main(["setup", "--environment", "ci-small", "--fresh"]) == 0
    assert calls == [(target_for("ci-small"), {"require_fresh": True})]


def test_fresh_and_teardown_mutually_exclusive():
    with pytest.raises(SystemExit) as exc:
        cli.main(["setup", "--environment", "ci-small", "--fresh", "--teardown"])
    assert exc.value.code == 2


def test_fresh_setup_rejects_existing_target_before_mutation(monkeypatch):
    target = target_for("ci-small")
    monkeypatch.setattr(database, "inspect_resources", lambda _: True)

    def forbidden(*args, **kwargs):
        pytest.fail("Fresh setup must not mutate or connect to existing resources")

    for name in ("credentials", "compose", "connect"):
        monkeypatch.setattr(database, name, forbidden)
    with pytest.raises(ValueError, match="pre-existing"):
        database.setup(target, require_fresh=True)


def test_load_requires_explicit_dataset():
    with pytest.raises(SystemExit) as exc:
        cli.main(["load", "--environment", "ci-small"])
    assert exc.value.code == 2


def test_warehouse_cli_delegation(monkeypatch, tmp_path):
    from ingestion import load
    from scripts import pipeline

    calls = []
    monkeypatch.setattr(load, "load_dataset",
                        lambda target, path: calls.append(("load", target, path)) or "run")
    monkeypatch.setattr(pipeline, "build_warehouse",
                        lambda target: calls.append(("build", target)) or "build")
    monkeypatch.setattr(pipeline, "verify_warehouse",
                        lambda target: calls.append(("verify", target)) or "build")
    target = target_for("ci-small")
    assert cli.main(["load", "--environment", "ci-small", "--dataset", str(tmp_path)]) == 0
    assert cli.main(["build", "--environment", "ci-small"]) == 0
    assert cli.main(["verify", "--environment", "ci-small"]) == 0
    assert calls == [("load", target, tmp_path), ("build", target), ("verify", target)]
