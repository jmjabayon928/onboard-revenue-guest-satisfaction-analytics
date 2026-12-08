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
from .verification_receipts import GATES, RUNTIME_GATES, ReceiptBook, read_prior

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
            "schema_version": 2,
            "receipt_id": directory.name,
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
                capture_output=True, text=True, encoding="utf-8",
                errors="replace",
            )
            entry["exit_code"] = result.returncode
            if capture and not private and result.returncode == expected:
                entry["output"] = (result.stdout or "").strip()
            if pytest_report is not None and pytest_report.is_file():
                entry["test_counts"] = test_counts(pytest_report)
                print(json.dumps(entry["test_counts"]), flush=True)
            if result.returncode != expected:
                entry["diagnostics"] = sanitized_diagnostics(
                    result.stdout or "", result.stderr or "", pytest_report
                )
                print(json.dumps(entry["diagnostics"]), flush=True)
                raise GateFailure(result.returncode)
            if pytest_report is not None:
                counts = entry.get("test_counts")
                if not counts or counts["passed"] < 1 or any(
                    counts[key] for key in ("failures", "errors", "skipped")
                ):
                    entry["diagnostics"] = sanitized_diagnostics(
                        result.stdout or "", result.stderr or "", pytest_report
                    )
                    raise GateFailure(1)
            return {}

        self.step(name, action)


def sanitized_diagnostics(stdout, stderr, report=None):
    """Persist only structured diagnostics, never raw command or test failure text."""
    codes = sorted(set(re.findall(r"\b(?:[EFWI][0-9]{3,4}|[A-Z]{2}[0-9]{2})\b",
                                  stdout + "\n" + stderr)))
    exceptions = sorted(set(re.findall(r"Command failed: ([A-Za-z_][A-Za-z0-9_]*)",
                                       stdout + "\n" + stderr)))
    failed = []
    if report is not None and report.is_file():
        for case in ET.parse(report).getroot().iter("testcase"):
            if any(case.find(tag) is not None for tag in ("failure", "error", "skipped")):
                # Strip parameter values and allow only Python identifier components.
                name = case.get("name", "").split("[", 1)[0]
                module = case.get("classname", "")
                if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name) and re.fullmatch(
                    r"[A-Za-z0-9_.]+", module
                ):
                    failed.append(f"{module}::{name}")
    return {"diagnostic_codes": codes, "exception_types": exceptions,
            "failed_test_names": sorted(set(failed)), "raw_output_retained": False}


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



def probe_runtime(evidence, uv):
    commands = [
        [uv, "run", "--frozen", "--no-sync", "python", "-c",
         "import sys; print(sys.version.split()[0]); print(sys.executable)"],
        [uv, "pip", "list", "--format", "json"],
        [uv, "pip", "check"],
    ]
    record = {}

    def probe():
        if not (ROOT / ".venv").is_dir():
            return {"available": False, "reason": "Project environment is absent"}
        results = [subprocess.run(cmd, cwd=ROOT, env=command_environment(),
                                  capture_output=True, text=True, check=False)
                   for cmd in commands]
        record["commands"] = [{"command": cmd, "exit_code": result.returncode}
                              for cmd, result in zip(commands, results)]
        if any(result.returncode for result in results):
            return {**record, "available": False}
        version, executable = results[0].stdout.strip().splitlines()
        if not version.startswith("3.12.") or not Path(executable).resolve().is_file():
            return {**record, "available": False}
        # Compare the actual project environment, not an unrelated activated environment.
        if (ROOT / ".venv").resolve() not in Path(executable).absolute().parents:
            return {**record, "available": False}
        packages = json.loads(results[1].stdout)
        record["identity"] = {
            "python_version": version, "executable": executable,
            "machine": platform.node(), "platform": platform.platform(),
            "uv": "0.7.13",
            "packages": sorted(packages, key=lambda package: package["name"]),
        }
        return {**record, "available": True}
    evidence.step("runtime-inventory-probe", probe)
    return record.get("identity")


def runtime_gate(evidence, uv, book, selected, forced):
    try:
        evidence.run("uv-version", [uv, "--version"], capture=True)
        version = evidence.data["steps"][-1]["output"]

        def check_version():
            if version.split()[:2] != ["uv", "0.7.13"]:
                raise GateFailure(1)
            return {"version": "0.7.13"}

        evidence.step("uv-version-pin", check_version)
        book.runtime = probe_runtime(evidence, uv)
    except GateFailure:
        book.runtime = None
        book.reuse_or_run("runtime", lambda: None, set())
        if "runtime" in selected:
            raise
        return

    def install():
        evidence.run("lock-check", [uv, "lock", "--check"])
        evidence.run("frozen-install", [uv, "sync", "--frozen"])
        book.runtime = probe_runtime(evidence, uv)
        if book.runtime is None:
            raise GateFailure(1)
    book.reuse_or_run("runtime", install, selected, force=forced)
    if book.runtime is None and "runtime" in selected:
        raise GateFailure(1)


def docker_identity(evidence):
    evidence.step("local-docker-boundary", check_local_docker)
    docker = ["docker", "--context", "default"]
    evidence.run("docker-version", [*docker, "version", "--format", "{{.Server.Version}}"],
                 env=docker_environment(), capture=True)
    server = evidence.data["steps"][-1]["output"]
    evidence.run("compose-version", [*docker, "compose", "version"],
                 env=docker_environment(), capture=True)
    compose = evidence.data["steps"][-1]["output"]
    evidence.run("docker-engine-identity", [*docker, "info", "--format", "{{.ID}}"],
                 env=docker_environment(), capture=True)
    engine = evidence.data["steps"][-1]["output"]
    if not engine:
        raise GateFailure(1)
    return {"server": server, "compose": compose, "machine": platform.node(), "engine": engine}


