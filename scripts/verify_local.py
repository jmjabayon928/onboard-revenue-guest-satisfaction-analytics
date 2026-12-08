"""Run the complete foundation acceptance suite on a trusted local workstation."""

import argparse
import json
import os
import platform
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from pathlib import Path

from .environments import ROOT, docker_environment, docker_output, inspect_resources, target_for

SCANNER = (
    "zricethezav/gitleaks:v8.24.2@"
    "sha256:b5918eb91b8d2473cec722f066abb4352e4ffdc4ec9f4283ec143aba9ec9ebc4"
)
POSTGRES = (
    "postgres:16.9-bookworm@"
    "sha256:253815cf7579ffa05e1673d92e78d37273e61be0e4414e9a1449337d7925be94"
)
PENDING = [
    "synthetic source generation and manifest validation",
    "production loading, dbt builds and warehouse reconciliation",
    "statistical recovery and notebook execution",
    "Power BI Desktop build, refresh, SQL/DAX reconciliation and RLS",
]


class GateFailure(Exception):
    def __init__(self, code=1):
        self.code = code if 0 < code <= 255 else 1
        super().__init__("Verification gate failed")


def command_environment():
    # A caller's active environment must not redirect the project installation.
    return {
        key: value
        for key, value in os.environ.items()
        if not key.upper().startswith((
            "UV_", "PG", "PYTHON", "PYTEST_", "RUFF_", "SQLFLUFF_", "COMPOSE_",
            "AURELIA_", "DOCKER_", "GIT_CONFIG_",
        ))
        and key.upper() not in {
            "VIRTUAL_ENV", "CONDA_PREFIX", "GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE",
            "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES",
        }
    }


def git(*args):
    return subprocess.run(
        ["git", *args], cwd=ROOT, env=command_environment(), check=True,
        capture_output=True, text=True,
        encoding="utf-8", errors="replace",
    ).stdout.strip()


def checkout_identity():
    return {
        "commit": git("rev-parse", "HEAD"),
        "tree": git("rev-parse", "HEAD^{tree}"),
        "clean": not git("status", "--porcelain", "--untracked-files=all"),
    }


def assert_checkout(expected_commit, expected_tree):
    actual = checkout_identity()
    if actual != {"commit": expected_commit, "tree": expected_tree, "clean": True}:
        raise ValueError("Expected exact commit and tree in a clean worktree")
    return actual


def test_counts(report):
    root = ET.parse(report).getroot()
    suites = [root] if root.tag == "testsuite" else list(root.findall("testsuite"))
    totals = {
        field: sum(int(suite.get(field, 0)) for suite in suites)
        for field in ("tests", "failures", "errors", "skipped")
    }
    totals["passed"] = (
        totals["tests"] - totals["failures"] - totals["errors"] - totals["skipped"]
    )
    return totals


