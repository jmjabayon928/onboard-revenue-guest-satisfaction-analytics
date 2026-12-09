"""Explicit opt-in native PostgreSQL/dbt tests on the disposable ci-small target."""

import os
import shutil
import subprocess
from decimal import Decimal
from pathlib import Path

import pytest

from fixture_data import quality_fixture, write_batch
from ingestion.load import load_dataset
from ingestion.manifest import DatasetError
from scripts.database import assert_identity, connect
from scripts.environments import credentials, target_for
from scripts.pipeline import build_warehouse

pytestmark = pytest.mark.database


@pytest.fixture
def target():
    if os.getenv("AURELIA_RUN_INGESTION_DB") != "1":
        pytest.skip("requires explicit disposable ci-small ingestion verification")
    if os.getenv("AURELIA_TEST_ENVIRONMENT", "ci-small") != "ci-small":
        pytest.fail("ingestion tests must never modify release-full")
    return target_for("ci-small")


def test_generated_fixture_copy(target, tmp_path):
    from generator.generate import generate_dataset

    supplied = os.getenv("AURELIA_INGESTION_FIXTURE")
    folder = Path(supplied).resolve() if supplied else tmp_path / "generated-fixture"
    if not supplied:
        generate_dataset({"scale": "fixture"}, folder)
    run_id = load_dataset(target, folder)
    with connect(target, credentials(target), "pipeline") as conn:
        assert_identity(conn, target)
        data = conn.execute("""
            select evidence, manifest from control.load_runs where run_id = %s
        """, (run_id,)).fetchone()
        counts, manifest = data[0]["row_counts"], data[1]
        assert len(counts) == 22
        assert counts == {entry["entity"]: entry["row_count"] for entry in manifest["files"]}
        assert counts["transactions"] > 0
        assert conn.execute("select count(*) from raw.transactions").fetchone()[0] == counts[
            "transactions"
        ]


def test_staging_quality_replay_and_atomic_rejection(target, tmp_path):
    folder = tmp_path / "quality-fixture"
    manifest = write_batch(folder, quality_fixture())
    first = load_dataset(target, folder)
    second = load_dataset(target, folder)
    assert first != second
    expected_raw = next(entry["row_count"] for entry in manifest["files"]
                        if entry["entity"] == "transactions")
    passwords = credentials(target)
    with connect(target, passwords, "pipeline") as conn:
        assert_identity(conn, target)
        assert conn.execute("select count(*) from raw.transactions").fetchone()[0] == expected_raw
        assert conn.execute("select run_id::text from control.current_run").fetchone()[0] == second
    rejected = tmp_path / "rejected"
    shutil.copytree(folder, rejected)
    with (rejected / "ships.csv").open("ab") as stream:
        stream.write(b"\n")
    with pytest.raises(DatasetError, match="hash mismatch"):
        load_dataset(target, rejected)
    with connect(target, passwords, "pipeline") as conn:
        assert conn.execute("select run_id::text from control.current_run").fetchone()[0] == second
        assert conn.execute("select count(*) from raw.transactions").fetchone()[0] == expected_raw
        assert conn.execute("""
            select count(*) from control.data_quality_result
            where rule_id = 'Q14' and outcome = 'rejected'
        """).fetchone()[0] >= 1
    build_id = build_warehouse(target, staging_only=True)
    with connect(target, passwords, "pipeline") as conn:
        assert_identity(conn, target)
        tx = conn.execute("""
            select event_id, venue_id, quantity, unit_price, refund_amount, tax_amount,
                   cogs_delta, other_variable_cost, money_unit, posting_date::text
            from staging.stg_transactions order by event_id
        """).fetchall()
        by_event = {row[0]: row[1:] for row in tx}
        assert set(by_event) == {
            "recover", "distinct-receipt", "cents-sale", "late-refund", "precruise",
            "overfull-child"
        }
        assert by_event["recover"][0] == "bar"
        assert by_event["cents-sale"][1:3] == (Decimal("2"), Decimal("10.00"))
        assert by_event["late-refund"][3:9] == (
            Decimal("1.50"), Decimal("-0.15"), Decimal("-0.50"), Decimal("-0.20"),
            "dollars", "2025-08-10"
        )
        assert conn.execute("""
            select sailing_id, planned_guest_count, actual_guest_count
            from staging.stg_sailings order by sailing_id
        """).fetchall() == [("overfull", 21, 1), ("valid", 21, 21)]
        assert conn.execute("""
            select sum(s.planned_guest_count)
            from staging.stg_sailings s join staging.stg_itinerary_days d using (sailing_id)
            where d.eligible_cruise_day
        """).fetchone()[0] == 168
        assert conn.execute("""
            select details->'raw'->>'actual_guest_count',
                details->'staged'->>'actual_guest_count', outcome, included
            from control.quality_evidence
            where build_id = %s and rule_id = 'Q10' and source = 'sailings'
        """, (build_id,)).fetchone() == ("23", "1", "corrected", True)
        assert conn.execute("""
            select response_id from staging.stg_surveys
        """).fetchall() == [("late-valid",)]
        assert conn.execute("""
            select response_id, venue_id, csat from staging.stg_venue_ratings
        """).fetchall() == [("late-valid", "bar", 1)]
        assert conn.execute("""
            select operation_event_id from staging.stg_venue_operational_events
        """).fetchall() == [("valid-op",)]
        rules = set(row[0] for row in conn.execute("""
            select distinct rule_id from control.quality_evidence where build_id = %s
        """, (build_id,)))
        assert rules == {"Q1", "Q3", "Q6", "Q7", "Q8", "Q9", "Q10"}
        assert conn.execute("""
            select sum(unresolved_count) from control.quality_evidence where build_id = %s
        """, (build_id,)).fetchone()[0] == 0
        assert conn.execute("""
            select unit_price, money_unit from raw.transactions where event_id = 'cents-sale'
        """).fetchone() == ("1000", "cents")
        assert conn.execute("""
            select status from control.build_runs where build_id = %s
        """, (build_id,)).fetchone()[0] == "staging_only"
        assert conn.execute("""
            select accepted_build_id from control.current_run
        """).fetchone()[0] is None
    from psycopg.errors import InsufficientPrivilege
    with connect(target, passwords, "bi") as bi:
        assert_identity(bi, target, published=True)
        for relation in ("raw.transactions", "staging.stg_transactions", "control.load_runs"):
            with pytest.raises(InsufficientPrivilege), bi.transaction():
                bi.execute("select count(*) from " + relation)


