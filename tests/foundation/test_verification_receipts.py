import json

import pytest

from scripts import verify_local
from scripts.verification_receipts import SCOPES, ReceiptBook, affected, parse_raw_diff

OLD = "1" * 40
OLD_TREE = "2" * 40
NEW = "3" * 40
NEW_TREE = "4" * 40
RUNTIME = {"python": "3.12", "packages": [{"name": "pytest", "version": "8.3.5"}]}
DOCKER = {"server": "27", "compose": "2"}


def raw(path):
    return f":100644 100644 {'5' * 40} {'6' * 40} M\0{path}\0"


def book_for(tmp_path, gate, changes="", *, commit=NEW, runtime=RUNTIME, docker=DOCKER,
             steps=None):
    tree = OLD_TREE if commit == OLD else NEW_TREE
    identity = {"commit": commit, "tree": tree, "clean": True}
    evidence = verify_local.Evidence(tmp_path, commit, tree)
    prior = {
        "schema_version": 2,
        "receipt_id": "original",
        "gates": {gate: {
            "status": "EXECUTED — PASS",
            "tested_commit": OLD,
            "tested_tree": OLD_TREE,
            "verified_checkout": {"commit": OLD, "tree": OLD_TREE, "clean": True},
            "source_dependencies": list(SCOPES[gate]),
            "runtime_identity": RUNTIME,
            "docker_identity": DOCKER,
            "steps": steps or [{"name": gate, "status": "pass", "command": ["example"]}],
        }},
    }

    def git(*args):
        if args[0] == "diff":
            assert args[-3:-1] == (OLD, commit)
            return changes
        if args == ("rev-parse", f"{OLD}^{{tree}}"):
            return OLD_TREE
        if args == ("rev-parse", "HEAD"):
            return commit
        if args == ("rev-parse", "HEAD^{tree}"):
            return tree
        if args[0] == "status":
            return ""
        raise AssertionError(args)

    book = ReceiptBook(evidence, git, identity, prior)
    book.runtime, book.docker = runtime, docker
    return book


def test_exact_diff_retains_object_ids_and_paths():
    change = parse_raw_diff(raw("docs/a b.md"))[0]
    assert change["old_blob"] == "5" * 40
    assert change["new_blob"] == "6" * 40
    assert change["path"] == "docs/a b.md"
    assert affected("runtime", [change]) == []
    assert affected("formatting", [change]) == ["docs/a b.md"]


def test_doc_only_carries_runtime_without_install(tmp_path):
    book = book_for(tmp_path, "runtime", raw("README.md"))
    book.reuse_or_run("runtime", lambda: pytest.fail("No reinstall needed"), {"runtime"})
    receipt = book.gates["runtime"]
    assert receipt["status"] == "CARRIED FORWARD — JUSTIFIED"
    assert receipt["tested_commit"] == OLD
    assert receipt["tested_tree"] == OLD_TREE
    assert receipt["intervening_diff"][0]["path"] == "README.md"
    assert receipt["steps"][0]["command"] == ["example"]
    assert receipt["source_receipt"] == "original"


def test_lock_change_invalidates_runtime(tmp_path):
    book = book_for(tmp_path, "runtime", raw("uv.lock"))
    book.reuse_or_run("runtime", lambda: pytest.fail("Unselected"), set())
    assert book.gates["runtime"]["status"] == "INVALIDATED BY CHANGE"


def test_runtime_inventory_change_disallows_reuse(tmp_path):
    book = book_for(tmp_path, "foundation-tests", runtime={"python": "3.13"})
    assert not book.decide("foundation-tests")[0]


def test_test_only_change_does_not_invalidate_live_database(tmp_path):
    steps = [{"name": name, "status": "pass"} for name in (
        "teardown-confirm-ci-small", "teardown-confirm-release-full",
        "live-two-environment-isolation", "database-permissions-ci-small",
        "database-permissions-release-full",
    )]
    book = book_for(tmp_path, "database", raw("tests/foundation/test_cli.py"), steps=steps)
    assert book.decide("database")[0]


def test_incomplete_database_lifecycle_never_reused(tmp_path):
    book = book_for(tmp_path, "database")
    assert not book.decide("database")[0]


def test_db_source_change_invalidates_lifecycle(tmp_path):
    book = book_for(tmp_path, "database", raw("scripts/database.py"))
    assert not book.decide("database")[0]


def test_new_commit_always_invalidates_history_scan(tmp_path):
    book = book_for(tmp_path, "secrets")
    assert not book.decide("secrets")[0]


def test_explicit_focused_gate_executes(tmp_path):
    book = book_for(tmp_path, "runtime", commit=OLD)
    book.reuse_or_run("runtime", lambda: book.evidence.step("check", lambda: {}),
                      {"runtime"}, force=True)
    assert book.gates["runtime"]["status"] == "EXECUTED — PASS"


def test_failure_does_not_erase_independent_receipt(tmp_path):
    book = book_for(tmp_path, "runtime", raw("README.md"))
    with pytest.raises(verify_local.GateFailure):
        book.reuse_or_run("formatting", lambda: (_ for _ in ()).throw(
            verify_local.GateFailure(7)), {"formatting"})
    book.reuse_or_run("runtime", lambda: pytest.fail("No reinstall needed"), set())
    data = json.loads(book.evidence.path.read_text())
    assert data["gates"]["formatting"]["status"] == "EXECUTED — FAIL"
    assert data["gates"]["runtime"]["status"] == "CARRIED FORWARD — JUSTIFIED"
    assert not book.complete()


def test_contract_source_changes_invalidate_receipt(tmp_path):
    book = book_for(tmp_path, "contract-tests", raw("config/scenario.yaml"))
    assert not book.decide("contract-tests")[0]


def test_sanitized_test_diagnostics(tmp_path):
    report = tmp_path / "results.xml"
    report.write_text(
        '<testsuite><testcase classname="tests.example" name="test_case[private-value]">'
        '<failure>password=private-value</failure></testcase></testsuite>', encoding="utf-8"
    )
    result = verify_local.sanitized_diagnostics("E501", "Command failed: ValueError", report)
    assert result["diagnostic_codes"] == ["E501"]
    assert result["exception_types"] == ["ValueError"]
    assert result["failed_test_names"] == ["tests.example::test_case"]
    assert "private-value" not in json.dumps(result)
