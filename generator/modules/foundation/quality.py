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
    sailings = foundation["sailings"]
    completed = [index for index, row in enumerate(sailings) if row["status"] == "completed"]
    limits = {row["ship_id"]: row["max_capacity"] for row in foundation["ships"]}
    requested_ops = requested_count(len(operations), q10["rate"]) if q10["enabled"] else 0
    requested_sailings = requested_count(len(completed), q10["rate"]) if q10["enabled"] else 0
    if config["scale"] == "fixture" and q10["enabled"] and q10["rate"] > 0:
        requested_ops = max(int(bool(operations)), requested_ops)
        requested_sailings = max(int(bool(completed)), requested_sailings)
    indexes = set(named_rng(config["seed"], "Q10-operations").sample(
        range(len(operations)), requested_ops
    ))
    bad_sailings = set(named_rng(config["seed"], "Q10-sailings").sample(
        completed, requested_sailings
    ))
    affected = []
    q10_evidence = {"requested": requested_ops + requested_sailings, "achieved": 0,
                    "requested_by_entity": {"sailings": requested_sailings,
                                            "venue_operational_events": requested_ops},
                    "affected_identities": affected, "kind": "impossible_capacity"}

    def record(entity, identity, original, injected):
        affected.append({"entity": entity, "identity": identity, "original": original,
                         "injected": injected})
        q10_evidence["achieved"] = len(affected)

    def raw_sailings():
        for index, row in enumerate(sailings):
            if index in bad_sailings:
                row = dict(row)
                original = row["actual_guest_count"]
                row["actual_guest_count"] = limits[row["ship_id"]] + 1
                record("sailings", row["sailing_id"], original, row["actual_guest_count"])
            yield row

    def raw_operations():
        for index, row in enumerate(operations):
            if index in indexes:
                row = dict(row)
                original = row["reservations_fulfilled"]
                row["reservations_fulfilled"] = max(
                    row["available_capacity"], row["reservations_requested"]
                ) + 1
                record("venue_operational_events", row["operation_event_id"], original,
                       row["reservations_fulfilled"])
            yield row

    # Only this iterable emits structurally valid business-invalid rows.
    rows["sailings"] = raw_sailings()
    rows["venue_operational_events"] = raw_operations()
    evidence["Q10"] = q10_evidence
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
        # Independent fixture oracle: all eligible keys in this source month, exact
        # cent shares using integer division and stable largest remainder tie-break.
        days = []
        sailings = {s["sailing_id"]: s for s in foundation["sailings"]}
        for day in foundation["itinerary_days"]:
            sailing = sailings[day["sailing_id"]]
            if (day["eligible_cruise_day"] and day["operational_date"][:7] == row["month"][:7]
                    and sailing["ship_id"] == row["ship_id"]):
                days.append((sailing["sailing_id"], day["operational_date"],
                             sailing["planned_guest_count"]))
        days.sort()
        total = sum(day[2] for day in days)
        values = [divmod(expected * day[2], total) for day in days]
        residual = expected - sum(value[0] for value in values)
        winners = set(sorted(range(len(days)), key=lambda i: (-values[i][1], days[i][:2]))
                      [:residual])
        clean = [{
            "sailing_id": sid, "operational_date": day, "ship_id": row["ship_id"],
            "revenue_center": row["revenue_center"], "budget_version": row["budget_version"],
            "allocated_cents": values[i][0] + int(i in winners), "planned_pcd": driver,
        } for i, (sid, day, driver) in enumerate(days)]
        allocations = [dict(value) for value in clean]
        if kind == "cent_mismatch":
            allocations[0]["allocated_cents"] += 1
        elif kind == "duplicate_key":
            allocations.append(dict(allocations[0]))
        elif kind == "missing_key":
            allocations.pop(0)
        elif kind == "mixed_version":
            allocations[0]["budget_version"] = (
                "forecast-v2" if row["budget_version"] == "approved-v1" else "approved-v1"
            )
        elif kind == "zero_driver":
            for allocation in allocations:
                allocation["planned_pcd"] = 0
        cases.append({
            "case_id": f"Q11-{index + 1:04d}", "kind": kind, "source": row,
            "source_cents": expected, "valid_reference_allocations": clean,
            "candidate_allocations": allocations,
            "expected_publication": "fail",
        })
    result["Q11"] = cases
    q13 = config["quality"]["Q13"]
    count = q13["count"] if q13["enabled"] else 0
    history = foundation["guest_loyalty_history"]
    cases = []
    for index in range(count if history else 0):
        original = dict(history[index % len(history)])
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
                 "effective_to_exclusive": None if index % 2 else end,
                 "is_current": bool(index % 2)},
                {"guest_id": original["guest_id"], "effective_from": start,
                 "effective_to_exclusive": None, "is_current": True},
            ],
            "expected_publication": "fail",
        })
    result["Q13"] = cases
    return result
