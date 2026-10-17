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


def dockerfile_text(base):
    # Inherited packaging artifacts may be root-owned; only the image build uses root.
    return ("FROM "+base+"\nUSER root\nWORKDIR /app/apps/api\n"
        "COPY --chown=999:999 apps/api/ /app/apps/api/\n"
        "RUN chmod -R a+rX /app/apps/api\nUSER akworld\n")

def legacy_dockerfile_text(base):
    return ("FROM "+base+"\nWORKDIR /app/apps/api\n"
        "COPY --chown=999:999 apps/api/ /app/apps/api/\n"
        "RUN chmod -R a+rX /app/apps/api\nUSER akworld\n")

def verify_source_context(context, archive):
    expected = {}
    with tarfile.open(fileobj=io.BytesIO(archive)) as source:
        for member in source.getmembers():
            relative = Path(member.name)
            if relative.is_absolute() or ".." in relative.parts or member.issym() or member.islnk():
                raise ValueError("Unexpected archive member in protected build context")
            if member.isfile():
                expected[relative.as_posix()] = source.extractfile(member).read()
            elif not member.isdir():
                raise ValueError("Unexpected special archive member")
    actual = set()
    for item in context.rglob("*"):
        if item.is_symlink():
            raise ValueError("Symlink in protected build context")
        if item.is_file():
            relative = item.relative_to(context).as_posix()
            if relative != "Dockerfile":
                actual.add(relative)
                if relative not in expected or item.read_bytes() != expected[relative]:
                    raise ValueError("Prepared source changed; permission-only recovery refused")
        elif not item.is_dir():
            raise ValueError("Special file in protected build context")
    if actual != set(expected):
        raise ValueError("Prepared source set differs from tested archive")

def main(*, resume_permission_failure=False):
    os.umask(0o077)
    if os.geteuid()!=0 or socket.gethostname()!="srv1909543":
        raise ValueError("Existing VPS root terminal required")
    if ROOT.is_symlink() or ROOT.stat().st_uid!=0 or ROOT.stat().st_mode & 0o077:
        raise ValueError("Protected preparation folder changed")
    resuming = WORK.exists()
    if WORK.is_symlink() or (resuming and not resume_permission_failure):
        raise ValueError("Image preparation already exists; nothing overwritten")
    if resume_permission_failure and not resuming:
        raise ValueError("Confirmed failed preparation required for targeted recovery")
    if resuming:
        if WORK.stat().st_uid!=0 or WORK.stat().st_mode & 0o077:
            raise ValueError("Protected failed preparation folder changed")
        if any((WORK/name).exists() for name in ("image-ready.private.json","offline.private.log","rollout")):
            raise ValueError("Preparation advanced beyond confirmed permission failure; recovery refused")
        log=WORK/"build.private.log"
        if not log.is_file() or log.is_symlink():
            raise ValueError("Confirmed private build failure evidence missing")
        evidence=log.read_bytes()
        if b"chmod" not in evidence or b"Operation not permitted" not in evidence:
            raise ValueError("Build failure differs from confirmed chmod permission error")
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
    context=WORK/"context"
    dockerfile=context/"Dockerfile"
    if resuming:
        saved=json.loads((WORK/"baseline.private.json").read_text())
        if set(saved)!=set(before) or any(fingerprint(saved[name])!=fingerprint(value) for name,value in before.items()):
            raise ValueError("Active runtime changed since failed build; recovery refused")
        if context.is_symlink() or dockerfile.is_symlink() or not context.is_dir():
            raise ValueError("Protected failed build context changed")
        verify_source_context(context,archive)
        if dockerfile.read_text()!=legacy_dockerfile_text(base):
            raise ValueError("Failed Dockerfile differs from confirmed baseline")
        with (WORK/"Dockerfile.before-permission-fix").open("xb") as handle:
            handle.write(dockerfile.read_bytes())
        with (WORK/"build.before-permission-fix.private.log").open("xb") as handle:
            handle.write((WORK/"build.private.log").read_bytes())
        print("FAILED_BUILD_SOURCE_AND_RUNTIME_BASELINE=VERIFIED",flush=True)
    else:
        WORK.mkdir(mode=0o700)
        (WORK/"baseline.private.json").write_text(json.dumps(before,indent=2))
        context.mkdir(mode=0o700)
        with tarfile.open(fileobj=io.BytesIO(archive)) as source:
            source.extractall(context,filter="data")
    dockerfile.write_text(dockerfile_text(base))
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
