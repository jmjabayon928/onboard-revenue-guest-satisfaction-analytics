"""Schema-conforming, hand-verifiable commercial integration fixtures."""
from collections import defaultdict
from copy import deepcopy
from datetime import date, timedelta
from decimal import Decimal
import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator, FormatChecker

from generator.modules.commercial import generate_commercial
from generator.modules.commercial.common import ENTITIES, MONEY_FIELDS, ident, instant
from generator.modules.commercial.effect_data import audit_evidence, recognized_sales
from generator.modules.commercial.finance import gaming_loss, lifecycle, linked_event, sale
from generator.validation.effects import validate_effects
from generator.validation.scenario import validate_scenario

ROOT = Path(__file__).resolve().parents[3]
CENTERS = (
    "Bars", "Specialty Dining", "Spa", "Retail", "Shore Excursions",
    "Casino", "Photo", "Internet", "Beverage Packages",
)


def config(**changes):
    raw = {
        "scale": "fixture", "reporting_start": "2025-07-01",
        "reporting_end": "2025-07-22", "cutoff": "2025-08-15",
    }
    raw.update(changes)
    return validate_scenario(raw)


def with_provenance(name, records):
    return [
        dict(row, source_system="fixture", batch_id=name,
             source_row_number=i, schema_version="1.0")
        for i, row in enumerate(records, 1)
    ]


@pytest.fixture
def foundation():
    rows = {name: [] for name in (
        "ships", "itineraries", "sailings", "itinerary_days", "guests",
        "guest_loyalty_history", "guest_sailings", "venues", "products",
        "venue_operational_events", "budget",
    )}
    rows["ships"].append(dict(ship_id="dawn", name="Aurelia Dawn",
                              lower_berths=2800, max_capacity=3200))
    rows["itineraries"].append(dict(itinerary_id="bahamas", region="Bahamas", nights=4))
    for n, center in enumerate(CENTERS):
        venue = f"v{n}"
        model = {"Shore Excursions": "commission", "Internet": "concession",
                 "Casino": "net_gaming"}.get(center, "owned")
        price = {"Bars": "10.00", "Specialty Dining": "45.00", "Spa": "95.00"}.get(
            center, "25.00"
        )
        rows["venues"].append(dict(
            venue_id=venue, ship_id="dawn", name=center, revenue_center=center,
            effective_from="2025-01-01", effective_to_exclusive=None,
        ))
        rows["products"].append(dict(
            product_id=f"p{n}", name=center, revenue_center=center, venue_id=venue,
            unit_price=price, unit_cost="4.00", commercial_model=model,
            recognition_rate="0.30" if model == "commission" else "0.70" if model == "concession" else "1",
            effective_from="2025-01-01", effective_to_exclusive=None,
        ))
        rows["budget"].append(dict(
            month="2025-07-01", ship_id="dawn", revenue_center=center,
            budget_version="approved-v1", version_type="approved", issue_date="2025-05-01",
            approved_amount="1000.00", currency="USD", allocation_driver="planned_pcd",
        ))
    # Three comparable sailings on the same operational weekday permit one
    # randomized treatment and two distinct randomized control sailings.
    for n in range(3):
        sid = f"s{n}"
        embark = date(2025, 7, 1) + timedelta(days=7 * n)
        debark = embark + timedelta(days=4)
        rows["sailings"].append(dict(
            sailing_id=sid, ship_id="dawn", itinerary_id="bahamas",
            embark_date=embark.isoformat(), debark_date=debark.isoformat(),
            planned_guest_count=48, actual_guest_count=48, status="completed",
            embark_at=f"{embark}T20:00:00Z", debark_at=f"{debark}T12:00:00Z",
        ))
        for i, kind in enumerate(("embark", "sea", "port", "sea", "debark")):
            d = (embark + timedelta(days=i)).isoformat()
            rows["itinerary_days"].append(dict(
                sailing_id=sid, operational_date=d, day_number=i, day_type=kind,
                port="Nassau" if kind == "port" else None, local_utc_offset_minutes=-240,
                eligible_cruise_day=kind != "debark",
            ))
            for j, center in enumerate(CENTERS):
                if kind == "debark" or (center == "Shore Excursions" and kind != "port"):
                    continue
                rows["venue_operational_events"].append(dict(
                    operation_event_id=f"{sid}-{i}-{j}", venue_id=f"v{j}", sailing_id=sid,
                    operational_date=d, start_at=f"{d}T20:00:00Z" if kind == "embark" else f"{d}T12:00:00Z",
                    end_at=f"{(date.fromisoformat(d) + timedelta(days=1)).isoformat()}T02:00:00Z",
                    available_capacity=16, planned_capacity=16, wait_minutes="2.00",
                    disruption_code=None, reservations_requested=12, reservations_fulfilled=10,
                    lost_reservations=2,
                ))
        for i in range(48):
            gid = f"{sid}-g{i:02}"
            rows["guests"].append(dict(guest_id=gid, age_band="30-44", country_code="CA"))
            rows["guest_loyalty_history"].append(dict(
                loyalty_event_id=f"{gid}-l0", guest_id=gid,
                tier="platinum" if i % 5 == 0 else "none", effective_from="2025-01-01T00:00:00Z",
            ))
            rows["guest_sailings"].append(dict(
                guest_id=gid, sailing_id=sid, cabin_category="suite" if i % 7 == 0 else "interior",
                party_type="family" if i % 3 == 0 else "couple", booking_channel="direct",
                booking_date="2025-03-01", eligible_from=embark.isoformat(),
                eligible_to_exclusive=debark.isoformat(), booking_status="sailed",
            ))
    return {name: with_provenance(name, values) for name, values in rows.items()}