class Evidence:
    def __init__(self, directory, commit, tree):
        self.directory = directory
        self.path = directory / "verification.json"
        self.data = {
            "schema_version": 1,
            "started_utc": datetime.now(UTC).isoformat(),
            "expected_commit": commit,
            "expected_tree": tree,
            "platform": platform.system(),
            "platform_release": platform.release(),
            "architecture": platform.machine(),
            "environment": "ci-small",
            "steps": [],
            "pending_later_phase_gates": PENDING,
            "status": "running",
        }
        self.save()

    def save(self):
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(json.dumps(self.data, indent=2) + "\n", encoding="utf-8")
        temporary.replace(self.path)

    def step(self, name, action):
        entry = {"name": name, "status": "running"}
        self.data["steps"].append(entry)
        self.save()
        start = time.monotonic()
        print(f"=== {name} ===", flush=True)
        try:
            details = action() or {}
            entry.update(details)
            entry["status"] = "pass"
        except GateFailure as exc:
            entry["status"] = "fail"
            entry.setdefault("exit_code", exc.code)
            raise
        except KeyboardInterrupt:
            entry.update(status="fail", error_type="KeyboardInterrupt", harness_exit_code=130)
            entry.setdefault("exit_code", None)
            raise GateFailure(130) from None
        except Exception as exc:
            # Never write connection strings, credentials or unrestricted exception text.
            entry.update(status="fail", error_type=type(exc).__name__, harness_exit_code=1)
            entry.setdefault("exit_code", None)
            raise GateFailure(1) from None
        finally:
            entry["elapsed_seconds"] = round(time.monotonic() - start, 3)
            self.save()
            print(f"{name}: {entry['status']}", flush=True)

    def run(self, name, args, *, expected=0, env=None, pytest_report=None,
            capture=False, private=False):
        def action():
            entry = self.data["steps"][-1]
            entry.update(command=list(args), expected_exit_code=expected)
            run_env = command_environment() if env is None else env
            self.save()
            result = subprocess.run(
                args, cwd=ROOT, env=run_env, check=False,
                capture_output=capture or private, text=True, encoding="utf-8",
                errors="replace",
            )
            entry["exit_code"] = result.returncode
            if capture and not private:
                entry["output"] = result.stdout.strip()
            if pytest_report is not None and pytest_report.is_file():
                entry["test_counts"] = test_counts(pytest_report)
                print(json.dumps(entry["test_counts"]), flush=True)
            if result.returncode != expected:
                raise GateFailure(result.returncode)
            if pytest_report is not None:
                counts = entry.get("test_counts")
                if not counts or counts["passed"] < 1 or any(
                    counts[key] for key in ("failures", "errors", "skipped")
                ):
                    raise GateFailure(1)
            return {}

        self.step(name, action)


def check_no_hosted_workflows():
    if git("ls-files", "--", ".github/workflows"):
        raise ValueError("Hosted workflow files are not permitted")
    return {"workflow_files": 0}


def check_local_docker():
    result = json.loads(docker_output("context", "inspect", "default"))
    endpoint = result[0]["Endpoints"]["docker"]["Host"]
    if not endpoint.startswith(("unix://", "npipe:////./pipe/")):
        raise ValueError("The default Docker context is not local")
    return {"docker_endpoint_kind": endpoint.split(":", 1)[0]}


def fresh_targets():
    for name in ("ci-small", "release-full"):
        target = target_for(name)
        if inspect_resources(target):
            raise ValueError("Pre-existing project resources; use a fresh disposable target")
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            probe.bind(("127.0.0.1", target.port))
    return {"targets": ["ci-small", "release-full"], "existing_resources": False}


def secret_scan(evidence):
    # A Git worktree contains a pointer to a Git directory outside the checkout.
    # Fetch the exact local commit into a temporary, self-contained repository.
    # No network fetch or remote repository mutation occurs.
    with tempfile.TemporaryDirectory(dir=evidence.directory, prefix="scan-") as temp:
        clone = Path(temp) / "source"
        clone.mkdir()
        evidence.run("secret-scan-init", ["git", "init", "--quiet", str(clone)])
        evidence.run(
            "secret-scan-local-fetch",
            ["git", "-C", str(clone), "fetch", "--no-tags", str(ROOT), "HEAD"],
        )
        evidence.run(
            "secret-scan-checkout",
            ["git", "-C", str(clone), "checkout", "--detach", "--quiet", "FETCH_HEAD"],
        )
        def confirm_scan_commit():
            actual = git("-C", str(clone), "rev-parse", "HEAD")
            if actual != evidence.data["expected_commit"]:
                raise ValueError("Scanner checkout identity mismatch")
            return {"commit": actual}
        evidence.step("secret-scan-identity", confirm_scan_commit)
        evidence.run(
            "secret-scan-history",
            ["docker", "--context", "default", "run", "--rm",
             "--mount", f"type=bind,source={clone},target=/repo,readonly",
             SCANNER, "git", "/repo", "--log-opts=HEAD", "--redact", "--no-banner"],
            env=docker_environment(),
        )
        evidence.run(
            "secret-scan-tree",
            ["docker", "--context", "default", "run", "--rm",
             "--mount", f"type=bind,source={clone},target=/repo,readonly",
             SCANNER, "dir", "/repo", "--redact", "--no-banner"],
            env=docker_environment(),
        )


