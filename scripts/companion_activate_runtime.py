"""Activate only fenced isolated companion services and its existing :8443 proxy."""
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import time
from urllib.request import build_opener, ProxyHandler
from urllib.error import HTTPError
from companion_runtime_policy import (
    API, WORKER, REDIS, CLAM, ROLE, DATABASE, QUEUE, KEY, BRAIN_ROOT,
    role_sql, runtime_environment, replace_upstream,
)

SOURCE = "ed0db86d5e2bf31fd22f11060f4a1c1fd12be82a"
ROOT = Path("/home/akadmin/AK_COMPANION_PREPARED_ed0db86")
WORK = ROOT / "isolated-runtime"
PG = "ak-companion-db-ed0db86"
NETWORK = "ak-companion-isolated-ed0db86"
FRONT = "ak-world-ai-os-staging_frontend"
OLD_PROXY = "ak-companion-https-candidate-3a316e3-execfix"
SHARED_CONFIG = Path("/opt/ak-shared-edge/Caddyfile")
DEFS = "ak-companion-clamdefs-ed0db86"
REDIS_DATA = "ak-companion-redisdata-ed0db86"
OPENER = build_opener(ProxyHandler({}))
CREATED_THIS_RUN = False

def run(args, *, payload=None, timeout=60, log=None):
    result = subprocess.run(args, input=payload, capture_output=True, timeout=timeout)
    if log:
        Path(log).write_bytes(result.stdout + b"\n" + result.stderr)
    if result.returncode:
        raise RuntimeError("Operation failed; private diagnostics retained")
    return result.stdout

def inspect(name):
    return json.loads(run(["docker", "inspect", name]))[0]

def fingerprint(value):
    return value["Id"], value["Image"], value["State"]["StartedAt"]

def private_env(path, env):
    with path.open("x") as handle:
        for key, value in sorted(env.items()):
            if not key.replace("_", "").isalnum() or any(c in value for c in ("\n", "\r", "\x00")):
                raise ValueError("Malformed protected environment")
            handle.write(key + "=" + value + "\n")

def read_env(path):
    env = {}
    for line in path.read_text().splitlines():
        key, sep, value = line.partition("=")
        if not sep:
            raise ValueError("Malformed protected environment")
        env[key] = value
    return env

def write_inplace(path, data):
    # Existing Docker single-file bind mounts must retain their inode.
    with path.open("r+b") as handle:
        handle.seek(0)
        handle.write(data)
        handle.truncate()
        handle.flush()
        os.fsync(handle.fileno())

def guarded_route_switch(path, original, updated, activate, rollback):
    if path.read_bytes() != original:
        raise ValueError("Isolated proxy changed before route switch")
    try:
        write_inplace(path, updated)
        activate()
    except Exception:
        write_inplace(path, original)
        rollback()
        raise RuntimeError("Isolated HTTPS activation failed; prior route restored and ready")

def health(url, attempts=1):
    for _ in range(attempts):
        try:
            with OPENER.open(url, timeout=10) as response:
                value = json.load(response)
                dependencies = value.get("dependencies", {})
                if response.status == 200 and value.get("status") == "ready" and all(
                    dependencies.get(k, {}).get("status") == "ok"
                    for k in ("database", "redis", "storage", "malware_scanner")):
                    return True
        except (OSError, ValueError, HTTPError):
            pass
        if attempts > 1:
            time.sleep(2)
    return False

DEFINITION_COPY = """
import os
from pathlib import Path
import shutil
source,target=Path('/source-defs'),Path('/new-defs')
stat=source.stat()
os.chown(target,stat.st_uid,stat.st_gid)
os.chmod(target,stat.st_mode & 0o777)
count=0
for item in source.iterdir():
    if item.suffix not in ('.cvd','.cld','.cud','.ndb','.hdb','.ldb','.hsb','.ign','.ign2'):
        continue
    if item.is_symlink() or not item.is_file():
        raise SystemExit('Invalid source definition entry')
    destination=target/item.name
    with item.open('rb') as src, destination.open('xb') as dst:
        shutil.copyfileobj(src,dst)
    metadata=item.stat()
    os.chown(destination,metadata.st_uid,metadata.st_gid)
    os.chmod(destination,metadata.st_mode & 0o777)
    count+=1
if count < 2:
    raise SystemExit('ClamAV signature baseline unavailable')
print('CLAMAV_DEFINITION_COPY=PASS')
"""

