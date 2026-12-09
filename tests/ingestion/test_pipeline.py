"""Publication gate and guarded subprocess tests without database provisioning."""

import json

import pytest

from ingestion.manifest import entity_names
from scripts import pipeline
from scripts.environments import target_for


def test_dbt_environment_cannot_inherit_external_credentials(monkeypatch, tmp_path):
    monkeypatch.setenv("PGHOST", "external.example")
    monkeypatch.setenv("DBT_PROFILES_DIR", "external")
    monkeypatch.setenv("AURELIA_DBT_DATABASE", "postgres")
    target = target_for("ci-small")
    env = pipeline.dbt_environment(target, {"pipeline": "placeholder"}, tmp_path)
    assert "PGHOST" not in env and "DBT_PROFILES_DIR" not in env
    assert env["AURELIA_DBT_HOST"] == "127.0.0.1"
    assert env["AURELIA_DBT_DATABASE"] == target.database
    assert env["AURELIA_DBT_PORT"] == str(target.port)
    assert env["DBT_ENV_SECRET_AURELIA_PASSWORD"] == "placeholder"
    command = pipeline.dbt_command({"cutoff": "2025-08-05", "run_id": "run", "build_id": "build"})
    assert "placeholder" not in " ".join(command)
    assert json.loads(command[command.index("--vars") + 1])["cutoff"] == "2025-08-05"


def fake_artifacts(folder):
    nodes = {}
    for name in ("stg_" + entity for entity in entity_names()):
        nodes["model.aurelia." + name] = {
            "name": name, "resource_type": "model", "schema": "staging",
            "package_name": "aurelia", "config": {"materialized": "table"},
            "original_file_path": "models/staging/" + name + ".sql",
        }
    for name in pipeline.published_relations():
        nodes["model.aurelia." + name] = {
            "name": name, "resource_type": "model", "schema": "marts",
            "package_name": "aurelia", "config": {"materialized": "table"},
            "original_file_path": "models/marts/" + name + ".sql",
        }
    for name in sorted(pipeline.REQUIRED_TESTS):
        nodes["test.aurelia." + name] = {
            "name": name, "resource_type": "test", "schema": "staging",
            "package_name": "aurelia", "config": {},
            "original_file_path": ("tests/staging/" if name.startswith("staging_")
                                   else "tests/marts/") + name + ".sql",
        }
    unit_nodes = {
        "unit_test.aurelia.model." + name: {
            "name": name, "resource_type": "unit_test", "package_name": "aurelia",
            "original_file_path": "models/intermediate/unit_tests.yml",
        } for name in sorted(pipeline.REQUIRED_UNIT_TESTS)
    }
    manifest = {"metadata": {"invocation_id": "inv", "dbt_version": "1.9.4"},
                "nodes": nodes, "unit_tests": unit_nodes}
    results = {"metadata": {"invocation_id": "inv"}, "results": [
        {"unique_id": key, "status": "pass" if key.startswith(("test.", "unit_test.")) else "success"}
        for key in (*nodes, *unit_nodes)
    ]}
    save_artifacts(folder, manifest, results)
    return manifest, results


