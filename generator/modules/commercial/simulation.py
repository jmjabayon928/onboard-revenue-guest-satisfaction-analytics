"""Generate all commercial sources using deterministic, sailing-local simulation."""
from collections import defaultdict
from datetime import timedelta
from decimal import Decimal
import math
from statistics import mean, pstdev

from generator.modules.commercial.common import (
    CommercialRows, amount, day, eligible, groups, ident, instant, local_at, rng, season, stamp,
)
from generator.modules.commercial.finance import gaming_loss, lifecycle, original_net, sale
from generator.modules.commercial.quality import Quality
from generator.promotion_design import allocate_spa, happy_day, preflight

CENTERS = (
    "Bars", "Specialty Dining", "Spa", "Retail", "Shore Excursions",
    "Casino", "Photo", "Internet", "Beverage Packages",
)
OFFERS = {
    "happy_hour": ("Bars", "Happy hour", "onboard_app"),
    "spa_port": ("Spa", "Port-day spa", "onboard_app"),
    "retail_timing": ("Retail", "Last sea day retail", "onboard_app"),
}
# Ordinary daily opportunities before guest, itinerary and season variation.
DAILY = {"Bars": .28, "Retail": .045, "Casino": .065, "Photo": .025}
# Ex-ante commercial assumption: some fulfilled dining reservations are
# complimentary/included; paid covers are generated separately. Not a budget target.
PAID_DINING_SHARE = .52


def _effective(row, d):
    return day(row["effective_from"]) <= d and (
        row["effective_to_exclusive"] is None or d < day(row["effective_to_exclusive"])
    )


def _poisson(random, intensity):
    # Small rates only; explicit independent draws preserve repeat purchases.
    threshold = math.exp(-max(0.0, intensity))
    product, count = random.random(), 0
    while product > threshold:
        count += 1
        product *= random.random()
    return count


def _bounded_score(value, low, high):
    return min(high, max(low, int(math.floor(value + .5))))


def _balanced_arms(sailings, seed, stream):
    strata = groups(sailings, "ship_id", "itinerary_id")
    result = {}
    for key, rows in sorted(strata.items()):
        candidates = sorted(rows, key=lambda s: (s["embark_date"], s["sailing_id"]))
        # Pair consecutive comparable sailings, randomize which receives treatment.
        for index in range(0, len(candidates), 2):
            pair = candidates[index:index + 2]
            flip = rng(seed, stream, *key, index).randrange(2)
            for pos, sailing in enumerate(pair):
                result[sailing["sailing_id"]] = (pos == flip)
    return result


