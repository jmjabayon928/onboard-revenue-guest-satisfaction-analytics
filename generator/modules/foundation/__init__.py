"""Canonical, pre-outcome population and operational source generation."""

from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP
from types import MappingProxyType

from generator.context import Rows, money, named_rng, utc_at
from generator.promotion_design import preflight

CENTERS = (
    "Bars", "Specialty Dining", "Spa", "Retail", "Shore Excursions", "Casino",
    "Photo", "Internet", "Beverage Packages",
)
ENTITIES = (
    "ships", "itineraries", "sailings", "itinerary_days", "guests", "guest_loyalty_history",
    "guest_sailings", "venues", "products", "venue_operational_events", "budget",
)
# Ex-ante dining plan: normal demand is uniform over 82–108% of slots,
# capped at available slots. Expected fulfilled utilization is about 93.77%;
# use a declared rounded planning assumption of 94%, independent of outcomes.
DINING_CAPACITY_SHARE = 0.18
DINING_PLANNED_UTILIZATION = Decimal("0.94")
DINING_PLANNED_PAID_SHARE = Decimal("0.52")
# Product prices/costs in cents, model, recognized share, planned daily rate per PCD.
# Dining's rate is derived from the independent planning assumptions below.
CATALOG = (
    ("bars", "Lounge", "Cocktail", 1000, 400, "owned", "1", 350),
    ("dining", "Specialty Grill", "Dinner reservation", 4500, 1400, "owned", "1", None),
    ("spa", "Ocean Spa", "Massage", 9500, 2800, "owned", "1", 300),
    ("retail", "Boutique", "Souvenir", 2800, 1200, "owned", "1", 190),
    ("excursions", "Excursion Desk", "Port tour", 8500, 0, "commission", "0.30", 180),
    ("casino", "Casino", "Net gaming", 2500, 300, "net_gaming", "1", 180),
    ("photo", "Photo Studio", "Portrait", 2500, 500, "owned", "1", 100),
    ("internet", "Connectivity Desk", "Internet pass", 1800, 400, "concession", "0.70", 100),
    ("packages", "Beverage Desk", "Beverage package", 5500, 2000, "owned", "1", 300),
)
TIERS = ("none", "bronze", "silver", "gold", "platinum")
ROUTES = {
    "caribbean": ("Caribbean", (None, None, "Cozumel", "George Town", None,
                               "Ocho Rios", None, None)),
    "bahamas": ("Bahamas", (None, "Nassau", "Freeport", None, None)),
    "alaska": ("Alaska", (None, None, "Juneau", "Skagway", "Ketchikan", None, None, None)),
}
DAY = timedelta(days=1)


