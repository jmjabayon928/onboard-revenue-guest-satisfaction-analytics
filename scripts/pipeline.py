"""Run the local dbt warehouse and publish only a successfully reconciled build."""

import hashlib
import json
import os
import subprocess
import sys
from time import perf_counter

from ingestion.control import (
    assert_publication_grants, grant_publication, guarded_connection, git_identity, json_text,
    new_id, published_relations,
    revoke_publication,
)
from ingestion.manifest import entity_names
from scripts.environments import ROOT

# These named, blocking checks are part of the Phase 3 publication contract.
REQUIRED_TESTS = {
    "staging_row_accounting", "staging_source_keys", "staging_no_unresolved",
    "staging_transaction_integrity", "staging_date_capacity", "staging_planned_driver_integrity",
    "financial_lifecycle_valid", "financial_independent_reconciliation",
    "guest_history_temporal_integrity", "guest_sailing_embarkation_integrity",
    "budget_exact_reconciliation", "pcd_aggregate_reconciliation", "pcd_detailed_reconciliation",
    "guest_sailing_reconciliation", "sailing_day_reconciliation", "survey_canonical_integrity",
    "promotion_assignment_integrity", "promotion_evaluation_reconciliation",
}
REQUIRED_UNIT_TESTS = {
    "recognition_preserves_event_grain_and_signed_components",
    "financial_lifecycle_late_void_and_outcome_cutoff", "scd2_exact_utc_transition",
    "canonical_survey_earliest_valid_and_cutoff", "financial_cutoff_and_exact_extension",
    "invalid_financial_overrefund_and_orphan_block", "guest_day_cross_month_no_debark",
    "budget_largest_remainder_cross_month_and_versions", "promotion_execution_cost_allocated_once",
}


def digest(path):
    sha = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            sha.update(block)
    return sha.hexdigest()


def read_artifact(directory, name):
    return json.loads((directory / name).read_text(encoding="utf-8"))


def dbt_environment(target, passwords, folder):
    # Ignore inherited dbt/libpq/Compose settings that could redirect the database.
    env = {key: value for key, value in os.environ.items()
           if not key.upper().startswith(("DBT_", "PG", "AURELIA_", "COMPOSE_", "DOCKER_"))}
    env.update({
        "AURELIA_DBT_HOST": "127.0.0.1",
        "AURELIA_DBT_PORT": str(target.port),
        "AURELIA_DBT_DATABASE": target.database,
        "AURELIA_DBT_USER": "aurelia_pipeline",
        "DBT_ENV_SECRET_AURELIA_PASSWORD": passwords["pipeline"],
        "DBT_TARGET_PATH": str(folder),
        "DBT_LOG_PATH": str(folder / "logs"),
        "DBT_SEND_ANONYMOUS_USAGE_STATS": "false",
        "DBT_PARTIAL_PARSE": "false",
        "DBT_USE_COLORS": "false",
        "PGOPTIONS": "-c timezone=UTC",
    })
    return env


def dbt_command(variables, *, staging_only=False):
    project = ROOT / "warehouse"
    command = [
        sys.executable, "-c", "from dbt.cli.main import cli; cli()",
        "build", "--project-dir", str(project), "--profiles-dir", str(project),
        "--target", "local", "--vars", json_text(variables),
    ]
    if staging_only:
        command += ["--select", "path:models/staging", "path:tests/staging",
                    "--indirect-selection", "cautious"]
    return command


