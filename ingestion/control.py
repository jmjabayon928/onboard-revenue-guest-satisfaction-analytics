"""Guarded warehouse run control and explicit BI publication boundary."""

import json
import subprocess
import uuid
from contextlib import contextmanager

from scripts.database import assert_identity, connect
from scripts.environments import ROOT, credentials, inspect_resources, validate_target

LOCK_KEY = 814726513
SUPPORTING_MARTS = (
    "mart_venue_labels", "mart_product_labels", "mart_promotion_labels",
    "mart_sailing_day_context", "mart_venue_operations", "mart_financial_posting_daily",
    "mart_budget_reconciliation", "mart_warehouse_quality",
    "mart_promotion_assignment_observations", "mart_promotion_comparison_status",
    "mart_financial_recognition_vintage", "mart_promotion_measurement",
)
CONTROL_DDL = """
create table if not exists control.load_runs (
    run_id uuid primary key,
    environment text not null,
    status text not null check (status in ('loaded', 'rejected', 'failed')),
    attempted_at timestamptz not null default clock_timestamp(),
    dataset_path text not null,
    manifest_sha256 text,
    config_sha256 text,
    cutoff date,
    manifest jsonb,
    git_commit text not null,
    git_tree text not null,
    git_clean boolean not null,
    evidence jsonb not null
);
create table if not exists control.current_run (
    singleton boolean primary key default true check (singleton),
    run_id uuid not null references control.load_runs(run_id),
    accepted_build_id uuid
);
create table if not exists control.build_runs (
    build_id uuid primary key,
    run_id uuid not null references control.load_runs(run_id),
    status text not null check (status in ('running', 'accepted', 'failed', 'staging_only')),
    started_at timestamptz not null default clock_timestamp(),
    finished_at timestamptz,
    git_commit text not null,
    git_tree text not null,
    evidence jsonb not null default '{}'::jsonb
);
create table if not exists control.quality_evidence (
    run_id uuid not null references control.load_runs(run_id),
    build_id uuid not null references control.build_runs(build_id),
    rule_id text not null,
    source text not null,
    layer text not null,
    batch_id text not null,
    source_row_number integer not null,
    outcome text not null check (outcome in ('corrected', 'quarantined', 'rejected', 'failed')),
    affected_count integer not null default 1,
    expected_injected_count integer,
    evidence_reference text not null,
    reason text not null,
    publication_blocking boolean not null,
    unresolved_count integer not null,
    included boolean not null,
    business_identity jsonb not null,
    details jsonb not null,
    primary key (build_id, source, batch_id, source_row_number, rule_id)
);
create table if not exists control.staging_counts (
    build_id uuid not null references control.build_runs(build_id),
    source text not null,
    raw_count bigint not null,
    included_count bigint not null,
    excluded_count bigint not null,
    corrected_included_count bigint not null,
    primary key (build_id, source)
);
create or replace view control.quality_summary as
select run_id, build_id, rule_id, source, layer, outcome, reason,
       publication_blocking, sum(affected_count) as affected_count,
       sum(unresolved_count) as unresolved_count
from control.quality_evidence
group by run_id, build_id, rule_id, source, layer, outcome, reason, publication_blocking;
create or replace view control.pipeline_run as
select l.run_id, l.environment, l.manifest_sha256, l.config_sha256, l.cutoff,
    l.git_commit as load_git_commit, l.git_tree as load_git_tree, l.attempted_at,
    l.status as load_status, l.evidence as load_evidence, b.build_id,
    b.git_commit, b.git_tree, b.status as build_status, b.started_at, b.finished_at,
    b.evidence as build_evidence,
    coalesce(c.run_id = l.run_id, false) as is_current,
    coalesce(c.accepted_build_id = b.build_id, false) as is_current_accepted
from control.load_runs l
left join control.build_runs b on b.run_id = l.run_id
left join control.current_run c on c.run_id = l.run_id;
create or replace view control.data_quality_result as
select run_id, build_id, rule_id, source, layer, batch_id, outcome, affected_count,
    expected_injected_count, evidence_reference, reason, publication_blocking, unresolved_count
from control.quality_evidence
union all
select run_id, null::uuid, 'Q14', coalesce(evidence->>'entity', 'manifest'),
    'before_load', coalesce(manifest_sha256, run_id::text), 'rejected', 1, null::integer,
    run_id::text, evidence->>'reason', true, 1
from control.load_runs where status = 'rejected';
"""