def rounded(value):
    return int(Decimal(str(value)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def requested_count(size, rate):
    return min(size, rounded(Decimal(size) * Decimal(str(rate))))


def schedule(config):
    start, end, cutoff = (date.fromisoformat(config[key]) for key in
                          ("reporting_start", "reporting_end", "cutoff"))
    settings = config["itineraries"]
    ships = []
    itineraries = [
        {"itinerary_id": key, "region": region, "nights": len(ports) - 1}
        for key, (region, ports) in ROUTES.items() if settings[key]
    ]
    sailings, days = [], []
    for ship in sorted(config["ships"], key=lambda row: row["id"]):
        sid = ship["id"]
        ships.append({"ship_id": sid, "name": f"Aurelia {sid.title()}",
                      "lower_berths": ship["lower_berths"], "max_capacity": ship["max_capacity"]})
        embark = start - 2 * DAY
        ordinal = 0
        while embark <= end:
            ordinal += 1
            sailing_id = f"{sid}-{embark:%Y%m%d}"
            rng = named_rng(config["seed"], "schedule", sailing_id)
            alaska = (sid == "horizon" and settings["alaska"]
                      and embark.month in (5, 6, 7, 8, 9)
                      and (embark + 7 * DAY).month in (5, 6, 7, 8, 9))
            if alaska:
                route = "alaska"
            elif settings["caribbean"] and settings["bahamas"]:
                route = "bahamas" if ordinal % 3 == 0 else "caribbean"
            else:
                route = "caribbean" if settings["caribbean"] else "bahamas"
            ports = ROUTES[route][1]
            nights = len(ports) - 1
            debark = embark + nights * DAY
            offset = -480 if alaska else -240
            # A fictional fixed ship clock per itinerary; timestamps retain the actual offset.
            # Seasonal demand shifts occupancy within the approved bounds.
            low, high = settings["occupancy_min"], settings["occupancy_max"]
            fraction = rng.betavariate(5, 2) if embark.month in (6, 7, 8, 12) else rng.betavariate(2, 3)
            planned = max(1, min(ship["max_capacity"], rounded(
                ship["lower_berths"] * (low + (high - low) * fraction)
            )))
            if config["scale"] == "fixture":
                planned = min(planned, 12)
            completed = debark <= cutoff
            actual = max(1, planned - rounded(planned * rng.uniform(0, 0.025))) if completed else 0
            if completed and config["scale"] == "fixture":
                actual = max(1, planned - 2)
            sailings.append({
                "sailing_id": sailing_id, "ship_id": sid, "itinerary_id": route,
                "embark_date": embark.isoformat(), "debark_date": debark.isoformat(),
                "planned_guest_count": planned, "actual_guest_count": actual,
                "status": "completed" if completed else "scheduled",
                "embark_at": utc_at(embark, 16, offset), "debark_at": utc_at(debark, 8, offset),
            })
            for number, port in enumerate(ports):
                kind = ("embark" if number == 0 else "debark" if number == nights
                        else "port" if port else "sea")
                days.append({
                    "sailing_id": sailing_id, "operational_date": (embark + number * DAY).isoformat(),
                    "day_number": number, "day_type": kind, "port": port,
                    "local_utc_offset_minutes": offset, "eligible_cruise_day": number < nights,
                })
            embark = debark
    return ships, itineraries, sailings, days


def population(config, sailings):
    guests = Rows._builder()
    first_booking = {}
    first_embark = {}
    last_debark = {}
    completed_pool = []
    bookings = Rows._builder()
    # Global chronology prevents any repeat guest from overlapping across ships.
    for sailing in sorted(sailings, key=lambda row: (row["embark_at"], row["sailing_id"])):
        sid = sailing["sailing_id"]
        embark = date.fromisoformat(sailing["embark_date"])
        rng = named_rng(config["seed"], "booking-population", sid)
        planned = sailing["planned_guest_count"]
        actual = sailing["actual_guest_count"]
        repeat_count = min(rounded(planned * 0.16), len(completed_pool))
        # Draw a bounded sample rather than scanning the entire historical population.
        candidates = rng.sample(completed_pool, min(len(completed_pool), repeat_count * 4))
        repeats = []
        for guest_id in candidates:
            if last_debark[guest_id] <= sailing["embark_at"]:
                repeats.append(guest_id)
                if len(repeats) == repeat_count:
                    break
        selected = set(repeats)
        for index in range(planned):
            if index < len(repeats):
                guest_id = repeats[index]
            else:
                guest_id = f"G{len(guests) + 1:08d}"
                guests._append({
                    "guest_id": guest_id,
                    "age_band": rng.choices(("18-29", "30-44", "45-59", "60+"),
                                            (15, 30, 32, 23))[0],
                    "country_code": rng.choices(("US", "CA", "GB", "AU", "DE", "FR"),
                                                (55, 20, 12, 5, 4, 4))[0],
                })
            booking_date = (embark - timedelta(days=rng.randint(7, 240))).isoformat()
            status = ("booked" if sailing["status"] == "scheduled" else "sailed" if index < actual
                      else "cancelled" if index % 2 else "no_show")
            bookings._append({
                "guest_id": guest_id, "sailing_id": sid,
                "cabin_category": rng.choices(("interior", "oceanview", "balcony", "suite"),
                                              (26, 25, 42, 7))[0],
                "party_type": rng.choices(("solo", "couple", "family", "group"),
                                          (10, 48, 29, 13))[0],
                "booking_channel": rng.choices(("direct", "travel_agent", "online_agency"),
                                               (45, 35, 20))[0],
                "booking_date": booking_date,
                "eligible_from": sailing["embark_date"] if status == "sailed" else None,
                "eligible_to_exclusive": sailing["debark_date"] if status == "sailed" else None,
                "booking_status": status,
            })
            first_booking[guest_id] = min(first_booking.get(guest_id, booking_date), booking_date)
            if guest_id not in first_embark and status == "sailed":
                first_embark[guest_id] = sailing["embark_at"]
            # Include all occupied/booked intervals in repeat exclusion, even no-shows.
            last_debark[guest_id] = sailing["debark_at"]
            if status == "sailed" and guest_id not in selected:
                completed_pool.append(guest_id)
    # Q5 is valid canonical effective-dated history, not a structural defect.
    settings = config["quality"]["Q5"]
    eligible = sorted(first_embark)
    count = requested_count(len(guests), settings["rate"]) if settings["enabled"] else 0
    changes = set(named_rng(config["seed"], "Q5").sample(eligible, min(count, len(eligible))))
    history = Rows._builder()
    rng = named_rng(config["seed"], "loyalty-base")
    for guest in guests:
        gid = guest["guest_id"]
        tier = rng.choices(range(5), (36, 25, 19, 14, 6))[0]
        history._append({
            "loyalty_event_id": f"{gid}-L0", "guest_id": gid, "tier": TIERS[tier],
            "effective_from": utc_at(first_booking[gid], 0, 0),
        })
        if gid in changes:
            # Explicit exact-embarkation and in-sailing boundaries, unique instants.
            boundary = first_embark[gid]
            next_tier = tier + 1 if tier < 4 else tier - 1
            history._append({"loyalty_event_id": f"{gid}-L1", "guest_id": gid,
                            "tier": TIERS[next_tier], "effective_from": boundary})
            later = (datetime.fromisoformat(boundary.replace("Z", "+00:00")) + DAY)
            history._append({"loyalty_event_id": f"{gid}-L2", "guest_id": gid,
                            "tier": TIERS[tier], "effective_from": later.isoformat(
                                timespec="seconds").replace("+00:00", "Z")})
    return guests._seal(), history._seal(), bookings._seal()


def catalog(ships, start):
    venues, products = [], []
    for ship in ships:
        sid = ship["ship_id"]
        for center, (slug, name, product, price, cost, model, rate, _) in zip(CENTERS, CATALOG):
            vid = f"{sid}-{slug}"
            venues.append({"venue_id": vid, "ship_id": sid, "name": f"{ship['name']} {name}",
                           "revenue_center": center, "effective_from": start,
                           "effective_to_exclusive": None})
            products.append({"product_id": f"{vid}-01", "name": product, "revenue_center": center,
                             "venue_id": vid, "unit_price": money(price), "unit_cost": money(cost),
                             "commercial_model": model, "recognition_rate": rate,
                             "effective_from": start, "effective_to_exclusive": None})
    return venues, products


def operations(config, sailings, days, venues):
    by_sailing = {row["sailing_id"]: row for row in sailings}
    by_ship = defaultdict(list)
    for venue in venues:
        by_ship[venue["ship_id"]].append(venue)
    effect = config["effects"]["E9"]
    for day in days:
        sailing = by_sailing[day["sailing_id"]]
        if sailing["status"] != "completed":
            continue
        kind, stamp = day["day_type"], day["operational_date"]
        offset = day["local_utc_offset_minutes"]
        for venue in by_ship[sailing["ship_id"]]:
            center = venue["revenue_center"]
            if center == "Shore Excursions" and kind != "port":
                continue
            if kind == "debark" and center not in ("Retail", "Photo", "Bars"):
                continue
            start, end = (16, 22) if kind == "embark" else (6, 8) if kind == "debark" else (
                (18, 22) if center == "Specialty Dining" else (8, 22)
            )
            if center == "Shore Excursions":
                start, end = 9, 16
            eid = f"{sailing['sailing_id']}-{stamp}-{venue['venue_id']}"
            rng = named_rng(config["seed"], "operations", eid)
            fraction = {"Specialty Dining": DINING_CAPACITY_SHARE, "Spa": 0.12,
                        "Shore Excursions": 0.55}.get(center, 0.65)
            planned = max(1, rounded(sailing["planned_guest_count"] * fraction))
            disrupted = (sailing["ship_id"] == "horizon" and center == "Specialty Dining"
                         and stamp >= effect["start_date"] and config["variant"] != "null_effect")
            available = max(1, rounded(planned * effect["capacity_multiplier"])) if disrupted else planned
            requested = max(0, rounded(planned * rng.uniform(0.82, 1.08)))
            # Spa slots are independently planned; the commercial allocation
            # supplies actual requests/fulfillment, before any sale or refund.
            if center == "Spa":
                requested = 0
            utilization = requested / available
            wait = rng.uniform(1, 4)
            if disrupted:
                wait += effect["wait_minutes_per_utilization"] * utilization
            # Fulfilment is capacity-limited and declines with excess waiting, not a revenue target.
            conversion = max(0, 1 - effect["conversion_wait_slope"] * max(0, wait - 4))
            fulfilled = min(available, requested, rounded(requested * conversion))
            yield {
                "operation_event_id": eid, "venue_id": venue["venue_id"],
                "sailing_id": sailing["sailing_id"], "operational_date": stamp,
                "start_at": utc_at(stamp, start, offset), "end_at": utc_at(stamp, end, offset),
                "available_capacity": available, "planned_capacity": planned,
                "wait_minutes": f"{wait:.2f}", "disruption_code": "dining_capacity" if disrupted else None,
                "reservations_requested": requested, "reservations_fulfilled": fulfilled,
                "lost_reservations": requested - fulfilled,
            }


def budgets(config, sailings, days):
    """Independent pre-outcome monthly plan. Never receives sales or operational outcomes."""
    plans = {row["sailing_id"]: row for row in sailings}
    pcd = Counter()
    for day in days:
        if day["eligible_cruise_day"]:
            sailing = plans[day["sailing_id"]]
            pcd[(day["operational_date"][:7] + "-01", sailing["ship_id"])] += (
                sailing["planned_guest_count"]
            )
    for (month, ship), driver in sorted(pcd.items()):
        for center, entry in zip(CENTERS, CATALOG):
            rng = named_rng(config["seed"], "budget-plan", month, ship, center)
            variation = rng.uniform(0.97, 1.03)
            if center == "Specialty Dining":
                rate = (Decimal(str(DINING_CAPACITY_SHARE)) * DINING_PLANNED_UTILIZATION
                        * DINING_PLANNED_PAID_SHARE * entry[3])
                cents = rounded(driver * rate * Decimal(str(variation)))
            else:
                cents = rounded(driver * entry[-1] * variation)
            for version, kind, issue, amount in (
                ("approved-v1", "approved", date.fromisoformat(month) - timedelta(days=60), cents),
                ("forecast-v2", "revised_forecast", date.fromisoformat(month) - timedelta(days=7),
                 rounded(cents * rng.uniform(0.94, 1.06))),
            ):
                yield {"month": month, "ship_id": ship, "revenue_center": center,
                       "budget_version": version, "version_type": kind, "issue_date": issue.isoformat(),
                       "approved_amount": money(amount), "currency": "USD",
                       "allocation_driver": "planned_pcd"}


def generate_foundation(config):
    """Return the clean canonical population as eleven read-only, re-iterable collections."""
    ships, itineraries, sailings, days = schedule(config)
    venues, products = catalog(ships, min(row["embark_date"] for row in sailings))
    # Calendar-only check before constructing the full guest population.
    preflight(config, sailings, days, venues, products)
    guests, history, bookings = population(config, sailings)
    return MappingProxyType({
        "ships": Rows(ships), "itineraries": Rows(itineraries), "sailings": Rows(sailings),
        "itinerary_days": Rows(days), "guests": guests, "guest_loyalty_history": history,
        "guest_sailings": bookings, "venues": Rows(venues), "products": Rows(products),
        "venue_operational_events": Rows(operations(config, sailings, days, venues)),
        "budget": Rows(budgets(config, sailings, days)),
    })