def save_artifacts(folder, manifest, results):
    (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    (folder / "run_results.json").write_text(json.dumps(results), encoding="utf-8")


def test_complete_execution_evidence(tmp_path):
    manifest, results = fake_artifacts(tmp_path)
    report = pipeline.inspect_results(tmp_path)
    assert report["models_passed"] == 22 + len(pipeline.published_relations())
    assert report["tests_passed"] == len(pipeline.REQUIRED_TESTS)
    assert report["unit_tests_passed"] == len(pipeline.REQUIRED_UNIT_TESTS)
    assert report["invocation_id"] == "inv"
    results["results"] = [result for result in results["results"]
                          if result["unique_id"] in manifest["nodes"]
                          and manifest["nodes"][result["unique_id"]]["original_file_path"]
                          .startswith(("models/staging/", "tests/staging/"))]
    save_artifacts(tmp_path, manifest, results)
    staging = pipeline.inspect_results(tmp_path, staging_only=True)
    assert staging["models_passed"] == 22
    assert staging["unit_tests_passed"] == 0


@pytest.mark.parametrize("failure", ["missing_test", "failed_test", "warn_test", "missing_result",
                                     "missing_mart", "wrong_schema", "invocation", "duplicate"])
def test_fail_closed_artifact_inspection(tmp_path, failure):
    manifest, results = fake_artifacts(tmp_path)
    key = "test.aurelia.financial_independent_reconciliation"
    if failure == "missing_test":
        del manifest["nodes"][key]
        results["results"] = [r for r in results["results"] if r["unique_id"] != key]
    elif failure in ("failed_test", "warn_test"):
        next(r for r in results["results"] if r["unique_id"] == key)["status"] = (
            "fail" if failure == "failed_test" else "warn"
        )
    elif failure == "missing_result":
        results["results"] = [r for r in results["results"] if r["unique_id"] != key]
    elif failure == "missing_mart":
        key = "model.aurelia.fct_transaction_line"
        del manifest["nodes"][key]
        results["results"] = [r for r in results["results"] if r["unique_id"] != key]
    elif failure == "wrong_schema":
        manifest["nodes"]["model.aurelia.stg_ships"]["schema"] = "staging_staging"
    elif failure == "invocation":
        results["metadata"]["invocation_id"] = "other"
    else:
        results["results"].append(dict(results["results"][0]))
    save_artifacts(tmp_path, manifest, results)
    with pytest.raises(ValueError):
        pipeline.inspect_results(tmp_path)


@pytest.mark.parametrize("failure", ["missing_unit", "missing_result", "failed", "skipped",
                                     "duplicate_result", "unknown_result", "overlapping_identity"])
def test_unit_test_artifact_fails_closed(tmp_path, failure):
    manifest, results = fake_artifacts(tmp_path)
    key = next(iter(manifest["unit_tests"]))
    if failure == "missing_unit":
        del manifest["unit_tests"][key]
        results["results"] = [r for r in results["results"] if r["unique_id"] != key]
    elif failure == "missing_result":
        results["results"] = [r for r in results["results"] if r["unique_id"] != key]
    elif failure in ("failed", "skipped"):
        next(r for r in results["results"] if r["unique_id"] == key)["status"] = (
            "fail" if failure == "failed" else "skipped"
        )
    elif failure == "duplicate_result":
        results["results"].append(next(r for r in results["results"] if r["unique_id"] == key))
    elif failure == "unknown_result":
        results["results"].append({"unique_id": "unit_test.aurelia.unknown", "status": "pass"})
    else:
        manifest["nodes"][key] = manifest["unit_tests"][key]
    save_artifacts(tmp_path, manifest, results)
    with pytest.raises(ValueError):
        pipeline.inspect_results(tmp_path)


@pytest.mark.parametrize("missing_mart", [
    "mart_warehouse_quality", "mart_financial_recognition_vintage", "mart_promotion_measurement",
])
def test_explicit_supporting_mart_allowlist(tmp_path, missing_mart):
    allowed = {
        "mart_bi_pcd_aggregate", "mart_venue_labels", "mart_product_labels",
        "mart_promotion_labels", "mart_sailing_day_context", "mart_venue_operations",
        "mart_financial_posting_daily", "mart_budget_reconciliation", "mart_warehouse_quality",
        "mart_promotion_assignment_observations", "mart_promotion_comparison_status",
        "mart_financial_recognition_vintage", "mart_promotion_measurement",
    }
    assert {name for name in pipeline.published_relations() if name.startswith("mart_")} == allowed
    assert len(pipeline.published_relations()) == 41
    manifest, results = fake_artifacts(tmp_path)
    key = "model.aurelia." + missing_mart
    del manifest["nodes"][key]
    results["results"] = [r for r in results["results"] if r["unique_id"] != key]
    save_artifacts(tmp_path, manifest, results)
    with pytest.raises(ValueError, match="published dbt models"):
        pipeline.inspect_results(tmp_path)