def new_id():
    return str(uuid.uuid4())


def git_identity():
    def git(*args):
        return subprocess.run(["git", *args], cwd=ROOT, check=True, text=True,
                              capture_output=True).stdout.strip()
    return {
        "git_commit": git("rev-parse", "HEAD"),
        "git_tree": git("rev-parse", "HEAD^{tree}"),
        "git_clean": not git("status", "--porcelain", "--untracked-files=all"),
    }


def json_text(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True)


@contextmanager
def guarded_connection(target):
    """Only the existing, owned Compose target and routine pipeline role."""
    validate_target(target)
    if not inspect_resources(target):
        raise ValueError("Selected local environment has not been set up")
    passwords = credentials(target)
    with connect(target, passwords, "pipeline") as conn:
        assert_identity(conn, target)
        if conn.execute("select current_user").fetchone()[0] != "aurelia_pipeline":
            raise ValueError("Warehouse operation requires the pipeline role")
        locked = conn.execute("select pg_try_advisory_lock(%s)", (LOCK_KEY,)).fetchone()[0]
        if not locked:
            raise ValueError("Another load or build owns the selected environment")
        try:
            conn.execute("set timezone to 'UTC'")
            conn.execute(CONTROL_DDL)
            conn.commit()
            yield conn, passwords
        finally:
            # Rollback aborted transactions before releasing the session lock.
            conn.rollback()
            conn.execute("select pg_advisory_unlock(%s)", (LOCK_KEY,))
            conn.commit()


def revoke_publication(conn):
    from psycopg import sql
    rows = conn.execute("""
        select c.relname
        from pg_class c join pg_namespace n on n.oid = c.relnamespace
        where n.nspname = 'marts' and c.relkind in ('r', 'p', 'v', 'm', 'f')
          and pg_get_userbyid(c.relowner) = current_user
          and c.relname <> 'foundation_environment'
    """).fetchall()
    for (name,) in rows:
        conn.execute(sql.SQL("revoke all on {} from aurelia_bi, public").format(
            sql.Identifier("marts", name)
        ))


def published_relations():
    contract = json.loads((ROOT / "config/contracts/warehouse.json").read_text(encoding="utf-8"))
    facts = tuple(contract["facts"])
    dimensions = tuple("dim_" + name for name in contract["dimensions"])
    return facts + dimensions + ("mart_bi_pcd_aggregate",) + SUPPORTING_MARTS


def grant_publication(conn):
    """No wildcard grant: only explicitly contracted marts, all of which must exist."""
    from psycopg import sql
    for name in published_relations():
        found = conn.execute("""
            select 1 from pg_class c join pg_namespace n on n.oid = c.relnamespace
            where n.nspname = 'marts' and c.relname = %s
              and c.relkind in ('r', 'p', 'v', 'm')
              and pg_get_userbyid(c.relowner) = current_user
        """, (name,)).fetchone()
        if found is None:
            raise ValueError(f"Required published relation missing: {name}")
        conn.execute(sql.SQL("grant select on {} to aurelia_bi").format(
            sql.Identifier("marts", name)
        ))


def assert_publication_grants(conn):
    granted = conn.execute("""
        select c.relname from pg_class c join pg_namespace n on n.oid = c.relnamespace
        where n.nspname = 'marts' and c.relkind in ('r', 'p', 'v', 'm', 'f')
          and has_table_privilege('aurelia_bi', c.oid, 'SELECT')
    """).fetchall()
    if {name for (name,) in granted} != set(published_relations()) | {"foundation_environment"}:
        raise ValueError("BI publication grants differ from the approved allowlist")
    if conn.execute("""
        select count(*) from pg_namespace
        where (nspname in ('raw','staging','intermediate','control','foundation')
               and has_schema_privilege('aurelia_bi', oid, 'USAGE'))
           or (nspname = 'marts' and has_schema_privilege('aurelia_bi', oid, 'CREATE'))
    """).fetchone()[0]:
        raise ValueError("BI has access to an unpublished schema or schema creation")
    if conn.execute("""
        select count(*) from pg_class c join pg_namespace n on n.oid = c.relnamespace
        where n.nspname = 'marts' and c.relkind in ('r','p','v','m','f')
          and has_table_privilege('aurelia_bi', c.oid, 'INSERT, UPDATE, DELETE, TRUNCATE')
    """).fetchone()[0]:
        raise ValueError("BI has write privileges on a mart")
