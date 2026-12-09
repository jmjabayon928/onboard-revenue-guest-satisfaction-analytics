"""Read-only observed inputs for the generator/audit validation boundary.

This module is not an ingestion or warehouse correction path. Known injected
defects are reconstructed only in transient audit copies using explicit evidence.
No truth parameter is used to construct any observed statistic.
"""
from collections import Counter, defaultdict
from datetime import timedelta
from decimal import Decimal, ROUND_HALF_UP
from itertools import groupby

from generator.modules.commercial.common import MONEY_FIELDS, day, instant, season
from generator.promotion_design import (
    effective, happy_day, integrated_foundation, spa_capacity_adequate, warehouse_season,
)

CENT = Decimal("0.01")
PROVENANCE = {"source_system", "batch_id", "source_row_number", "schema_version"}
BASE_CENTERS = {"Bars", "Retail", "Casino", "Photo"}


def cents(value):
    return int(Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP) * 100)


def extended(quantity, price):
    return cents(Decimal(quantity) * Decimal(price))


def audit_evidence(commercial):
    evidence = getattr(commercial, "quality_evidence", {})
    repairs = defaultdict(dict)
    for rule in ("Q3", "Q7", "Q8", "Q9"):
        for item in evidence.get(rule, {}).get("affected_identities", []):
            repairs[item["identity"]][item["field"]] = item["original"]
    invalid = {r["identity"] for r in evidence.get("Q12", {}).get("affected_identities", [])}
    batches = {r["identity"] for r in evidence.get("Q6", {}).get("affected_identities", [])}
    duplicates = {r["identity"] for r in evidence.get("Q1", {}).get("affected_identities", [])}
    return repairs, invalid, batches, duplicates


def clean_events(rows, repairs, invalid, batches, duplicates):
    seen = {}
    for raw in rows:
        row = dict(raw)
        eid = row["event_id"]
        business = {k: v for k, v in row.items() if k not in PROVENANCE}
        if eid in seen:
            if eid not in duplicates or business != seen[eid]:
                raise ValueError("Unexplained or conflicting duplicate event: " + eid)
            continue
        seen[eid] = business
        if eid in invalid:
            # Explicit negative Q12 fixture, not an accepted financial outcome.
            continue
        row.update(repairs.get(eid, {}))
        if row["money_unit"] == "cents":
            if row["batch_id"] not in batches:
                raise ValueError("Cents batch lacks injection evidence")
            for field in MONEY_FIELDS:
                if row[field] is not None:
                    value = Decimal(row[field])
                    if value != value.to_integral_value():
                        raise ValueError("Cents encoding must contain integer values")
                    row[field] = format(value / 100, ".2f")
            row["money_unit"] = "dollars"
        elif row["money_unit"] != "dollars":
            raise ValueError("Unknown monetary unit")
        yield row


def _known(row, cutoff):
    return (
        row["status"] == "completed"
        and instant(row["event_at"]).date() <= cutoff
        and day(row["posting_date"]) <= cutoff
    )


