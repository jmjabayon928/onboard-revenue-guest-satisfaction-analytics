"""Conservative local gate receipts; never treat a historical pass as a new execution."""

import fnmatch
import json
import re
from pathlib import Path

ENGINE = ("scripts/verify_local.py", "scripts/verification_receipts.py")
LOCK = ("pyproject.toml", "uv.lock", ".python-version", ".gitattributes")
PYTEST = ("conftest.py", "tests/conftest.py", "pytest.ini", "setup.cfg", "tox.ini")
DB = (
    "scripts/*", "config/environments/*", "infrastructure/*", "docker-compose.yml",
    "tests/foundation/test_database.py", "tests/foundation/test_native_isolation.py",
    "tests/foundation/conftest.py", ".gitignore",
)
SCOPES = {
    "runtime": LOCK + ENGINE,
    "formatting": ("*",),
    "ruff": ("*.py", "*.pyi", "*.ipynb", "*.toml", ".ruff*", "ruff.toml", ".gitignore")
    + LOCK + ENGINE,
    "sqlfluff": ("*.sql", ".sqlfluff*", "warehouse/*", "infrastructure/*", ".gitignore")
    + LOCK + ENGINE,
    "secrets": ("*",),
    "cli": ("scripts/*", "config/environments/*", ".gitignore") + LOCK,
    "foundation-tests": ("scripts/*", "tests/foundation/*", "tests/conftest.py",
                         "conftest.py", "config/*", "infrastructure/*", "docker-compose.yml",
                         ".gitignore", "pytest.ini", "setup.cfg", "tox.ini",
                         "generator/validation/*", "generator/__init__.py") + LOCK,
    # Contract tests may consume schemas, configs and documentation. Conservatively
    # invalidate them for any tree change rather than guessing their dependencies.
    "contract-tests": ("*",),
    "database": DB + LOCK + ENGINE + PYTEST,
}
GATES = tuple(SCOPES)
RUNTIME_GATES = {"runtime", "ruff", "sqlfluff", "cli", "foundation-tests", "contract-tests",
                 "database"}
SHA = re.compile(r"[0-9a-f]{40}")


def parse_raw_diff(raw):
    """Git --raw -z --no-renames: exact old/new object IDs and paths."""
    if not raw:
        return []
    parts = raw.rstrip("\0").split("\0")
    if len(parts) % 2:
        raise ValueError("Unexpected Git raw diff")
    changes = []
    for index in range(0, len(parts), 2):
        header, path = parts[index:index + 2]
        fields = header.split()
        if len(fields) != 5 or not header.startswith(":") or not path:
            raise ValueError("Unexpected Git raw diff entry")
        changes.append({"old_mode": fields[0][1:], "new_mode": fields[1],
                        "old_blob": fields[2], "new_blob": fields[3],
                        "status": fields[4], "path": path})
    return changes


def affected(gate, changes):
    patterns = SCOPES[gate]
    return [item["path"] for item in changes
            if any(fnmatch.fnmatchcase(item["path"], pattern) for pattern in patterns)]


def read_prior(path):
    if path is None:
        return {}
    report = json.loads(Path(path).read_text(encoding="utf-8"))
    if report.get("schema_version") != 2 or not isinstance(report.get("gates"), dict):
        raise ValueError("Unsupported verification receipt")
    return report