def formatting_gate(evidence):
    empty = subprocess.run(
        ["git", "hash-object", "-t", "tree", "--stdin"], input="",
        cwd=ROOT, env=command_environment(), check=True, capture_output=True, text=True,
    ).stdout.strip()
    evidence.run("formatting-whitespace", ["git", "diff", "--check", empty, "HEAD"])


def cli_gate(evidence, uv):
    cli = [uv, "run", "--frozen", "--no-sync", "python", "-m", "scripts.cli"]
    run = evidence.run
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


def contract_gate(evidence, uv):
    # Combined Phase 1 must contain actual contract tests. No empty-suite pass.
    files = git("ls-files", "--", "tests").splitlines()
    if not any(path.startswith("tests/contracts/") and
               (Path(path).name.startswith("test_") or Path(path).name.endswith("_test.py"))
               and path.endswith(".py") for path in files):
        raise ValueError("Combined contract tests are not present")
    run_suite(evidence, uv, "contract-tests",
              ["tests", "--ignore=tests/foundation", "-m", "not database"])


def run_database(evidence, uv):
    cli = [uv, "run", "--frozen", "--no-sync", "python", "-m", "scripts.cli"]
    run = evidence.run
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



def run_acceptance(evidence, uv, prior=None, focus=None):
    selected = set(focus or GATES)
    # Runtime prerequisites are required for any Python-dependent gate. On resume,
    # probe the actual environment before accepting previous runtime receipts.
    if selected & RUNTIME_GATES:
        selected.add("runtime")
    identity = assert_checkout(evidence.data["expected_commit"], evidence.data["expected_tree"])
    book = ReceiptBook(evidence, git, identity, prior)
    evidence.step("source-only-governance", check_no_hosted_workflows)
    failure = None
    if "runtime" in selected or prior:
        try:
            runtime_gate(evidence, uv, book, selected, bool(focus and "runtime" in focus))
        except Exception as exc:
            book.runtime = None
            failure = exc
    uv_run = [uv, "run", "--frozen", "--no-sync"]

    def ruff_gate():
        evidence.run("ruff", [*uv_run, "ruff", "check", "."])
        evidence.run("python-whitespace", [*uv_run, "ruff", "check", "--select", "W", "."])

    def sql_gate():
        # SQLFluff uses the pinned raw templater for standalone PostgreSQL SQL.
        # dbt Jinja and hooks are compiled/executed by the warehouse build gate.
        files = [path for path in tracked_sql() if not path.startswith('warehouse/')]
        if not files:
            raise GateFailure(1)
        evidence.run("sqlfluff-standalone", [*uv_run, "sqlfluff", "lint", *files])

    actions = {
        "formatting": lambda: formatting_gate(evidence),
        "ruff": ruff_gate,
        "sqlfluff": sql_gate,
        "secrets": lambda: secret_scan(evidence),
        "cli": lambda: cli_gate(evidence, uv),
        "foundation-tests": lambda: run_suite(
            evidence, uv, "foundation-tests", ["tests/foundation", "-m", "not database"]
        ),
        "contract-tests": lambda: contract_gate(evidence, uv),
        "database": lambda: run_database(evidence, uv),
    }
    docker_checked = False
    docker_failure = None
    for gate, action in actions.items():
        try:
            # Probe Docker once, only for an executed or potentially reusable Docker gate.
            if gate in ("database", "secrets") and not docker_checked and (
                (failure is None and gate in selected)
                or book.previous_success(gate).get("status") in
                ("EXECUTED — PASS", "CARRIED FORWARD — JUSTIFIED")
            ):
                docker_checked = True
                try:
                    book.docker = docker_identity(evidence)
                except Exception as exc:
                    docker_failure = exc
            if gate in ("database", "secrets") and docker_failure is not None:
                book.reuse_or_run(gate, action, set())
                if failure is None and gate in selected:
                    failure = docker_failure
                continue
            book.reuse_or_run(gate, action, selected if failure is None else set(),
                              force=bool(failure is None and focus and gate in focus))
        except Exception as exc:
            if failure is None:
                failure = exc
            # Other independently valid historical receipts can still be retained.
    if failure is not None:
        raise failure
    return book.complete()


def parser():
    result = argparse.ArgumentParser(description=__doc__)
    result.add_argument("--environment", choices=["ci-small"], required=True)
    result.add_argument("--include-release-isolation", action="store_true", required=True,
                        help="Explicitly permit creation and deletion of a fresh release-full target")
    result.add_argument("--expected-commit", required=True)
    result.add_argument("--expected-tree", required=True)
    result.add_argument("--resume", type=Path, help="Prior local verification.json receipt")
    result.add_argument("--gate", action="append", choices=GATES,
                        help="Force a focused gate; repeat for multiple gates")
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
    try:
        prior = read_prior(args.resume)
    except Exception:
        print("Prior verification receipt is unreadable or unsupported", file=sys.stderr)
        return 1
    directory = ROOT / "local-verification" / (
        datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ") + "-" + args.expected_commit[:12]
    )
    directory.mkdir(parents=True, exist_ok=False)
    evidence = Evidence(directory, args.expected_commit, args.expected_tree)
    evidence.data["start_identity"] = identity
    evidence.save()
    code = 0
    incomplete = False
    try:
        complete = run_acceptance(evidence, uv, prior, args.gate)
        if not complete:
            incomplete = True
            code = 4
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
            incomplete = False
            code = code or 1
        evidence.data.update(
            status="pass" if code == 0 else ("incomplete" if incomplete else "fail"),
            exit_code=code,
            finished_utc=datetime.now(UTC).isoformat(),
        )
        evidence.save()
        print(f"Evidence: {evidence.path}")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