def inspect_results(folder, *, staging_only=False):
    manifest = read_artifact(folder, "manifest.json")
    results = read_artifact(folder, "run_results.json")
    nodes = manifest["nodes"]
    unit_nodes = manifest.get("unit_tests", {})
    if not isinstance(unit_nodes, dict) or set(nodes) & set(unit_nodes):
        raise ValueError("Invalid or overlapping dbt unit-test manifest inventory")
    if any(node.get("resource_type") != "unit_test" for node in unit_nodes.values()):
        raise ValueError("Invalid dbt unit-test resource type")
    known_nodes = {**nodes, **unit_nodes}
    invocation = manifest["metadata"].get("invocation_id")
    if not invocation or invocation != results["metadata"].get("invocation_id"):
        raise ValueError("dbt artifacts do not identify the same invocation")
    completed = {}
    for result in results["results"]:
        identity = result["unique_id"]
        if identity in completed or identity not in known_nodes:
            raise ValueError("Unexpected or duplicate dbt execution identity")
        completed[identity] = result["status"]
    staging_names = {"stg_" + entity for entity in entity_names()}
    stage_nodes = {
        node["name"]: key for key, node in nodes.items()
        if node["resource_type"] == "model" and node.get("schema") == "staging"
        and node["package_name"] == "aurelia"
    }
    if set(stage_nodes) != staging_names:
        raise ValueError("dbt staging inventory differs from the 22-entity contract")
    models = {
        key: node for key, node in nodes.items()
        if node["resource_type"] == "model" and node["package_name"] == "aurelia"
        and node["config"].get("materialized") != "ephemeral"
    }
    tests = {
        key: node for key, node in nodes.items()
        if node["resource_type"] == "test" and node["package_name"] == "aurelia"
    }
    unit_tests = {
        key: node for key, node in unit_nodes.items() if node["package_name"] == "aurelia"
    }
    if staging_only:
        models = {key: node for key, node in models.items() if node["name"] in staging_names}
        tests = {key: node for key, node in tests.items()
                 if node["original_file_path"].replace("\\", "/").startswith(
                     ("tests/staging/", "models/staging/")
                 )}
        unit_tests = {key: node for key, node in unit_tests.items()
                      if node["original_file_path"].replace("\\", "/").startswith(
                          ("models/staging/", "tests/staging/")
                      )}
        required = {name for name in REQUIRED_TESTS if name.startswith("staging_")}
    else:
        marts = {node["name"] for node in models.values() if node["schema"] == "marts"}
        if not set(published_relations()).issubset(marts):
            raise ValueError("Required published dbt models are missing")
        required = REQUIRED_TESTS
        if not REQUIRED_UNIT_TESTS.issubset({node["name"] for node in unit_tests.values()}):
            raise ValueError("Required dbt unit tests are missing from the project")
    if not required.issubset({node["name"] for node in tests.values()}):
        raise ValueError("Required publication tests are missing from the project")
    if not models or not tests:
        raise ValueError("No model or test execution evidence")
    if any(completed.get(key) != "success" for key in models):
        raise ValueError("Required dbt model execution did not succeed")
    if any(completed.get(key) != "pass" for key in tests):
        raise ValueError("Required dbt test execution did not pass")
    if any(completed.get(key) != "pass" for key in unit_tests):
        raise ValueError("Required dbt unit-test execution did not pass")
    if any(status not in ("success", "pass") for status in completed.values()):
        raise ValueError("dbt returned a nonpassing execution result")
    return {
        "invocation_id": invocation,
        "dbt_version": manifest["metadata"].get("dbt_version"),
        "models_passed": len(models), "tests_passed": len(tests),
        "unit_tests_passed": len(unit_tests),
        "elapsed_seconds": results.get("elapsed_time"),
        "artifact_hashes": {name: digest(folder / name)
                            for name in ("manifest.json", "run_results.json")},
    }


def loaded_run(conn):
    row = conn.execute("""
        select l.run_id::text, l.cutoff::text, l.manifest_sha256, l.config_sha256,
               l.manifest, l.evidence, c.accepted_build_id::text
        from control.current_run c join control.load_runs l on l.run_id = c.run_id
        where c.singleton and l.status = 'loaded'
    """).fetchone()
    if row is None:
        raise ValueError("No successfully loaded manifest-controlled dataset")
    keys = ("run_id", "cutoff", "manifest_sha256", "config_sha256", "manifest",
            "load_evidence", "accepted_build_id")
    return dict(zip(keys, row))


def verify_staging_counts(conn, loaded, build_id):
    from psycopg import sql
    rows = conn.execute("""
        select source, raw_count, included_count, excluded_count, corrected_included_count
        from control.staging_counts where build_id = %s
    """, (build_id,)).fetchall()
    counts = {row[0]: dict(zip(("raw", "included", "excluded", "corrected_included"), row[1:]))
              for row in rows}
    if set(counts) != set(entity_names()):
        raise ValueError("Staging evidence must cover all 22 source entities")
    expected = {entry["entity"]: entry["row_count"] for entry in loaded["manifest"]["files"]}
    accounted = dict(conn.execute("""
        select source, count(distinct (batch_id, source_row_number))
        from control.quality_evidence where build_id = %s and not included
        group by source
    """, (build_id,)).fetchall())
    for entity, count in counts.items():
        actual = conn.execute(sql.SQL("select count(*) from {}").format(
            sql.Identifier("staging", "stg_" + entity)
        )).fetchone()[0]
        if (count["raw"] != expected[entity] or count["included"] != actual
                or count["included"] + count["excluded"] != count["raw"]
                or count["excluded"] != accounted.get(entity, 0)):
            raise ValueError(f"Unaccounted raw-to-staging rows: {entity}")
    unresolved = conn.execute("""
        select coalesce(sum(unresolved_count), 0)
        from control.quality_evidence where build_id = %s and publication_blocking
    """, (build_id,)).fetchone()[0]
    if unresolved:
        raise ValueError("Unresolved publication-blocking staging defects")
    outcomes = conn.execute("""
        select rule_id, source, outcome, sum(affected_count), sum(unresolved_count)
        from control.quality_evidence where build_id = %s
        group by rule_id, source, outcome order by rule_id, source, outcome
    """, (build_id,)).fetchall()
    return {"row_counts": counts, "quality_outcomes": [
        {"rule_id": row[0], "source": row[1], "outcome": row[2],
         "affected_count": row[3], "unresolved_count": row[4]} for row in outcomes
    ]}