ROLE_PROBE = """
from sqlalchemy import text
from app.core.database import engine
with engine.connect() as c:
    flags=c.execute(text("SELECT rolsuper,rolcreatedb,rolcreaterole,rolreplication,rolbypassrls FROM pg_roles WHERE rolname=current_user")).one()
    assert tuple(flags)==(False,)*5
    assert c.execute(text("SELECT current_user")).scalar_one()=='ak_companion_runtime'
    assert c.execute(text("SELECT current_database()")).scalar_one()=='ak_companion_ed0db86'
    c.execute(text("SELECT 1 FROM public.device_credentials LIMIT 1"))
    c.rollback()
    try:
        c.execute(text("SELECT token FROM public._ak_companion_staging_guard"))
    except Exception:
        c.rollback()
    else:
        raise SystemExit('Runtime guard access must be denied')
print('LIMITED_RUNTIME_DATABASE_ROLE=PASS')
"""

WORKER_PROBE = """
from datetime import UTC, datetime
from sqlalchemy import select
from app.core.database import SessionLocal
from app.models import WorkerHeartbeat
with SessionLocal() as db:
    value=db.scalar(select(WorkerHeartbeat).where(WorkerHeartbeat.worker_key=='companion-isolated-ed0db86'))
    assert value and value.queue_name=='executive-companion-v1'
    assert value.last_seen_at and (datetime.now(UTC)-value.last_seen_at).total_seconds()<20
    assert (value.worker_metadata or {}).get('isolated_queue') is True
print('ISOLATED_COMPANION_WORKER_HEARTBEAT=PASS')
"""