def validators(names):
    return {
        name: Draft202012Validator(
            json.loads((ROOT / "ingestion/schemas" / f"{name}.json").read_text(encoding="utf-8")),
            format_checker=FormatChecker(),
        )
        for name in names
    }


def snapshot(rows):
    return {name: list(rows[name]) for name in rows}


def test_fixture_schema_reproducibility_and_read_only(foundation):
    before = deepcopy(foundation)
    first = generate_commercial(config(), foundation)
    second = generate_commercial(config(), foundation)
    third = generate_commercial(config(seed=104729), foundation)
    try:
        assert set(first) == set(ENTITIES)
        a = snapshot(first)
        assert a == snapshot(first) == snapshot(second)
        assert first.quality_evidence == second.quality_evidence
        assert a["transactions"] != snapshot(third)["transactions"]
        assert foundation == before
        for entity, validator in validators(set(ENTITIES) | set(foundation)).items():
            validator.check_schema(validator.schema)
            for row in a[entity] if entity in a else foundation[entity]:
                validator.validate(row)
        products = {p["product_id"]: p for p in foundation["products"]}
        represented = {products[r["product_id"]]["revenue_center"] for r in a["transactions"]}
        assert represented == set(CENTERS)
        for name, rows in a.items():
            assert [r["source_row_number"] for r in rows] == list(range(1, len(rows) + 1)), name
        assert len({r["event_id"] for r in a["transactions"]}) <= len(a["transactions"])
    finally:
        first.close()
        second.close()
        third.close()


def test_assignment_exposure_and_redemption_consistency(foundation):
    # Canonical identities must agree before deliberate raw-data corruption.
    cfg = config()
    cfg["quality"] = {key: {**value, "enabled": False} for key, value in cfg["quality"].items()}
    result = generate_commercial(cfg, foundation)
    try:
        rows = snapshot(result)
        instances = {r["instance_id"]: r for r in rows["promotion_instances"]}
        assignments = {(r["instance_id"], r["assignment_unit_id"]): r
                       for r in rows["experiment_assignments"]}
        eligibility = {(r["instance_id"], r["guest_id"]): r for r in rows["promotion_eligibility"]}
        assert len(eligibility) == len(rows["promotion_eligibility"])
        assert {a["arm"] for a in assignments.values()} == {"control", "treatment"}
        exposed = set()
        engaged = set()
        for row in rows["campaign_exposures"]:
            key = row["instance_id"], row["guest_id"]
            member = eligibility[key]
            arm = assignments[(row["instance_id"], member["assignment_unit_id"])]
            assert arm["arm"] == "treatment"
            assert instant(member["eligibility_at"]) <= instant(arm["assigned_at"])
            assert instant(arm["assigned_at"]) < instant(row["event_at"])
            assert instant(row["event_at"]) < instant(instances[row["instance_id"]]["window_start_at"])
            if row["event_type"] == "exposure":
                exposed.add(key)
            else:
                engaged.add(key)
        assert engaged <= exposed
        assert set(eligibility) - exposed
        original = {r["sale_line_id"]: r for r in rows["transactions"] if r["event_type"] == "sale"}
        voided = {r["original_sale_line_id"] for r in rows["transactions"] if r["event_type"] == "void"}
        assert rows["promotion_redemptions"]
        for row in rows["promotion_redemptions"]:
            assert (row["instance_id"], row["guest_id"]) in exposed
            assert row["sale_line_id"] in original
            assert row["sale_line_id"] not in voided
            assert original[row["sale_line_id"]]["guest_id"] == row["guest_id"]
        assert len({r["cost_id"] for r in rows["campaign_costs"]}) == len(rows["campaign_costs"])
        assert len({(r["guest_id"], r["sailing_id"]) for r in rows["surveys"]}) == len(rows["surveys"])
        assert len({(r["response_id"], r["venue_id"]) for r in rows["venue_ratings"]}) == len(rows["venue_ratings"])
    finally:
        result.close()


