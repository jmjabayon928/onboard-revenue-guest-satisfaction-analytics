"""Manifest preflight rejects structural incompatibility without a database."""

import csv
import hashlib
import json

import pytest

from ingestion.manifest import DatasetError, entity_names, safe_source, verified_dataset
from fixture_data import revise_file, sale, save_manifest, write_batch


@pytest.fixture
def batch(tmp_path):
    folder = tmp_path / "dataset"
    manifest = write_batch(folder, {
        "ships": [{"ship_id": "dawn", "name": 'Aurelia, "Dawn"', "lower_berths": 20,
                   "max_capacity": 22}],
        "transactions": [sale("sale1")],
    })
    return folder, manifest


def test_exact_inventory_and_snapshot(batch):
    folder, manifest = batch
    with verified_dataset(folder, target_scale="small") as verified:
        assert set(verified.snapshots) == set(entity_names())
        assert len(verified.snapshots) == 22
        assert verified.manifest == manifest
        assert verified.manifest_sha256 == hashlib.sha256(
            (folder / "manifest.json").read_bytes()
        ).hexdigest()
        with verified.snapshots["ships"].open(encoding="utf-8", newline="") as stream:
            assert next(csv.DictReader(stream))["name"] == 'Aurelia, "Dawn"'
        snapshot = verified.snapshots["transactions"]
        before = snapshot.read_bytes()
        (folder / "transactions.csv").write_text("tampered", encoding="utf-8")
        assert snapshot.read_bytes() == before
    assert not snapshot.exists()


@pytest.mark.parametrize("mutate", [
    lambda m: m.update(schema_version="9.0"),
    lambda m: m["files"].pop(),
    lambda m: m["files"][1].update(entity=m["files"][0]["entity"]),
    lambda m: m["files"][1].update(path=m["files"][0]["path"]),
    lambda m: m["files"][0].update(schema_version="9.0"),
    lambda m: m["files"][0].update(format="parquet"),
    lambda m: m.update(cutoff="2025-02-30"),
])
def test_bad_manifest_rejected(batch, mutate):
    folder, manifest = batch
    mutate(manifest)
    save_manifest(folder, manifest)
    with pytest.raises(DatasetError):
        with verified_dataset(folder):
            pytest.fail("incompatible manifest was accepted")


@pytest.mark.parametrize("path", ["../ships.csv", "/tmp/ships.csv", "C:/ships.csv",
                                  "a\\ships.csv", "x/../ships.csv", "./ships.csv", "x//y",
                                  "ships.csv.", "CON", ".. /ships.csv"])
def test_unsafe_paths(batch, path):
    folder, _ = batch
    with pytest.raises(DatasetError, match="unsafe"):
        safe_source(folder, path)


def test_symlink_rejected(batch):
    folder, _ = batch
    try:
        (folder / "alias.csv").symlink_to(folder / "ships.csv")
    except OSError:
        pytest.skip("symlink creation unavailable on this platform")
    with pytest.raises(DatasetError, match="symlink"):
        safe_source(folder, "alias.csv")


def test_hash_and_count_validation(batch):
    folder, manifest = batch
    path = folder / "ships.csv"
    original = path.read_bytes()
    path.write_bytes(original + b"\n")
    with pytest.raises(DatasetError, match="hash mismatch"):
        with verified_dataset(folder):
            pytest.fail("hash mismatch accepted")
    path.write_bytes(original)
    manifest["files"][0]["row_count"] += 1
    save_manifest(folder, manifest)
    with pytest.raises(DatasetError, match="row count"):
        with verified_dataset(folder):
            pytest.fail("row count mismatch accepted")


@pytest.mark.parametrize("transform", [
    lambda rows: [rows[0][:-1], rows[1][:-1]],
    lambda rows: [rows[0] + ["extra"], rows[1] + ["unexpected"]],
    lambda rows: [list(reversed(rows[0])), rows[1]],
    lambda rows: [rows[0], rows[1][:2] + ["twenty"] + rows[1][3:]],
    lambda rows: [rows[0], rows[1], rows[1]],
])
def test_bad_source_shape_and_identity(batch, transform):
    folder, manifest = batch
    revise_file(folder, manifest, "ships", transform)
    with pytest.raises(DatasetError):
        with verified_dataset(folder):
            pytest.fail("incompatible CSV accepted")


@pytest.mark.parametrize(("field", "value"), [
    ("service_date", "2025-02-30"), ("event_at", "2025-07-02T17:00:00"),
    ("unit_price", "1.001"), ("unit_price", "10000000000000000"),
    ("quantity", "NaN"), ("guest_id", ""), ("schema_version", "9.0"),
])
def test_invalid_transaction_types(batch, field, value):
    folder, manifest = batch

    def change(rows):
        rows[1][rows[0].index(field)] = value
        return rows

    revise_file(folder, manifest, "transactions", change)
    with pytest.raises(DatasetError):
        with verified_dataset(folder):
            pytest.fail("incompatible typed value accepted")


def test_business_invalid_rows_remain_structurally_loadable(batch):
    folder, manifest = batch

    def change(rows):
        rows[1][rows[0].index("service_date")] = "2026-01-01"
        rows[1][rows[0].index("venue_id")] = ""
        rows[1][rows[0].index("unit_price")] = "-10.00"
        return rows

    revise_file(folder, manifest, "transactions", change)
    with verified_dataset(folder) as verified:
        assert verified.manifest == manifest


def test_wrong_environment_scale_rejected(batch):
    folder, _ = batch
    with pytest.raises(DatasetError, match="scale"):
        with verified_dataset(folder, target_scale="full"):
            pytest.fail("fixture allowed in full target")


def test_config_hash_and_identity(batch):
    folder, manifest = batch
    config = {"seed": 42, "scenario": "fixture", "variant": "standard", "scale": "fixture",
              "cutoff": "2025-08-05"}
    path = folder / "normalized_config.json"
    canonical = json.dumps(config, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    path.write_text(canonical, encoding="utf-8")
    manifest["config_sha256"] = hashlib.sha256(canonical.encode()).hexdigest()
    save_manifest(folder, manifest)
    with verified_dataset(folder):
        pass
    config["seed"] = 43
    path.write_text(json.dumps(config), encoding="utf-8")
    with pytest.raises(DatasetError, match="configuration hash"):
        with verified_dataset(folder):
            pytest.fail("modified configuration accepted")


def test_duplicate_json_keys_rejected(batch):
    folder, _ = batch
    path = folder / "manifest.json"
    path.write_text('{"schema_version":"1.0","schema_version":"1.0"}', encoding="utf-8")
    with pytest.raises(DatasetError, match="duplicate JSON"):
        with verified_dataset(folder):
            pytest.fail("duplicate JSON keys accepted")
