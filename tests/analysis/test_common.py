import json
from decimal import Decimal

import pandas as pd
import pytest

from analysis.common import Context, read_frame, validate_metadata, write_results


def receipt():
    return dict(environment="ci-small", status="accepted",
                run_id="00000000-0000-0000-0000-000000000001",
                build_id="00000000-0000-0000-0000-000000000002",
                cutoff="2025-12-31", manifest_sha256="a" * 64,
                warehouse_git_commit="b" * 40, warehouse_git_tree="c" * 40)


@pytest.mark.parametrize("key,value", [
    ("status", "failed"), ("environment", "release-full"),
    ("manifest_sha256", "invalid"), ("cutoff", "2025-99-99"),
    ("build_id", "../bad"),
])
def test_invalid_metadata(key, value):
    with pytest.raises(ValueError):
        validate_metadata(receipt() | {key: value}, "ci-small")


def test_export_identity_and_decimal(tmp_path):
    meta = validate_metadata(receipt(), "ci-small")
    context = Context("ci-small", "db", 55432, tmp_path, meta,
                      tmp_path, "d" * 40, "e" * 40, "private")
    frame = pd.DataFrame({"value": [Decimal("4.50"), None]})
    path = write_results(frame, "n01_example", context=context)
    result = json.loads(path.with_suffix(".json").read_text())
    assert result["rows"][0]["value"] == "4.50"
    assert result["rows"][1]["value"] is None
    assert result["identity"]["warehouse_git_commit"] == "b" * 40
    assert result["identity"]["notebook_git_commit"] == "d" * 40
    assert "private" not in path.read_text()
    with pytest.raises(ValueError):
        write_results(frame, "../bad", context=context)


@pytest.mark.parametrize("sql", ["delete from marts.fct_guest_sailing",
                                 "select 1; delete from marts.fct_guest_sailing",
                                 "set transaction read write"])
def test_read_frame_rejects_non_select_or_multiple_statements(sql):
    with pytest.raises(ValueError):
        read_frame(sql, context=None)


def test_read_frame_keeps_decimal_and_checks_role(monkeypatch, tmp_path):
    from types import SimpleNamespace

    from analysis import common

    meta = receipt()
    context = Context("ci-small", "db", 55432, tmp_path, meta, tmp_path,
                      "d" * 40, "e" * 40, "private")

    class Cursor:
        description = [SimpleNamespace(name="amount")]

        def fetchone(self):
            return ("db", "aurelia_bi", 160000, "on")

        def fetchall(self):
            return [(Decimal("4.50"),), (None,)]

    class Connection:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def execute(self, sql, params=None, **kwargs):
            if "foundation_environment" in sql:
                return SimpleNamespace(fetchall=lambda: [("ci-small",)])
            if sql.startswith("select current_database"):
                return Cursor()
            assert params == ("key",)
            assert kwargs == {"prepare": True}
            return Cursor()

    monkeypatch.setattr(common, "_connect", lambda context: Connection())
    frame = read_frame("select amount from marts.example where key = %s", ("key",),
                       context=context)
    assert frame.amount.iloc[0] == Decimal("4.50")
    assert frame.amount.iloc[1] is None