def main():
    global CREATED_THIS_RUN
    os.umask(0o077)
    if os.geteuid() != 0 or socket.gethostname() != "srv1909543":
        raise ValueError("Existing VPS root terminal required")
    if ROOT.is_symlink() or ROOT.stat().st_uid != 0 or ROOT.stat().st_mode & 0o077:
        raise ValueError("Protected preparation folder changed")
    if WORK.exists() or WORK.is_symlink():
        raise ValueError("Runtime preparation already exists; nothing overwritten")
    prepared = json.loads((ROOT / "prepared.json").read_text())
    db_ready = json.loads((ROOT / "isolated-db/database-ready.private.json").read_text())
    storage = json.loads((ROOT / "isolated-storage/storage-ready.private.json").read_text())
    if any(item["source_commit"] != SOURCE for item in (prepared, db_ready, storage)):
        raise ValueError("Tested source mismatch")
    if (not db_ready["pairing_preserved"] or not db_ready["prior_pending_effects_quarantined"]
        or not storage["all_document_checksums_verified"] or storage["source_storage_write"]):
        raise ValueError("Database or storage isolation verification incomplete")
    database = inspect(PG)
    if database["Id"] != db_ready["database_container_id"] or not database["State"]["Running"]:
        raise ValueError("Verified isolated database changed")
    if database["HostConfig"].get("PortBindings"):
        raise ValueError("Isolated database unexpectedly has public ports")
    expected_guard = read_env(ROOT / "isolated-db/copy.private.env")["AK_DEST_GUARD"]
    actual_guard = run(["docker", "exec", PG, "psql", "-At", "-U", "ak_companion_stage",
                        "-d", DATABASE, "-c", "SELECT token FROM public._ak_companion_staging_guard"]).decode().strip()
    if actual_guard != expected_guard:
        raise ValueError("Isolated database guard no longer matches verified copy")
    net = json.loads(run(["docker", "network", "inspect", NETWORK]))[0]
    if not net.get("Internal"):
        raise ValueError("Database network must remain internal")
    available = next(int(line.split()[1])*1024 for line in Path("/proc/meminfo").read_text().splitlines()
                     if line.startswith("MemAvailable:"))
    if available < 4 * 1024**3 or shutil.disk_usage(ROOT).free < 3 * 1024**3:
        raise ValueError("Runtime requires 4 GiB available RAM and 3 GiB free disk")
    baseline = json.loads((ROOT / "isolated-db/protected-baseline.private.json").read_text())
    protected = {name: inspect(name) for name in baseline}
    if any(fingerprint(value) != fingerprint(baseline[name]) for name, value in protected.items()):
        raise ValueError("Protected runtime changed since verified copy")
    shared_hash = hashlib.sha256(SHARED_CONFIG.read_bytes()).hexdigest()
    oldproxy = inspect(OLD_PROXY)
    if (not oldproxy["State"]["Running"] or
        oldproxy["Config"].get("Labels", {}).get("ak.scope") != "executive-companion-isolated-https"):
        raise ValueError("Existing isolated HTTPS proxy unavailable")
    if not any(v.get("HostPort") == "8443" for bindings in
               (oldproxy["HostConfig"].get("PortBindings") or {}).values() for v in (bindings or [])):
        raise ValueError("Existing isolated HTTPS port mismatch")
    config_mount = [m for m in oldproxy["Mounts"] if m["Destination"] == "/etc/caddy/Caddyfile"]
    if len(config_mount) != 1 or config_mount[0]["Type"] != "bind":
        raise ValueError("Expected isolated HTTPS config bind missing")
    config = Path(config_mount[0]["Source"])
    allowed = Path("/home/akadmin/AK_COMPANION_CANDIDATE_3a316e3/https").resolve()
    if config.is_symlink() or not config.resolve().is_relative_to(allowed):
        raise ValueError("Isolated proxy config outside expected folder")
    original = config.read_bytes()
    updated = replace_upstream(original.decode()).encode()
    image = prepared["image"]
    if inspect(image)["Id"] != prepared["image_id"]:
        raise ValueError("Tested candidate image changed")
    source_redis = inspect("ak-world-ai-os-staging-redis-1")
    source_clam = inspect("ak-world-ai-os-staging-clamav-1")
    for value in (source_redis, source_clam):
        if not value["State"]["Running"]:
            raise ValueError("Existing source service unavailable")
    protected["ak-world-ai-os-staging-redis-1"] = source_redis
    protected["ak-world-ai-os-staging-clamav-1"] = source_clam
    definitions = [m for m in source_clam["Mounts"] if m["Destination"] == "/var/lib/clamav"]
    if len(definitions) != 1 or definitions[0]["Type"] != "volume":
        raise ValueError("Expected source ClamAV definitions volume unavailable")
    names = set(run(["docker", "ps", "-a", "--format", "{{.Names}}"]).decode().splitlines())
    volumes = set(run(["docker", "volume", "ls", "--format", "{{.Name}}"]).decode().splitlines())
    if {API, WORKER, REDIS, CLAM} & names or {DEFS, REDIS_DATA} & volumes:
        raise ValueError("Runtime resources already exist; nothing overwritten")
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 18082))
    volume = storage["volume"]
    if volume != "ak-companion-brain-ed0db86":
        raise ValueError("Verified storage volume mismatch")
    metadata = json.loads(run(["docker", "volume", "inspect", volume]))[0]
    if any(metadata[k] != storage["volume_metadata"][k] for k in ("Name", "Mountpoint", "CreatedAt")):
        raise ValueError("Verified storage volume changed")
    hmac = Path("/root/ak-world-fcm-relay/hmac-secret")
    if not hmac.is_file() or hmac.is_symlink():
        raise ValueError("Existing relay HMAC mount unavailable")
    original_env = read_env(ROOT / "runtime.private.env")
    if original_env.get("FCM_RELAY_HMAC_FILE") != "/run/secrets/ak_fcm_relay_hmac":
        raise ValueError("Existing relay secret destination mismatch")
    password, redis_password = secrets.token_urlsafe(36), secrets.token_urlsafe(36)
    env = runtime_environment(original_env, password, redis_password)
    WORK.mkdir(mode=0o700)
    CREATED_THIS_RUN = True
    (WORK / "protected-baseline.private.json").write_text(json.dumps(protected, indent=2))
    (WORK / "proxy-baseline.private.json").write_text(json.dumps(oldproxy, indent=2))
    (WORK / "Caddyfile.before").write_bytes(original)
    newconfig = WORK / "Caddyfile.candidate"
    newconfig.write_bytes(updated)
    newconfig.chmod(0o644)
    private_env(WORK / "api.private.env", env)
    worker_env = dict(env, COMPANION_WORKER_ENABLED="1")
    private_env(WORK / "worker.private.env", worker_env)
    # SQL and role password are passed on stdin, never process arguments or public output.
    run(["docker", "exec", "-i", PG, "psql", "-v", "ON_ERROR_STOP=1",
         "-U", "ak_companion_stage", "-d", DATABASE], payload=role_sql(password).encode(),
         log=WORK / "role.private.log")
    print("LIMITED_RUNTIME_DATABASE_ROLE=CREATED", flush=True)
    labels = ["--label", "ak.scope=executive-companion-isolated-runtime", "--label", "ak.source=" + SOURCE]
    for name in (REDIS_DATA, DEFS):
        run(["docker", "volume", "create", *labels, name])
    redis_config = WORK / "redis.private.conf"
    redis_config.write_text("bind 0.0.0.0\nprotected-mode yes\nrequirepass " + redis_password +
        '\nappendonly yes\nsave ""\nmaxmemory 64mb\nmaxmemory-policy noeviction\ndir /data\n')
    redis_config.chmod(0o644)  # Parent remains root-only; Docker mounts the file individually.
    common = ["--restart", "unless-stopped", "--security-opt", "no-new-privileges:true",
              "--log-opt", "max-size=10m", "--log-opt", "max-file=3", *labels]
    run(["docker", "run", "-d", "--name", REDIS, "--network", NETWORK,
         "--memory", "128m", "--cpus", "0.25", "--pids-limit", "80",
         "--mount", "type=volume,src=" + REDIS_DATA + ",dst=/data",
         "--mount", "type=bind,src=" + str(redis_config) + ",dst=/usr/local/etc/redis/redis.conf,readonly",
         *common, source_redis["Image"], "redis-server", "/usr/local/etc/redis/redis.conf"])
    run(["docker", "run", "--rm", "--network", "none", "--user", "0:0",
         "--mount", "type=volume,src=" + definitions[0]["Name"] + ",dst=/source-defs,readonly",
         "--mount", "type=volume,src=" + DEFS + ",dst=/new-defs",
         *labels, image, "python", "-c", DEFINITION_COPY], timeout=180,
         log=WORK / "definitions.private.log")
    run(["docker", "create", "--name", CLAM, "--network", NETWORK, "--memory", "2g",
         "--cpus", "0.75", "--pids-limit", "160",
         "--mount", "type=volume,src=" + DEFS + ",dst=/var/lib/clamav",
         *common, source_clam["Image"]])
    run(["docker", "network", "connect", FRONT, CLAM])
    run(["docker", "start", CLAM])
    print("ISOLATED_REDIS_AND_CLAMAV=STARTING", flush=True)
    security = ["--read-only", "--tmpfs", "/tmp:rw,nosuid,size=128m,mode=1777",
                "--cap-drop", "ALL", "--pids-limit", "160",
                "--mount", "type=volume,src=" + volume + ",dst=" + BRAIN_ROOT,
                "--mount", "type=bind,src=" + str(hmac) + ",dst=/run/secrets/ak_fcm_relay_hmac,readonly"]
    run(["docker", "create", "--name", API, "--network", NETWORK,
         "--env-file", str(WORK / "api.private.env"), "--memory", "768m", "--cpus", "1",
         "-p", "127.0.0.1:18082:8000", *security, *common, image,
         "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000",
         "--workers", "1", "--access-log", "--proxy-headers"])
    run(["docker", "network", "connect", FRONT, API])
    run(["docker", "start", API])
    print("ISOLATED_API_DEPENDENCY_READINESS=WAITING", flush=True)
    if not health("http://127.0.0.1:18082/api/v1/health/ready", attempts=90):
        run(["docker", "logs", "--tail", "60", API], log=WORK / "api.private.log")
        raise ValueError("Isolated API dependencies not ready; no routing changed")
    run(["docker", "exec", API, "python", "-c", ROLE_PROBE], log=WORK / "role-probe.private.log")
    probe = json.loads(run(["docker", "exec", API, "python", "scripts/companion_readiness.py"],
                          timeout=90, log=WORK / "speech.private.log"))
    if probe.get("status") != "READY_FOR_DEVICE_TEST":
        raise ValueError("Speech infrastructure not ready; no routing changed")
    print("ISOLATED_API_STORAGE_SCANNER_AND_SPEECH_INFRASTRUCTURE=PASS", flush=True)
    run(["docker", "create", "--name", WORKER, "--network", NETWORK,
         "--env-file", str(WORK / "worker.private.env"), "--memory", "512m", "--cpus", "0.5",
         "--no-healthcheck", *security, *common, image, "python", "-m", "app.companion_worker"])
    run(["docker", "network", "connect", FRONT, WORKER])
    run(["docker", "start", WORKER])
    for _ in range(20):
        result = subprocess.run(["docker", "exec", API, "python", "-c", WORKER_PROBE],
                                capture_output=True, timeout=15)
        if result.returncode == 0:
            break
        time.sleep(1)
    else:
        raise ValueError("Companion worker heartbeat unavailable; no routing changed")
    for name in (API, WORKER):
        value = inspect(name)
        if (not value["State"]["Running"] or value["Image"] != prepared["image_id"]
            or set(value["NetworkSettings"]["Networks"]) != {NETWORK, FRONT}):
            raise ValueError("New runtime identity or network isolation mismatch")
    print("ISOLATED_COMPANION_WORKER_HEARTBEAT=PASS", flush=True)
    # Validate with the same capability-free Caddy binary and existing certificates,
    # without touching the running proxy or mounting any certificate writable.
    validation = ["docker", "run", "--rm", "--network", "none", "--read-only",
                  "--tmpfs", "/tmp:rw,nosuid,size=16m", "--cap-drop", "ALL",
                  "--security-opt", "no-new-privileges:true", "--entrypoint", "/usr/bin/caddy"]
    for mount in oldproxy["Mounts"]:
        if mount["Type"] not in ("bind", "volume"):
            raise ValueError("Unexpected isolated HTTPS mount type")
        src = str(newconfig) if mount["Destination"] == "/etc/caddy/Caddyfile" else (
            mount["Name"] if mount["Type"] == "volume" else mount["Source"])
        validation += ["--mount", "type=" + mount["Type"] + ",src=" + src +
                       ",dst=" + mount["Destination"] + ",readonly"]
    validation += [oldproxy["Image"], "validate", "--config", "/etc/caddy/Caddyfile", "--adapter", "caddyfile"]
    run(validation, log=WORK / "proxy-validation.private.log")
    def protected_unchanged():
        return (all(fingerprint(value) == fingerprint(inspect(name)) for name, value in protected.items())
                and hashlib.sha256(SHARED_CONFIG.read_bytes()).hexdigest() == shared_hash)
    if (not protected_unchanged() or config.read_bytes() != original
        or fingerprint(inspect(OLD_PROXY)) != fingerprint(oldproxy)):
        raise ValueError("Protected runtime or isolated proxy changed concurrently")
    print("ISOLATED_HTTPS_CONFIG_VALIDATION=PASS", flush=True)
    def activate_route():
        mounted = run(["docker", "exec", OLD_PROXY, "cat", "/etc/caddy/Caddyfile"])
        if mounted != updated:
            raise ValueError("Isolated config bind did not retain expected contents")
        run(["docker", "restart", OLD_PROXY], timeout=60, log=WORK / "proxy-restart.private.log")
        nonce = secrets.token_hex(16)
        if not health("https://staging.akworldservice.com:8443/api/v1/health/ready?ak_stage_probe=" + nonce, attempts=8):
            raise ValueError("Isolated HTTPS readiness failed")
        access = run(["docker", "logs", "--tail", "100", API], log=WORK / "route-proof.private.log")
        # Docker splits logs between stdout/stderr; search only the retained private log.
        if nonce.encode() not in (WORK / "route-proof.private.log").read_bytes():
            raise ValueError("HTTPS request did not reach the verified new API")
        if not protected_unchanged():
            raise ValueError("Protected runtime changed during isolated route switch")
        evidence = {"source_commit": SOURCE, "api_id": inspect(API)["Id"],
            "worker_id": inspect(WORKER)["Id"], "limited_database_role": ROLE,
            "storage_volume": volume, "redis_isolated": True, "scanner_isolated": True,
            "companion_worker_heartbeat": True, "dependency_readiness": True,
            "speech_infrastructure": probe, "isolated_https_routing": True,
            "protected_runtime_unchanged": True, "fcm_fallback": "DISABLED_PENDING_DEVICE_ACCEPTANCE",
            "physical_acceptance": "NOT_TESTED"}
        with (WORK / "runtime-ready.private.json").open("x") as handle:
            json.dump(evidence, handle, indent=2)
    def rollback_route():
        run(["docker", "restart", OLD_PROXY], timeout=60, log=WORK / "rollback.private.log")
        restored = (run(["docker", "exec", OLD_PROXY, "cat", "/etc/caddy/Caddyfile"]) == original)
        restored = restored and health("https://staging.akworldservice.com:8443/api/v1/health/ready", attempts=8)
        print("ISOLATED_ROUTING_ROLLBACK=" + ("RESTORED_AND_READY" if restored else "BLOCKED"), flush=True)
        if not restored:
            raise RuntimeError("Isolated HTTPS rollback verification failed")
    guarded_route_switch(config, original, updated, activate_route, rollback_route)
    print("ISOLATED_API_AND_COMPANION_WORKER=PASS")
    print("DATABASE_REDIS_STORAGE_CLAMAV_READINESS=PASS")
    print("EXISTING_PAIRING_COPY_AND_SIGNING_KEY=UNCHANGED")
    print("ISOLATED_HTTPS_ROUTE_TO_TESTED_SOURCE=PASS")
    print("CANDIDATE_URL=https://staging.akworldservice.com:8443")
    print("PROTECTED_RUNTIME_UNCHANGED=PASS SHARED_PROXY_RESTARTED=NO")
    print("SOURCE_DATABASE_WRITE=NO SOURCE_STORAGE_WRITE=NO SECRET_PRINTED=NO")
    print("FCM_FALLBACK=DISABLED_PENDING_DEVICE_ACCEPTANCE")
    print("PHYSICAL_ACCEPTANCE=NOT_TESTED FINAL_INSTALLER=NOT_RELEASED")

if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        # Stop only newly created API/worker after a refusal; keep old route and all recovery data.
        if CREATED_THIS_RUN:
            for name in (WORKER, API):
                try:
                    value = inspect(name)
                    if value["Config"].get("Labels", {}).get("ak.scope") == "executive-companion-isolated-runtime":
                        subprocess.run(["docker", "stop", "-t", "10", name], capture_output=True, timeout=20)
                except Exception:
                    pass
        print("STOP=" + (str(error) if isinstance(error, (ValueError, RuntimeError)) else type(error).__name__))
        raise SystemExit(1)