def recognized_sales(rows, cutoff, *, repairs=None, invalid=(), batches=(), duplicates=(),
                     bookings=None):
    """Independent audit projection of observed valid lifecycle components, in cents.

    Original sale timestamps remain attached to the collapsed observation only
    for effect measurement. No mart or production reconciliation is implemented.
    """
    originals, linked, standalone = {}, defaultdict(list), []
    for row in clean_events(rows, repairs or {}, invalid, batches, duplicates):
        kind = row["event_type"]
        if kind == "sale":
            line = row["sale_line_id"]
            if not line or line in originals or row["original_sale_line_id"] is not None:
                raise ValueError("Invalid original sale identity")
            if row["quantity"] is None or Decimal(row["quantity"]) <= 0:
                raise ValueError("Invalid original quantity")
            if any(cents(row[k]) < 0 for k in (
                "unit_price", "unit_cost", "discount_amount", "tax_amount", "other_variable_cost"
            )):
                raise ValueError("Negative sale component")
            if any(cents(row[k]) != 0 for k in ("refund_amount", "net_adjustment", "cogs_delta")):
                raise ValueError("Non-sale component on sale")
            originals[line] = row
        else:
            if kind not in ("void", "refund", "adjustment"):
                raise ValueError("Unknown event type")
            if any(row[k] is not None for k in ("quantity", "unit_price", "unit_cost")):
                raise ValueError("Fabricated non-sale quantity or price")
            if cents(row["discount_amount"]) != 0 or not row["reason_code"]:
                raise ValueError("Invalid non-sale component/reason")
            if kind == "void" and any(cents(row[k]) != 0 for k in (
                "refund_amount", "net_adjustment", "cogs_delta", "tax_amount", "other_variable_cost"
            )):
                raise ValueError("Void must have zero own components")
            if kind == "refund" and (
                cents(row["refund_amount"]) < 0 or cents(row["net_adjustment"]) != 0
                or any(cents(row[k]) > 0 for k in ("tax_amount", "cogs_delta", "other_variable_cost"))
                or (cents(row["refund_amount"]) == 0 and cents(row["tax_amount"]) == 0)
            ):
                raise ValueError("Invalid refund signs")
            if kind == "adjustment" and (
                not row["adjustment_authority_ref"] or cents(row["refund_amount"]) != 0
                or not any(cents(row[k]) for k in (
                    "net_adjustment", "tax_amount", "cogs_delta", "other_variable_cost"
                ))
            ):
                raise ValueError("Invalid adjustment authority/components")
            if row["original_sale_line_id"]:
                linked[row["original_sale_line_id"]].append(row)
            elif kind == "adjustment" and row["service_status"] == "delivered":
                standalone.append(row)
            else:
                raise ValueError("Unlinked lifecycle event")
    if set(linked) - set(originals):
        raise ValueError("Orphan original sale reference")
    result = []
    for line, row in originals.items():
        gross = extended(row["quantity"], row["unit_price"])
        net_sale = gross - cents(row["discount_amount"])
        tax = cents(row["tax_amount"])
        cost = extended(row["quantity"], row["unit_cost"])
        variable = cents(row["other_variable_cost"])
        if net_sale < 0:
            raise ValueError("Discount exceeds gross sale")
        events = linked.get(line, ())
        for event in events:
            if any(event[k] != row[k] for k in (
                "guest_id", "sailing_id", "product_id", "venue_id", "service_date"
            )):
                raise ValueError("Inconsistent original-sale attribution")
            if instant(event["event_at"]) < instant(row["event_at"]):
                raise ValueError("Lifecycle event precedes original sale")
        completed = [e for e in events if e["status"] == "completed"]
        voids = [e for e in completed if e["event_type"] == "void"]
        if voids and (len(voids) != 1 or len(completed) != 1):
            raise ValueError("Void conflicts with other lifecycle events")
        refunds = [e for e in completed if e["event_type"] == "refund"]
        if (
            sum(cents(e["refund_amount"]) for e in refunds) > net_sale
            or -sum(cents(e["tax_amount"]) for e in refunds) > tax
            or -sum(cents(e["cogs_delta"]) for e in refunds) > cost
            or -sum(cents(e["other_variable_cost"]) for e in refunds) > variable
        ):
            raise ValueError("Original refundable balance exceeded")
        known = [e for e in completed if _known(e, cutoff)]
        if not _known(row, cutoff) or any(e["event_type"] == "void" for e in known):
            continue
        if bookings is not None and net_sale > 0:
            bookings.append({**row, "sale_units": float(Decimal(row["quantity"]))})
        status_known = row["service_status_at"] and instant(row["service_status_at"]).date() <= cutoff
        if not status_known or row["service_status"] != "delivered":
            if status_known and row["service_status"] in ("cancelled", "unfulfilled"):
                if (
                    sum(cents(e["refund_amount"]) for e in known) != net_sale
                    or -sum(cents(e["tax_amount"]) for e in known) != tax
                ):
                    raise ValueError("Known never-delivered service not fully reversed")
            continue
        if day(row["service_date"]) > cutoff:
            continue
        net = net_sale - sum(cents(e["refund_amount"]) for e in known)
        net += sum(cents(e["net_adjustment"]) for e in known)
        cost += sum(cents(e["cogs_delta"]) for e in known)
        variable += sum(cents(e["other_variable_cost"]) for e in known)
        result.append({
            **row, "net_cents": net, "margin_cents": net - cost - variable,
            "paid_purchase": net_sale > 0, "sale_units": float(Decimal(row["quantity"])),
            "service_at": row["service_status_at"],
        })
    for row in standalone:
        if _known(row, cutoff) and day(row["service_date"]) <= cutoff:
            net = cents(row["net_adjustment"])
            result.append({
                **row, "net_cents": net,
                "margin_cents": net - cents(row["cogs_delta"]) - cents(row["other_variable_cost"]),
                "paid_purchase": False, "sale_units": 0, "service_at": row["event_at"],
            })
    return result


