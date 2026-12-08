"""Deterministic generator primitives shared by population and commercial modules."""

import hashlib
import json
import random
from collections.abc import Sequence
from datetime import UTC, date, datetime, time, timedelta, timezone
from types import MappingProxyType


def canonical_json(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False).encode("utf-8")


def config_hash(config):
    return hashlib.sha256(canonical_json(config)).hexdigest()


def named_rng(seed, stream, *keys):
    """A fresh, independent stream; stable across processes and invocation order."""
    digest = hashlib.sha256(canonical_json([seed, stream, *keys])).digest()
    return random.Random(int.from_bytes(digest, "big"))


def money(cents):
    sign = "-" if cents < 0 else ""
    dollars, remainder = divmod(abs(cents), 100)
    return f"{sign}{dollars}.{remainder:02d}"


def utc_at(day, hour, offset, minute=0):
    if isinstance(day, str):
        day = date.fromisoformat(day)
    return datetime.combine(day, time(hour, minute), timezone(timedelta(minutes=offset))).astimezone(
        UTC
    ).isoformat(timespec="seconds").replace("+00:00", "Z")


def guest_preferences(config, guest_id):
    """Latent pre-outcome traits, not extra raw source columns."""
    rng = named_rng(config["seed"], "guest-preferences", guest_id)
    return MappingProxyType({
        "zero_spend": rng.random() < 0.08,
        "spend_propensity": min(3.0, max(0.25, rng.lognormvariate(-0.15, 0.5))),
        "dining_preference": rng.random(),
        "spa_preference": rng.random(),
        "photo_preference": rng.random(),
    })


class Rows(Sequence):
    """Compact, immutable, re-iterable rows in stable producer order."""

    def __init__(self, rows=()):
        self._fields = ()
        self._values = []
        for row in rows:
            self._append(row)
        self._seal()

    @classmethod
    def _builder(cls):
        instance = cls()
        instance._values = []
        return instance

    def _append(self, row):
        if not self._fields:
            self._fields = tuple(row)
        if set(row) != set(self._fields):
            raise ValueError("Inconsistent row shape")
        self._values.append(tuple(row[key] for key in self._fields))

    def _seal(self):
        self._values = tuple(self._values)
        return self

    def __len__(self):
        return len(self._values)

    def __getitem__(self, index):
        if isinstance(index, slice):
            return tuple(MappingProxyType(dict(zip(self._fields, values)))
                         for values in self._values[index])
        return MappingProxyType(dict(zip(self._fields, self._values[index])))

    def __iter__(self):
        for values in self._values:
            yield MappingProxyType(dict(zip(self._fields, values)))