def test_conflicting_identity_and_unsupported_unit_block_build(target, tmp_path):
    folder = tmp_path / "blocking-fixture"
    write_batch(folder, quality_fixture(blocking=True))
    run_id = load_dataset(target, folder)
    with pytest.raises((subprocess.CalledProcessError, ValueError)):
        build_warehouse(target, staging_only=True)
    with connect(target, credentials(target), "pipeline") as conn:
        assert_identity(conn, target)
        latest = conn.execute("""
            select build_id, status from control.build_runs
            where run_id = %s order by started_at desc limit 1
        """, (run_id,)).fetchone()
        assert latest[1] == "failed"
        rules = set(row[0] for row in conn.execute("""
            select distinct rule_id from control.quality_evidence
            where build_id = %s and publication_blocking
        """, (latest[0],)))
        assert {"Q1", "Q6"} <= rules
        assert conn.execute("""
            select accepted_build_id from control.current_run
        """).fetchone()[0] is None


def test_uncorroborated_capacity_cannot_redistribute_plan(target, tmp_path):
    rows = quality_fixture()
    # Duplicate a booking identity: a distinct count alone is not sufficient proof.
    rows["guest_sailings"].append(dict(rows["guest_sailings"][-1]))
    folder = tmp_path / "uncorroborated-capacity"
    write_batch(folder, rows)
    run_id = load_dataset(target, folder)
    with pytest.raises((subprocess.CalledProcessError, ValueError)):
        build_warehouse(target, staging_only=True)
    with connect(target, credentials(target), "pipeline") as conn:
        latest = conn.execute("""
            select build_id, status from control.build_runs
            where run_id = %s order by started_at desc limit 1
        """, (run_id,)).fetchone()
        assert latest[1] == "failed"
        assert conn.execute("""
            select outcome, publication_blocking, unresolved_count
            from control.quality_evidence
            where build_id = %s and source = 'sailings' and rule_id = 'Q10'
        """, (latest[0],)).fetchone() == ("rejected", True, 1)
        assert conn.execute("""
            select accepted_build_id from control.current_run
        """).fetchone()[0] is None