def index(rows, field):
    result = defaultdict(list)
    for row in rows:
        result[row[field]].append(row)
    return result


class SailingStream:
    """Bound memory to a sailing, preserving producer order and empty populations."""

    def __init__(self, rows, key):
        self._groups = iter(groupby(rows, key))
        self._next = next(self._groups, None)
        self._seen = set()

    def take(self, sid):
        if self._next is None or self._next[0] != sid:
            return []
        key, rows = self._next
        if key in self._seen:
            raise ValueError("Noncontiguous commercial sailing stream")
        self._seen.add(key)
        result = list(rows)
        self._next = next(self._groups, None)
        return result


def planned_budget(foundation, sailings, days, start, end, onset):
    """Allocate the independent approved monthly plan, exact cents, before selection."""
    weights = defaultdict(list)
    for sid, records in days.items():
        sailing = sailings[sid]
        for row in records:
            if row["eligible_cruise_day"]:
                d = row["operational_date"]
                weights[(d[:7] + "-01", sailing["ship_id"])].append(
                    (sid, d, int(sailing["planned_guest_count"]))
                )
    allocations = defaultdict(int)
    expected_keys = {key for key, items in weights.items() if key[1] == "horizon" and any(
        start <= d <= end and d >= onset and sailings[sid]["status"] == "completed"
        for sid, d, _ in items
    )}
    seen = set()
    for row in foundation["budget"]:
        if (
            row["version_type"] != "approved"
            or row["revenue_center"] != "Specialty Dining"
            or row["ship_id"] != "horizon"
        ):
            continue
        key = (row["month"], row["ship_id"])
        if key in seen:
            raise ValueError("Multiple approved budget rows per monthly ship/center scope")
        seen.add(key)
        items = weights.get(key, [])
        total = sum(x[2] for x in items)
        value = cents(row["approved_amount"])
        if total <= 0:
            if value:
                raise ValueError("Approved budget without allocation driver")
            continue
        quotas = [(sid, d, *divmod(value * weight, total)) for sid, d, weight in items]
        residual = value - sum(x[2] for x in quotas)
        ranked = sorted(quotas, key=lambda x: (-x[3], x[0], x[1]))
        for pos, (sid, d, amount, _) in enumerate(ranked):
            if (
                start <= d <= end and d >= onset
                and sailings[sid]["status"] == "completed"
            ):
                allocations[sid] += amount + (pos < residual)
        if sum(x[2] for x in ranked) + residual != value:
            raise ValueError("Budget allocation not reconciled")
    if expected_keys - seen:
        raise ValueError("Missing independently approved Horizon dining budget months")
    return allocations


