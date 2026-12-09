"""Prospective calendar and reservation allocation contracts."""
from datetime import date, timedelta
from random import Random
from types import SimpleNamespace

import pytest

from generator.promotion_design import (
    allocate_spa, happy_day, happy_hour_plan, integrated_foundation, preflight,
    spa_capacity_adequate, warehouse_season,
)


def calendar():
    sailings, days = [], []
    for n in range(7):
        sid = f"s{n}"
        embark = date(2025, 7, 1) + timedelta(days=7 * n + (1 if n >= 5 else 0))
        sailings.append(dict(sailing_id=sid, status="completed", ship_id="dawn",
                             itinerary_id="caribbean", actual_guest_count=100))
        for i, kind in enumerate(("embark", "sea", "port", "sea", "debark")):
            days.append(dict(sailing_id=sid, operational_date=(embark + timedelta(days=i)).isoformat(),
                             day_type=kind, local_utc_offset_minutes=-240))
    venues = [dict(venue_id=name, revenue_center=center, ship_id="dawn",
                   effective_from="2025-01-01", effective_to_exclusive=None)
              for name, center in (("bar", "Bars"), ("photo", "Photo"))]
    products = [dict(venue_id="bar", revenue_center="Bars",
                     effective_from="2025-01-01", effective_to_exclusive=None)]
    return sailings, days, venues, products


def config(seed=42, scale="fixture"):
    return dict(seed=seed, scale=scale, reporting_start="2025-07-01",
                reporting_end="2025-09-01", cutoff="2025-09-30")


def test_exact_strata_support_and_sparse_nonparticipation():
    sources = calendar()
    arms, report = preflight(config(), *sources)
    assert set(arms) == {f"s{i}" for i in range(5)}
    assert sum(arms.values()) == 2
    assert len(arms) - sum(arms.values()) == 3
    assert set(report["excluded"]) == {"s5", "s6"}
    assert report["all_treated_blocks_supported"]
    assert not report["minimum_clusters_met"]
    assert all(not b["treatment"] or len(b["control"]) >= 2 for b in report["blocks"])
    assert happy_hour_plan(config(), *[list(reversed(x)) for x in sources]) == (arms, report)
    assert any(happy_hour_plan(config(seed), *sources)[0] != arms for seed in (1, 2, 3, 4))
    with pytest.raises(ValueError, match="fewer than 24"):
        preflight(config(scale="full"), *sources)


@pytest.mark.parametrize("stamp, expected", [
    ("2025-01-03", "high"), ("2025-01-04", "ordinary"),
    ("2025-05-31", "ordinary"), ("2025-06-01", "high"),
    ("2025-08-31", "high"), ("2025-09-01", "ordinary"),
    ("2025-12-19", "ordinary"), ("2025-12-20", "high"),
])
def test_warehouse_operational_season(stamp, expected):
    assert warehouse_season(stamp) == expected


def test_first_sea_and_port_fallback():
    days = [dict(operational_date="2025-01-02", day_type="port"),
            dict(operational_date="2025-01-03", day_type="sea")]
    assert happy_day(days) == days[1]
    assert happy_day(days[:1]) == days[0]
    assert happy_day([]) is None


@pytest.mark.parametrize("capacity, requested", [(10, 3), (10, 10), (2, 7), (0, 7), (3, 0)])
def test_actual_request_allocation_preserves_lost_demand(capacity, requested):
    requests = list(range(requested))
    fulfilled, counts = allocate_spa(requests, capacity, Random(42))
    assert (fulfilled, counts) == allocate_spa(requests, capacity, Random(42))
    assert requests == list(range(requested))
    assert len(fulfilled) == min(requested, capacity)
    assert len(set(fulfilled)) == len(fulfilled)
    assert counts == dict(reservations_requested=requested, reservations_fulfilled=len(fulfilled),
                          lost_reservations=requested - len(fulfilled))