def tracked_sql():
    paths = git("ls-files", "--", "infrastructure", "warehouse").splitlines()
    return [path for path in paths if path.endswith(".sql")]


def run_suite(evidence, uv, name, args, target="ci-small"):
    # Keep raw JUnit failure text out of durable evidence; only parsed counts persist.
    with tempfile.TemporaryDirectory(dir=evidence.directory, prefix="pytest-") as temp:
        report = Path(temp) / "results.xml"
        env = command_environment()
        env["AURELIA_TEST_ENVIRONMENT"] = target
        evidence.run(
            name,
            [uv, "run", "--frozen", "--no-sync", "python", "-m", "pytest",
             *args, "--tb=no", "--junitxml", str(report)],
            env=env, pytest_report=report, private=True,
        )


def run_acceptance(evidence, uv):
    run = evidence.run
    uv_run = [uv, "run", "--frozen", "--no-sync"]
    cli = [*uv_run, "python", "-m", "scripts.cli"]
    evidence.step("source-only-governance", check_no_hosted_workflows)
    run("uv-version", [uv, "--version"], capture=True)
    uv_version = evidence.data["steps"][-1]["output"]
    def check_uv_version():
        if uv_version.split()[:2] != ["uv", "0.7.13"]:
            raise ValueError("Use uv 0.7.13")
        return {"version": "0.7.13"}
    evidence.step("uv-version-pin", check_uv_version)
    run("lock-check", [uv, "lock", "--check"])
    run("frozen-install", [uv, "sync", "--frozen"])
    run("python-version", [*uv_run, "python", "--version"], capture=True)
    python_version = evidence.data["steps"][-1]["output"]
    def check_python_version():
        if not python_version.startswith("Python 3.12."):
            raise ValueError("Use Python 3.12")
        return {"version": python_version}
    evidence.step("python-version-pin", check_python_version)
    run("dependency-inventory", [uv, "pip", "list", "--format", "json"], capture=True)
    run("git-version", ["git", "--version"], capture=True)
    run("docker-version", ["docker", "--context", "default", "version",
                           "--format", "{{.Server.Version}}"],
        env=docker_environment(), capture=True)
    run("compose-version", ["docker", "--context", "default", "compose", "version"],
        env=docker_environment(), capture=True)
    evidence.step("local-docker-boundary", check_local_docker)
    # Check the entire committed tree for Git whitespace errors, not just the last diff.
    empty = subprocess.run(
        ["git", "hash-object", "-t", "tree", "--stdin"], input="",
        cwd=ROOT, env=command_environment(), check=True, capture_output=True, text=True,
    ).stdout.strip()
    run("formatting-whitespace", ["git", "diff", "--check", empty, "HEAD"])
    run("ruff", [*uv_run, "ruff", "check", "."])
    run("python-whitespace", [*uv_run, "ruff", "check", "--select", "W", "."])
    sql_files = tracked_sql()
    if not sql_files:
        raise GateFailure(1)
    run("sqlfluff", [*uv_run, "sqlfluff", "lint", *sql_files])
    secret_scan(evidence)
    run("cli-help", [*cli, "--help"])
    run("cli-invalid-environment", [*cli, "setup", "--environment", "postgres"], expected=2)
    run("cli-unimplemented", [*cli, "all", "--environment", "ci-small"], expected=3)
    if platform.system() == "Windows":
        shell = shutil.which("pwsh") or shutil.which("powershell")
        if shell is None:
            raise GateFailure(1)
        wrapper = [shell, "-NoLogo", "-NoProfile", "-File", str(ROOT / "scripts/run.ps1")]
        run("powershell-help", [*wrapper, "--help"])
        run("powershell-exit-propagation",
            [*wrapper, "all", "--environment", "ci-small"], expected=3)
    else:
        evidence.data["steps"].append({
            "name": "windows-powershell", "status": "not_applicable_on_platform"
        })
        evidence.save()
    run_suite(evidence, uv, "unit-and-contract-tests", ["tests", "-m", "not database"])
    evidence.step("fresh-target-preflight", fresh_targets)

    created = []
    failure = None
    try:
        for target in ("ci-small", "release-full"):
            run(f"setup-{target}", [*cli, "setup", "--environment", target, "--fresh"])
            created.append(target)
        run("postgres-image-identity",
            ["docker", "--context", "default", "image", "inspect", POSTGRES,
             "--format", "{{json .RepoDigests}}"],
            env=docker_environment(), capture=True)
        for target in created:
            config = target_for(target)
            run(f"postgres-version-{target}",
                ["docker", "--context", "default", "exec", f"{config.project}-postgres-1",
                 "psql", "-U", "postgres", "-d", config.database, "-Atc", "SELECT version()"],
                env=docker_environment(), capture=True)
            run_suite(evidence, uv, f"database-permissions-{target}",
                      ["tests/foundation", "-m", "database and not native_isolation"], target)
        run_suite(evidence, uv, "live-two-environment-isolation",
                  ["tests/foundation/test_native_isolation.py"])
    except GateFailure as exc:
        failure = exc
    finally:
        # Only targets whose setup succeeded in this run are eligible for deletion.
        # A partial setup is deliberately retained for safe manual investigation.
        for target in reversed(created):
            try:
                run(f"teardown-{target}", [*cli, "setup", "--environment", target, "--teardown"])
                def confirm_removed(name=target):
                    if inspect_resources(target_for(name)):
                        raise ValueError("Owned resources remain after teardown")
                    return {"resources_remaining": False}
                evidence.step(f"teardown-confirm-{target}", confirm_removed)
            except GateFailure as exc:
                if failure is None:
                    failure = exc
    if failure is not None:
        raise failure


