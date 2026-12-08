"""Atomic, full-rebuild loading of a verified source batch using PostgreSQL COPY."""

from pathlib import Path
from time import perf_counter

from ingestion.control import guarded_connection, git_identity, json_text, new_id, revoke_publication
from ingestion.manifest import DatasetError, entity_names, nullable_fields, schema_for, verified_dataset


def write_attempt(conn, run_id, target, directory, status, identity, *, manifest=None,
                  manifest_sha=None, evidence=None):
    manifest = manifest or {}
    conn.execute("""
        insert into control.load_runs
            (run_id, environment, status, dataset_path, manifest_sha256, config_sha256,
             cutoff, manifest, git_commit, git_tree, git_clean, evidence)
        values (%s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s, %s, %s::jsonb)
    """, (
        run_id, target.environment, status, str(directory), manifest_sha,
        manifest.get("config_sha256"), manifest.get("cutoff"),
        json_text(manifest) if manifest else None, identity["git_commit"],
        identity["git_tree"], identity["git_clean"], json_text(evidence or {}),
    ))


def ensure_raw_table(conn, entity):
    from psycopg import sql
    schema = schema_for(entity)
    nullable = set(nullable_fields(schema))
    fields = [
        sql.SQL("{} text{}").format(sql.Identifier(key),
                                    sql.SQL("") if key in nullable else sql.SQL(" not null"))
        for key in schema["required"]
    ]
    fields.append(sql.SQL("primary key (batch_id, source_row_number)"))
    table = sql.Identifier("raw", entity)
    conn.execute(sql.SQL("create table if not exists {} ({})").format(
        table, sql.SQL(", ").join(fields)
    ))
    existing = conn.execute("""
        select column_name, data_type, is_nullable
        from information_schema.columns
        where table_schema = 'raw' and table_name = %s
        order by ordinal_position
    """, (entity,)).fetchall()
    expected = [(key, "text", "YES" if key in nullable else "NO") for key in schema["required"]]
    if existing != expected:
        raise ValueError(f"Existing raw relation has an incompatible definition: {entity}")


def copy_entity(conn, entity, path):
    from psycopg import sql
    schema = schema_for(entity)
    columns = sql.SQL(", ").join(map(sql.Identifier, schema["required"]))
    nullable = nullable_fields(schema)
    force_null = (
        sql.SQL(", force_null ({})").format(sql.SQL(", ").join(map(sql.Identifier, nullable)))
        if nullable else sql.SQL("")
    )
    command = sql.SQL("copy {} ({}) from stdin with (format csv, header true, null ''{})").format(
        sql.Identifier("raw", entity), columns, force_null
    )
    with conn.cursor() as cursor, cursor.copy(command) as copy, path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            copy.write(block)
    return conn.execute(sql.SQL("select count(*) from {}").format(
        sql.Identifier("raw", entity)
    )).fetchone()[0]


def load_dataset(target, directory):
    """Validate before mutation; rollback raw replacement and active identity on failure."""
    directory = Path(directory).resolve()
    started = perf_counter()
    run_id = new_id()
    identity = git_identity()
    with guarded_connection(target) as (conn, _):
        manifest = None
        manifest_sha = None
        try:
            with verified_dataset(directory, target_scale=target.scale) as dataset:
                manifest = dataset.manifest
                manifest_sha = dataset.manifest_sha256
                from psycopg import sql
                with conn.transaction():
                    for entity in entity_names():
                        ensure_raw_table(conn, entity)
                    # Never cascade, drop a database or touch unlisted raw relations.
                    conn.execute(sql.SQL("truncate table {}").format(sql.SQL(", ").join(
                        sql.Identifier("raw", entity) for entity in entity_names()
                    )))
                    counts = {}
                    for entry in manifest["files"]:
                        entity = entry["entity"]
                        actual = copy_entity(conn, entity, dataset.snapshots[entity])
                        if actual != entry["row_count"]:
                            raise DatasetError("COPY row count mismatch", entity=entity,
                                               expected=entry["row_count"], observed=actual)
                        counts[entity] = actual
                    conn.execute("create index if not exists raw_transactions_event_id "
                                 "on raw.transactions (event_id)")
                    conn.execute("analyze raw.transactions")
                    revoke_publication(conn)
                    write_attempt(conn, run_id, target, directory, "loaded", identity,
                                  manifest=manifest, manifest_sha=manifest_sha,
                                  evidence={"row_counts": counts, "validated_files": manifest["files"],
                                            "load_seconds": perf_counter() - started})
                    conn.execute("""
                        insert into control.current_run (singleton, run_id, accepted_build_id)
                        values (true, %s, null)
                        on conflict (singleton) do update
                        set run_id = excluded.run_id, accepted_build_id = null
                    """, (run_id,))
                conn.commit()
        except DatasetError as exc:
            conn.rollback()
            evidence = {"rule_id": "Q14", "source": "manifest", "layer": "before_load",
                        "outcome": "rejected", "publication_blocking": True,
                        "affected_count": 1, "unresolved_count": 1,
                        "evidence_reference": run_id, **exc.evidence}
            write_attempt(conn, run_id, target, directory, "rejected", identity,
                          manifest=manifest, manifest_sha=exc.evidence.get("manifest_sha256",
                                                                         manifest_sha),
                          evidence=evidence)
            conn.commit()
            raise
        except Exception as exc:
            conn.rollback()
            write_attempt(conn, run_id, target, directory, "failed", identity,
                          manifest=manifest, manifest_sha=manifest_sha,
                          evidence={"reason": type(exc).__name__, "publication_blocking": True})
            conn.commit()
            raise
    return run_id
