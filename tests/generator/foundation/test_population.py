"""Canonical population and independent operations/budget contract tests."""

from collections import Counter, defaultdict
from datetime import datetime
from decimal import Decimal

import pytest

from generator.context import guest_preferences, named_rng
from generator.modules.foundation import CENTERS, ENTITIES, generate_foundation
from generator.modules.foundation.quality import invalid_publication_fixtures, quality_rows
from generator.validation.scenario import validate_scenario


@pytest.fixture(scope="module")
def fixture_config():
    return validate_scenario({"scale": "fixture"})


@pytest.fixture(scope="module")
def population(fixture_config):
    return generate_foundation(fixture_config)


def test_named_rng_and_preferences(fixture_config):
    expected = named_rng(42, "a", "guest").random()
    named_rng(42, "b", "guest").random()
    assert named_rng(42, "a", "guest").random() == expected
    assert named_rng(42, "b", "guest").random() != expected
    preferences = [guest_preferences(fixture_config, f"G{i:08d}") for i in range(100)]
    assert any(row["zero_spend"] for row in preferences)
    assert len({row["spend_propensity"] for row in preferences}) > 20


def test_immutable_and_reiterable(population, fixture_config):
    assert set(population) == set(ENTITIES)
    another = generate_foundation(fixture_config)
    for entity in ENTITIES:
        assert list(population[entity]) == list(another[entity])
        assert len(population[entity]) > 0
    with pytest.raises(TypeError):
        population["ships"][0]["name"] = "unexpected"
    with pytest.raises(TypeError):
        population["ships"] = []


def assert_schedule(data):
    ships = {row["ship_id"]: row for row in data["ships"]}
    schedules = defaultdict(list)
    by_sailing = defaultdict(list)
    for day in data["itinerary_days"]:
        by_sailing[day["sailing_id"]].append(day)
    for sailing in data["sailings"]:
        schedules[sailing["ship_id"]].append(sailing)
        assert sailing["actual_guest_count"] <= ships[sailing["ship_id"]]["max_capacity"]
        assert sailing["planned_guest_count"] <= ships[sailing["ship_id"]]["max_capacity"]
        days = by_sailing[sailing["sailing_id"]]
        assert days[0]["day_type"] == "embark"
        assert days[-1]["day_type"] == "debark"
        assert not days[-1]["eligible_cruise_day"]
        assert all(day["eligible_cruise_day"] for day in days[:-1])
        assert [day["day_number"] for day in days] == list(range(len(days)))
        assert days[0]["operational_date"] == sailing["embark_date"]
        assert days[-1]["operational_date"] == sailing["debark_date"]
        assert all(day["port"] for day in days if day["day_type"] == "port")
        if sailing["itinerary_id"] == "alaska":
            assert sailing["ship_id"] == "horizon"
            assert 5 <= int(sailing["embark_date"][5:7]) <= 9
            assert 5 <= int(sailing["debark_date"][5:7]) <= 9
        assert datetime.fromisoformat(sailing["embark_at"]) < datetime.fromisoformat(
            sailing["debark_at"]
        )
    for rows in schedules.values():
        for left, right in zip(rows, rows[1:]):
            assert left["debark_at"] <= right["embark_at"]


def test_fixture_dates_capacity_and_eligibility(population):
    assert_schedule(population)
    assert population["ships"][0]["lower_berths"] == 2800
    assert population["ships"][0]["max_capacity"] == 3200
    sailings = {row["sailing_id"]: row for row in population["sailings"]}
    actual = Counter()
    bookings = defaultdict(list)
    for row in population["guest_sailings"]:
        sailing = sailings[row["sailing_id"]]
        bookings[row["guest_id"]].append(sailing)
        assert row["booking_date"] < sailing["embark_date"]
        if row["booking_status"] == "sailed":
            actual[row["sailing_id"]] += 1
            assert row["eligible_from"] == sailing["embark_date"]
            assert row["eligible_to_exclusive"] == sailing["debark_date"]
        else:
            assert row["eligible_from"] is None
            assert row["eligible_to_exclusive"] is None
    assert all(actual[key] == row["actual_guest_count"] for key, row in sailings.items())
    assert any(len(rows) > 1 for rows in bookings.values())
    for rows in bookings.values():
        rows.sort(key=lambda row: row["embark_at"])
        assert all(a["debark_at"] <= b["embark_at"] for a, b in zip(rows, rows[1:]))


