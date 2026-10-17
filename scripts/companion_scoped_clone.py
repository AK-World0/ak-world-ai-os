"""Tenant-scoped relational staging copy. Source uses enforced read-only snapshots."""
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os

from sqlalchemy import MetaData, and_, create_engine, exists, func, or_, select, text, tuple_
from sqlalchemy.pool import NullPool

DEST_DATABASE = "ak_companion_ed0db86"
DEST_ROLE = "ak_companion_stage"
GUARD_TABLE = "_ak_companion_staging_guard"
ROW_LIMIT = 200000

class CopyRefused(ValueError):
    pass

@contextmanager
def source_snapshot(engine):
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
        connection.exec_driver_sql("BEGIN TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        try:
            connection.exec_driver_sql("SET LOCAL statement_timeout = '20s'")
            connection.exec_driver_sql("SET LOCAL lock_timeout = '2s'")
            if connection.scalar(text("SELECT current_setting('transaction_read_only')")) != "on":
                raise CopyRefused("Source read-only transaction not enforced")
            yield connection
        finally:
            connection.exec_driver_sql("ROLLBACK")

def collect_rows(connection, tenant, owner):
    metadata = MetaData()
    metadata.reflect(bind=connection, schema="public")
    tables = {table.name: table for table in metadata.tables.values()}
    required = {"tenants", "users", "executive_devices", "device_credentials"}
    if not required.issubset(tables):
        raise CopyRefused("Pairing schema unavailable")
    selected = {name: {} for name in tables if name not in ("alembic_version", GUARD_TABLE)}
    count = 0
    def add(table, values):
        nonlocal count
        name = table.name
        if name not in selected:
            raise CopyRefused("Unexpected schema dependency")
        if "tenant_id" in values and values["tenant_id"] not in (tenant, None):
            raise CopyRefused("Cross-workspace foreign key refused")
        if name == "tenants" and values["id"] != tenant:
            raise CopyRefused("Another workspace dependency refused")
        key_columns = list(table.primary_key.columns)
        if not key_columns:
            raise CopyRefused("Nonempty table without primary key")
        key = tuple(values[column.name] for column in key_columns)
        if key not in selected[name]:
            selected[name][key] = dict(values)
            count += 1
            if count > ROW_LIMIT:
                raise CopyRefused("Scoped row budget exceeded")

    for name, table in tables.items():
        if name not in selected:
            continue
        condition = None
        if "tenant_id" in table.c:
            condition = table.c.tenant_id == tenant
        elif name == "tenants":
            condition = table.c.id == tenant
        elif name == "users":
            condition = table.c.id == owner
        if condition is not None:
            for row in connection.execute(select(table).where(condition)).mappings():
                add(table, row)

    if not any(row.get("id") == owner and row.get("is_active") is True
               for row in selected["users"].values()):
        raise CopyRefused("Selected owner unavailable")
    platforms = {row["platform"].lower() for row in selected["executive_devices"].values()
        if row["owner_user_id"] == owner and row.get("revoked_at") is None and row.get("status") == "trusted"
        and any(credential["device_id"] == row["id"] and credential["status"] == "active"
                and credential.get("revoked_at") is None for credential in selected["device_credentials"].values())}
    if not {"windows", "android"}.issubset(platforms):
        raise CopyRefused("Selected paired owner scope changed")

    requested = {}
    for _ in range(64):
        previous = count
        # Explicit inbound association: do not follow global users into other workspaces.
        if "role_permissions" in tables and "roles" in selected:
            roles = [row["id"] for row in selected["roles"].values()]
            for offset in range(0, len(roles), 200):
                for row in connection.execute(select(tables["role_permissions"]).where(
                        tables["role_permissions"].c.role_id.in_(roles[offset:offset+200]))).mappings():
                    add(tables["role_permissions"], row)
        for name, records in list(selected.items()):
            table = tables[name]
            for constraint in table.foreign_key_constraints:
                elements = list(constraint.elements)
                parent = constraint.referred_table
                if parent.schema not in (None, "public"):
                    raise CopyRefused("Cross-schema dependency refused")
                cache_key = (name, tuple(element.parent.name for element in elements),
                             parent.name, tuple(element.column.name for element in elements))
                seen = requested.setdefault(cache_key, set())
                keys = {tuple(row[element.parent.name] for element in elements)
                        for row in list(records.values())}
                keys = {key for key in keys if all(value is not None for value in key)} - seen
                keys = list(keys)
                for offset in range(0, len(keys), 200):
                    chunk = keys[offset:offset+200]
                    condition = tuple_(*(element.column for element in elements)).in_(chunk)
                    found = set()
                    for row in connection.execute(select(parent).where(condition)).mappings():
                        found.add(tuple(row[element.column.name] for element in elements))
                        add(parent, row)
                    if found != set(chunk):
                        raise CopyRefused("Missing source foreign-key dependency")
                    seen.update(chunk)
        if count == previous:
            return tables, selected
    raise CopyRefused("Dependency closure budget exceeded")

def digest_rows(rows):
    values = [dict(row) for row in rows]
    return hashlib.sha256(json.dumps(sorted(values, key=lambda row: str(row.get("id", ""))),
        sort_keys=True, default=str, separators=(",", ":")).encode()).hexdigest()

def write_rows(engine, source_tables, selected, guard):
    if not guard:
        raise CopyRefused("Destination guard missing")
    metadata = MetaData()
    with engine.begin() as connection:
        if connection.scalar(text("SELECT current_database()")) != DEST_DATABASE:
            raise CopyRefused("Destination database identity mismatch")
        if connection.scalar(text("SELECT current_user")) != DEST_ROLE:
            raise CopyRefused("Destination database role mismatch")
        actual_guard = connection.scalar(text("SELECT token FROM public._ak_companion_staging_guard"))
        if actual_guard != guard:
            raise CopyRefused("Destination fence mismatch")
        metadata.reflect(bind=connection, schema="public")
        targets = {table.name: table for table in metadata.tables.values()}
        for name, rows in selected.items():
            if rows and (name not in targets or not set(source_tables[name].c.keys()).issubset(targets[name].c.keys())):
                raise CopyRefused("Destination schema incompatible with source")
        names = [connection.dialect.identifier_preparer.format_table(table)
                 for name, table in targets.items() if name not in ("alembic_version", GUARD_TABLE)]
        # Only the newly-created, secret-fenced destination is ever cleared.
        connection.exec_driver_sql("SET LOCAL session_replication_role = 'replica'")
        if names:
            connection.exec_driver_sql("TRUNCATE TABLE " + ", ".join(names) + " RESTART IDENTITY")
        for name, records in selected.items():
            rows = list(records.values())
            for offset in range(0, len(rows), 200):
                connection.execute(targets[name].insert(), rows[offset:offset+200])
        for table in targets.values():
            for constraint in table.foreign_key_constraints:
                child, parent = table.alias("child"), constraint.referred_table.alias("parent")
                elements = list(constraint.elements)
                nonnull = and_(*(child.c[element.parent.name].is_not(None) for element in elements))
                join = and_(*(child.c[element.parent.name] == parent.c[element.column.name] for element in elements))
                missing = ~exists(select(1).select_from(parent).where(join))
                invalid = and_(nonnull, missing)
                if constraint.match == "FULL":
                    partial = and_(or_(*(child.c[e.parent.name].is_(None) for e in elements)),
                                   or_(*(child.c[e.parent.name].is_not(None) for e in elements)))
                    invalid = or_(invalid, partial)
                if connection.scalar(select(1).select_from(child).where(invalid).limit(1)) is not None:
                    raise CopyRefused("Destination foreign-key verification failed")
        # Pairing/profile/grant rows must remain byte-equivalent at the data level.
        for name in ("executive_devices", "device_credentials", "device_capability_grants"):
            if name in selected and selected[name]:
                columns = [targets[name].c[column] for column in source_tables[name].c.keys()]
                actual = list(connection.execute(select(*columns)).mappings())
                if digest_rows(actual) != digest_rows(selected[name].values()):
                    raise CopyRefused("Pairing preservation verification failed")
        # Copied historical pending effects must never execute on a new staging worker/device.
        pending = ("queued", "scheduled", "running", "leased", "dispatched", "acknowledged", "retrying")
        for name in ("device_commands", "job_runs"):
            if name in targets and "status" in targets[name].c:
                table = targets[name]
                updates = {"status": "cancelled"}
                if "error_message" in table.c:
                    updates["error_message"] = "Isolated staging snapshot: prior pending effects are not replayed."
                if "completed_at" in table.c:
                    updates["completed_at"] = datetime.now(timezone.utc)
                connection.execute(table.update().where(table.c.status.in_(pending)).values(**updates))
        connection.exec_driver_sql("SET LOCAL session_replication_role = 'origin'")
    return {"tables_copied": sum(bool(rows) for rows in selected.values()),
            "rows_copied": sum(len(rows) for rows in selected.values()),
            "pairing_preserved": True, "prior_pending_effects_quarantined": True}

def main():
    source_url, destination_url = os.environ["AK_SOURCE_DATABASE_URL"], os.environ["AK_DEST_DATABASE_URL"]
    source = create_engine(source_url, poolclass=NullPool)
    destination = create_engine(destination_url, poolclass=NullPool)
    if source.url.database == destination.url.database:
        raise CopyRefused("Source and destination database names must differ")
    scope = json.loads(open("/run/ak-isolation-plan.json").read())["selected_scope"]
    if not scope:
        raise CopyRefused("Unique paired scope required")
    try:
        with source_snapshot(source) as connection:
            tables, selected = collect_rows(connection, scope["tenant_id"], scope["owner_user_id"])
        result = write_rows(destination, tables, selected, os.environ["AK_DEST_GUARD"])
        print(json.dumps(result, sort_keys=True))
    finally:
        source.dispose()
        destination.dispose()

if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print("SCOPED_COPY_REFUSED=" + type(error).__name__, flush=True)
        raise SystemExit(1)
