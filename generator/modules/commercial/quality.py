"""Commercial defect injection after valid rows have been constructed."""
from datetime import timedelta
from decimal import Decimal

from generator.modules.commercial.common import MONEY_FIELDS, day, ident, instant, rng
from generator.modules.commercial.finance import linked_event, original_net


class Quality:
    def __init__(self, config):
        self.config = config["quality"]
        self.seed = config["seed"]
        self.evidence = {
            f"Q{i}": {"requested": 0, "achieved": 0, "affected_identities": []}
            for i in (1, 2, 3, 4, 6, 7, 8, 9, 12)
        }
        self._population = {}
        self._cents_batches = set()
        self._seen_batches = set()

    def choose(self, rule, rows, identity, rate_key="rate"):
        """Deterministic cumulative rounding; return sampled positions, no row removal."""
        settings = self.config[rule]
        previous = self._population.get(rule, 0)
        self._population[rule] = previous + len(rows)
        if not settings["enabled"]:
            return []
        rate = Decimal(str(settings[rate_key]))
        count = int(rate * (previous + len(rows)) + Decimal("0.5")) - int(
            rate * previous + Decimal("0.5")
        )
        self.evidence[rule]["requested"] += count
        return sorted(rng(self.seed, "quality:" + rule, identity).sample(range(len(rows)), count))

    def record(self, rule, identity, **details):
        evidence = self.evidence[rule]
        evidence["achieved"] += 1
        evidence["affected_identities"].append({"identity": identity, **details})

    def surveys(self, rows, sailing):
        identity = sailing["sailing_id"]
        for index in self.choose("Q4", rows, identity):
            row = rows[index]
            delay = rng(self.seed, "quality:late", row["response_id"]).randint(
                1, self.config["Q4"]["max_late_days"]
            )
            original = row["received_at"]
            row["received_at"] = (
                instant(sailing["debark_at"]) + timedelta(days=delay)
            ).isoformat().replace("+00:00", "Z")
            self.record("Q4", row["response_id"], original=original, delay_days=delay)
        for index in self.choose("Q9", rows, identity):
            row = rows[index]
            old = row["recommendation_score"]
            row["recommendation_score"] = 11
            self.record("Q9", row["response_id"], field="recommendation_score", original=old)

    def transactions(self, rows, sailing):
        identity = sailing["sailing_id"]
        sales = [r for r in rows if r["event_type"] == "sale"]
        linked = {r["original_sale_line_id"] for r in rows if r["original_sale_line_id"]}
        settings = self.config["Q2"]
        e = self.evidence["Q2"]
        requested = e.setdefault("requested_random", {"void": 0, "refund": 0})
        achieved = e.setdefault("achieved_random", {"void": 0, "refund": 0})
        e.setdefault("mandatory_service_reversals", 0)
        if settings["enabled"]:
            delivered = sum(r["service_status"] == "delivered" for r in sales)
            previous = self._population.get("Q2", 0)
            self._population["Q2"] = previous + delivered
            for kind, rate in (("void", settings["rate"]), ("refund", settings["refund_rate"])):
                fraction = Decimal(str(rate))
                count = int(fraction * (previous + delivered) + Decimal(".5")) - int(
                    fraction * previous + Decimal(".5")
                )
                requested[kind] += count
                e["requested"] += count
        for row in rows:
            if row["event_type"] in ("void", "refund"):
                if row["reason_code"] == "never_delivered":
                    e["mandatory_service_reversals"] += 1
                else:
                    achieved[row["event_type"]] += 1
                self.record("Q2", row["event_id"], kind=row["event_type"],
                            original_sale_line_id=row["original_sale_line_id"],
                            reason=row["reason_code"])
        for rule, field in (("Q3", "venue_id"), ("Q7", "guest_id"), ("Q8", "service_date")):
            for index in self.choose(rule, sales, identity):
                row = sales[index]
                old = row[field]
                if rule == "Q3":
                    row[field] = None
                elif rule == "Q7":
                    row[field] = ident("orphan", row["event_id"])
                else:
                    row[field] = (day(sailing["debark_date"]) + timedelta(days=31)).isoformat()
                self.record(rule, row["event_id"], field=field, original=old)
        invalid = self.config["Q12"]
        if invalid["enabled"]:
            self.evidence["Q12"]["requested"] = invalid["count"]
            remaining = invalid["count"] - self.evidence["Q12"]["achieved"]
            candidates = [
                r for r in sales if r["sale_line_id"] not in linked
                and r["service_status"] == "delivered" and original_net(r) > 0
            ]
            for original in candidates[:remaining]:
                row = linked_event(
                    original, "refund", instant(original["service_status_at"]) + timedelta(days=1),
                    refund=original_net(original) + Decimal("0.01"),
                    reason="deliberate_over_refund_fixture",
                )
                rows.append(row)
                self.record("Q12", row["event_id"], original_sale_line_id=original["sale_line_id"])
        duplicates = []
        for index in self.choose("Q1", rows, identity):
            row = dict(rows[index])
            duplicates.append(row)
            self.record("Q1", row["event_id"])
        rows.extend(duplicates)

    def batch(self, row, original_context):
        """Use original venue/month to retain a single corroborated batch boundary."""
        original = original_context.get(row["original_sale_line_id"] or row["sale_line_id"])
        venue, month = original or (row["venue_id"], row["service_date"][:7])
        batch = ident("commercial-tx", venue, month)
        if batch not in self._seen_batches:
            self._seen_batches.add(batch)
            settings = self.config["Q6"]
            if settings["enabled"]:
                self.evidence["Q6"]["requested"] = settings["count"]
                if len(self._cents_batches) < settings["count"]:
                    self._cents_batches.add(batch)
                    self.record("Q6", batch, venue=venue, month=month)
        if batch in self._cents_batches:
            evidence = self.evidence["Q6"]
            evidence["affected_row_count"] = evidence.get("affected_row_count", 0) + 1
            evidence.setdefault("affected_event_ids", []).append(row["event_id"])
            row = dict(row)
            for field in MONEY_FIELDS:
                if row[field] is not None:
                    row[field] = str(int(Decimal(row[field]) * 100))
            row["money_unit"] = "cents"
        return row, batch
