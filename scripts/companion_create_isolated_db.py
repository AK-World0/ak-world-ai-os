"""Create a fenced, private companion PostgreSQL copy. Does not start API/worker or change routing."""
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import time

SOURCE = "ed0db86d5e2bf31fd22f11060f4a1c1fd12be82a"
ROOT = Path("/home/akadmin/AK_COMPANION_PREPARED_ed0db86")
WORK = ROOT / "isolated-db"
ORIGINAL = "ak-world-ai-os-staging-api-1"
CANDIDATE = "ak-companion-api-candidate-3a316e3"
PROXY = "ak-world-ai-os-staging-proxy-1"
SOURCE_PG = "ak-world-ai-os-staging-postgres-1"
NETWORK = "ak-companion-isolated-ed0db86"
VOLUME = "ak-companion-pg-ed0db86"
DATABASE_CONTAINER = "ak-companion-db-ed0db86"
COPY_CONTAINER = "ak-companion-copy-ed0db86"
DATABASE = "ak_companion_ed0db86"
ROLE = "ak_companion_stage"

def run(args, *, payload=None, timeout=60, log=None):
    result = subprocess.run(args, input=payload, capture_output=True, timeout=timeout)
    if log:
        Path(log).write_bytes(result.stdout + b"\n" + result.stderr)
    if result.returncode:
        raise RuntimeError("Command failed; private diagnostics retained" if log else "Command failed; output withheld")
    return result.stdout

def inspect(name):
    return json.loads(run(["docker", "inspect", name]))[0]

def fingerprint(value):
    return value["Id"], value["Image"], value["State"]["StartedAt"]

def write_private(path, values):
    for key, value in values.items():
        if not key.replace("_", "").isalnum() or any(char in value for char in ("\n", "\r", "\x00")):
            raise ValueError("Invalid protected environment format")
    with path.open("x") as file:
        file.write("".join(key + "=" + value + "\n" for key, value in sorted(values.items())))

