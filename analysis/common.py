"""Shared read-only notebook access and reproducible local exports."""

import json
import os
import re
import subprocess
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from pathlib import Path
from uuid import UUID

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
TARGETS = {
    "ci-small": ("aurelia-ci-small", "aurelia_ci_small", 55432, "small"),
    "release-full": ("aurelia-release-full", "aurelia_release_full", 55433, "full"),
}
IDENTITY = ("environment", "run_id", "build_id", "cutoff", "manifest_sha256",
            "warehouse_git_commit", "warehouse_git_tree")
HEX = re.compile(r"[0-9a-f]{40}")
SHA256 = re.compile(r"[0-9a-f]{64}")


@dataclass(frozen=True)
class Context:
    environment: str
    database: str
    port: int
    warehouse_root: Path
    metadata: dict
    output_dir: Path
    notebook_git_commit: str
    notebook_git_tree: str
    password: str = field(repr=False)
    notebook_git_clean: bool = True


def _absolute(name):
    path = Path(os.environ[name])
    if not path.is_absolute():
        raise ValueError(f"{name} must be absolute")
    return path.resolve(strict=True)


def validate_metadata(data, environment):
    """Validate the owner's accepted-build receipt; never infer acceptance."""
    if data.get("environment") != environment or data.get("status") != "accepted":
        raise ValueError("Metadata must describe an accepted build for this environment")
    for key in ("run_id", "build_id"):
        if str(UUID(data[key])) != data[key]:
            raise ValueError(f"Noncanonical {key}")
    for key in ("warehouse_git_commit", "warehouse_git_tree"):
        if not HEX.fullmatch(data[key]):
            raise ValueError(f"Invalid {key}")
    if not SHA256.fullmatch(data["manifest_sha256"]):
        raise ValueError("Invalid manifest digest")
    cutoff = date.fromisoformat(data["cutoff"])
    if cutoff.isoformat() != data["cutoff"]:
        raise ValueError("Cutoff must be an ISO calendar date")
    return data


def _git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


def _connect(context):
    import psycopg

    return psycopg.connect(
        host="127.0.0.1", hostaddr="127.0.0.1", port=context.port,
        dbname=context.database, user="aurelia_bi", password=context.password,
        connect_timeout=5, sslmode="disable",
        options="-c search_path=pg_catalog -c default_transaction_read_only=on",
    )


def _check(conn, context):
    row = conn.execute(
        "select current_database(), current_user, "
        "current_setting('server_version_num')::integer, "
        "current_setting('transaction_read_only')"
    ).fetchone()
    if (row[:2] != (context.database, "aurelia_bi")
            or not 160000 <= row[2] < 170000 or row[3] != "on"):
        raise ValueError("Unexpected database, role, version or transaction mode")
    marker = conn.execute("select environment from marts.foundation_environment").fetchall()
    if marker != [(context.environment,)]:
        raise ValueError("Unexpected warehouse environment marker")


def load_context():
    """Open the accepted local warehouse selected by the three environment variables."""
    environment = os.environ["AURELIA_ANALYSIS_ENVIRONMENT"]
    if environment not in TARGETS:
        raise ValueError("Unsupported analysis environment")
    root = _absolute("AURELIA_ANALYSIS_WAREHOUSE_ROOT")
    metadata_path = _absolute("AURELIA_ANALYSIS_METADATA")
    project, database, port, scale = TARGETS[environment]
    expected = dict(environment=environment, project=project, database=database,
                    port=port, scale=scale)
    config_path = root / "config" / "environments" / f"{environment}.json"
    if json.loads(config_path.read_text(encoding="utf-8")) != expected:
        raise ValueError("Unsafe environment configuration")
    metadata = validate_metadata(json.loads(metadata_path.read_text(encoding="utf-8")),
                                 environment)
    secret_path = root / ".secrets" / f"{environment}.json"
    password = json.loads(secret_path.read_text(encoding="utf-8"))["bi"]
    if not isinstance(password, str) or len(password) < 32:
        raise ValueError("Invalid BI credential")
    output = ROOT / "analysis" / "outputs" / "local" / metadata["build_id"]
    context = Context(environment, database, port, root, metadata, output,
                      _git("rev-parse", "HEAD"), _git("rev-parse", "HEAD^{tree}"), password,
                      not _git("status", "--porcelain", "--untracked-files=all"))
    with _connect(context) as conn:
        _check(conn, context)
    return context


def read_frame(sql, params=None, *, context):
    """Execute one read-only SELECT using BI grants; retain PostgreSQL Decimal values."""
    statement = sql.strip().removesuffix(";").strip()
    if ";" in statement or not re.match(r"^(select|with)\b", statement, re.I):
        raise ValueError("Expected one SELECT or SELECT CTE")
    # PostgreSQL is the authority on accessible objects. No raw/staging/control grants.
    with _connect(context) as conn:
        _check(conn, context)
        cursor = conn.execute(statement, params, prepare=True)
        columns = [column.name for column in cursor.description]
        rows = cursor.fetchall()
    # dtype=object preserves Decimal and integer/NULL without implicit float coercion.
    return pd.DataFrame(rows, columns=columns, dtype=object)


def _json_value(value):
    if isinstance(value, Decimal):
        return str(value)
    if hasattr(value, "isoformat"):
        return value.isoformat()
    if hasattr(value, "item"):
        return value.item()
    raise TypeError(f"Unsupported export value: {type(value).__name__}")


def write_results(frame, name, *, context):
    """Write a CSV and JSON companion with source and implementation identities."""
    if not re.fullmatch(r"[a-z][a-z0-9_]{0,100}", name):
        raise ValueError("Invalid result name")
    identity = {key: context.metadata[key] for key in IDENTITY}
    identity.update(notebook_git_commit=context.notebook_git_commit,
                    notebook_git_tree=context.notebook_git_tree,
                    notebook_git_clean=context.notebook_git_clean)
    if set(frame.columns) & set(identity):
        raise ValueError("Reserved provenance column")
    result = frame.assign(**identity)
    folder = context.output_dir
    folder.mkdir(parents=True, exist_ok=True)
    csv_path, json_path = folder / f"{name}.csv", folder / f"{name}.json"
    result.to_csv(csv_path, index=False)
    records = result.astype(object).where(pd.notna(result), None).to_dict("records")
    json_path.write_text(json.dumps({"identity": identity, "columns": list(result.columns),
                                     "rows": records},
                                    default=_json_value, allow_nan=False, indent=2),
                         encoding="utf-8")
    return csv_path
