"""Stable random streams, typed date helpers and bounded-memory row storage."""
from collections import defaultdict
from collections.abc import Iterable, Mapping
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import json
from pathlib import Path
import random
from tempfile import TemporaryDirectory

CENT = Decimal("0.01")
ZERO = Decimal("0.00")
ENTITIES = (
    "transactions", "campaigns", "promotions", "promotion_instances",
    "promotion_eligibility", "experiment_assignments", "campaign_exposures",
    "promotion_redemptions", "campaign_costs", "surveys", "venue_ratings",
)
MONEY_FIELDS = (
    "unit_price", "discount_amount", "tax_amount", "unit_cost",
    "other_variable_cost", "booking_value", "refund_amount", "net_adjustment",
    "cogs_delta",
)


def money(value):
    return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)


def amount(value):
    return format(money(value), ".2f")


def rng(seed, stream, *identity):
    payload = json.dumps([seed, stream, *identity], separators=(",", ":"), ensure_ascii=True)
    return random.Random(int.from_bytes(hashlib.sha256(payload.encode()).digest(), "big"))


def ident(prefix, *parts):
    payload = json.dumps(parts, separators=(",", ":"), ensure_ascii=True)
    return prefix + "-" + hashlib.sha256(payload.encode()).hexdigest()[:24]


def day(value):
    return value if isinstance(value, date) and not isinstance(value, datetime) else date.fromisoformat(str(value))


def instant(value):
    if isinstance(value, datetime):
        result = value
    else:
        result = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if result.tzinfo is None:
        raise ValueError("Foundation timestamps must contain a UTC offset")
    return result.astimezone(timezone.utc)


def stamp(value):
    return instant(value).isoformat().replace("+00:00", "Z")


def local_at(value, hour, minute=0, offset=0):
    zone = timezone(timedelta(minutes=int(offset)))
    return datetime.combine(day(value), time(hour, minute), tzinfo=zone).astimezone(timezone.utc)


def groups(rows, *keys):
    result = defaultdict(list)
    for row in rows:
        key = tuple(row[k] for k in keys)
        result[key[0] if len(key) == 1 else key].append(row)
    return result


class RowFile(Iterable):
    """Read fresh rows on each iteration; own the backing temporary directory."""

    def __init__(self, owner, path):
        self._owner = owner
        self.path = path

    def __iter__(self):
        with self.path.open(encoding="utf-8") as handle:
            for line in handle:
                yield json.loads(line)


class CommercialRows(Mapping):
    """Exactly 11 source keys; quality evidence is metadata, not a source entity."""

    def __init__(self):
        self._owner = TemporaryDirectory(prefix="commercial-")
        self._paths = {name: Path(self._owner.name) / (name + ".jsonl") for name in ENTITIES}
        self._handles = {
            name: path.open("w", encoding="utf-8", newline="\n")
            for name, path in self._paths.items()
        }
        self.counts = dict.fromkeys(ENTITIES, 0)
        self.quality_evidence = {}

    def emit(self, name, row, batch=None):
        self.counts[name] += 1
        payload = dict(row)
        payload.update(
            source_system="synthetic_commercial",
            batch_id=batch or ("commercial-" + name),
            source_row_number=self.counts[name],
            schema_version="1.0",
        )
        self._handles[name].write(json.dumps(payload, separators=(",", ":"), ensure_ascii=True) + "\n")

    def finish(self):
        for handle in self._handles.values():
            if not handle.closed:
                handle.close()
        return self

    def close(self):
        self.finish()
        self._owner.cleanup()

    def __iter__(self):
        return iter(ENTITIES)

    def __len__(self):
        return len(ENTITIES)

    def __getitem__(self, name):
        return RowFile(self._owner, self._paths[name])


def eligible(guest, operational_date, *, debark=False):
    if guest["booking_status"] != "sailed":
        return False
    start, end = guest.get("eligible_from"), guest.get("eligible_to_exclusive")
    if start is None or end is None:
        return False
    d = day(operational_date)
    return day(start) <= d and (d <= day(end) if debark else d < day(end))


def season(d):
    d = day(d)
    return d.month in (6, 7, 8) or (d.month == 12 and d.day >= 20) or (
        d.month == 1 and d.day <= 3
    )