def build_warehouse(target, *, staging_only=False):
    """The load/build lock spans all dbt subprocess work and publication."""
    identity = git_identity()
    if not identity["git_clean"]:
        raise ValueError("Refusing to certify a dirty repository checkout")
    build_id = new_id()
    start = perf_counter()
    with guarded_connection(target) as (conn, passwords):
        loaded = loaded_run(conn)
        if not loaded["load_evidence"].get("row_counts"):
            raise ValueError("Loaded run lacks row-count evidence")
        # Fail closed even when a previous build was accepted. Its evidence remains
        # immutable; the current relations may be replaced during this attempt.
        revoke_publication(conn)
        conn.execute("update control.current_run set accepted_build_id = null where singleton")
        conn.execute("""
            insert into control.build_runs
                (build_id, run_id, status, git_commit, git_tree)
            values (%s, %s, 'running', %s, %s)
        """, (build_id, loaded["run_id"], identity["git_commit"], identity["git_tree"]))
        conn.commit()
        folder = ROOT / "local-verification" / "warehouse" / target.environment / build_id
        evidence = {
            "run_id": loaded["run_id"], "cutoff": loaded["cutoff"],
            "manifest_sha256": loaded["manifest_sha256"],
            "config_sha256": loaded["config_sha256"],
            "artifact_directory": str(folder.relative_to(ROOT)),
            "python_version": sys.version.split()[0], "postgres_version": 16,
            "staging_only": staging_only,
        }
        try:
            folder.mkdir(parents=True, exist_ok=False)
            variables = {
                "cutoff": loaded["cutoff"], "run_id": loaded["run_id"], "build_id": build_id,
            }
            result = subprocess.run(dbt_command(variables, staging_only=staging_only),
                                    cwd=ROOT / "warehouse",
                                    env=dbt_environment(target, passwords, folder))
            evidence["dbt_exit_code"] = result.returncode
            if result.returncode != 0:
                raise subprocess.CalledProcessError(result.returncode, "dbt build")
            evidence.update(inspect_results(folder, staging_only=staging_only))
            evidence.update(verify_staging_counts(conn, loaded, build_id))
            if not staging_only and any(
                evidence["row_counts"][entity]["included"] == 0
                for entity in ("ships", "sailings", "guests", "guest_sailings",
                               "transactions", "budget")
            ):
                raise ValueError("Core analytical population is empty after staging")
            if git_identity() != identity or loaded_run(conn)["run_id"] != loaded["run_id"]:
                raise ValueError("Source or loaded run identity changed during build")
            revoke_publication(conn)
            if not staging_only:
                grant_publication(conn)
                assert_publication_grants(conn)
                conn.execute("""
                    update control.current_run set accepted_build_id = %s where singleton
                """, (build_id,))
            evidence["total_seconds"] = perf_counter() - start
            status = "staging_only" if staging_only else "accepted"
            conn.execute("""
                update control.build_runs set status = %s, finished_at = clock_timestamp(),
                    evidence = %s::jsonb where build_id = %s and status = 'running'
            """, (status, json_text(evidence), build_id))
            conn.commit()
        except BaseException as exc:
            conn.rollback()
            revoke_publication(conn)
            evidence["failure_type"] = type(exc).__name__
            evidence["total_seconds"] = perf_counter() - start
            evidence["artifact_hashes"] = {
                name: digest(folder / name) for name in ("manifest.json", "run_results.json")
                if (folder / name).is_file()
            }
            conn.execute("""
                update control.build_runs set status = 'failed', finished_at = clock_timestamp(),
                    evidence = %s::jsonb where build_id = %s and status = 'running'
            """, (json_text(evidence), build_id))
            conn.commit()
            raise
    return build_id


def verify_warehouse(target):
    """Check the current accepted build, evidence and BI grants without rebuilding."""
    identity = git_identity()
    with guarded_connection(target) as (conn, _):
        loaded = loaded_run(conn)
        build_id = loaded["accepted_build_id"]
        row = conn.execute("""
            select git_commit, git_tree, evidence
            from control.build_runs
            where build_id = %s and run_id = %s and status = 'accepted'
        """, (build_id, loaded["run_id"])).fetchone()
        if row is None or not identity["git_clean"] or tuple(row[:2]) != (
            identity["git_commit"], identity["git_tree"]
        ):
            raise ValueError("No accepted build for the current clean source identity")
        evidence = row[2]
        if (evidence["manifest_sha256"] != loaded["manifest_sha256"]
                or evidence["cutoff"] != loaded["cutoff"]):
            raise ValueError("Accepted build manifest identity mismatch")
        folder = (ROOT / evidence["artifact_directory"]).resolve()
        if not folder.is_relative_to((ROOT / "local-verification" / "warehouse").resolve()):
            raise ValueError("Unsafe evidence directory")
        current = inspect_results(folder)
        if current["artifact_hashes"] != evidence["artifact_hashes"]:
            raise ValueError("Accepted dbt artifacts have changed")
        verify_staging_counts(conn, loaded, build_id)
        assert_publication_grants(conn)
        return build_id
