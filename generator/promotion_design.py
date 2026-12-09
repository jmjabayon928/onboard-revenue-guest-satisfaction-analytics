"""Prospective promotion design and allocation; never reads realized sales."""
from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone

from generator.context import named_rng


def happy_day(days):
    ordered = sorted(days, key=lambda row: row["operational_date"])
    return next((d for d in ordered if d["day_type"] == "sea"),
                next((d for d in ordered if d["day_type"] == "port"), None))


def effective(row, stamp):
    return row["effective_from"] <= stamp and (
        row["effective_to_exclusive"] is None or stamp < row["effective_to_exclusive"]
    )


def warehouse_season(stamp):
    d = date.fromisoformat(stamp)
    high = d.month in (6, 7, 8) or (d.month == 12 and d.day >= 20) or (
        d.month == 1 and d.day <= 3
    )
    return "high" if high else "ordinary"


def happy_hour_plan(config, sailings, days, venues, products):
    """Randomize within exact calendar/component blocks; sparse blocks do not participate."""
    by_day = defaultdict(list)
    by_ship = defaultdict(list)
    by_center = defaultdict(list)
    for row in days:
        by_day[row["sailing_id"]].append(row)
    for row in venues:
        by_ship[row["ship_id"]].append(row)
    for row in products:
        by_center[row["revenue_center"]].append(row)
    blocks = defaultdict(list)
    excluded = {}
    for sailing in sorted(sailings, key=lambda row: row["sailing_id"]):
        sid = sailing["sailing_id"]
        if sailing["status"] != "completed":
            continue
        selected = happy_day(by_day[sid])
        if selected is None or sailing["actual_guest_count"] <= 0:
            excluded[sid] = "no_eligible_operational_day"
            continue
        stamp = selected["operational_date"]
        end = datetime.combine(date.fromisoformat(stamp), time(20), timezone(
            timedelta(minutes=selected["local_utc_offset_minutes"])
        )).astimezone(timezone.utc)
        if not (config["reporting_start"] <= stamp <= config["reporting_end"]
                and end.date().isoformat() <= config["cutoff"]):
            excluded[sid] = "outside_reporting_or_cutoff"
            continue
        current = [v for v in by_ship[sailing["ship_id"]] if effective(v, stamp)]
        bars = sorted(v["venue_id"] for v in current if v["revenue_center"] == "Bars"
                      and any(p["venue_id"] in (None, v["venue_id"]) and effective(p, stamp)
                              for p in by_center["Bars"]))
        if not bars:
            excluded[sid] = "no_effective_bar_catalog"
            continue
        photo = tuple(sorted(v["venue_id"] for v in current if v["revenue_center"] == "Photo"))
        key = (sailing["ship_id"], sailing["itinerary_id"], warehouse_season(stamp),
               date.fromisoformat(stamp).isoweekday(), selected["day_type"], 16,
               bars[0], photo)
        blocks[key].append(sid)
    arms = {}
    evidence = []
    for key, members in sorted(blocks.items()):
        candidates = sorted(members)
        if len(candidates) < 3:
            excluded.update(dict.fromkeys(candidates, "fewer_than_three_exact_block_sailings"))
            evidence.append({"block": key, "candidates": candidates, "treatment": [],
                             "control": [], "nonparticipating": candidates})
            continue
        named_rng(config["seed"], "happy-hour-exact-block-v1", *key).shuffle(candidates)
        treatment_count = min(len(candidates) // 2, len(candidates) - 2)
        treated, controls = candidates[:treatment_count], candidates[treatment_count:]
        if len(set(controls)) < 2 or set(treated) & set(controls):
            raise ValueError("Invalid happy-hour comparison block")
        arms.update({sid: True for sid in treated})
        arms.update({sid: False for sid in controls})
        evidence.append({"block": key, "candidates": sorted(candidates),
                         "treatment": sorted(treated), "control": sorted(controls),
                         "nonparticipating": []})
    nt = sum(arms.values())
    nc = len(arms) - nt
    report = {"treatment_sailings": nt, "control_sailings": nc,
              "minimum_clusters_met": min(nt, nc) >= 24,
              "all_treated_blocks_supported": all(
                  not b["treatment"] or len(b["control"]) >= 2 for b in evidence),
              "excluded": excluded, "blocks": evidence}
    return arms, report


def preflight(config, sailings, days, venues, products):
    arms, report = happy_hour_plan(config, sailings, days, venues, products)
    if not report["all_treated_blocks_supported"]:
        raise ValueError("Happy-hour exact-block support failed")
    if config["scale"] == "full" and not report["minimum_clusters_met"]:
        raise ValueError("Full happy-hour calendar has fewer than 24 clusters per arm")
    return arms, report


def allocate_spa(requests, capacity, random):
    """Allocate actual requests once, independently of price/revenue realization."""
    if type(capacity) is not int or capacity < 0:
        raise ValueError("Invalid Spa capacity")
    ordered = list(requests)
    random.shuffle(ordered)
    fulfilled = ordered[:capacity]
    counts = {"reservations_requested": len(ordered),
              "reservations_fulfilled": len(fulfilled),
              "lost_reservations": len(ordered) - len(fulfilled)}
    return fulfilled, counts


def spa_capacity_adequate(operation, start_at, end_at):
    """Same single-interval capacity contract as the downstream measurement mart."""
    def timestamp(value):
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if result.tzinfo is None:
            raise ValueError("Spa interval timestamps require UTC offsets")
        return result

    return (
        timestamp(operation["start_at"]) <= timestamp(start_at)
        < timestamp(end_at) <= timestamp(operation["end_at"])
        and operation["available_capacity"] > 0
        and operation["available_capacity"] >= operation["reservations_requested"]
        and operation["reservations_requested"] == operation["reservations_fulfilled"]
        + operation["lost_reservations"]
        and 0 <= operation["reservations_fulfilled"] <= operation["available_capacity"]
        and operation["lost_reservations"] == 0
    )


def integrated_foundation(foundation, commercial):
    """Return a new view of canonical operations with pre-financial Spa outcomes."""
    outcomes = getattr(commercial, "spa_reservations", None)
    if outcomes is None:
        return foundation
    from generator.context import Rows

    operations = []
    spa_venues = {v["venue_id"] for v in foundation["venues"] if v["revenue_center"] == "Spa"}
    seen = set()
    for row in foundation["venue_operational_events"]:
        if row["venue_id"] in spa_venues:
            key = row["operation_event_id"]
            if key in seen or key not in outcomes:
                raise ValueError("Missing or duplicate Spa reservation allocation")
            seen.add(key)
            counts = outcomes[key]
            fields = {"reservations_requested", "reservations_fulfilled", "lost_reservations"}
            if set(counts) != fields or any(type(v) is not int or v < 0 for v in counts.values()):
                raise ValueError("Spa allocation must contain only nonnegative reservation counts")
            row = {**row, **counts}
            if (row["reservations_requested"] != row["reservations_fulfilled"]
                    + row["lost_reservations"] or row["reservations_fulfilled"]
                    != min(row["reservations_requested"], row["available_capacity"])):
                raise ValueError("Spa operational reservation allocation did not reconcile")
        operations.append(row)
    if seen != set(outcomes):
        raise ValueError("Unexpected Spa reservation allocation")
    return {**foundation, "venue_operational_events": Rows(operations)}


def main(argv=None):
    import argparse
    import json
    from pathlib import Path

    from generator.modules.foundation import catalog, schedule
    from generator.validation.scenario import validate_scenario

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", required=True, type=Path)
    args = parser.parse_args(argv)
    config = validate_scenario(json.loads(args.scenario.read_text(encoding="utf-8")))
    ships, _, sailings, days = schedule(config)
    venues, products = catalog(ships, min(s["embark_date"] for s in sailings))
    _, report = preflight(config, sailings, days, venues, products)
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
