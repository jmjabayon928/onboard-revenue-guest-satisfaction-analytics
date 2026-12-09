"""Stream deterministic synthetic source CSVs and manifests; no database writes."""

import argparse
import csv
import hashlib
import json
import os
import re
import shutil
import tempfile
from collections.abc import Mapping
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path
from time import perf_counter

from jsonschema import Draft202012Validator, FormatChecker

from generator.context import canonical_json, config_hash
from generator.modules.foundation import ENTITIES as FOUNDATION_ENTITIES
from generator.modules.foundation import generate_foundation
from generator.modules.foundation.quality import invalid_publication_fixtures, quality_rows
from generator.promotion_design import integrated_foundation
from generator.validation.scenario import validate_scenario

ROOT = Path(__file__).resolve().parents[1]
FORMAT_CHECKER = FormatChecker()
COMMERCIAL_ENTITIES = (
    "transactions", "campaigns", "promotions", "promotion_instances", "promotion_eligibility",
    "experiment_assignments", "campaign_exposures", "promotion_redemptions", "campaign_costs",
    "surveys", "venue_ratings",
)


def schema_for(entity):
    return json.loads((ROOT / "ingestion" / "schemas" / f"{entity}.json").read_text(
        encoding="utf-8"
    ))


def file_hash(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def write_json(path, value):
    path.write_bytes(canonical_json(value) + b"\n")


def source_record(entity, row, ordinal, batch, schema):
    if not isinstance(row, Mapping):
        raise ValueError(f"{entity}: row must be a mapping")
    record = dict(row)
    record.setdefault("source_system", "synthetic_foundation" if entity in FOUNDATION_ENTITIES
                      else "synthetic_commercial")
    record.setdefault("batch_id", batch)
    # File ordinal is unique even when raw commercial rows contain multiple sub-batches.
    # Preserve explicitly provided raw identity, provided it is valid.
    record.setdefault("source_row_number", ordinal)
    record.setdefault("schema_version", "1.0")
    if set(record) != set(schema["properties"]):
        raise ValueError(f"{entity}: incompatible row fields at ordinal {ordinal}")
    if (not record["batch_id"] or not record["source_system"]
            or type(record["source_row_number"]) is not int or record["source_row_number"] < 1
            or record["schema_version"] != "1.0"):
        raise ValueError(f"{entity}: invalid source provenance at ordinal {ordinal}")
    return record


@lru_cache(maxsize=8192)
def valid_format(kind, value):
    return FORMAT_CHECKER.conforms(value, kind)


def compile_validator(schema):
    """Fast structural validation for the certified flat source schemas.

    Fall back to the full JSON Schema implementation for any unfamiliar constraint.
    No business-validity filtering occurs here; raw Q defects must survive.
    """
    allowed = {"$schema", "title", "description", "type", "additionalProperties",
               "properties", "required"}
    supported = {"type", "pattern", "const", "format", "description"}
    fields = schema["properties"]
    if (set(schema) - allowed or schema.get("type") != "object"
            or schema.get("additionalProperties") is not False
            or set(fields) != set(schema["required"])
            or any(set(rule) - supported for rule in fields.values())):
        return Draft202012Validator(schema, format_checker=FormatChecker()).is_valid
    types = {"string": str, "integer": int, "boolean": bool, "null": type(None)}
    checks = []
    for field, rule in fields.items():
        names = rule["type"] if isinstance(rule["type"], list) else [rule["type"]]
        if any(name not in types for name in names):
            return Draft202012Validator(schema, format_checker=FormatChecker()).is_valid
        checks.append((field, tuple(types[name] for name in names),
                       re.compile(rule["pattern"]) if "pattern" in rule else None,
                       rule.get("format"), rule.get("const"), "const" in rule))

    def validate(record):
        for key, accepted, pattern, fmt, constant, has_const in checks:
            value = record[key]
            if type(value) not in accepted or (has_const and value != constant):
                return False
            if isinstance(value, str):
                if not value or (pattern and not pattern.fullmatch(value)):
                    return False
                if fmt and not valid_format(fmt, value):
                    return False
        return True

    return validate


def csv_value(value):
    if value is None:
        return ""
    if type(value) is bool:
        return "true" if value else "false"
    if isinstance(value, (str, int)):
        return value
    raise ValueError("Source values must be schema-compatible JSON scalars")


def write_entity(directory, entity, rows, digest):
    path = directory / f"{entity}.csv"
    schema = schema_for(entity)
    columns = schema["required"]
    valid = compile_validator(schema)
    batch = f"{digest[:20]}-{entity}"
    count = 0
    # Per-sub-batch monotonically increasing ordinals enforce raw identity without
    # retaining millions of event IDs. Business duplicates remain intact.
    last = {}
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(columns)
        for count, row in enumerate(rows, 1):
            record = source_record(entity, row, count, batch, schema)
            if not valid(record):
                raise ValueError(f"{entity}: structural validation failed at ordinal {count}")
            raw_batch, ordinal = record["batch_id"], record["source_row_number"]
            if ordinal <= last.get(raw_batch, 0):
                raise ValueError(f"{entity}: duplicate or unordered raw ordinal {ordinal}")
            last[raw_batch] = ordinal
            writer.writerow(csv_value(record[column]) for column in columns)
    return {"entity": entity, "path": path.name, "sha256": file_hash(path), "row_count": count,
            "schema_version": "1.0", "batch_id": batch, "format": "csv"}


def manifest_for(config, files):
    return {
        "schema_version": "1.0", "seed": config["seed"], "scenario": config["scenario"],
        "scale": config["scale"], "variant": config["variant"], "config_sha256": config_hash(config),
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "cutoff": config["cutoff"], "files": files,
    }


def incompatible_batches(directory, config, manifest):
    """Create small, separate 22-entity negative batches for pre-load rejection tests."""
    settings = config["quality"]["Q14"]
    count = settings["count"] if settings["enabled"] else 0
    cases = []
    for index in range(count):
        case = f"Q14-{index + 1:04d}"
        folder = directory / "invalid" / case
        folder.mkdir(parents=True)
        files = []
        kind = ("unknown_version", "extra_field", "missing_field",
                "incompatible_type", "tampered_hash")[index % 5]
        for entry in manifest["files"]:
            source = directory / entry["path"]
            dest = folder / entry["path"]
            with source.open(encoding="utf-8", newline="") as handle:
                reader = csv.reader(handle)
                header, row = next(reader), next(reader, None)
            invalid_batch = f"{case}-{entry['entity']}"
            if row is not None:
                row[header.index("batch_id")] = invalid_batch
                row[header.index("source_row_number")] = "1"
            if entry["entity"] == "ships":
                if kind == "extra_field":
                    header.append("unexpected_field")
                    if row is not None:
                        row.append("unexpected")
                elif kind == "missing_field":
                    header.pop(0)
                    if row is not None:
                        row.pop(0)
                elif kind == "incompatible_type" and row is not None:
                    row[header.index("lower_berths")] = "not-an-integer"
            with dest.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.writer(handle, lineterminator="\n")
                writer.writerow(header)
                if row is not None:
                    writer.writerow(row)
            files.append({**entry, "batch_id": invalid_batch, "sha256": file_hash(dest),
                          "row_count": int(row is not None)})
        invalid = {**manifest, "files": files}
        if kind == "unknown_version":
            invalid["schema_version"] = "99.0"
        elif kind == "tampered_hash":
            files[0]["sha256"] = "0" * 64
        write_json(folder / "manifest.json", invalid)
        cases.append({"case_id": case, "kind": kind, "path": f"invalid/{case}/manifest.json",
                      "expected_batch": "reject_before_load"})
    return cases


def generate_dataset(config, output, *, foundation_only=False, commercial_factory=None):
    """Generate an atomic output directory; caller supplies normalized or raw scenario config."""
    config = validate_scenario(config)
    output = Path(output).resolve()
    if output.exists():
        raise FileExistsError("Output directory already exists; no overwrite is supported")
    output.parent.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix=".generating-", dir=output.parent))
    commercial = None
    started = perf_counter()
    try:
        foundation = generate_foundation(config)
        foundation_elapsed = perf_counter() - started
        if not foundation_only:
            if commercial_factory is None:
                from generator.modules.commercial import generate_commercial
                commercial_factory = generate_commercial
            commercial = commercial_factory(config, foundation)
            if not isinstance(commercial, Mapping) or set(commercial) != set(COMMERCIAL_ENTITIES):
                raise ValueError("Commercial generator must return exactly eleven source entities")
        # Serialize actual reservation outcomes before injecting Q10, without
        # mutating the immutable capacity plan supplied to the commercial module.
        foundation = integrated_foundation(foundation, commercial)
        rows, evidence = quality_rows(config, foundation)
        if commercial is not None:
            rows.update(commercial)
            commercial_evidence = getattr(commercial, "quality_evidence", {})
            if set(commercial_evidence) & set(evidence):
                raise ValueError("Overlapping foundation and commercial quality ownership")
            evidence.update(commercial_evidence)
        entities = FOUNDATION_ENTITIES if foundation_only else FOUNDATION_ENTITIES + COMMERCIAL_ENTITIES
        digest = config_hash(config)
        files = [write_entity(stage, name, rows[name], digest) for name in entities]
        manifest = manifest_for(config, files)
        if not foundation_only:
            Draft202012Validator(schema_for("manifest"), format_checker=FormatChecker()).validate(
                manifest
            )
        fixtures = invalid_publication_fixtures(config, foundation)
        for rule, cases in fixtures.items():
            settings = config["quality"][rule]
            count = settings["count"] if settings["enabled"] else 0
            if cases:
                folder = stage / "invalid"
                folder.mkdir(exist_ok=True)
                write_json(folder / f"{rule}.json", cases)
            evidence[rule] = {"requested": count, "achieved": len(cases),
                              "affected_identities": [case["case_id"] for case in cases],
                              "kind": "publication_negative_fixture"}
        if not foundation_only:
            cases = incompatible_batches(stage, config, manifest)
            evidence["Q14"] = {"requested": config["quality"]["Q14"]["count"]
                               if config["quality"]["Q14"]["enabled"] else 0,
                               "achieved": len(cases), "affected_identities": cases,
                               "kind": "structurally_incompatible_batch"}
        else:
            evidence["Q14"] = {"status": "pending_integrated_22_entity_batch"}
        # Business-content identity excludes volatile run metadata, timestamps and timings.
        if evidence["Q10"]["achieved"] != evidence["Q10"]["requested"]:
            raise ValueError("Q10 injection count mismatch")
        write_json(stage / "normalized_config.json", config)
        write_json(stage / "quality_injections.json", evidence)
        write_json(stage / "business_hashes.json", {
            "config_sha256": digest, "files": files,
            "quality_sha256": file_hash(stage / "quality_injections.json"),
        })
        write_json(stage / ("foundation_manifest.json" if foundation_only else "manifest.json"),
                   manifest)
        write_json(stage / "generation_evidence.json", {
            "foundation_only": foundation_only, "foundation_seconds": foundation_elapsed,
            "elapsed_seconds": perf_counter() - started, "row_counts": {
                entry["entity"]: entry["row_count"] for entry in files
            }, "promotion_design": getattr(commercial, "promotion_design", None),
            "status": "generated_not_loaded_or_certified",
        })
        if commercial is not None and callable(getattr(commercial, "close", None)):
            commercial.close()
            commercial = None
        # A successful directory rename publishes complete local output, never partial CSVs.
        if output.exists():
            raise FileExistsError("Output directory already exists")
        os.rename(stage, output)
        return manifest
    finally:
        try:
            if commercial is not None and callable(getattr(commercial, "close", None)):
                commercial.close()
        finally:
            if stage.exists():
                shutil.rmtree(stage)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--foundation-only", action="store_true")
    args = parser.parse_args(argv)
    config = json.loads(args.scenario.read_text(encoding="utf-8"))
    generate_dataset(config, args.output, foundation_only=args.foundation_only)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
