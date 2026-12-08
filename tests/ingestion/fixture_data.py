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
    values = {
        "receipt_id": None, "sale_line_id": None, "original_sale_line_id": original + "-line",
        "purchase_at": None, "event_at": "2025-08-10T17:00:00Z", "posting_date": "2025-08-10",
        "quantity": None, "unit_price": None, "unit_cost": None, "service_status": None,
        "service_status_at": None, "event_type": "refund", "reason_code": "partial_refund",
        "refund_amount": "1.50", "tax_amount": "-0.15", "cogs_delta": "-0.50",
        "other_variable_cost": "-0.20", **overrides,
    }
    return sale(event, **values)


def quality_fixture(*, blocking=False):
    """Business-invalid rows have valid CSV structure; outcomes are independently authored."""
    rows = {
        "ships": [{"ship_id": "dawn", "name": "Aurelia Dawn", "lower_berths": 20,
                   "max_capacity": 22}],
        "itineraries": [{"itinerary_id": "bahamas", "region": "Bahamas", "nights": 4}],
        "sailings": [
            {"sailing_id": sid, "ship_id": "dawn", "itinerary_id": "bahamas",
             "embark_date": f"2025-07-{start:02d}", "debark_date": f"2025-07-{end:02d}",
             "planned_guest_count": 21, "actual_guest_count": actual, "status": "completed",
             "embark_at": f"2025-07-{start:02d}T20:00:00Z",
             "debark_at": f"2025-07-{end:02d}T12:00:00Z"}
            for sid, start, end, actual in (("valid", 1, 5, 21), ("overfull", 5, 9, 23))
        ],
        "itinerary_days": [
            {"sailing_id": sid, "operational_date": f"2025-07-{start + i:02d}",
             "day_number": i, "day_type": kind, "port": "Nassau" if kind == "port" else None,
             "local_utc_offset_minutes": -240, "eligible_cruise_day": i < 4}
            for sid, start in (("valid", 1), ("overfull", 5))
            for i, kind in enumerate(("embark", "port", "port", "sea", "debark"))
        ],
        "guests": [{"guest_id": f"g{i}", "age_band": "30-44", "country_code": "US"}
                   for i in range(1, 22)],
        "guest_loyalty_history": [
            {"loyalty_event_id": f"loyalty{i}", "guest_id": f"g{i}", "tier": "bronze",
             "effective_from": "2025-01-01T00:00:00Z"} for i in range(1, 22)
        ],
        "guest_sailings": [
            {"guest_id": f"g{i}", "sailing_id": sid, "cabin_category": "interior",
             "party_type": "solo", "booking_channel": "direct", "booking_date": "2025-06-01",
             "eligible_from": f"2025-07-{start:02d}",
             "eligible_to_exclusive": f"2025-07-{end:02d}", "booking_status": "sailed"}
            for sid, start, end, size in (("valid", 1, 5, 21), ("overfull", 5, 9, 1))
            for i in range(1, size + 1)
        ],
        "venues": [
            {"venue_id": vid, "ship_id": "dawn", "name": center, "revenue_center": center,
             "effective_from": "2025-01-01", "effective_to_exclusive": None}
            for vid, center in (("bar", "Bars"), ("tour", "Shore Excursions"))
        ],
        "products": [
            {"product_id": pid, "name": pid, "revenue_center": center, "venue_id": vid,
             "unit_price": price, "unit_cost": cost, "commercial_model": model,
             "recognition_rate": rate, "effective_from": "2025-01-01",
             "effective_to_exclusive": None}
            for pid, center, vid, price, cost, model, rate in (
                ("drink", "Bars", "bar", "10.00", "4.00", "owned", "1"),
                ("excursion", "Shore Excursions", "tour", "85.00", "0.00", "commission", "0.30"),
                ("unmapped", "Bars", None, "10.00", "4.00", "owned", "1"),
            )
        ],
        "venue_operational_events": [
            {"operation_event_id": eid, "venue_id": "bar", "sailing_id": "valid",
             "operational_date": "2025-07-02", "start_at": "2025-07-02T16:00:00Z",
             "end_at": "2025-07-02T20:00:00Z", "available_capacity": 10,
             "planned_capacity": 10, "wait_minutes": "2.00", "disruption_code": None,
             "reservations_requested": 10, "reservations_fulfilled": fulfilled,
             "lost_reservations": max(0, 10 - fulfilled)}
            for eid, fulfilled in (("valid-op", 9), ("invalid-op", 11))
        ],
        "surveys": [
            {"response_id": sid, "guest_id": "g1", "sailing_id": "valid",
             "recommendation_score": score, "overall_csat": 5,
             "received_at": "2025-08-10T17:00:00Z"}
            for sid, score in (("late-valid", 10), ("bad-score", 11))
        ],
        "venue_ratings": [
            {"response_id": sid, "venue_id": vid, "csat": score, "issue_category": None,
             "issue_severity": "none", "rated_service_date": "2025-07-02"}
            for sid, vid, score in (("late-valid", "bar", 1), ("late-valid", "tour", 6),
                                    ("bad-score", "bar", 5))
        ],
    }
    recovered = sale("recover", venue_id=None)
    cents_sale = sale(
        "cents-sale", batch_id="cents-bars-july", money_unit="cents", quantity="2",
        unit_price="1000", unit_cost="400", discount_amount="100", tax_amount="45",
        other_variable_cost="20", refund_amount="0", net_adjustment="0", cogs_delta="0",
    )
    cents_refund = refund(
        "late-refund", "cents-sale", batch_id="cents-bars-july", money_unit="cents",
        discount_amount="0", refund_amount="150", tax_amount="-15", cogs_delta="-50",
        other_variable_cost="-20", net_adjustment="0",
    )
    rows["transactions"] = [
        recovered, dict(recovered), sale("distinct-receipt"),
        cents_sale, cents_refund,
        sale("precruise", product_id="excursion", venue_id="tour", unit_price="25.50",
             unit_cost="0.00", booking_value="85.00", purchase_at="2025-06-20T12:00:00Z",
             event_at="2025-06-20T12:00:00Z", posting_date="2025-06-20", channel="precruise"),
        sale("no-mapping", product_id="unmapped", venue_id=None),
        sale("orphan", guest_id="unknown"), refund("orphan-child", "orphan"),
        sale("bad-date", service_date="2025-09-01"), refund("bad-date-child", "bad-date"),
        sale("overfull-child", sailing_id="overfull", service_date="2025-07-06",
             purchase_at="2025-07-06T17:00:00Z", event_at="2025-07-06T17:00:00Z",
             posting_date="2025-07-06", service_status_at="2025-07-06T17:00:00Z"),
    ]
    if blocking:
        rows["transactions"] += [
            sale("conflict"), sale("conflict", unit_price="11.00"),
            sale("unsupported-cents", batch_id="unsupported-cents", money_unit="cents",
                 unit_price="1000", unit_cost="400", tax_amount="45",
                 discount_amount="0.50", other_variable_cost="0", refund_amount="0",
                 net_adjustment="0", cogs_delta="0"),
        ]
    return rows