class ReceiptBook:
    def __init__(self, evidence, git, identity, prior=None):
        self.evidence = evidence
        self.git = git
        self.identity = identity
        self.prior = prior or {}
        self.runtime = None
        self.docker = None
        self.gates = {gate: {"status": "OUTSTANDING", "source_dependencies": list(SCOPES[gate])}
                      for gate in GATES}
        evidence.data["gates"] = self.gates
        evidence.save()

    def decide(self, gate):
        old = self.prior.get("gates", {}).get(gate, {})
        if old.get("status") not in ("EXECUTED — PASS", "CARRIED FORWARD — JUSTIFIED"):
            return False, {"impact_justification": "No successful prior gate receipt"}
        commit, tree = old.get("tested_commit", ""), old.get("tested_tree", "")
        if not SHA.fullmatch(commit) or not SHA.fullmatch(tree):
            return False, {"impact_justification": "Invalid prior source identity"}
        try:
            if self.git("rev-parse", f"{commit}^{{tree}}") != tree:
                raise ValueError("Tree mismatch")
            changes = parse_raw_diff(self.git(
                "diff", "--raw", "-z", "--no-abbrev", "--no-renames", "--no-ext-diff",
                commit, self.identity["commit"], "--",
            ))
        except Exception:
            return False, {"impact_justification": "Prior Git objects or exact diff unavailable"}
        details = {"intervening_diff": changes, "prior_tested_commit": commit,
                   "prior_tested_tree": tree}
        hits = affected(gate, changes)
        if old.get("source_dependencies") != list(SCOPES[gate]):
            reason = "Gate dependency definition changed"
        elif self.prior.get("identity_recheck") == "failed":
            reason = "Prior report detected a checkout identity failure"
        elif old.get("verified_checkout") != {"commit": commit, "tree": tree, "clean": True}:
            reason = "Prior gate has no clean tested checkout receipt"
        elif gate == "secrets" and commit != self.identity["commit"]:
            reason = "Commit history changed; repeat history and tree scan"
        elif hits:
            reason = "Changed relevant source paths: " + ", ".join(hits)
        elif gate in RUNTIME_GATES and (
            self.runtime is None or old.get("runtime_identity") != self.runtime
        ):
            reason = "Pinned local runtime or installed package inventory changed"
        elif gate in ("database", "secrets") and (
            self.docker is None or old.get("docker_identity") != self.docker
        ):
            reason = "Local Docker engine or context identity changed"
        elif not old.get("steps") or any(
            step.get("status") not in ("pass", "not_applicable_on_platform")
            for step in old["steps"]
        ):
            reason = "Prior receipt is missing complete successful step evidence"
        elif gate == "database" and not {
            "teardown-confirm-ci-small", "teardown-confirm-release-full",
            "live-two-environment-isolation", "database-permissions-ci-small",
            "database-permissions-release-full",
        }.issubset({step["name"] for step in old.get("steps", [])
                     if step.get("status") == "pass"}):
            reason = "Prior database lifecycle was not fully verified and cleaned"
        else:
            details["impact_justification"] = (
                "Exact Git object diff has no changed gate dependencies; "
                "required runtime identities and prior successful receipt match"
            )
            return True, details
        details["impact_justification"] = reason
        return False, details

    def reuse_or_run(self, gate, action, selected, *, force=False):
        reusable, details = self.decide(gate)
        entry = self.gates[gate]
        entry.update(details)
        if reusable and not force:
            old = self.prior["gates"][gate]
            for field in ("tested_commit", "tested_tree", "verified_checkout",
                          "runtime_identity", "docker_identity", "steps"):
                if field in old:
                    entry[field] = old[field]
            entry["status"] = "CARRIED FORWARD — JUSTIFIED"
            entry["source_receipt"] = old.get("source_receipt", self.prior.get("receipt_id"))
            entry["reused_from_receipt"] = self.prior.get("receipt_id")
            self.evidence.save()
            print(f"{gate}: CARRIED FORWARD — JUSTIFIED", flush=True)
            return
        if gate not in selected:
            if self.prior.get("gates", {}).get(gate, {}).get("status") in (
                "EXECUTED — PASS", "CARRIED FORWARD — JUSTIFIED"
            ):
                entry["status"] = "INVALIDATED BY CHANGE"
            self.evidence.save()
            return
        if force:
            entry["execution_reason"] = "Explicit focused re-execution requested"
        start = len(self.evidence.data["steps"])
        try:
            action()
            checkout = self.identity
            actual = {
                "commit": self.git("rev-parse", "HEAD"),
                "tree": self.git("rev-parse", "HEAD^{tree}"),
                "clean": not self.git("status", "--porcelain", "--untracked-files=all"),
            }
            if actual != checkout:
                raise ValueError("Checkout changed during gate execution")
            entry.update(status="EXECUTED — PASS", verified_checkout=actual)
        except BaseException as exc:
            entry["status"] = "EXECUTED — FAIL"
            entry["error_type"] = type(exc).__name__
            raise
        finally:
            entry.update(tested_commit=self.identity["commit"], tested_tree=self.identity["tree"],
                         runtime_identity=self.runtime, docker_identity=self.docker,
                         steps=self.evidence.data["steps"][start:],
                         source_receipt=self.evidence.data["receipt_id"])
            self.evidence.save()

    def complete(self):
        return all(entry["status"] in ("EXECUTED — PASS", "CARRIED FORWARD — JUSTIFIED")
                   for entry in self.gates.values())
