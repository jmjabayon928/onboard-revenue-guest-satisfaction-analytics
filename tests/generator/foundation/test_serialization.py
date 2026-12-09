"""Source serialization, manifest and atomic rejection regressions."""

import csv
import json

import pytest
from jsonschema import Draft202012Validator, FormatChecker

from generator.generate import (
    COMMERCIAL_ENTITIES, compile_validator, file_hash, generate_dataset, schema_for, source_record,
)
from generator.modules.foundation import ENTITIES
from generator.validation.scenario import validate_scenario


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def empty_commercial(config, foundation):
    # Test-only adapter exercises the integration boundary without pretending that
    # absent commercial functionality has generated valid business outcomes.
    assert len(foundation) == 11
    return {entity: iter(()) for entity in COMMERCIAL_ENTITIES}


def test_fixture_repeatable_hashes_and_provenance(tmp_path):
    config = validate_scenario({"scale": "fixture"})
    a, b = tmp_path / "a", tmp_path / "b"
    generate_dataset(config, a, foundation_only=True)
    generate_dataset(config, b, foundation_only=True)
    assert load(a / "business_hashes.json") == load(b / "business_hashes.json")
    manifest = load(a / "foundation_manifest.json")
    assert not (a / "manifest.json").exists()
    assert {entry["entity"] for entry in manifest["files"]} == set(ENTITIES)
    for entry in manifest["files"]:
        path = a / entry["path"]
        assert file_hash(path) == entry["sha256"]
        with path.open(encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            rows = list(reader)
        assert reader.fieldnames == schema_for(entry["entity"])["required"]
        assert len(rows) == entry["row_count"]
        assert all(row["schema_version"] == "1.0" for row in rows)
        assert all(row["batch_id"] == entry["batch_id"] for row in rows)
        assert [int(row["source_row_number"]) for row in rows] == list(range(1, len(rows) + 1))


def test_integrated_manifest_shape_and_q14_isolation(tmp_path):
    config = {"scale": "fixture", "quality": {"Q14": {"enabled": True, "count": 5}}}
    output = tmp_path / "dataset"
    manifest = generate_dataset(config, output, commercial_factory=empty_commercial)
    Draft202012Validator(schema_for("manifest"), format_checker=FormatChecker()).validate(manifest)
    assert len(manifest["files"]) == 22
    assert all(file_hash(output / entry["path"]) == entry["sha256"] for entry in manifest["files"])
    evidence = load(output / "quality_injections.json")["Q14"]
    assert evidence["requested"] == evidence["achieved"] == 5
    for case in evidence["affected_identities"]:
        bad_path = output / case["path"]
        bad = load(bad_path)
        if case["kind"] == "unknown_version":
            assert bad["schema_version"] == "99.0"
        elif case["kind"] == "tampered_hash":
            assert any(file_hash(bad_path.parent / entry["path"]) != entry["sha256"]
                       for entry in bad["files"])
        else:
            ships = next(entry for entry in bad["files"] if entry["entity"] == "ships")
            with (bad_path.parent / ships["path"]).open(encoding="utf-8", newline="") as handle:
                header, row = list(csv.reader(handle))
            if case["kind"] == "incompatible_type":
                assert row[header.index("lower_berths")] == "not-an-integer"
            else:
                assert header != schema_for("ships")["required"]


def test_fast_structural_validator_matches_schema_on_typed_rows():
    schema = schema_for("ships")
    row = {"ship_id": "dawn", "name": "Aurelia Dawn", "lower_berths": 2800, "max_capacity": 3200}
    record = source_record("ships", row, 1, "batch", schema)
    fast = compile_validator(schema)
    reference = Draft202012Validator(schema, format_checker=FormatChecker())
    for candidate in (record, {**record, "lower_berths": True},
                      {**record, "lower_berths": "2800"}, {**record, "schema_version": "99"}):
        assert fast(candidate) == reference.is_valid(candidate)


def test_invalid_commercial_shape_and_existing_output_rejected(tmp_path):
    output = tmp_path / "dataset"
    with pytest.raises(ValueError, match="eleven"):
        generate_dataset({"scale": "fixture"}, output, commercial_factory=lambda *_: {})
    assert not output.exists()
    assert not list(tmp_path.glob(".generating-*"))
    output.mkdir()
    with pytest.raises(FileExistsError):
        generate_dataset({"scale": "fixture"}, output, foundation_only=True)


def test_integrated_spa_operations_match_serialized_original_sales(tmp_path):
    from collections import Counter

    config = validate_scenario({"scale": "fixture"})
    config["quality"] = {k: {**v, "enabled": False} for k, v in config["quality"].items()}
    output = tmp_path / "spa"
    generate_dataset(config, output)
    def records(name):
        with (output / f"{name}.csv").open(encoding="utf-8", newline="") as stream:
            return list(csv.DictReader(stream))
    spa = {r["venue_id"] for r in records("venues") if r["revenue_center"] == "Spa"}
    sales = Counter((r["sailing_id"], r["service_date"], r["venue_id"])
                    for r in records("transactions")
                    if r["event_type"] == "sale" and r["venue_id"] in spa)
    for op in records("venue_operational_events"):
        if op["venue_id"] not in spa:
            continue
        requested, fulfilled, lost, capacity = (int(op[k]) for k in (
            "reservations_requested", "reservations_fulfilled", "lost_reservations",
            "available_capacity",
        ))
        assert requested == fulfilled + lost
        assert fulfilled == sales.pop((op["sailing_id"], op["operational_date"], op["venue_id"]), 0)
        assert fulfilled <= capacity
    assert not sales
    assert load(output / "generation_evidence.json")["promotion_design"]["all_treated_blocks_supported"]
