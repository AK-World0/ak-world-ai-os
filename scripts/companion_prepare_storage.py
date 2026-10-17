"""Prepare isolated Company Brain objects; never activate API, worker, or routing."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess

SOURCE = "ed0db86d5e2bf31fd22f11060f4a1c1fd12be82a"
ROOT = Path("/home/akadmin/AK_COMPANION_PREPARED_ed0db86")
WORK = ROOT / "isolated-storage"
DATABASE = "ak-companion-db-ed0db86"
NETWORK = "ak-companion-isolated-ed0db86"
VOLUME = "ak-companion-brain-ed0db86"
COPY = "ak-companion-brain-copy-ed0db86"

def run(args, payload=None, timeout=60, log=None):
    result = subprocess.run(args, input=payload, capture_output=True, timeout=timeout)
    if log:
        Path(log).write_bytes(result.stdout + b"\n" + result.stderr)
    if result.returncode:
        raise RuntimeError("Operation failed; diagnostic values withheld")
    return result.stdout

def inspect(name):
    return json.loads(run(["docker", "inspect", name]))[0]

def fingerprint(value):
    return value["Id"], value["Image"], value["State"]["StartedAt"]

def read_env(path):
    result = {}
    for line in path.read_text().splitlines():
        key, separator, value = line.partition("=")
        if not separator or not key.replace("_", "").isalnum() or any(c in value for c in ("\r", "\x00")):
            raise ValueError("Invalid private environment")
        result[key] = value
    return result

def main():
    os.umask(0o077)
    if os.geteuid() != 0 or socket.gethostname() != "srv1909543":
        raise ValueError("Existing VPS root terminal required")
    if ROOT.is_symlink() or ROOT.stat().st_uid != 0 or ROOT.stat().st_mode & 0o077:
        raise ValueError("Protected preparation folder changed")
    if WORK.exists() or WORK.is_symlink():
        raise ValueError("Storage work folder exists; nothing overwritten")
    ready = json.loads((ROOT / "isolated-db/database-ready.private.json").read_text())
    prepared = json.loads((ROOT / "prepared.json").read_text())
    if ready["source_commit"] != SOURCE or prepared["source_commit"] != SOURCE or not ready["pairing_preserved"]:
        raise ValueError("Verified isolated database required")
    if inspect(DATABASE)["Id"] != ready["database_container_id"]:
        raise ValueError("Isolated database changed")
    if inspect(prepared["image"])["Id"] != prepared["image_id"]:
        raise ValueError("Tested API image changed")
    baseline = json.loads((ROOT / "isolated-db/protected-baseline.private.json").read_text())
    before = {name: inspect(name) for name in baseline}
    if any(fingerprint(value) != fingerprint(baseline[name]) for name, value in before.items()):
        raise ValueError("Protected runtime changed")
    if shutil.disk_usage(ROOT).free < 3 * 1024**3:
        raise ValueError("At least 3 GiB free disk required")
    names = run(["docker", "ps", "-a", "--format", "{{.Names}}"]).decode().splitlines()
    volumes = run(["docker", "volume", "ls", "--format", "{{.Name}}"]).decode().splitlines()
    if COPY in names or VOLUME in volumes:
        raise ValueError("Storage resources already exist; nothing reused")
    env = read_env(ROOT / "isolated-db/runtime.private.env")
    if env.get("BRAIN_STORAGE_BACKEND", "").lower() != "s3":
        raise ValueError("Expected existing S3 Company Brain source")
    helper = Path(__file__).with_name("companion_copy_brain.py")
    if not helper.is_file():
        raise ValueError("Verified storage helper unavailable")
    WORK.mkdir(mode=0o700)
    code = WORK / "companion_copy_brain.py"
    code.write_bytes(helper.read_bytes())
    code.chmod(0o644)
    scope = WORK / "scope.private.json"
    plan = json.loads((ROOT / "isolation-plan.private.json").read_text())
    scope.write_text(json.dumps({"selected_scope": plan["selected_scope"]}))
    scope.chmod(0o644)
    labels = ["--label", "ak.scope=executive-companion-isolated-storage",
              "--label", "ak.source=" + SOURCE]
    run(["docker", "volume", "create", *labels, VOLUME])
    run(["docker", "run", "--rm", "--network", "none", "--user", "0:0",
         "--mount", "type=volume,src=" + VOLUME + ",dst=/brain",
         *labels, prepared["image"], "python", "-c",
         "import os; os.chown('/brain',999,999); os.chmod('/brain',0o700)"])
    run(["docker", "create", "--name", COPY, "--network", NETWORK,
         "--env-file", str(ROOT / "isolated-db/runtime.private.env"),
         "--read-only", "--memory", "384m", "--cpus", "0.5", "--pids-limit", "80",
         "--tmpfs", "/tmp:rw,nosuid,size=32m", "--cap-drop", "ALL",
         "--security-opt", "no-new-privileges:true",
         "--mount", "type=volume,src=" + VOLUME + ",dst=/var/lib/ak-companion-brain",
         "--mount", "type=bind,src=" + str(code) + ",dst=/opt/companion_copy_brain.py,readonly",
         "--mount", "type=bind,src=" + str(scope) + ",dst=/run/ak-scope.json,readonly",
         *labels, prepared["image"], "python", "/opt/companion_copy_brain.py"])
    run(["docker", "network", "connect", "ak-world-ai-os-staging_backend", COPY])
    print("SELECTED_COMPANY_BRAIN_COPY=RUNNING (source GET only)", flush=True)
    raw = run(["docker", "start", "-a", COPY], timeout=900, log=WORK / "copy.private.log")
    state = inspect(COPY)["State"]
    if state["Running"] or state["ExitCode"] != 0:
        raise ValueError("Storage copy refused; private evidence retained")
    result = json.loads(raw)
    if result.get("all_document_checksums_verified") is not True or result.get("source_storage_write") is not False:
        raise ValueError("Storage verification incomplete")
    if any(fingerprint(value) != fingerprint(inspect(name)) for name, value in before.items()):
        raise ValueError("Protected runtime changed concurrently")
    result.update({"source_commit": SOURCE, "volume": VOLUME,
                   "volume_metadata": json.loads(run(["docker", "volume", "inspect", VOLUME]))[0],
                   "copy_container_id": inspect(COPY)["Id"],
                   "helper_sha256": hashlib.sha256(code.read_bytes()).hexdigest(),
                   "api_started": False, "worker_started": False,
                   "public_routing_changed": False, "physical_acceptance": "NOT_TESTED"})
    with (WORK / "storage-ready.private.json").open("x") as handle:
        json.dump(result, handle, indent=2)
    print("ISOLATED_COMPANY_BRAIN_STORAGE=PASS")
    print("DOCUMENTS_COPIED=" + str(result["documents_copied"]) + " BYTES_COPIED=" + str(result["bytes_copied"]))
    print("SOURCE_STORAGE_WRITE=NO SOURCE_DATABASE_WRITE=NO")
    print("PROTECTED_RUNTIME_UNCHANGED=PASS")
    print("API_STARTED=NO WORKER_STARTED=NO PUBLIC_ROUTING_CHANGED=NO SECRET_PRINTED=NO")
    print("RUNTIME_ACTIVATION=PENDING PHYSICAL_ACCEPTANCE=NOT_TESTED")

if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print("STOP=" + (str(error) if isinstance(error, (ValueError, RuntimeError)) else type(error).__name__))
        raise SystemExit(1)