def test_q7_redemption_guest_mismatch_has_event_level_evidence(foundation):
    result = generate_commercial(config(), foundation)
    try:
        rows = snapshot(result)
        q7 = result.quality_evidence["Q7"]
        evidence = {r["identity"]: r for r in q7["affected_identities"]}
        assert q7["requested"] == q7["achieved"] == len(evidence) > 0
        original = {r["sale_line_id"]: r for r in rows["transactions"] if r["event_type"] == "sale"}
        valid_guests = {(r["sailing_id"], r["guest_id"]) for r in foundation["guest_sailings"]}
        orphan_events = {r["event_id"] for r in original.values()
                         if (r["sailing_id"], r["guest_id"]) not in valid_guests}
        assert orphan_events == set(evidence)
        for sale_row in original.values():
            eid = sale_row["event_id"]
            if eid in evidence:
                item = evidence[eid]
                assert item["field"] == "guest_id"
                assert (sale_row["sailing_id"], item["original"]) in valid_guests
                assert sale_row["guest_id"] == ident("orphan", eid)
        mismatches = []
        for redemption in rows["promotion_redemptions"]:
            sale_row = original[redemption["sale_line_id"]]
            assert sale_row["sailing_id"] == redemption["sailing_id"]
            if sale_row["guest_id"] != redemption["guest_id"]:
                item = evidence[sale_row["event_id"]]
                assert item["field"] == "guest_id"
                assert item["original"] == redemption["guest_id"]
                mismatches.append(sale_row["event_id"])
        assert mismatches, "Default fixture must exercise a real Q7 redemption mismatch"
        assert snapshot(result)["transactions"] == rows["transactions"]
    finally:
        result.close()


def test_injected_defects_are_retained_and_auditable(foundation):
    cfg = config(quality={
        "Q1": {"enabled": True, "rate": .2}, "Q2": {"enabled": True, "rate": .1, "refund_rate": .2},
        "Q3": {"enabled": True, "rate": .1}, "Q4": {"enabled": True, "rate": .3},
        "Q6": {"enabled": True, "count": 1}, "Q7": {"enabled": True, "rate": .1},
        "Q8": {"enabled": True, "rate": .1}, "Q9": {"enabled": True, "rate": .2},
        "Q12": {"enabled": True, "count": 2},
    })
    result = generate_commercial(cfg, foundation)
    try:
        rows = list(result["transactions"])
        evidence = result.quality_evidence
        for rule in ("Q1", "Q3", "Q4", "Q6", "Q7", "Q8", "Q9", "Q12"):
            assert evidence[rule]["requested"] == evidence[rule]["achieved"] > 0, rule
        assert len({r["event_id"] for r in rows}) < len(rows)
        assert any(r["venue_id"] is None for r in rows)
        assert any(r["guest_id"].startswith("orphan-") for r in rows)
        assert any(r["service_date"] > "2025-08-01" for r in rows)
        assert any(r["recommendation_score"] == 11 for r in result["surveys"])
        assert any(r["reason_code"] == "deliberate_over_refund_fixture" for r in rows)
        batches = defaultdict(set)
        for row in rows:
            batches[row["batch_id"]].add(row["money_unit"])
        assert all(len(units) == 1 for units in batches.values())
        encoded = [r for r in rows if r["money_unit"] == "cents"]
        assert len(encoded) == evidence["Q6"]["affected_row_count"]
        assert all(Decimal(r[f]) == Decimal(r[f]).to_integral_value()
                   for r in encoded for f in MONEY_FIELDS if r[f] is not None)
        repairs, invalid, cents_batches, duplicates = audit_evidence(result)
        cleaned = recognized_sales(
            rows, date(2025, 8, 15), repairs=repairs, invalid=invalid,
            batches=cents_batches, duplicates=duplicates,
        )
        assert cleaned
        assert snapshot(result)["transactions"] == rows
    finally:
        result.close()