class Simulation:
    def __init__(self, config, foundation):
        self.config = config
        self.seed = config["seed"]
        self.effects = config["effects"]
        self.null = config["variant"] == "null_effect"
        self.realistic = config["scenario"] == "realistic"
        self.cutoff = day(config["cutoff"])
        self.rows = CommercialRows()
        self.quality = Quality(config)
        self.scheduled = sorted(
            (s for s in foundation["sailings"] if s["status"] == "scheduled"),
            key=lambda s: (s["embark_date"], s["sailing_id"]),
        )
        self.sailings = sorted(
            (s for s in foundation["sailings"] if s["status"] == "completed"),
            key=lambda s: (s["embark_date"], s["sailing_id"]),
        )
        self.days = groups(foundation["itinerary_days"], "sailing_id")
        self.guests = groups(foundation["guest_sailings"], "sailing_id")
        self.loyalty = groups(foundation["guest_loyalty_history"], "guest_id")
        self.venues = groups(foundation["venues"], "ship_id")
        self.products = groups(foundation["products"], "revenue_center")
        self.ops = groups(foundation["venue_operational_events"], "sailing_id")
        happy_arms, self.rows.promotion_design = preflight(
            config, self.sailings, foundation["itinerary_days"], foundation["venues"],
            foundation["products"],
        )
        self.arms = {
            "happy_hour": happy_arms,
            "retail_timing": _balanced_arms(self.sailings, self.seed, "retail_timing"),
        }
        spa_venues = {v["venue_id"] for v in foundation["venues"] if v["revenue_center"] == "Spa"}
        spa_ops = [op for op in foundation["venue_operational_events"]
                   if op["venue_id"] in spa_venues]
        self.spa_expected = {op["operation_event_id"] for op in spa_ops}
        if len(self.spa_expected) != len(spa_ops):
            raise ValueError("Duplicate planned Spa interval")
        kinds = {(d["sailing_id"], d["operational_date"]): d["day_type"]
                 for d in foundation["itinerary_days"]}
        # Idle embarkation intervals have explicitly zero demand. Sea/port rows
        # must receive an actual allocation, not silently default to zero.
        self.rows.spa_reservations = {
            op["operation_event_id"]: dict(reservations_requested=0, reservations_fulfilled=0,
                                           lost_reservations=0)
            for op in spa_ops
            if kinds[op["sailing_id"], op["operational_date"]] not in ("sea", "port")
        }
        self.happy_participants = set()
        self.discount = {
            "happy_hour": 0 if self.null else self.effects["E4"]["discount_rate"],
            "spa_port": 0 if self.null else self.effects["E5"]["discount_rate"],
            "retail_timing": 0,
        }

    def emit(self, entity, row):
        self.rows.emit(entity, row)

    def catalog(self, sailing, date, center):
        venues = sorted(
            (v for v in self.venues.get(sailing["ship_id"], ())
             if v["revenue_center"] == center and _effective(v, date)),
            key=lambda v: v["venue_id"],
        )
        result = []
        for venue in venues:
            products = sorted(
                (p for p in self.products.get(center, ())
                 if p["venue_id"] in (None, venue["venue_id"]) and _effective(p, date)),
                key=lambda p: p["product_id"],
            )
            result.extend((venue, p) for p in products)
        return result

    def offers(self):
        for offer, (_, name, channel) in OFFERS.items():
            self.emit("campaigns", {"campaign_id": offer, "objective": name, "channel": channel})
            self.emit("promotions", {
                "promotion_id": offer, "campaign_id": offer, "offer_name": name,
                "discount_rate": format(Decimal(str(self.discount[offer])), "f"),
            })

    def instance(self, offer, sailing, venue, itinerary_day, guests, start_hour, end_hour,
                 *, cluster, evaluation_end=None):
        d = day(itinerary_day["operational_date"])
        offset = itinerary_day["local_utc_offset_minutes"]
        start = local_at(d, start_hour, offset=offset)
        end = local_at(d, end_hour, offset=offset)
        iid = ident("instance", offer, sailing["sailing_id"], venue["venue_id"], d.isoformat())
        assigned_at = start - timedelta(hours=2)
        eligible_at = assigned_at - timedelta(minutes=30)
        self.emit("promotion_instances", {
            "instance_id": iid, "promotion_id": offer, "ship_id": sailing["ship_id"],
            "sailing_id": sailing["sailing_id"], "venue_id": venue["venue_id"],
            "assignment_unit": "sailing" if cluster else "guest",
            "eligibility_cutoff_at": stamp(eligible_at), "window_start_at": stamp(start),
            "window_end_at": stamp(end), "evaluation_start_at": stamp(start),
            "evaluation_end_at": stamp(local_at(d, evaluation_end or end_hour, offset=offset)),
            "outcome_definition": (
                "Valid positive completed purchase in offer venue and window; "
                "adjacent Bars and Photo 18-20 are disjoint spillover components"
                if offer == "happy_hour" else "Valid positive completed purchase in offer venue and window"
            ),
        })
        members = {}
        cluster_arm = self.arms[offer][sailing["sailing_id"]] if cluster else None
        if cluster:
            self.emit("experiment_assignments", {
                "instance_id": iid, "assignment_unit_id": sailing["sailing_id"],
                "assigned_at": stamp(assigned_at),
                "arm": "treatment" if cluster_arm else "control", "method": "randomized",
            })
        for guest in guests:
            gid = guest["guest_id"]
            unit = sailing["sailing_id"] if cluster else gid
            random = rng(self.seed, "assignment:" + offer, iid, gid)
            treatment = cluster_arm if cluster else random.random() < .5
            self.emit("promotion_eligibility", {
                "instance_id": iid, "guest_id": gid, "sailing_id": sailing["sailing_id"],
                "assignment_unit_id": unit, "eligibility_at": stamp(eligible_at),
            })
            if not cluster:
                self.emit("experiment_assignments", {
                    "instance_id": iid, "assignment_unit_id": unit,
                    "assigned_at": stamp(assigned_at),
                    "arm": "treatment" if treatment else "control", "method": "randomized",
                })
            exposed = bool(treatment and random.random() < .85)
            if exposed:
                at = assigned_at + timedelta(minutes=15)
                for kind in ("exposure", "engagement"):
                    if kind == "engagement" and random.random() >= .55:
                        continue
                    self.emit("campaign_exposures", {
                        "exposure_event_id": ident("exposure", iid, gid, kind),
                        "instance_id": iid, "guest_id": gid, "sailing_id": sailing["sailing_id"],
                        "event_at": stamp(at), "event_type": kind, "channel": "onboard_app",
                    })
                    at += timedelta(minutes=1)
            members[gid] = (treatment, exposed)
        cost = Decimal("0")
        if offer == "happy_hour" and cluster_arm:
            cost = Decimal(str(self.effects["E4"]["execution_cost_cents"])) / 100
        elif offer == "spa_port" and any(t for t, _ in members.values()):
            cost = Decimal("1.00")
        if cost > 0:
            self.emit("campaign_costs", {
                "cost_id": ident("cost", iid), "campaign_id": offer, "instance_id": iid,
                "cost_amount": amount(cost), "currency": "USD", "posting_date": d.isoformat(),
                "allocation_rule": "direct_instance_once",
            })
        return iid, members

    def propensity(self, guest, sailing):
        gid = guest["guest_id"]
        random = rng(self.seed, "guest-preference", gid)
        if random.random() < .12:
            return 0.0
        value = math.exp(random.gauss(-.1, .55 if self.realistic else .35))
        eligible_history = [
            h for h in self.loyalty.get(gid, ())
            if instant(h["effective_from"]) <= instant(sailing["embark_at"])
        ]
        tier = max(eligible_history, key=lambda h: instant(h["effective_from"]))["tier"] if (
            eligible_history
        ) else "none"
        e7 = self.effects["E7"]
        if not self.null:
            if tier == "platinum":
                value *= e7["top_tier_multiplier"]
            if guest["cabin_category"] == "suite":
                value *= e7["suite_multiplier"]
            if guest["party_type"] == "family":
                value *= e7["family_per_capita_multiplier"]
            if season(sailing["embark_date"]):
                value *= self.effects["E8"]["seasonal_propensity_multiplier"]
        return value

    def run(self):
        self.offers()
        for sailing in self.sailings:
            self.simulate_sailing(sailing)
        for sailing in self.scheduled:
            self.prepaid(sailing)
        if self.happy_participants != set(self.arms["happy_hour"]):
            raise ValueError("Actual happy-hour participation differs from calendar design")
        if set(self.rows.spa_reservations) != self.spa_expected:
            raise ValueError("Spa allocation coverage differs from planned intervals")
        self.rows.quality_evidence = self.quality.evidence
        return self.rows.finish()

    def prepaid(self, sailing):
        """Future associated services may be paid before cutoff without recognition."""
        sid = sailing["sailing_id"]
        days = sorted(self.days.get(sid, ()), key=lambda row: row["operational_date"])
        if not days:
            return
        embark = days[0]
        service_date = day(embark["operational_date"])
        catalog = self.catalog(sailing, service_date, "Beverage Packages")
        if not catalog:
            return
        service_at = instant(sailing["embark_at"])
        venue, product = catalog[0]
        for guest in sorted(self.guests.get(sid, ()), key=lambda row: row["guest_id"]):
            if guest["booking_status"] != "booked":
                continue
            random = rng(self.seed, "future-prepayment", sid, guest["guest_id"])
            if random.random() >= .08:
                continue
            purchase_at = service_at - timedelta(days=random.randint(1, 45))
            earliest = local_at(guest["booking_date"], 12)
            purchase_at = max(earliest, purchase_at)
            if purchase_at >= service_at or purchase_at.date() > self.cutoff:
                continue
            original = sale(
                guest=guest, sailing=sailing, product=product, venue=venue,
                service_date=service_date, purchase_at=purchase_at, service_at=service_at,
                key=ident("prepaid", sid, guest["guest_id"]), outcome="prepaid",
            )
            row, batch = self.quality.batch(original, {
                original["sale_line_id"]: (venue["venue_id"], service_date.isoformat()[:7])
            })
            self.rows.emit("transactions", row, batch=batch)

    def simulate_sailing(self, sailing):
        sid = sailing["sailing_id"]
        days = sorted(self.days.get(sid, ()), key=lambda d: d["operational_date"])
        guests = sorted(
            (g for g in self.guests.get(sid, ()) if g["booking_status"] == "sailed"
             and g["eligible_from"] is not None and g["eligible_to_exclusive"] is not None),
            key=lambda g: g["guest_id"],
        )
        if not days or not guests:
            return
        props = {g["guest_id"]: self.propensity(g, sailing) for g in guests}
        transactions = []
        visits = defaultdict(dict)
        spends = defaultdict(Decimal)
        original_context = {}
        operations = groups(self.ops.get(sid, ()), "operational_date")
        serial = 0

        def purchase(guest, item, itinerary_day, *, hour=13, minute=0, discount=0,
                     precruise=False, price=None, offer=None, treatment=False,
                     exposed=False, random_lifecycle=True, outcome="delivered", wait=0,
                     negative_gaming=False, variable_unit_cost=None):
            nonlocal serial
            venue, product = item
            serial += 1
            d = day(itinerary_day["operational_date"])
            service_at = local_at(d, hour, minute, itinerary_day["local_utc_offset_minutes"])
            service_at = max(instant(sailing["embark_at"]), service_at)
            service_at = min(instant(sailing["debark_at"]) - timedelta(minutes=1), service_at)
            purchase_at = service_at
            if precruise:
                purchase_at = instant(sailing["embark_at"]) - timedelta(
                    days=rng(self.seed, "purchase-lead", sid, serial).randint(1, 60)
                )
                purchase_at = max(local_at(guest["booking_date"], 12), purchase_at)
                if purchase_at >= instant(sailing["embark_at"]):
                    purchase_at = service_at
            key = ident("purchase", sid, serial)
            original = sale(
                guest=guest, sailing=sailing, product=product, venue=venue,
                service_date=d, purchase_at=purchase_at, service_at=service_at,
                key=key, discount=discount, price=price, outcome=outcome,
                variable_unit_cost=variable_unit_cost,
            )
            if negative_gaming:
                delta = gaming_loss(original, service_at, Decimal(original["unit_price"]))
                transactions.append(delta)
                if service_at.date() <= self.cutoff:
                    spends[guest["guest_id"]] += Decimal(delta["net_adjustment"])
                    visits[guest["guest_id"]][venue["venue_id"]] = (d, wait, product["revenue_center"])
                return
            lifecycle_rows = lifecycle(
                original, service_at, rng(self.seed, "lifecycle", key), self.config["quality"],
                allow_random=random_lifecycle,
            )
            transactions.extend(lifecycle_rows)
            original_context[original["sale_line_id"]] = (venue["venue_id"], d.isoformat()[:7])
            gid = guest["guest_id"]
            included = [
                r for r in lifecycle_rows if instant(r["event_at"]).date() <= self.cutoff
                and day(r["posting_date"]) <= self.cutoff
            ]
            valid = (
                original in included and outcome == "delivered"
                and service_at.date() <= self.cutoff
                and not any(r["event_type"] == "void" for r in included)
            )
            if valid:
                net = original_net(original) - sum(
                    Decimal(r["refund_amount"]) for r in included
                ) + sum(Decimal(r["net_adjustment"]) for r in included)
                spends[gid] += net
                previous = visits[gid].get(venue["venue_id"])
                if previous is None or d >= previous[0]:
                    visits[gid][venue["venue_id"]] = (d, wait, product["revenue_center"])
                if offer and treatment and exposed and discount > 0 and original_net(original) > 0:
                    self.emit("promotion_redemptions", {
                        "redemption_id": ident("redeem", offer, original["sale_line_id"]),
                        "instance_id": offer, "guest_id": gid, "sailing_id": sid,
                        "sale_line_id": original["sale_line_id"], "redeemed_at": stamp(purchase_at),
                    })

        sea = [d for d in days if d["day_type"] == "sea"]
        last_sea = sea[-1] if sea else None
        bar_day = happy_day(days)
        e1, e2, e3 = (self.effects[k] for k in ("E1", "E2", "E3"))
        e4, e5, e6 = (self.effects[k] for k in ("E4", "E5", "E6"))
        for itinerary_day in days:
            d = day(itinerary_day["operational_date"])
            kind = itinerary_day["day_type"]
            current = [g for g in guests if eligible(g, d, debark=kind == "debark")]
            if not current:
                continue
            catalogs = {c: self.catalog(sailing, d, c) for c in CENTERS}
            # Ordinary hours do not overlap promotion windows; all effects use
            # observed eligible populations, never a target revenue total.
            retail_treatment = self.arms["retail_timing"][sid]
            if last_sea is itinerary_day and catalogs["Retail"]:
                self.instance("retail_timing", sailing, catalogs["Retail"][0][0],
                              itinerary_day, current, 12, 16, cluster=True)
            if kind == "debark" and catalogs["Retail"]:
                self.instance("retail_timing", sailing, catalogs["Retail"][0][0],
                              itinerary_day, current, 6, 8, cluster=True)
            for guest in current:
                gid = guest["guest_id"]
                prop = props[gid]
                random = rng(self.seed, "daily-demand", sid, gid, d.isoformat())
                if prop == 0:
                    continue
                for center, rate in DAILY.items():
                    items = catalogs[center]
                    if not items or (kind == "debark" and center != "Retail"):
                        continue
                    multiplier = 1.0
                    if center == "Retail" and retail_treatment and not self.null:
                        if itinerary_day is last_sea:
                            multiplier *= e6["last_sea_sales_multiplier"]
                        if kind == "debark":
                            multiplier *= e6["debark_sales_multiplier"]
                    # Separate Photo late-window spillover avoids overlap with E6 retail.
                    photo_window = center == "Photo" and itinerary_day is bar_day
                    if photo_window:
                        rate = .01
                    # Thin baseline Photo demand with an independent stream.
                    # Consume the same daily draws in either arm so displacement
                    # cannot change unrelated subsequent purchase opportunities.
                    displacement = (
                        rng(self.seed, "happy-hour-photo-displacement", sid, gid, d.isoformat())
                        if photo_window and self.arms["happy_hour"].get(sid, False)
                        and not self.null else None
                    )
                    if center == "Photo" and guest["party_type"] == "family" and not self.null:
                        e7 = self.effects["E7"]
                        multiplier *= e7["family_photo_multiplier"] / max(
                            .01, e7["family_per_capita_multiplier"]
                        )
                    for _ in range(_poisson(random, rate * prop * multiplier)):
                        chosen_hour = 7 if kind == "debark" else 17 if kind == "embark" else 13
                        if photo_window:
                            chosen_hour = 18 + random.randrange(2)
                        item = random.choice(items)
                        minute = random.randrange(60)
                        negative_gaming = center == "Casino" and random.random() < .08
                        if displacement is not None and displacement.random() < .10:
                            continue
                        purchase(guest, item, itinerary_day, hour=chosen_hour, minute=minute,
                                 negative_gaming=negative_gaming)
                if kind == "port" and catalogs["Shore Excursions"]:
                    if random.random() < min(.8, .13 * prop):
                        pre = random.random() < e2["precruise_booking_share"]
                        outcome = "delivered"
                        if pre and random.random() < .006:
                            outcome = random.choice(["cancelled", "unfulfilled"])
                        purchase(guest, random.choice(catalogs["Shore Excursions"]), itinerary_day,
                                 hour=9, precruise=pre, outcome=outcome)
                if kind == "embark" and catalogs["Internet"] and random.random() < min(.8, .16 * prop):
                    purchase(guest, random.choice(catalogs["Internet"]), itinerary_day, hour=15)
                if catalogs["Beverage Packages"] and kind != "debark":
                    # One purchase opportunity distributed across all eligible days.
                    package_rng = rng(self.seed, "package", sid, gid)
                    if package_rng.random() < min(.75, .18 * prop):
                        embark = day(sailing["embark_date"])
                        share = e3["embark_package_share"]
                        choice = package_rng.random()
                        pre = choice >= share and choice < share + (1 - share) / 2
                        later = [x for x in days if x["day_type"] not in ("embark", "debark")]
                        chosen = embark if choice < share or pre or not later else day(
                            package_rng.choice(later)["operational_date"]
                        )
                        if d == chosen:
                            purchase(guest, package_rng.choice(catalogs["Beverage Packages"]),
                                     itinerary_day, hour=15, precruise=pre)
            if itinerary_day is bar_day and catalogs["Bars"]:
                item = catalogs["Bars"][0]
                iid, members = None, {}
                if sid in self.arms["happy_hour"]:
                    iid, members = self.instance("happy_hour", sailing, item[0], itinerary_day,
                                                 current, 16, 18, cluster=True, evaluation_end=20)
                    self.happy_participants.add(sid)
                treatment = self.arms["happy_hour"].get(sid, False)
                active = treatment and not self.null
                random = rng(self.seed, "bar-window-demand", sid)
                buyers = [g for g in current if props[g["guest_id"]] > 0]
                if buyers:
                    weights = [props[g["guest_id"]] for g in buyers]
                    scale = len(current) / max(1, sailing["planned_guest_count"])
                    if self.config["scale"] == "fixture":
                        scale *= min(1, len(current) / 100)
                    for hour, base_units, mult, price in (
                        (16, e4["window_baseline_units"], e4["window_volume_multiplier"],
                         e4["window_price_cents"]),
                        (18, e4["adjacent_baseline_units"], e4["adjacent_volume_multiplier"],
                         e4["adjacent_price_cents"]),
                    ):
                        expected = base_units * scale * (mult if active else 1)
                        count = max(0, round(random.gauss(expected, math.sqrt(expected))))
                        for guest in random.choices(buyers, weights=weights, k=count):
                            tr, exp = members.get(guest["guest_id"], (False, False))
                            purchase(guest, item, itinerary_day, hour=hour + random.randrange(2),
                                     minute=random.randrange(60), price=Decimal(price) / 100,
                                     variable_unit_cost=Decimal(e4["variable_cost_cents"]) / 100,
                                     discount=self.discount["happy_hour"] if active and hour == 16 else 0,
                                     offer=iid if hour == 16 else None, treatment=tr, exposed=exp)
            if kind in ("sea", "port") and catalogs["Spa"]:
                item = catalogs["Spa"][0]
                random = rng(self.seed, "spa-demand", sid, d.isoformat())
                members = {}
                iid = None
                if kind == "port":
                    iid, members = self.instance("spa_port", sailing, item[0], itinerary_day,
                                                 current, 10, 16, cluster=False)
                # The source has one daily Spa interval. Fail closed on missing or
                # ambiguous planned capacity rather than fabricating availability.
                spa_ops = [op for op in operations.get(d.isoformat(), ())
                           if op["venue_id"] == item[0]["venue_id"]]
                if len(spa_ops) != 1:
                    raise ValueError("Expected exactly one planned Spa interval")
                op = spa_ops[0]
                offset = itinerary_day["local_utc_offset_minutes"]
                start, end = local_at(d, 10, offset=offset), local_at(d, 16, offset=offset)
                if not instant(op["start_at"]) <= start < end <= instant(op["end_at"]):
                    raise ValueError("Spa operational interval does not cover service window")
                capacity = int(op["available_capacity"])
                requests = []
                for guest in current:
                    gid = guest["guest_id"]
                    tr, exp = members.get(gid, (False, False))
                    active = tr and not self.null
                    multiplier = 1.0
                    if kind == "sea" and not self.null:
                        multiplier = e1["sea_port_yield_ratio"] * (
                            1 + (e5["booking_multiplier"] * (1 - self.discount["spa_port"]) - 1) / 2
                        )
                    elif active:
                        multiplier = e5["booking_multiplier"]
                    if random.random() < min(.9, .035 * props[gid] * multiplier):
                        requests.append((guest, tr, exp))
                fulfilled, counts = allocate_spa(requests, capacity, random)
                if op["operation_event_id"] in self.rows.spa_reservations:
                    raise ValueError("Duplicate actual Spa allocation")
                self.rows.spa_reservations[op["operation_event_id"]] = counts
                first = len(transactions)
                for guest, tr, exp in fulfilled:
                    purchase(guest, item, itinerary_day, hour=12, minute=random.randrange(60),
                             discount=self.discount["spa_port"] if tr else 0,
                             offer=iid, treatment=tr, exposed=exp)
                # Reconcile before intentional quality injection. Refunds/voids
                # alter recognized finance, not the original reservation count.
                originals = [row for row in transactions[first:] if row["event_type"] == "sale"]
                if (len(originals) != counts["reservations_fulfilled"]
                        or {row["guest_id"] for row in originals}
                        != {guest["guest_id"] for guest, _, _ in fulfilled}
                        or any(Decimal(row["quantity"]) != 1
                               or not start <= instant(row["service_status_at"]) < end
                               for row in originals)):
                    raise ValueError("Spa fulfilled reservation / original booking mismatch")
            # Dining demand/fulfilled sales use independently generated operational evidence.
            if kind != "debark" and catalogs["Specialty Dining"]:
                for op in sorted(operations.get(d.isoformat(), ()),
                                 key=lambda o: o["operation_event_id"]):
                    items = [i for i in catalogs["Specialty Dining"]
                             if i[0]["venue_id"] == op["venue_id"]]
                    if not items:
                        continue
                    random = rng(self.seed, "dining-reservations", op["operation_event_id"])
                    candidates = [g for g in current if props[g["guest_id"]] > 0]
                    if not candidates:
                        continue
                    requested = min(len(candidates), max(0, int(op["reservations_requested"])))
                    fulfilled = min(requested, max(0, int(op["reservations_fulfilled"])),
                                    max(0, int(op["available_capacity"])))
                    random.shuffle(candidates)
                    wait = float(op["wait_minutes"])
                    for guest in candidates[:requested]:
                        visits[guest["guest_id"]][op["venue_id"]] = (d, wait, "Specialty Dining")
                    mean_prop = mean(props[g["guest_id"]] for g in candidates) or 1
                    for guest in candidates[:fulfilled]:
                        paid_probability = min(.95, PAID_DINING_SHARE * props[guest["guest_id"]] / mean_prop)
                        paid = random.random() < paid_probability
                        purchase(guest, random.choice(items), itinerary_day,
                                 hour=19, minute=random.randrange(60), wait=wait,
                                 price=None if paid else 0)
        self.surveys(sailing, guests, visits, spends)
        self.quality.transactions(transactions, sailing)
        for row in transactions:
            payload, batch = self.quality.batch(row, original_context)
            self.rows.emit("transactions", payload, batch=batch)

    def surveys(self, sailing, guests, visits, spends):
        sid = sailing["sailing_id"]
        e10, e11 = self.effects["E10"], self.effects["E11"]
        totals = [float(spends[g["guest_id"]]) for g in guests]
        average = mean(totals)
        spread = pstdev(totals) or 1
        rho = 0 if self.null else e10["recommendation_spend_correlation"]
        issue_gap = 0 if self.null else e11["issue_csat_decrement"]
        responses, ratings = [], []
        for guest in guests:
            gid = guest["guest_id"]
            random = rng(self.seed, "survey", sid, gid)
            # Response selection varies by booking segment and latent preference.
            response_rate = .32 if guest["cabin_category"] != "suite" else .4
            if random.random() >= response_rate:
                continue
            rid = ident("response", sid, gid)
            issue = False
            for venue_id, (rated_date, wait, center) in sorted(visits[gid].items()):
                probability = min(.65, .035 + max(0, wait - 5) * .012)
                has_issue = random.random() < probability
                issue |= has_issue
                severity = random.choice(["low", "medium", "high"]) if has_issue else "none"
                category = ("waiting" if wait > 10 else "service") if has_issue else None
                # Capacity disruption influences rating through actual wait evidence.
                wait_slope = self.effects["E9"]["csat_wait_slope"]
                wait_penalty = max(0, wait - 5) * wait_slope if center == "Specialty Dining" else 0
                rating = _bounded_score(
                    4.35 - wait_penalty - (.35 if has_issue else 0) + random.gauss(0, .45), 1, 5
                )
                ratings.append({
                    "response_id": rid, "venue_id": venue_id, "csat": rating,
                    "issue_category": category, "issue_severity": severity,
                    "rated_service_date": rated_date.isoformat(),
                })
            z = (float(spends[gid]) - average) / spread
            score = _bounded_score(
                7 + 1.9 * (rho * z + math.sqrt(1 - rho * rho) * random.gauss(0, 1)), 0, 10
            )
            csat = _bounded_score(
                4.25 - (issue_gap if issue else 0) + random.gauss(0, .55 if self.realistic else .4), 1, 5
            )
            responses.append({
                "response_id": rid, "guest_id": gid, "sailing_id": sid,
                "recommendation_score": score, "overall_csat": csat,
                "received_at": stamp(instant(sailing["debark_at"])),
            })
        self.quality.surveys(responses, sailing)
        for row in responses:
            self.emit("surveys", row)
        for row in ratings:
            self.emit("venue_ratings", row)


def generate_commercial(config, foundation):
    """Return re-iterable commercial rows; do not alter any foundation row."""
    simulation = Simulation(config, foundation)
    try:
        return simulation.run()
    except BaseException:
        simulation.rows.close()
        raise
