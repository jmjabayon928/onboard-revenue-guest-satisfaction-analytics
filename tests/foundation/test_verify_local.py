import json
import subprocess

import pytest

from scripts import verify_local


def test_test_counts(tmp_path):
    path = tmp_path / "results.xml"
    path.write_text(
        '<testsuites><testsuite tests="4" failures="1" errors="0" skipped="1"/>'
        '<testsuite tests="2" failures="0" errors="0" skipped="0"/></testsuites>',
        encoding="utf-8",
    )
    assert verify_local.test_counts(path) == {
        "tests": 6, "failures": 1, "errors": 0, "skipped": 1, "passed": 4
    }


def test_identity_mismatch_rejected(monkeypatch):
    monkeypatch.setattr(verify_local, "checkout_identity",
                        lambda: {"commit": "a", "tree": "b", "clean": False})
    with pytest.raises(ValueError):
        verify_local.assert_checkout("a", "b")


def test_expected_native_failure_is_a_pass(monkeypatch, tmp_path):
    evidence = verify_local.Evidence(tmp_path, "a", "b")
    monkeypatch.setattr(
        verify_local.subprocess, "run", lambda *a, **kw: subprocess.CompletedProcess(a, 3)
    )
    evidence.run("pending", ["example"], expected=3)
    record = json.loads(evidence.path.read_text())
    assert record["steps"][0]["status"] == "pass"
    assert record["steps"][0]["exit_code"] == 3


def test_unexpected_native_failure_is_retained(monkeypatch, tmp_path):
    evidence = verify_local.Evidence(tmp_path, "a", "b")
    monkeypatch.setattr(
        verify_local.subprocess, "run", lambda *a, **kw: subprocess.CompletedProcess(a, 7)
    )
    with pytest.raises(verify_local.GateFailure) as exc:
        evidence.run("failure", ["example"])
    assert exc.value.code == 7
    record = json.loads(evidence.path.read_text())
    assert record["steps"][0]["status"] == "fail"
    assert record["steps"][0]["exit_code"] == 7


def test_release_isolation_requires_explicit_option():
    with pytest.raises(SystemExit) as exc:
        verify_local.parser().parse_args([
            "--environment", "ci-small", "--expected-commit", "a" * 40,
            "--expected-tree", "b" * 40,
        ])
    assert exc.value.code == 2


def test_existing_database_preflight_refuses_mutation(monkeypatch):
    monkeypatch.setattr(verify_local, "inspect_resources", lambda target: True)
    with pytest.raises(ValueError):
        verify_local.fresh_targets()


def test_private_command_output_is_not_persisted(monkeypatch, tmp_path):
    evidence = verify_local.Evidence(tmp_path, "a", "b")
    monkeypatch.setattr(
        verify_local.subprocess, "run",
        lambda *a, **kw: subprocess.CompletedProcess(a, 0, stdout="private value", stderr="secret"),
    )
    evidence.run("private", ["example"], private=True)
    assert "private value" not in evidence.path.read_text()
    assert "secret" not in evidence.path.read_text()


def test_interrupted_gate_cannot_be_certified(monkeypatch, tmp_path):
    evidence = verify_local.Evidence(tmp_path, "a", "b")

    def interrupt(*args, **kwargs):
        raise KeyboardInterrupt()

    monkeypatch.setattr(verify_local.subprocess, "run", interrupt)
    with pytest.raises(verify_local.GateFailure) as exc:
        evidence.run("interrupted", ["example"])
    assert exc.value.code == 130
    record = json.loads(evidence.path.read_text())
    assert record["steps"][0]["status"] == "fail"
    assert record["steps"][0]["exit_code"] is None


def test_hosted_workflow_rejected(monkeypatch):
    monkeypatch.setattr(verify_local, "git", lambda *args: ".github/workflows/ci.yml")
    with pytest.raises(ValueError):
        verify_local.check_no_hosted_workflows()


def test_git_and_python_environment_overrides_removed(monkeypatch):
    for name in ("GIT_DIR", "GIT_WORK_TREE", "UV_PROJECT_ENVIRONMENT",
                 "PYTHONPATH", "PGHOST", "DOCKER_HOST", "PYTEST_ADDOPTS",
                 "RUFF_CACHE_DIR", "SQLFLUFF_CONFIG", "GIT_CONFIG_COUNT"):
        monkeypatch.setenv(name, "unrelated")
        assert name not in verify_local.command_environment()


def test_partial_setup_cleans_only_successful_target(monkeypatch, tmp_path):
    evidence = verify_local.Evidence(tmp_path, "a", "b")
    calls = []

    def fake_run(name, args, **kwargs):
        calls.append(name)
        if name == "uv-version":
            evidence.data["steps"].append({"output": "uv 0.7.13"})
        elif name == "python-version":
            evidence.data["steps"].append({"output": "Python 3.12.16"})
        elif name == "setup-release-full":
            raise verify_local.GateFailure(7)

    monkeypatch.setattr(evidence, "run", fake_run)
    for name in ("check_no_hosted_workflows", "check_local_docker", "fresh_targets",
                 "secret_scan", "run_suite"):
        monkeypatch.setattr(verify_local, name, lambda *args: {})
    monkeypatch.setattr(verify_local, "tracked_sql", lambda: ["infrastructure/bootstrap.sql"])
    monkeypatch.setattr(verify_local, "inspect_resources", lambda target: False)
    monkeypatch.setattr(verify_local.platform, "system", lambda: "Linux")
    monkeypatch.setattr(
        verify_local.subprocess, "run",
        lambda *args, **kwargs: subprocess.CompletedProcess(args, 0, stdout="empty-tree"),
    )
    with pytest.raises(verify_local.GateFailure) as exc:
        verify_local.run_acceptance(evidence, "uv")
    assert exc.value.code == 7
    assert "setup-ci-small" in calls
    assert "setup-release-full" in calls
    assert "teardown-ci-small" in calls
    assert "teardown-release-full" not in calls