def _original(foundation, *, outcome="delivered", product_index=0, quantity=1):
    s = foundation["sailings"][0]
    p = foundation["products"][product_index]
    v = foundation["venues"][product_index]
    at = instant("2025-07-03T18:00:00Z")
    return sale(
        guest=foundation["guest_sailings"][0], sailing=s, product=p, venue=v,
        service_date="2025-07-03", purchase_at=instant("2025-06-01T12:00:00Z"),
        service_at=at, key="fixture-original", quantity=quantity, outcome=outcome,
        discount=Decimal(".1"),
    )


def test_exact_cent_lifecycle_and_cutoff(foundation):
    row = _original(foundation, quantity="1.005")
    # 1.005 × 10 = 10.05, discount rounds 1.005 to 1.01.
    assert row["discount_amount"] == "1.01"
    when = instant("2025-08-01T12:00:00Z")
    refund = linked_event(row, "refund", when, refund="1.37", tax="-0.07",
                          cogs="-0.50", variable="-0.05")
    delta = linked_event(row, "adjustment", when, sequence=2, adjustment="-0.02",
                         reason="billing_correction")
    assert refund["quantity"] is refund["unit_price"] is refund["unit_cost"] is None
    assert delta["adjustment_authority_ref"]
    before = recognized_sales([row, refund, delta], date(2025, 7, 31))[0]
    after = recognized_sales([row, refund, delta], date(2025, 8, 1))[0]
    assert before["net_cents"] == 904
    assert after["net_cents"] == 765
    assert after["margin_cents"] - before["margin_cents"] == -84
    with pytest.raises(ValueError, match="refundable"):
        recognized_sales([row, linked_event(row, "refund", when, refund="9.05")],
                         date(2025, 8, 1))
    assert recognized_sales([row, linked_event(row, "void", when)], date(2025, 8, 1)) == []


def test_prepayment_cancelled_commission_and_gaming(foundation):
    from random import Random

    cfg = config()
    at = instant("2025-07-03T18:00:00Z")
    prepaid = _original(foundation, outcome="prepaid")
    assert recognized_sales([prepaid], date(2025, 8, 15)) == []
    delivered = _original(foundation)
    assert recognized_sales([delivered], date(2025, 7, 2)) == []
    for outcome in ("cancelled", "unfulfilled"):
        cancelled = _original(foundation, outcome=outcome)
        rows = lifecycle(cancelled, at, Random(42), cfg["quality"])
        assert rows[1]["refund_amount"] == "9.00"
        assert recognized_sales(rows, date(2025, 7, 3)) == []
    commission = _original(foundation, product_index=4)
    assert commission["booking_value"] == "25.00"
    assert commission["unit_price"] == "7.50"
    assert recognized_sales([commission], date(2025, 8, 15))[0]["net_cents"] == 675
    concession = _original(foundation, product_index=7)
    assert concession["unit_price"] == "17.50"
    casino = _original(foundation, product_index=5)
    loss = gaming_loss(casino, at, "13.37")
    assert loss["sale_line_id"] is loss["original_sale_line_id"] is None
    assert recognized_sales([loss], date(2025, 8, 15))[0]["net_cents"] == -1337


def test_fixture_effect_audit_never_certifies_insufficient_samples(foundation):
    cfg = config()
    commercial = generate_commercial(cfg, foundation)
    try:
        report = validate_effects(cfg, foundation, commercial)
        assert set(report["effects"]) == {f"E{i}" for i in range(1, 12)}
        assert report["status"] == "not_certified"
        assert report["effects"]["E9"]["status"] == "not_applicable"
        assert report["effects"]["E4"]["status"] == "underpowered"
        assert all(r["status"] != "passed" for r in report["effects"].values())
        json.dumps(report, allow_nan=False)
    finally:
        commercial.close()


def test_happy_hour_configured_all_in_variable_cost(foundation):
    cfg = config(effects={"E4": {"variable_cost_cents": 673}})
    cfg["quality"] = {key: {**value, "enabled": False} for key, value in cfg["quality"].items()}
    commercial = generate_commercial(cfg, foundation)
    try:
        instances = [r for r in commercial["promotion_instances"] if r["promotion_id"] == "happy_hour"]
        matched = []
        for row in commercial["transactions"]:
            if row["event_type"] != "sale":
                continue
            for instance in instances:
                if (row["sailing_id"] == instance["sailing_id"]
                        and row["venue_id"] == instance["venue_id"]
                        and instant(instance["window_start_at"]) <= instant(row["service_status_at"])
                        < instant(instance["evaluation_end_at"])):
                    matched.append(row)
        assert matched
        assert all(r["unit_cost"] == "6.73" and r["other_variable_cost"] == "0.00"
                   for r in matched)
    finally:
        commercial.close()


