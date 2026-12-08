"""Foundation injection cases; no loader or warehouse correction is performed."""

from collections import Counter
from datetime import date, timedelta

from generator.context import named_rng
from generator.modules.foundation import requested_count


def quality_rows(config, foundation):
    """Return raw row iterables and injection evidence; canonical population is untouched."""
    evidence = {}
    rows = dict(foundation)
    loyalty = Counter(row["guest_id"] for row in foundation["guest_loyalty_history"])
    changed = sorted(guest for guest, count in loyalty.items() if count > 1)
    q5 = config["quality"]["Q5"]
    requested = requested_count(len(foundation["guests"]), q5["rate"]) if q5["enabled"] else 0
    evidence["Q5"] = {"requested": requested, "achieved": len(changed),
                      "affected_identities": changed, "kind": "valid_tier_transitions"}

    q10 = config["quality"]["Q10"]
    operations = foundation["venue_operational_events"]
    requested = requested_count(len(operations), q10["rate"]) if q10["enabled"] else 0
    if config["scale"] == "fixture" and q10["enabled"] and q10["rate"] > 0 and operations:
        requested = max(1, requested)
    indexes = set(named_rng(config["seed"], "Q10").sample(range(len(operations)), requested))
    affected = []

    def raw_operations():
        for index, row in enumerate(operations):
            if index in indexes:
                row = dict(row)
                row["reservations_fulfilled"] = max(
                    row["available_capacity"], row["reservations_requested"]
                ) + 1
                affected.append(row["operation_event_id"])
            yield row

    # Only this iterable emits structurally valid business-invalid rows.
    rows["venue_operational_events"] = raw_operations()
    evidence["Q10"] = {"requested": requested, "achieved": requested,
                       "affected_identities": affected, "kind": "impossible_fulfilment"}
    return rows, evidence


def invalid_publication_fixtures(config, foundation):
    """Explicit negative fixtures for later publication tests, not warehouse verification."""
    result = {}
    q11 = config["quality"]["Q11"]
    count = q11["count"] if q11["enabled"] else 0
    budget = foundation["budget"]
    cases = []
    for index in range(count):
        row = dict(budget[index % len(budget)])
        expected = int(row["approved_amount"].replace(".", ""))
        kind = ("cent_mismatch", "duplicate_key", "missing_key", "mixed_version",
                "zero_driver")[index % 5]
        cases.append({
            "case_id": f"Q11-{index + 1:04d}", "kind": kind, "source": row,
            "source_cents": expected, "allocated_cents": expected + 1 if kind == "cent_mismatch"
            else expected, "duplicate_key": kind == "duplicate_key",
            "missing_key": kind == "missing_key", "mixed_version": kind == "mixed_version",
            "planned_pcd": 0 if kind == "zero_driver" else 1,
            "expected_publication": "fail",
        })
    result["Q11"] = cases
    q13 = config["quality"]["Q13"]
    count = q13["count"] if q13["enabled"] else 0
    history = foundation["guest_loyalty_history"]
    cases = []
    for index in range(min(count, len(history))):
        original = dict(history[index])
        duplicate = {**original, "loyalty_event_id": f"Q13-{index + 1:04d}",
                     "tier": "gold" if original["tier"] != "gold" else "silver"}
        # Event-only source contract represents ambiguity as competing events at an instant.
        # The derived interval fixture additionally exercises actual overlap in Phase 3.
        start = original["effective_from"]
        end = (date.fromisoformat(start[:10]) + timedelta(days=10)).isoformat() + "T00:00:00Z"
        cases.append({
            "case_id": duplicate["loyalty_event_id"], "raw_events": [original, duplicate],
            "invalid_intervals": [
                {"guest_id": original["guest_id"], "effective_from": start,
                 "effective_to_exclusive": end, "is_current": False},
                {"guest_id": original["guest_id"], "effective_from": start,
                 "effective_to_exclusive": None, "is_current": True},
            ],
            "expected_publication": "fail",
        })
    result["Q13"] = cases
    return result