def test_capacity_contract_requires_coverage_and_no_lost_demand():
    op = dict(start_at="2025-07-01T12:00:00Z", end_at="2025-07-02T02:00:00Z",
              available_capacity=10, reservations_requested=10,
              reservations_fulfilled=10, lost_reservations=0)
    start, end = "2025-07-01T14:00:00Z", "2025-07-01T20:00:00Z"
    assert spa_capacity_adequate(op, start, end)
    assert not spa_capacity_adequate({**op, "end_at": start}, start, end)
    assert not spa_capacity_adequate({**op, "reservations_requested": 11, "lost_reservations": 1}, start, end)
    assert not spa_capacity_adequate({**op, "reservations_fulfilled": 9}, start, end)


def test_operational_overlay_is_read_only_and_rejects_missing_outcomes():
    spa = dict(operation_event_id="s", venue_id="spa", available_capacity=10,
               planned_capacity=10, reservations_requested=0, reservations_fulfilled=0,
               lost_reservations=0)
    other = {**spa, "operation_event_id": "d", "venue_id": "dining"}
    foundation = dict(venues=[dict(venue_id="spa", revenue_center="Spa")],
                      venue_operational_events=[spa, other])
    counts = dict(reservations_requested=12, reservations_fulfilled=10, lost_reservations=2)
    result = integrated_foundation(foundation, SimpleNamespace(spa_reservations={"s": counts}))
    assert dict(result["venue_operational_events"][0]) == {**spa, **counts}
    assert dict(result["venue_operational_events"][1]) == other
    assert foundation["venue_operational_events"][0]["reservations_requested"] == 0
    with pytest.raises(ValueError, match="Missing or duplicate"):
        integrated_foundation(foundation, SimpleNamespace(spa_reservations={}))
    with pytest.raises(ValueError, match="did not reconcile"):
        integrated_foundation(foundation, SimpleNamespace(spa_reservations={
            "s": {**counts, "reservations_fulfilled": 11},
        }))


@pytest.mark.parametrize("seed", [42, 104729, 130363])
def test_standard_full_calendar_has_supported_clusters_without_population(seed):
    from generator.modules.foundation import catalog, schedule

    cfg = {
        "seed": seed, "scale": "full", "reporting_start": "2023-01-01",
        "reporting_end": "2025-12-31", "cutoff": "2026-01-30",
        "ships": [
            {"id": "dawn", "lower_berths": 2800, "max_capacity": 3200},
            {"id": "horizon", "lower_berths": 1600, "max_capacity": 1850},
        ],
        "itineraries": dict(caribbean=True, bahamas=True, alaska=True,
                            occupancy_min=.95, occupancy_max=1.1),
    }
    ships, _, sailings, days = schedule(cfg)
    venues, products = catalog(ships, min(s["embark_date"] for s in sailings))
    arms, evidence = preflight(cfg, sailings, days, venues, products)
    assert (evidence["treatment_sailings"], evidence["control_sailings"]) == (160, 181)
    assert len(evidence["excluded"]) == 15
    assert len(arms) + len(evidence["excluded"]) == 356
    assert evidence["minimum_clusters_met"] and evidence["all_treated_blocks_supported"]
    assert sum(bool(block["treatment"]) for block in evidence["blocks"]) == 44
    assert all(not block["treatment"] or len(block["control"]) >= 2 for block in evidence["blocks"])


def test_overlay_cannot_change_capacity_or_suppress_losses():
    spa = dict(operation_event_id="s", venue_id="spa", available_capacity=10,
               planned_capacity=10, reservations_requested=0, reservations_fulfilled=0,
               lost_reservations=0)
    foundation = dict(venues=[dict(venue_id="spa", revenue_center="Spa")],
                      venue_operational_events=[spa])
    counts = dict(reservations_requested=12, reservations_fulfilled=10, lost_reservations=2)
    for invalid in (
        {**counts, "available_capacity": 12},
        {**counts, "lost_reservations": -1},
        {**counts, "reservations_fulfilled": 9, "lost_reservations": 3},
    ):
        with pytest.raises(ValueError):
            integrated_foundation(foundation, SimpleNamespace(spa_reservations={"s": invalid}))