def main():
    os.umask(0o077)
    if os.geteuid() != 0 or socket.gethostname() != "srv1909543":
        raise ValueError("Existing owner VPS root terminal required")
    if ROOT.is_symlink() or ROOT.stat().st_uid != 0 or ROOT.stat().st_mode & 0o077:
        raise ValueError("Protected preparation folder changed")
    available = next((int(line.split()[1]) * 1024 for line in Path("/proc/meminfo").read_text().splitlines()
                      if line.startswith("MemAvailable:")), 0)
    if available < 2 * 1024**3:
        raise ValueError("At least 2 GiB available RAM is required for bounded reversible copy")
    if WORK.exists() or WORK.is_symlink():
        raise ValueError("Isolated database work folder exists; nothing overwritten")
    prepared = json.loads((ROOT / "prepared.json").read_text())
    baseline = json.loads((ROOT / "baseline.private.json").read_text())
    plan = json.loads((ROOT / "isolation-plan.private.json").read_text())
    if prepared["source_commit"] != SOURCE or plan["source_commit"] != SOURCE:
        raise ValueError("Tested source mismatch")
    if plan.get("read_only_verified") is not True or plan.get("paired_scope_count") != 1 or not plan.get("selected_scope"):
        raise ValueError("Verified unique paired owner scope required")
    before = {name: inspect(name) for name in (ORIGINAL, CANDIDATE, PROXY, SOURCE_PG)}
    if any(fingerprint(before[name]) != fingerprint(baseline[name]) for name in (ORIGINAL, CANDIDATE, PROXY)):
        raise ValueError("Protected runtime changed since preparation")
    if any(not value["State"]["Running"] for value in before.values()):
        raise ValueError("Protected source container unavailable")
    image = prepared["image"]
    if inspect(image)["Id"] != prepared["image_id"]:
        raise ValueError("Tested candidate image changed")
    if shutil.disk_usage(ROOT).free < max(4 * plan["database_bytes"] + 2 * 1024**3, 3 * 1024**3):
        raise ValueError("Insufficient reversible-copy free space")
    names = set(run(["docker", "ps", "-a", "--format", "{{.Names}}"]).decode().splitlines())
    volumes = set(run(["docker", "volume", "ls", "--format", "{{.Name}}"]).decode().splitlines())
    networks = set(run(["docker", "network", "ls", "--format", "{{.Name}}"]).decode().splitlines())
    if {DATABASE_CONTAINER, COPY_CONTAINER} & names or VOLUME in volumes or NETWORK in networks:
        raise ValueError("Isolation resource already exists; nothing reused")
    backend = "ak-world-ai-os-staging_backend"
    if backend not in before[CANDIDATE]["NetworkSettings"]["Networks"] or backend not in before[SOURCE_PG]["NetworkSettings"]["Networks"]:
        raise ValueError("Verified source backend network unavailable")
    WORK.mkdir(mode=0o700)
    (WORK / "protected-baseline.private.json").write_text(json.dumps(before, indent=2))
    env = {}
    for line in (ROOT / "runtime.private.env").read_text().splitlines():
        key, separator, value = line.partition("=")
        if not separator:
            raise ValueError("Prepared runtime environment malformed")
        env[key] = value
    password, guard = secrets.token_urlsafe(36), secrets.token_hex(32)
    destination = "postgresql+psycopg://" + ROLE + ":" + password + "@" + DATABASE_CONTAINER + ":5432/" + DATABASE
    write_private(WORK / "postgres.private.env", {"POSTGRES_DB": DATABASE, "POSTGRES_USER": ROLE,
        "POSTGRES_PASSWORD": password, "POSTGRES_INITDB_ARGS": "--auth-host=scram-sha-256 --auth-local=trust"})
    write_private(WORK / "copy.private.env", {"AK_SOURCE_DATABASE_URL": env["DATABASE_URL"],
        "AK_DEST_DATABASE_URL": destination, "AK_DEST_GUARD": guard})
    env["DATABASE_URL"] = destination
    # This is a private migration/copy environment, not an activated application runtime.
    env["FCM_RELAY_ENABLED"] = "false"
    env["COMPANION_WORKER_ENABLED"] = "0"
    env["REDIS_URL"] = "redis://127.0.0.1:1/15"
    write_private(WORK / "runtime.private.env", env)
    source_file = Path(__file__).with_name("companion_scoped_clone.py")
    if not source_file.is_file():
        raise ValueError("Verified scoped-copy companion script unavailable")
    # File is bind-mounted individually; parent WORK remains root-only.
    copier = WORK / "companion_scoped_clone.py"
    copier.write_bytes(source_file.read_bytes())
    copier.chmod(0o644)
    safe_plan = WORK / "scope.private.json"
    safe_plan.write_text(json.dumps({"selected_scope": plan["selected_scope"]}))
    safe_plan.chmod(0o644)
    labels = ["--label", "ak.scope=executive-companion-isolated-db", "--label", "ak.source=" + SOURCE]
    run(["docker", "network", "create", "--internal", *labels, NETWORK])
    run(["docker", "volume", "create", *labels, VOLUME])
    run(["docker", "run", "-d", "--name", DATABASE_CONTAINER, "--network", NETWORK,
        "--env-file", str(WORK / "postgres.private.env"), "--mount",
        "type=volume,src=" + VOLUME + ",dst=/var/lib/postgresql/data", "--memory", "384m",
        "--cpus", "0.75", "--pids-limit", "160", "--restart", "unless-stopped",
        "--security-opt", "no-new-privileges:true", "--log-opt", "max-size=10m",
        "--log-opt", "max-file=3", *labels, before[SOURCE_PG]["Image"],
        "postgres", "-c", "max_connections=30", "-c", "shared_buffers=64MB"])
    print("ISOLATED_POSTGRES=STARTING (no public ports)", flush=True)
    for _ in range(60):
        result = subprocess.run(["docker", "exec", DATABASE_CONTAINER, "pg_isready", "-U", ROLE, "-d", DATABASE],
                                capture_output=True, timeout=10)
        if result.returncode == 0:
            break
        time.sleep(1)
    else:
        raise RuntimeError("Isolated PostgreSQL did not become ready; resources retained")
    print("ISOLATED_SCHEMA_MIGRATION=RUNNING", flush=True)
    run(["docker", "run", "--rm", "--network", NETWORK, "--env-file", str(WORK / "runtime.private.env"),
        "--read-only", "--tmpfs", "/tmp:rw,nosuid,size=128m", "--security-opt", "no-new-privileges:true",
        "--cap-drop", "ALL", *labels, image, "alembic", "upgrade", "head"],
        timeout=300, log=WORK / "migration.private.log")
    guard_sql = ("CREATE TABLE public._ak_companion_staging_guard(token text NOT NULL); "
                 "INSERT INTO public._ak_companion_staging_guard(token) VALUES ('" + guard + "');")
    run(["docker", "exec", "-i", DATABASE_CONTAINER, "psql", "-v", "ON_ERROR_STOP=1",
         "-U", ROLE, "-d", DATABASE], payload=guard_sql.encode())
    run(["docker", "create", "--name", COPY_CONTAINER, "--network", NETWORK,
        "--env-file", str(WORK / "copy.private.env"), "--read-only", "--memory", "768m",
        "--cpus", "0.75", "--pids-limit", "80", "--tmpfs", "/tmp:rw,nosuid,size=64m",
        "--security-opt", "no-new-privileges:true", "--cap-drop", "ALL",
        "--mount", "type=bind,src=" + str(copier) + ",dst=/opt/ak-companion-copy.py,readonly",
        "--mount", "type=bind,src=" + str(safe_plan) + ",dst=/run/ak-isolation-plan.json,readonly",
        *labels, image, "python", "/opt/ak-companion-copy.py"])
    run(["docker", "network", "connect", backend, COPY_CONTAINER])
    print("SCOPED_READ_ONLY_SOURCE_COPY=RUNNING", flush=True)
    raw = run(["docker", "start", "-a", COPY_CONTAINER], timeout=900, log=WORK / "copy.private.log")
    state = inspect(COPY_CONTAINER)["State"]
    if state["Running"] or state["ExitCode"] != 0:
        raise RuntimeError("Scoped copy refused; private log retained and no routing changed")
    result = json.loads(raw)
    if result.get("pairing_preserved") is not True:
        raise ValueError("Pairing verification missing")
    if any(fingerprint(value) != fingerprint(inspect(name)) for name, value in before.items()):
        raise ValueError("Protected runtime changed concurrently")
    image_state = inspect(DATABASE_CONTAINER)
    if image_state["HostConfig"].get("PortBindings"):
        raise ValueError("Unexpected public database port binding")
    result.update({"source_commit": SOURCE, "database_container_id": image_state["Id"],
        "private_network": NETWORK, "source_database_write": False, "api_started": False, "worker_started": False,
        "public_routing_changed": False, "physical_acceptance": "NOT_TESTED",
        "copier_sha256": hashlib.sha256(copier.read_bytes()).hexdigest()})
    with (WORK / "database-ready.private.json").open("x") as file:
        json.dump(result, file, indent=2)
    print("ISOLATED_DATABASE_SCHEMA_AND_COPY=PASS")
    print("COPIED_TABLES=" + str(result["tables_copied"]) + " COPIED_ROWS=" + str(result["rows_copied"]))
    print("EXISTING_PAIRING_AND_GRANTS_PRESERVED=PASS")
    print("COPIED_PENDING_EFFECTS=QUARANTINED")
    print("SOURCE_READ_ONLY=VERIFIED")
    print("PROTECTED_RUNTIME_UNCHANGED=PASS")
    print("PUBLIC_DATABASE_PORTS=NONE")
    print("API_STARTED=NO WORKER_STARTED=NO PUBLIC_ROUTING_CHANGED=NO SECRET_PRINTED=NO")
    print("OBJECT_STORAGE_AND_RUNTIME_ACTIVATION=PENDING")
    print("PHYSICAL_ACCEPTANCE=NOT_TESTED")

if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print("STOP=" + (str(error) if isinstance(error, (ValueError, RuntimeError)) else type(error).__name__))
        raise SystemExit(1)