def observed(config, foundation, commercial):
    """Produce bounded per-cluster sufficient statistics and observed diagnostics."""
    foundation = integrated_foundation(foundation, commercial)
    cutoff = day(config["cutoff"])
    start, end = config["reporting_start"], config["reporting_end"]
    onset = config["effects"]["E9"]["start_date"]
    sailings = {r["sailing_id"]: r for r in foundation["sailings"]}
    ordered = sorted(
        (r for r in sailings.values() if r["status"] == "completed"),
        key=lambda r: (r["embark_date"], r["sailing_id"]),
    )
    days = index(foundation["itinerary_days"], "sailing_id")
    guests = index(foundation["guest_sailings"], "sailing_id")
    loyalty = index(foundation["guest_loyalty_history"], "guest_id")
    venues = {r["venue_id"]: r for r in foundation["venues"]}
    products = {r["product_id"]: r for r in foundation["products"]}
    ships = {r["ship_id"]: r for r in foundation["ships"]}
    operations = index(foundation["venue_operational_events"], "sailing_id")
    instances = {r["instance_id"]: r for r in commercial["promotion_instances"]}
    instance_groups = index(instances.values(), "sailing_id")
    response_sailing = {r["response_id"]: r["sailing_id"] for r in commercial["surveys"]}
    costs = defaultdict(int)
    for row in commercial["campaign_costs"]:
        if row["instance_id"] is not None:
            costs[row["instance_id"]] += cents(row["cost_amount"])
    tx_stream = SailingStream(commercial["transactions"], lambda r: r["sailing_id"])
    elig_stream = SailingStream(commercial["promotion_eligibility"], lambda r: r["sailing_id"])
    arm_stream = SailingStream(
        commercial["experiment_assignments"], lambda r: instances[r["instance_id"]]["sailing_id"]
    )
    survey_stream = SailingStream(commercial["surveys"], lambda r: r["sailing_id"])
    rating_stream = SailingStream(
        commercial["venue_ratings"], lambda r: response_sailing[r["response_id"]]
    )
    repairs, invalid, batches, duplicates = audit_evidence(commercial)
    budget = planned_budget(foundation, sailings, days, start, end, onset)
    data = {f"E{i}": [] for i in range(1, 12)}
    data["population"] = Counter()
    data["E9_operations"] = []
    data["E9_budget"] = []
    data["E7_segments"] = Counter()
    data["E5_capacity"] = Counter()
    data["E4_balance"] = Counter()
    data["E4_exact_blocks"] = Counter()
    data["E10_coverage"] = Counter()
    data["E11_severity"] = Counter()
    for sailing in ordered:
        sid = sailing["sailing_id"]
        date_rows = {r["operational_date"]: r for r in days.get(sid, [])}
        eligible_guests = {
            g["guest_id"]: g for g in guests.get(sid, [])
            if g["booking_status"] == "sailed" and g["eligible_from"] and g["eligible_to_exclusive"]
        }
        cohort = start <= sailing["embark_date"] <= end
        ship = sailing["ship_id"]
        itinerary = sailing["itinerary_id"]
        segment = {}
        for gid, guest in eligible_guests.items():
            history = [r for r in loyalty[gid] if instant(r["effective_from"]) <= instant(
                sailing["embark_at"]
            )]
            if not history:
                raise ValueError("Missing embarkation loyalty history")
            tier = max(history, key=lambda r: instant(r["effective_from"]))["tier"]
            segment[gid] = (int(tier == "platinum"), int(guest["cabin_category"] == "suite"),
                            int(guest["party_type"] == "family"), tier, guest["cabin_category"])
        def population(d, debark=False):
            return sum(g["eligible_from"] <= d and (
                d <= g["eligible_to_exclusive"] if debark else d < g["eligible_to_exclusive"]
            ) for g in eligible_guests.values())
        bookings = []
        sales = recognized_sales(tx_stream.take(sid), cutoff, repairs=repairs, invalid=invalid,
                                 batches=batches, duplicates=duplicates, bookings=bookings)
        by_center_date = defaultdict(list)
        spends = Counter()
        for row in sales:
            if row["guest_id"] not in eligible_guests or row["product_id"] not in products:
                raise ValueError("Unknown guest/product in observed eligible sale")
            center = products[row["product_id"]]["revenue_center"]
            d = row["service_date"]
            if d not in date_rows:
                raise ValueError("Unexplained service date outside sailing")
            by_center_date[(center, d)].append(row)
            spends[row["guest_id"]] += row["net_cents"]
        elig = elig_stream.take(sid)
        assignment = {}
        for row in arm_stream.take(sid):
            key = (row["instance_id"], row["assignment_unit_id"])
            if key in assignment:
                raise ValueError("Duplicate assignment unit")
            assignment[key] = row
        membership = defaultdict(dict)
        for row in elig:
            key = (row["instance_id"], row["assignment_unit_id"])
            a = assignment[key]
            i = instances[row["instance_id"]]
            if not (
                instant(row["eligibility_at"]) <= instant(a["assigned_at"])
                < instant(i["window_start_at"])
            ):
                raise ValueError("Assignment is not pre-exposure")
            gid = row["guest_id"]
            if gid in membership[row["instance_id"]] or gid not in eligible_guests:
                raise ValueError("Duplicate or ineligible experiment member")
            membership[row["instance_id"]][gid] = a["arm"]
        # E1: matched sea and port eligible-day yield within sailing.
        spa = Counter()
        for d, row in sorted(date_rows.items()):
            kind = row["day_type"]
            if start <= d <= end and kind in ("sea", "port"):
                spa[kind + "_revenue"] += sum(x["net_cents"] for x in by_center_date["Spa", d])
                spa[kind + "_pcd"] += population(d)
                spa[kind + "_days"] += 1
        if spa["sea_pcd"] and spa["port_pcd"]:
            data["E1"].append([spa[k] for k in (
                "sea_revenue", "sea_pcd", "port_revenue", "port_pcd", "sea_days", "port_days"
            )])
        if cohort:
            excursion = [r for r in bookings
                         if products[r["product_id"]]["revenue_center"] == "Shore Excursions"]
            delivered = [r for (center, _), rows in by_center_date.items()
                         if center == "Shore Excursions" for r in rows if r["paid_purchase"]]
            packages = [r for r in bookings
                        if products[r["product_id"]]["revenue_center"] == "Beverage Packages"]
            data["E2"].append([
                sum(instant(r["purchase_at"]) < instant(sailing["embark_at"]) for r in excursion),
                len(excursion),
                sum(date_rows[r["service_date"]]["day_type"] == "port" for r in delivered),
                len(delivered),
            ])
            embark_offset = date_rows[sailing["embark_date"]]["local_utc_offset_minutes"]
            data["E3"].append([
                sum(r["sale_units"] for r in packages if (
                    instant(r["purchase_at"]) + timedelta(minutes=embark_offset)
                ).date().isoformat() == sailing["embark_date"]),
                sum(r["sale_units"] for r in packages),
            ])
        # Campaign windows are selected by observed instance timestamps, never truth targets.
        selected = happy_day(date_rows.values())
        # Exclude special baseline demand even on prospectively nonparticipating sailings.
        happy_days = {selected["operational_date"]} if selected else set()
        retail_days = set()
        spa_stats = Counter()
        retail = {}
        for instance in instance_groups.get(sid, ()):
            iid = instance["instance_id"]
            offer = instance["promotion_id"]
            begin, finish, scope_end = map(instant, (
                instance["window_start_at"], instance["window_end_at"], instance["evaluation_end_at"]
            ))
            local_date = next((d for d, row in date_rows.items() if (
                begin + timedelta(minutes=row["local_utc_offset_minutes"])
            ).date().isoformat() == d), None)
            if local_date is None:
                raise ValueError("Instance outside sailing")
            members = membership[iid]
            if not members:
                continue
            arms = set(members.values())
            if offer == "happy_hour":
                happy_days.add(local_date)
            if offer == "retail_timing":
                retail_days.add(local_date)
            if not start <= local_date <= end:
                continue
            center = {"happy_hour": "Bars", "spa_port": "Spa", "retail_timing": "Retail"}[offer]
            relevant = [r for r in by_center_date[center, local_date]
                        if r["venue_id"] == instance["venue_id"]]
            window = [r for r in relevant if begin <= instant(r["service_at"]) < finish]
            if offer == "happy_hour":
                if len(arms) != 1:
                    raise ValueError("Venue-wide happy hour must have one sailing arm")
                arm = next(iter(arms))
                adjacent = [r for r in relevant if finish <= instant(r["service_at"]) < scope_end]
                photo = [r for r in by_center_date["Photo", local_date]
                         if finish <= instant(r["service_at"]) < scope_end]
                placebo = [r for r in relevant if begin - timedelta(hours=4) <= instant(
                    r["service_at"]
                ) < begin - timedelta(hours=2)]
                def rev(rows):
                    return sum(r["net_cents"] for r in rows)

                def margin(rows):
                    return sum(r["margin_cents"] for r in rows)

                data["E4"].append({
                    "sailing": sid, "arm": arm, "ship": ship, "itinerary": itinerary,
                    "values": [
                        sum(r["paid_purchase"] for r in window),
                        sum(r["paid_purchase"] for r in adjacent), rev(window), rev(adjacent),
                        rev(photo), margin(window + adjacent + photo) - costs[iid], rev(placebo),
                        len(members), costs[iid],
                    ],
                })
                data["E4_balance"][(ship, itinerary, arm)] += 1
                local_begin = begin + timedelta(minutes=date_rows[local_date]["local_utc_offset_minutes"])
                photo_scope = ",".join(sorted(v["venue_id"] for v in venues.values()
                                             if v["ship_id"] == ship
                                             and v["revenue_center"] == "Photo"
                                             and effective(v, local_date)))
                block = (ship, itinerary, warehouse_season(local_date),
                         str(local_begin.isoweekday()), date_rows[local_date]["day_type"],
                         str(local_begin.hour), instance["venue_id"], photo_scope)
                data["E4_exact_blocks"][block + (arm,)] += 1
                if any(a["method"] != "randomized" for (instance_id, _), a in assignment.items()
                       if instance_id == iid):
                    raise ValueError("Nonrandomized happy-hour participant")
            elif offer == "spa_port":
                prior = max((d for d, v in date_rows.items() if d < local_date
                             and v["day_type"] == "sea"), default=None)
                for gid, arm in members.items():
                    spa_stats[arm + "_eligible"] += 1
                    if prior:
                        spa_stats[arm + "_placebo_eligible"] += 1
                for row in window:
                    arm = members[row["guest_id"]]
                    spa_stats[arm + "_bookings"] += int(row["paid_purchase"])
                    spa_stats[arm + "_revenue"] += row["net_cents"]
                    spa_stats[arm + "_margin"] += row["margin_cents"]
                spa_stats["treatment_cost"] += costs[iid]
                if prior:
                    for row in by_center_date["Spa", prior]:
                        if row["guest_id"] in members:
                            spa_stats[members[row["guest_id"]] + "_placebo"] += row["net_cents"]
                ops = [o for o in operations.get(sid, ()) if o["operational_date"] == local_date
                       and o["venue_id"] == instance["venue_id"]]
                cap = sum(int(o["available_capacity"]) for o in ops)
                paid = sum(int(row["paid_purchase"]) for row in window)
                data["E5_capacity"]["port_days"] += 1
                data["E5_capacity"]["observed_capacity"] += cap
                data["E5_capacity"]["completed_bookings"] += paid
                for field in ("reservations_requested", "reservations_fulfilled", "lost_reservations"):
                    data["E5_capacity"][field] += sum(int(o[field]) for o in ops)
                if (len(ops) != 1 or not spa_capacity_adequate(
                        ops[0], instance["window_start_at"], instance["window_end_at"])
                        or paid > ops[0]["reservations_fulfilled"]):
                    data["E5_capacity"]["capacity_limited_days"] += 1
            else:
                if len(arms) != 1:
                    raise ValueError("Retail comparison requires one sailing arm")
                label = "debark" if date_rows[local_date]["day_type"] == "debark" else "last_sea"
                retail[label] = (next(iter(arms)), sum(r["net_cents"] for r in window), len(members))
        if spa_stats["treatment_eligible"] and spa_stats["control_eligible"]:
            data["E5"].append([spa_stats[arm + "_" + field] for arm in ("treatment", "control")
                               for field in ("eligible", "bookings", "revenue",
                                             "placebo", "placebo_eligible", "margin", "cost")])
        if set(retail) == {"last_sea", "debark"}:
            a, rev, n = retail["last_sea"]
            b, rev2, n2 = retail["debark"]
            if a != b:
                raise ValueError("Retail sailing arm changed between evaluation windows")
            data["E6"].append({"sailing": sid, "arm": a, "values": [rev, n, rev2, n2]})
        if cohort:
            # E7/E8 baseline purchase frequency: identical ordinary opportunity
            # days across arms, excluding all event days and capacity-limited dining.
            baseline = {d for d, row in date_rows.items() if row["eligible_cruise_day"]
                        and d not in happy_days and d not in retail_days}
            purchases, photos = Counter(), Counter()
            for (center, d), rows in by_center_date.items():
                if center not in BASE_CENTERS or d not in baseline:
                    continue
                for row in rows:
                    purchases[row["guest_id"]] += int(row["paid_purchase"])
                    if center == "Photo":
                        photos[row["guest_id"]] += int(row["paid_purchase"])
            strata = defaultdict(lambda: [0, 0, 0, 0, 0])
            for gid, guest in eligible_guests.items():
                exposure = sum(guest["eligible_from"] <= d < guest["eligible_to_exclusive"]
                               for d in baseline)
                if not exposure:
                    continue
                top, suite, family, _, _ = segment[gid]
                a = strata[top, suite, family]
                a[0] += exposure
                a[1] += purchases[gid]
                a[2] += photos[gid]
                a[3] += 1
                a[4] += spends[gid]
                for name, value in (("top_tier", top), ("suite", suite), ("family", family)):
                    data["E7_segments"][(name, value)] += 1
            price_index = sum(cents(p["unit_price"]) for p in products.values()
                              if p["revenue_center"] in BASE_CENTERS and p["venue_id"] in venues
                              and venues[p["venue_id"]]["ship_id"] == ship
                              and p["effective_from"] <= sailing["embark_date"]
                              and (p["effective_to_exclusive"] is None
                                   or sailing["embark_date"] < p["effective_to_exclusive"]))
            for (top, suite, family), values in strata.items():
                data["E7"].append({
                    "sailing": sid, "ship": ship, "itinerary": itinerary,
                    "top_tier": top, "suite": suite, "family": family,
                    "high_season": int(season(sailing["embark_date"])),
                    "occupancy": int(sailing["actual_guest_count"]) / int(ships[ship]["lower_berths"]),
                    "price_index": price_index, "exposure": values[0], "purchases": values[1],
                    "photo": values[2], "guests": values[3], "net_cents": values[4],
                })
        # E9 uses actual operations and independent planned budget, not a target.
        post_revenue = sum(r["net_cents"] for (center, d), rows in by_center_date.items()
                           if center == "Specialty Dining" and start <= d <= end and d >= onset
                           for r in rows)
        if ship == "horizon" and sid in budget:
            data["E9_budget"].append([post_revenue, budget[sid]])
        for op in operations.get(sid, ()):
            d = op["operational_date"]
            if venues[op["venue_id"]]["revenue_center"] == "Specialty Dining" and start <= d <= end:
                data["E9_operations"].append({
                    "sailing": sid, "ship": ship, "post": int(d >= onset),
                    "available": int(op["available_capacity"]), "planned": int(op["planned_capacity"]),
                    "wait": float(op["wait_minutes"]), "requested": int(op["reservations_requested"]),
                    "fulfilled": int(op["reservations_fulfilled"]), "lost": int(op["lost_reservations"]),
                })
        survey_rows = survey_stream.take(sid)
        rating_rows = index(rating_stream.take(sid), "response_id")
        canonical = {}
        for original in survey_rows:
            row = dict(original)
            row.update(repairs.get(row["response_id"], {}))
            if instant(row["received_at"]).date() > cutoff:
                continue
            gid = row["guest_id"]
            if gid not in eligible_guests or not (
                0 <= row["recommendation_score"] <= 10 and 1 <= row["overall_csat"] <= 5
            ):
                raise ValueError("Unexplained invalid survey")
            if gid not in canonical or (
                row["received_at"], row["response_id"]
            ) < (canonical[gid]["received_at"], canonical[gid]["response_id"]):
                canonical[gid] = row
        if cohort:
            data["population"]["eligible_guest_sailings"] += len(eligible_guests)
            data["population"]["responding_guest_sailings"] += len(canonical)
            for gid, guest in eligible_guests.items():
                label = guest["cabin_category"]
                data["E10_coverage"][(label, "eligible")] += 1
                data["E10_coverage"][(label, "responded")] += int(gid in canonical)
        for gid, response in canonical.items():
            ratings = rating_rows.get(response["response_id"], ())
            seen_venues = set()
            issues = []
            for rating in ratings:
                venue = rating["venue_id"]
                if venue in seen_venues or not 1 <= rating["csat"] <= 5:
                    raise ValueError("Invalid or duplicate venue rating")
                seen_venues.add(venue)
                if rating["issue_category"] is not None:
                    issues.append(rating["issue_severity"])
                d = rating["rated_service_date"]
                if venues[venue]["revenue_center"] == "Specialty Dining" and start <= d <= end:
                    data["E9"].append({
                        "sailing": sid, "ship": ship, "date": d,
                        "post": int(d >= onset), "horizon": int(ship == "horizon"),
                        "month": int(d[5:7]), "day_type": date_rows[d]["day_type"],
                        "rating": rating["csat"],
                    })
            if cohort:
                top, suite, family, tier, cabin = segment[gid]
                data["E10"].append({
                    "sailing": sid, "ship": ship, "itinerary": itinerary,
                    "score": response["recommendation_score"], "spend": spends[gid] / 100,
                    "csat": response["overall_csat"], "issue": int(bool(issues)),
                    "issue_count": len(issues), "top_tier": top, "suite": suite,
                    "family": family, "tier": tier, "cabin": cabin,
                })
                data["E11_severity"].update(issues)
    return data
