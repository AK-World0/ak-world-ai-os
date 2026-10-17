"""Capture an enforced read-only isolation plan; never copy data or migrate live DB."""
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess

SOURCE = "ed0db86d5e2bf31fd22f11060f4a1c1fd12be82a"
FOLDER = Path("/home/akadmin/AK_COMPANION_PREPARED_ed0db86")
ORIGINAL = "ak-world-ai-os-staging-api-1"
CANDIDATE = "ak-companion-api-candidate-3a316e3"
PROXY = "ak-world-ai-os-staging-proxy-1"

READONLY_PROBE = r'''
import json, os
from sqlalchemy import create_engine, text
from sqlalchemy.pool import NullPool
engine = create_engine(os.environ["DATABASE_URL"], isolation_level="AUTOCOMMIT", poolclass=NullPool)
if engine.dialect.name != "postgresql":
    raise SystemExit("Unexpected database engine")
with engine.connect() as connection:
    connection.exec_driver_sql("BEGIN TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
    try:
        connection.exec_driver_sql("SET LOCAL statement_timeout = '12s'")
        connection.exec_driver_sql("SET LOCAL lock_timeout = '2s'")
        if connection.scalar(text("SELECT current_setting('transaction_read_only')")) != "on":
            raise SystemExit("Read-only transaction not enforced")
        size = connection.scalar(text("SELECT pg_database_size(current_database())"))
        scopes = connection.execute(text("""
            SELECT d.tenant_id, d.owner_user_id, lower(d.platform) AS platform, count(*) AS devices
            FROM executive_devices d
            WHERE d.revoked_at IS NULL AND d.status = 'trusted'
              AND EXISTS (SELECT 1 FROM device_credentials c WHERE c.device_id = d.id
                          AND c.status = 'active' AND c.revoked_at IS NULL)
            GROUP BY d.tenant_id, d.owner_user_id, lower(d.platform)
            ORDER BY d.tenant_id, d.owner_user_id, lower(d.platform)
        """)).mappings().all()
        columns = connection.execute(text("""
            SELECT table_name, column_name, data_type, is_nullable
            FROM information_schema.columns WHERE table_schema = 'public'
            ORDER BY table_name, ordinal_position
        """)).mappings().all()
        constraints = connection.execute(text("""
            SELECT rel.relname AS table_name, con.conname AS name, con.contype AS type,
                   pg_get_constraintdef(con.oid) AS definition
            FROM pg_constraint con
            JOIN pg_class rel ON rel.oid = con.conrelid
            JOIN pg_namespace ns ON ns.oid = rel.relnamespace
            WHERE ns.nspname = 'public' AND con.contype IN ('p','f','u')
            ORDER BY rel.relname, con.conname
        """)).mappings().all()
        print(json.dumps({"read_only_verified": True, "database_bytes": size,
            "scopes": [dict(row) for row in scopes], "columns": [dict(row) for row in columns],
            "constraints": [dict(row) for row in constraints]}))
    finally:
        connection.exec_driver_sql("ROLLBACK")
engine.dispose()
'''

def run(args, *, payload=None, timeout=30):
    result = subprocess.run(args, input=payload, capture_output=True, timeout=timeout)
    if result.returncode:
        raise RuntimeError("Operation failed; private diagnostics withheld")
    return result.stdout

def inspect(name):
    return json.loads(run(["docker", "inspect", name]))[0]

def fingerprint(container):
    return container["Id"], container["Image"], container["State"]["StartedAt"]

def paired_scopes(rows):
    result = {}
    for row in rows:
        if row["platform"] not in ("windows", "android"):
            continue
        key = (row["tenant_id"], row["owner_user_id"])
        result.setdefault(key, {})[row["platform"]] = int(row["devices"])
    return {key: value for key, value in result.items()
            if value.get("windows", 0) > 0 and value.get("android", 0) > 0}

def main():
    os.umask(0o077)
    if os.geteuid() != 0 or socket.gethostname() != "srv1909543":
        raise ValueError("Existing owner VPS root terminal required")
    if FOLDER.is_symlink() or FOLDER.stat().st_uid != 0 or FOLDER.stat().st_mode & 0o077:
        raise ValueError("Protected preparation folder permissions changed")
    output = FOLDER / "isolation-plan.private.json"
    if output.exists() or output.is_symlink():
        raise ValueError("Isolation plan already exists; nothing overwritten")
    prepared = json.loads((FOLDER / "prepared.json").read_text())
    baseline = json.loads((FOLDER / "baseline.private.json").read_text())
    if prepared["source_commit"] != SOURCE:
        raise ValueError("Prepared source mismatch")
    before = {name: inspect(name) for name in (ORIGINAL, CANDIDATE, PROXY)}
    if any(fingerprint(value) != fingerprint(baseline[name]) for name, value in before.items()):
        raise ValueError("Protected containers changed since preparation")
    if inspect(prepared["image"])["Id"] != prepared["image_id"]:
        raise ValueError("Prepared image identity changed")
    raw = run(["docker", "exec", "-i", CANDIDATE, "python", "-"], payload=READONLY_PROBE.encode(), timeout=90)
    plan = json.loads(raw)
    if plan.get("read_only_verified") is not True:
        raise ValueError("Read-only evidence missing")
    if any(fingerprint(value) != fingerprint(inspect(name)) for name, value in before.items()):
        raise ValueError("Protected container changed concurrently")
    pairs = paired_scopes(plan["scopes"])
    plan["source_commit"] = SOURCE
    plan["source_container_id"] = before[CANDIDATE]["Id"]
    plan["paired_scope_count"] = len(pairs)
    if len(pairs) == 1:
        tenant, owner = next(iter(pairs))
        plan["selected_scope"] = {"tenant_id": tenant, "owner_user_id": owner}
    else:
        plan["selected_scope"] = None
    plan["free_disk_bytes"] = shutil.disk_usage(FOLDER).free
    with output.open("x") as handle:
        json.dump(plan, handle, indent=2)
    print("READ_ONLY_DATABASE_TRANSACTION=VERIFIED")
    print("DATABASE_SIZE_MIB=" + str((plan["database_bytes"] + 1048575) // 1048576))
    print("FREE_DISK_MIB=" + str(plan["free_disk_bytes"] // 1048576))
    print("PAIRED_WINDOWS_ANDROID_SCOPE_COUNT=" + str(len(pairs)))
    print("PAIRING_SCOPE=" + ("UNIQUE" if len(pairs) == 1 else "REQUIRES_REVIEW"))
    print("SCHEMA_TABLE_COUNT=" + str(len({row["table_name"] for row in plan["columns"]})))
    print("PRIVATE_ISOLATION_PLAN=SAVED")
    print("PROTECTED_CONTAINERS_UNCHANGED=PASS")
    print("DATABASE_COPY=NO MIGRATION=NO PUBLIC_ROUTING_CHANGED=NO SECRET_PRINTED=NO")
    print("PHYSICAL_ACCEPTANCE=NOT_TESTED")

if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print("STOP=" + (str(error) if isinstance(error, (ValueError, RuntimeError)) else type(error).__name__))
        raise SystemExit(1)