@pytest.mark.parametrize("variant, constrained", [
    ("standard", False), ("null_effect", False), ("standard", True),
])
def test_spa_allocation_reconciles_original_bookings(foundation, variant, constrained):
    from generator.promotion_design import integrated_foundation

    cfg = config(scale="small", scenario="controlled", variant=variant)
    cfg["quality"] = {k: {**v, "enabled": False} for k, v in cfg["quality"].items()}
    cfg["quality"]["Q2"] = {"enabled": True, "rate": .15, "refund_rate": .20}
    if constrained:
        cfg["effects"]["E5"]["booking_multiplier"] = 4
        for op in foundation["venue_operational_events"]:
            if op["venue_id"] == "v2":
                op["available_capacity"] = 1
    before = deepcopy(foundation)
    commercial = generate_commercial(cfg, foundation)
    try:
        final = integrated_foundation(foundation, commercial)
        assert foundation == before
        ops = [op for op in final["venue_operational_events"] if op["venue_id"] == "v2"]
        originals = defaultdict(list)
        for row in commercial["transactions"]:
            if row["event_type"] == "sale" and row["venue_id"] == "v2":
                originals[row["sailing_id"], row["service_date"]].append(row)
        losses = 0
        for op in ops:
            rows = originals[op["sailing_id"], op["operational_date"]]
            assert op["reservations_requested"] == op["reservations_fulfilled"] + op["lost_reservations"]
            assert op["reservations_fulfilled"] == len(rows) <= op["available_capacity"]
            assert all(Decimal(row["quantity"]) == 1 for row in rows)
            assert all(instant(op["start_at"]) <= instant(row["service_status_at"])
                       < instant(op["end_at"]) for row in rows)
            losses += op["lost_reservations"]
        assert sum(map(len, originals.values())) > 0
        assert (losses > 0) == constrained
        if variant == "null_effect":
            assert all(Decimal(row["discount_amount"]) == 0
                       for rows in originals.values() for row in rows)
        elif not constrained:
            assert any(Decimal(row["discount_amount"]) == Decimal("19.00")
                       for rows in originals.values() for row in rows)
        clean = recognized_sales(list(commercial["transactions"]), date.fromisoformat(cfg["cutoff"]))
        paid_spa = sum(row["paid_purchase"] for row in clean if row["venue_id"] == "v2")
        assert paid_spa <= sum(op["reservations_fulfilled"] for op in ops)
    finally:
        commercial.close()


def test_happy_hour_source_assignments_match_prospective_blocks(foundation):
    commercial = generate_commercial(config(), foundation)
    try:
        instances = {r["instance_id"]: r for r in commercial["promotion_instances"]
                     if r["promotion_id"] == "happy_hour"}
        arms = {instances[r["instance_id"]]["sailing_id"]: r["arm"]
                for r in commercial["experiment_assignments"] if r["instance_id"] in instances}
        assert len(arms) == 3
        assert list(arms.values()).count("control") == 2
        assert list(arms.values()).count("treatment") == 1
        assert all(r["method"] == "randomized" for r in commercial["experiment_assignments"]
                   if r["instance_id"] in instances)
        assert commercial.promotion_design["all_treated_blocks_supported"]
    finally:
        commercial.close()


def test_e4_arm_changes_do_not_perturb_unrelated_service_demand(foundation):
    from collections import Counter

    from generator.modules.commercial.simulation import Simulation

    cfg = config()
    cfg["quality"] = {k: {**v, "enabled": False} for k, v in cfg["quality"].items()}
    first, second = Simulation(cfg, foundation), Simulation(cfg, foundation)
    treatment = next(sid for sid, arm in first.arms["happy_hour"].items() if arm)
    control = next(sid for sid, arm in first.arms["happy_hour"].items() if not arm)
    second.arms["happy_hour"][treatment] = False
    second.arms["happy_hour"][control] = True

    def demand(result):
        return Counter(
            (row["sailing_id"], row["guest_id"], row["product_id"], row["service_date"],
             row["service_status"], row["quantity"], row["unit_price"])
            for row in result["transactions"] if row["event_type"] == "sale"
            and row["venue_id"] not in ("v0", "v6")
        )

    try:
        assert demand(first.run()) == demand(second.run())
        assert first.rows.spa_reservations == second.rows.spa_reservations
    finally:
        first.rows.close()
        second.rows.close()


def test_spa_missing_catalog_cannot_publish_zero_demand(foundation):
    foundation["products"] = [p for p in foundation["products"] if p["venue_id"] != "v2"]
    with pytest.raises(ValueError, match="Spa allocation coverage"):
        generate_commercial(config(), foundation)
