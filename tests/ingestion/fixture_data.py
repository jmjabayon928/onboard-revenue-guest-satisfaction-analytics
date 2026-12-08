"""Small, independent CSV batches for ingestion acceptance tests."""

import csv
import hashlib
import json
from pathlib import Path

from ingestion.manifest import entity_names, schema_for


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save_manifest(folder, manifest):
    (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")


def write_batch(folder, rows):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=False)
    files = []
    for entity in entity_names():
        columns = schema_for(entity)["required"]
        path = folder / (entity + ".csv")
        count = 0
        with path.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=columns, lineterminator="\n")
            writer.writeheader()
            for count, row in enumerate(rows.get(entity, ()), 1):
                payload = {
                    "source_system": "fixture", "batch_id": "fixture-" + entity,
                    "source_row_number": count, "schema_version": "1.0", **row,
                }
                assert set(payload) == set(columns)
                writer.writerow({key: str(value).lower() if type(value) is bool else value
                                 for key, value in payload.items()})
        files.append({
            "entity": entity, "path": path.name, "sha256": sha(path),
            "row_count": count, "batch_id": "fixture-" + entity,
            "schema_version": "1.0", "format": "csv",
        })
    manifest = {
        "schema_version": "1.0", "seed": 42, "scale": "fixture",
        "scenario": "fixture", "variant": "standard", "config_sha256": "a" * 64,
        "generated_at": "2025-08-01T00:00:00Z", "cutoff": "2025-08-05", "files": files,
    }
    save_manifest(folder, manifest)
    return manifest


def revise_file(folder, manifest, entity, transform):
    entry = next(item for item in manifest["files"] if item["entity"] == entity)
    path = folder / entry["path"]
    with path.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.reader(stream))
    rows = transform(rows)
    with path.open("w", encoding="utf-8", newline="") as stream:
        csv.writer(stream, lineterminator="\n").writerows(rows)
    entry["sha256"] = sha(path)
    entry["row_count"] = len(rows) - 1
    save_manifest(folder, manifest)


def sale(event, **overrides):
    return {
        "event_id": event, "receipt_id": event + "-receipt", "sale_line_id": event + "-line",
        "original_sale_line_id": None, "guest_id": "g1", "sailing_id": "valid",
        "product_id": "drink", "venue_id": "bar", "purchase_at": "2025-07-02T17:00:00Z",
        "event_at": "2025-07-02T17:00:00Z", "service_date": "2025-07-02",
        "posting_date": "2025-07-02", "quantity": "1", "unit_price": "10.00",
        "discount_amount": "0.00", "tax_amount": "0.50", "unit_cost": "4.00",
        "other_variable_cost": "0.20", "booking_value": None, "currency": "USD",
        "channel": "onboard", "status": "completed", "event_type": "sale",
        "service_status": "delivered", "money_unit": "dollars", "reason_code": None,
        "refund_amount": "0.00", "net_adjustment": "0.00", "cogs_delta": "0.00",
        "service_status_at": "2025-07-02T17:00:00Z", "adjustment_authority_ref": None,
        **overrides,
    }


def refund(event, original, **overrides):
    return sale(
        event, receipt_id=None, sale_line_id=None, original_sale_line_id=original + "-line",
        purchase_at=None, event_at="2025-08-10T17:00:00Z", posting_date="2025-08-10",
        quantity=None, unit_price=None, unit_cost=None, service_status=None,
        service_status_at=None, event_type="refund", reason_code="partial_refund",
        refund_amount="1.50", tax_amount="-0.15", cogs_delta="-0.50",
        other_variable_cost="-0.20", **overrides,
    )
