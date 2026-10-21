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
from companion_prepare_delivery_image import dockerfile_text, verify_source_context
from companion_project_upgrade_policy import (
    verify_active, verify_protected_snapshot, host_boot_time, RETIRED_CANDIDATE,
)

SOURCE = ""  # Set once by the pinned rollout launcher before main().
ROOT = Path("/home/akadmin/AK_COMPANION_PREPARED_ed0db86")
PRIOR = ROOT / "specialist-image-9e62adb/recovery-openai-v2-20261021"
WORK = ROOT / "project-image-unconfigured"
API = "ak-companion-api-9e62adb"
WORKER = "ak-companion-worker-9e62adb"
IMAGE = ""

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
    import re
    if not re.fullmatch(r"[0-9a-f]{40}",SOURCE):
        raise ValueError("Pinned project source required")
    if os.geteuid()!=0 or socket.gethostname()!="srv1909543":
        raise ValueError("Existing VPS root terminal required")
    if ROOT.is_symlink() or ROOT.stat().st_uid!=0 or ROOT.stat().st_mode & 0o077:
        raise ValueError("Protected preparation folder changed")
    if WORK.exists() or WORK.is_symlink():
        raise ValueError("Streaming preparation already exists or unsupported recovery requested")
    ready=json.loads((PRIOR/"runtime-ready.private.json").read_text())
    protected=json.loads((ROOT/"isolated-runtime/protected-baseline.private.json").read_text())
    names=list(protected)+[API,WORKER,"ak-companion-https-candidate-3a316e3-execfix"]
    before={name:inspect(name) for name in names}
    verify_protected_snapshot(protected,{name:before[name] for name in protected},host_boot_time())
    verify_active(ready,before[API],before[WORKER])
    if any(not value["State"]["Running"] for name,value in before.items() if name!=RETIRED_CANDIDATE):
        raise ValueError("Expected running service unavailable")
    base="ak-companion-api-candidate:9e62adb"
    if inspect(base)["Id"]!=before[API]["Image"]:
        raise ValueError("Verified active base image changed")
    if shutil.disk_usage(ROOT).free<1024**3:
        raise ValueError("At least 1 GiB free disk required")
    existing=subprocess.run(["docker","image","inspect",IMAGE],capture_output=True,timeout=15)
    if existing.returncode==0:
        raise ValueError("Next candidate image exists; nothing overwritten")
    git("fetch","origin","feature/executive-companion-completion-checkpoint-20261015")
    if git("diff","9e62adb8d389db037f1b7649f3ff0133f33b5da9",SOURCE,"--",
           "apps/api/pyproject.toml","apps/api/alembic").strip():
        raise ValueError("Dependencies or schema changed; this bounded image update is not applicable")
    from companion_project_upgrade_policy import verify_change_paths, PRIOR_SOURCE
    verify_change_paths(git("diff","--name-only",PRIOR_SOURCE,SOURCE,"--","apps/api").decode().splitlines())
    archive=git("archive",SOURCE,"apps/api")
    expected=hashlib.sha256(git("show",SOURCE+":apps/api/app/services/companion_project.py")).hexdigest()
    shared=Path("/opt/ak-shared-edge/Caddyfile")
    shared_hash=hashlib.sha256(shared.read_bytes()).hexdigest()
    context=WORK/"context"
    dockerfile=context/"Dockerfile"
    WORK.mkdir(mode=0o700)
    (WORK/"reboot-continuity.private.json").write_text(json.dumps({
        "host_boot":host_boot_time().isoformat(),
        "original_baseline_sha256":hashlib.sha256(
            (ROOT/"isolated-runtime/protected-baseline.private.json").read_bytes()).hexdigest(),
        "original_baseline_overwritten":False,
        "retired_candidate_restarted":False,
        "allowed_differences":["confirmed_boot_start_time","null_empty_dns","mount_order"],
    },indent=2))
    (WORK/"baseline.private.json").write_text(json.dumps(before,indent=2))
    context.mkdir(mode=0o700)
    with tarfile.open(fileobj=io.BytesIO(archive)) as source:
        source.extractall(context,filter="data")
    verify_source_context(context,archive)
    dockerfile.write_text(dockerfile_text(base))
    print("PROJECT_CANDIDATE_IMAGE=BUILDING (active services stay online)",flush=True)
    run(["docker","build","--network","none","--label","ak.source="+SOURCE,
         "-t",IMAGE,str(context)],timeout=300,log=WORK/"build.private.log")
    image_id=inspect(IMAGE)["Id"]
    check=("import hashlib; from pathlib import Path; "
           "import app.companion_worker; import app.services.companion_project as d; "
           "p=Path(d.__file__); "
           "assert str(p)=='/app/apps/api/app/services/companion_project.py'; "
           "assert hashlib.sha256(p.read_bytes()).hexdigest()=='"+expected+"'; "
           "import os; assert os.getuid()==999; "
           "print('PROJECT_IMAGE_IMPORT_AND_SOURCE=PASS')")
    run(["docker","run","--rm","--network","none","--read-only","--memory","384m",
         "--cap-drop","ALL","--security-opt","no-new-privileges:true",
         "--tmpfs","/tmp:rw,nosuid,size=32m",
         "--env-file",str(PRIOR/"api.private.env"),
         IMAGE,"python","-c",check],log=WORK/"offline.private.log")
    if any(fingerprint(value)!=fingerprint(inspect(name)) for name,value in before.items()):
        raise ValueError("Active service changed concurrently")
    if hashlib.sha256(shared.read_bytes()).hexdigest()!=shared_hash:
        raise ValueError("Shared routing changed concurrently")
    with (WORK/"image-ready.private.json").open("x") as handle:
        json.dump({"source_commit":SOURCE,"image":IMAGE,"image_id":image_id,
            "source_sha256":expected,"archive_sha256":hashlib.sha256(archive).hexdigest(),
            "active_runtime_changed":False,"fcm_settings_changed":False,"physical_acceptance":"NOT_TESTED"},handle,indent=2)
    print("PROJECT_IMAGE_IMPORT_AND_SOURCE=PASS")
    print("CANDIDATE_IMAGE="+IMAGE)
    print("ACTIVE_API_WORKER_AND_HTTPS_UNCHANGED=PASS")
    print("FCM_SETTINGS_CHANGED=NO DATABASE_MIGRATION=NO SECRET_PRINTED=NO")
    print("NEXT_RUNTIME_ROLLOUT=PENDING PHYSICAL_ACCEPTANCE=NOT_TESTED")

if __name__=="__main__":
    try:
        main()
    except Exception as error:
        print("STOP="+(str(error) if isinstance(error,(ValueError,RuntimeError)) else type(error).__name__))
        raise SystemExit(1)


