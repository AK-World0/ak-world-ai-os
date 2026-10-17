"""Build the next isolated image only; do not change active containers, env, database or routes."""
import hashlib
import io
import json
import os
from pathlib import Path
import socket
import shutil
import subprocess
import tarfile

SOURCE = "d035dcf5c4e76da3ec65556a0d79abf8bc453c1c"
ROOT = Path("/home/akadmin/AK_COMPANION_PREPARED_ed0db86")
WORK = ROOT / "delivery-image-d035dcf"
API = "ak-companion-api-ed0db86"
WORKER = "ak-companion-worker-ed0db86"
IMAGE = "ak-companion-api-candidate:d035dcf"

def run(args, *, payload=None, timeout=60, log=None):
    result = subprocess.run(args, input=payload, capture_output=True, timeout=timeout)
    if log:
        Path(log).write_bytes(result.stdout + b"\n" + result.stderr)
    if result.returncode:
        raise RuntimeError("Operation failed; sensitive diagnostic values withheld")
    return result.stdout

def inspect(name):
    return json.loads(run(["docker", "inspect", name]))[0]

def fingerprint(value):
    return value["Id"], value["Image"], value["State"]["StartedAt"]

def git(*args):
    return run(["sudo", "-Hu", "akadmin", "env", "GIT_TERMINAL_PROMPT=0",
        "git", "-C", "/opt/ak-world-ai-os/current", *args], timeout=180)

def main():
    os.umask(0o077)
    if os.geteuid()!=0 or socket.gethostname()!="srv1909543":
        raise ValueError("Existing VPS root terminal required")
    if ROOT.is_symlink() or ROOT.stat().st_uid!=0 or ROOT.stat().st_mode & 0o077:
        raise ValueError("Protected preparation folder changed")
    if WORK.exists() or WORK.is_symlink():
        raise ValueError("Image preparation already exists; nothing overwritten")
    ready=json.loads((ROOT/"isolated-runtime/runtime-ready.private.json").read_text())
    if ready.get("isolated_https_routing") is not True or ready.get("protected_runtime_unchanged") is not True:
        raise ValueError("Verified isolated runtime required")
    protected=json.loads((ROOT/"isolated-runtime/protected-baseline.private.json").read_text())
    names=list(protected)+[API,WORKER,"ak-companion-https-candidate-3a316e3-execfix"]
    before={name:inspect(name) for name in names}
    if any(fingerprint(before[name])!=fingerprint(old) for name,old in protected.items()):
        raise ValueError("Protected original runtime changed")
    if before[API]["Id"]!=ready["api_id"] or before[WORKER]["Id"]!=ready["worker_id"]:
        raise ValueError("Verified companion runtime changed")
    if any(not value["State"]["Running"] for value in before.values()):
        raise ValueError("Expected running service unavailable")
    prepared=json.loads((ROOT/"prepared.json").read_text())
    base=prepared["image"]
    if inspect(base)["Id"]!=before[API]["Image"]:
        raise ValueError("Verified local base image changed")
    if shutil.disk_usage(ROOT).free<1024**3:
        raise ValueError("At least 1 GiB free disk required")
    existing=subprocess.run(["docker","image","inspect",IMAGE],capture_output=True,timeout=15)
    if existing.returncode==0:
        raise ValueError("Next candidate image exists; nothing overwritten")
    git("fetch","origin","feature/executive-companion-completion-checkpoint-20261015")
    if git("diff","ed0db86d5e2bf31fd22f11060f4a1c1fd12be82a",SOURCE,"--",
           "apps/api/pyproject.toml","apps/api/alembic").strip():
        raise ValueError("Dependencies or schema changed; this bounded image update is not applicable")
    archive=git("archive",SOURCE,"apps/api")
    expected=hashlib.sha256(git("show",SOURCE+":apps/api/app/services/companion_delivery.py")).hexdigest()
    shared=Path("/opt/ak-shared-edge/Caddyfile")
    shared_hash=hashlib.sha256(shared.read_bytes()).hexdigest()
    WORK.mkdir(mode=0o700)
    (WORK/"baseline.private.json").write_text(json.dumps(before,indent=2))
    context=WORK/"context"
    context.mkdir(mode=0o700)
    with tarfile.open(fileobj=io.BytesIO(archive)) as source:
        source.extractall(context,filter="data")
    dockerfile=context/"Dockerfile"
    dockerfile.write_text("FROM "+base+"\n"
        "WORKDIR /app/apps/api\n"
        "COPY --chown=999:999 apps/api/ /app/apps/api/\n"
        "RUN chmod -R a+rX /app/apps/api\n"
        "USER akworld\n")
    print("SCOPED_FCM_CANDIDATE_IMAGE=BUILDING (active services stay online)",flush=True)
    run(["docker","build","--network","none","--label","ak.source="+SOURCE,
         "-t",IMAGE,str(context)],timeout=300,log=WORK/"build.private.log")
    image_id=inspect(IMAGE)["Id"]
    check=("import hashlib; from pathlib import Path; "
           "import app.companion_worker; import app.services.companion_delivery as d; "
           "p=Path(d.__file__); "
           "assert str(p)=='/app/apps/api/app/services/companion_delivery.py'; "
           "assert hashlib.sha256(p.read_bytes()).hexdigest()=='"+expected+"'; "
           "assert d.DeliveryScope.from_environment({}) is None; "
           "print('SCOPED_FCM_IMAGE_IMPORT_AND_SOURCE=PASS')")
    run(["docker","run","--rm","--network","none","--read-only","--memory","384m",
         "--cap-drop","ALL","--security-opt","no-new-privileges:true",
         "--tmpfs","/tmp:rw,nosuid,size=32m",
         "--env-file",str(ROOT/"isolated-runtime/api.private.env"),
         IMAGE,"python","-c",check],log=WORK/"offline.private.log")
    if any(fingerprint(value)!=fingerprint(inspect(name)) for name,value in before.items()):
        raise ValueError("Active service changed concurrently")
    if hashlib.sha256(shared.read_bytes()).hexdigest()!=shared_hash:
        raise ValueError("Shared routing changed concurrently")
    with (WORK/"image-ready.private.json").open("x") as handle:
        json.dump({"source_commit":SOURCE,"image":IMAGE,"image_id":image_id,
            "source_sha256":expected,"archive_sha256":hashlib.sha256(archive).hexdigest(),
            "active_runtime_changed":False,"fcm_enabled":False,"physical_acceptance":"NOT_TESTED"},handle,indent=2)
    print("SCOPED_FCM_IMAGE_IMPORT_AND_SOURCE=PASS")
    print("CANDIDATE_IMAGE="+IMAGE)
    print("ACTIVE_API_WORKER_AND_HTTPS_UNCHANGED=PASS")
    print("FCM_ENABLED=NO DATABASE_MIGRATION=NO SECRET_PRINTED=NO")
    print("NEXT_RUNTIME_ROLLOUT=PENDING PHYSICAL_ACCEPTANCE=NOT_TESTED")

if __name__=="__main__":
    try:
        main()
    except Exception as error:
        print("STOP="+(str(error) if isinstance(error,(ValueError,RuntimeError)) else type(error).__name__))
        raise SystemExit(1)
