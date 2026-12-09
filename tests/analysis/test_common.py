import json
from decimal import Decimal

import pandas as pd
import pytest

from analysis.common import Context, validate_metadata, write_results


def receipt():
    return dict(environment="ci-small", status="accepted",
                run_id="00000000-0000-0000-0000-000000000001",
                build_id="00000000-0000-0000-0000-000000000002",
                cutoff="2025-12-31T23:59:59+00:00", manifest_sha256="a" * 64,
                warehouse_git_commit="b" * 40, warehouse_git_tree="c" * 40)


@pytest.mark.parametrize("key,value", [
    ("status", "failed"), ("environment", "release-full"),
    ("manifest_sha256", "invalid"), ("cutoff", "2025-12-31"),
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