def test_loyalty_complete_and_unique(population):
    groups = defaultdict(list)
    for row in population["guest_loyalty_history"]:
        groups[row["guest_id"]].append(row)
    assert set(groups) == {row["guest_id"] for row in population["guests"]}
    assert any(len(rows) > 1 for rows in groups.values())
    for rows in groups.values():
        instants = [row["effective_from"] for row in rows]
        assert instants == sorted(set(instants))
    sailings = {row["sailing_id"]: row for row in population["sailings"]}
    for row in population["guest_sailings"]:
        assert groups[row["guest_id"]][0]["effective_from"] <= sailings[
            row["sailing_id"]
        ]["embark_at"]


def test_catalog_and_operations(population):
    venues = {row["venue_id"]: row for row in population["venues"]}
    assert {row["revenue_center"] for row in venues.values()} == set(CENTERS)
    assert {row["commercial_model"] for row in population["products"]} == {
        "owned", "commission", "concession", "net_gaming"
    }
    for product in population["products"]:
        assert product["revenue_center"] == venues[product["venue_id"]]["revenue_center"]
        assert Decimal("0") <= Decimal(product["recognition_rate"]) <= Decimal("1")
    for row in population["venue_operational_events"]:
        assert row["start_at"] < row["end_at"]
        assert 0 <= row["reservations_fulfilled"] <= min(
            row["available_capacity"], row["reservations_requested"]
        )
        assert row["lost_reservations"] == row["reservations_requested"] - row["reservations_fulfilled"]


def test_horizon_disruption_and_budget_independence():
    raw = {
        "scale": "small", "ships": [{"id": "horizon", "lower_berths": 1600, "max_capacity": 1850}],
        "reporting_start": "2025-06-20", "reporting_end": "2025-07-12", "cutoff": "2025-08-12",
        "itineraries": {"alaska": True},
    }
    config = validate_scenario(raw)
    treated = generate_foundation(config)
    control = generate_foundation(validate_scenario({**raw, "variant": "null_effect"}))
    assert_schedule(treated)
    assert any(s["itinerary_id"] == "alaska" for s in treated["sailings"])
    assert list(treated["budget"]) == list(control["budget"])
    assert list(treated["guest_sailings"]) == list(control["guest_sailings"])
    before = [row for row in treated["venue_operational_events"] if row["disruption_code"]]
    assert before
    assert all(row["operational_date"] >= "2025-07-01" for row in before)
    assert all(row["available_capacity"] < row["planned_capacity"] for row in before)
    comparison = {row["operation_event_id"]: row for row in control["venue_operational_events"]}
    assert all(row["reservations_requested"] == comparison[row["operation_event_id"]][
        "reservations_requested"] for row in before)
    assert all(Decimal(row["wait_minutes"]) > Decimal(comparison[row["operation_event_id"]][
        "wait_minutes"]) for row in before)
    assert sum(row["lost_reservations"] for row in before) > sum(
        comparison[row["operation_event_id"]]["lost_reservations"] for row in before
    )


def test_quality_injection_leaves_canonical_population_unchanged(population, fixture_config):
    rows, evidence = quality_rows(fixture_config, population)
    raw_sailings = list(rows["sailings"])
    raw_ops = list(rows["venue_operational_events"])
    assert evidence["Q10"]["achieved"] == evidence["Q10"]["requested"] == 2
    assert max(row["actual_guest_count"] for row in raw_sailings) == 3201
    assert max(row["actual_guest_count"] for row in population["sailings"]) <= 3200
    assert any(row["reservations_fulfilled"] > row["available_capacity"] for row in raw_ops)
    assert evidence["Q5"]["requested"] == evidence["Q5"]["achieved"]


def test_invalid_publication_fixture_oracles(population):
    config = validate_scenario({"scale": "fixture", "quality": {
        "Q11": {"enabled": True, "count": 5}, "Q13": {"enabled": True, "count": 2}
    }})
    fixtures = invalid_publication_fixtures(config, population)
    assert len(fixtures["Q11"]) == 5
    assert len(fixtures["Q13"]) == 2
    for case in fixtures["Q11"]:
        assert sum(row["allocated_cents"] for row in case["valid_reference_allocations"]) == (
            case["source_cents"]
        )
        assert case["candidate_allocations"] != case["valid_reference_allocations"]
        assert case["expected_publication"] == "fail"
    for case in fixtures["Q13"]:
        a, b = case["raw_events"]
        assert a["guest_id"] == b["guest_id"] and a["effective_from"] == b["effective_from"]
        assert a["loyalty_event_id"] != b["loyalty_event_id"]
