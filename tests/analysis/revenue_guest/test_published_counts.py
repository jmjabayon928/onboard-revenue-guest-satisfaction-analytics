"""Focused compatibility tests for the explicitly bounded published-mart inventory."""

import re

import pandas as pd
import pytest

from analysis.revenue_guest import queries

APPROVED_OPTIONAL = (
    "mart_financial_recognition_vintage",
    "mart_promotion_measurement",
)


@pytest.mark.parametrize("present", [(False, False), (True, False), (False, True), (True, True)])
def test_published_counts_includes_only_present_approved_relations(monkeypatch, present):
    context = object()
    calls = []

    def read(sql, params=None, *, context):
        calls.append((sql, params, context))
        if len(calls) == 1:
            return pd.DataFrame([present], columns=["vintage_present", "measurement_present"])
        names = re.findall(r"from marts\.(\w+)", sql)
        return pd.DataFrame({"relation": names, "row_count": [0] * len(names)})

    monkeypatch.setattr(queries, "read_frame", read)
    result = queries.published_counts(context)
    assert len(queries.PUBLISHED) == 39
    assert len(set(queries.PUBLISHED)) == 39
    assert queries.OPTIONAL_PUBLISHED == APPROVED_OPTIONAL
    assert result.relation.tolist() == list(queries.PUBLISHED) + [
        relation for relation, exists in zip(APPROVED_OPTIONAL, present, strict=True) if exists
    ]
    assert len(result) == 39 + sum(present)
    assert result.row_count.eq(0).all()
    assert len(calls) == 2
    assert calls[0][0] == (
        "select pg_catalog.to_regclass(%s) is not null as vintage_present, "
        "pg_catalog.to_regclass(%s) is not null as measurement_present"
    )
    assert calls[0][1] == tuple(f"marts.{relation}" for relation in APPROVED_OPTIONAL)
    assert calls[1][1] is None
    assert all(call[2] is context for call in calls)
    assert calls[1][0].count("count(*)") == len(result)


@pytest.mark.parametrize("message", ["required relation missing", "optional permission denied"])
def test_published_counts_propagates_count_failure(monkeypatch, message):
    def read(sql, params=None, *, context):
        if params is not None:
            return pd.DataFrame([[True, True]])
        raise RuntimeError(message)

    monkeypatch.setattr(queries, "read_frame", read)
    with pytest.raises(RuntimeError, match=message):
        queries.published_counts(object())