def parser():
    result = argparse.ArgumentParser(description=__doc__)
    result.add_argument("--environment", choices=["ci-small"], required=True)
    result.add_argument("--include-release-isolation", action="store_true", required=True,
                        help="Explicitly permit creation and deletion of a fresh release-full target")
    result.add_argument("--expected-commit", required=True)
    result.add_argument("--expected-tree", required=True)
    return result


def main(argv=None):
    args = parser().parse_args(argv)
    if any(not re.fullmatch(r"[0-9a-f]{40}", sha)
           for sha in (args.expected_commit, args.expected_tree)):
        print("Full lowercase commit and tree SHAs are required", file=sys.stderr)
        return 2
    if os.environ.get("GITHUB_ACTIONS") == "true":
        print("Local verification only", file=sys.stderr)
        return 2
    uv = shutil.which("uv")
    if uv is None:
        print("uv is required", file=sys.stderr)
        return 1
    try:
        identity = assert_checkout(args.expected_commit, args.expected_tree)
    except Exception:
        print("Checkout identity or cleanliness check failed", file=sys.stderr)
        return 1
    directory = ROOT / "local-verification" / (
        datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ") + "-" + args.expected_commit[:12]
    )
    directory.mkdir(parents=True, exist_ok=False)
    evidence = Evidence(directory, args.expected_commit, args.expected_tree)
    evidence.data["start_identity"] = identity
    evidence.save()
    code = 0
    try:
        run_acceptance(evidence, uv)
    except GateFailure as exc:
        code = exc.code
    except KeyboardInterrupt:
        evidence.data["unexpected_error_type"] = "KeyboardInterrupt"
        code = 130
    except Exception as exc:
        evidence.data["unexpected_error_type"] = type(exc).__name__
        code = 1
    finally:
        try:
            evidence.data["end_identity"] = assert_checkout(args.expected_commit, args.expected_tree)
        except Exception:
            evidence.data["identity_recheck"] = "failed"
            code = code or 1
        evidence.data.update(
            status="pass" if code == 0 else "fail",
            exit_code=code,
            finished_utc=datetime.now(UTC).isoformat(),
        )
        evidence.save()
        print(f"Evidence: {evidence.path}")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
