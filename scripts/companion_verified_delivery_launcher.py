"""Checksum-pinned owner launcher. Its worker survives terminal/network disconnects."""
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time

SOURCE="776d5398bf7464775f8c55429c050622e10fab8c"
MANIFEST_SHA="94ac64621cdf89d2b533b41debedda1637042af304565ca34a618d472ccdc801"
NAMES=("Executive Companion Engineering Acceptance Gates","Consolidated Companion Candidate","Companion Delivery Tools")
FOLDER=Path("/root/ak_companion_final_"+SOURCE[:7])
UNIT="ak-companion-delivery-"+SOURCE[:7]


def require_host():
    if os.geteuid()!=0 or socket.gethostname()!="srv1909543":
        raise ValueError("Existing VPS root terminal required")


def checked_manifest(raw):
    if hashlib.sha256(raw).hexdigest()!=MANIFEST_SHA:
        raise ValueError("Finalization manifest checksum mismatch")
    manifest=json.loads(raw)
    if manifest.get("schema")!=1 or manifest.get("entrypoint")!="companion_complete_delivery.py" or len(manifest.get("files",{}))!=12:
        raise ValueError("Unexpected finalization manifest")
    return manifest


def wait_for_builds(fetch_runs, *, sleep=time.sleep, clock=time.monotonic, emit=print):
    deadline=clock()+3600
    while clock()<deadline:
        runs=fetch_runs();states=[]
        for name in NAMES:
            relevant=sorted([r for r in runs if r.get("name")==name and r.get("head_sha")==SOURCE],key=lambda r:r["id"])
            row=relevant[-1] if relevant else None
            if row and row.get("status")=="completed" and row.get("conclusion")!="success":
                raise ValueError("GitHub gate failed; VPS unchanged: "+name)
            states.append(bool(row and row.get("status")=="completed" and row.get("conclusion")=="success"))
        if all(states):
            emit("EXACT_SOURCE_ENGINEERING_BUILDS_AND_DELIVERY_TOOLS=PASS",flush=True)
            return
        emit("GITHUB_BUILD_GATES=WAITING VPS_UNCHANGED=YES",flush=True)
        sleep(20)
    raise ValueError("Build wait deadline exceeded; no VPS rollout attempted")


def git(*args):
    result=subprocess.run(["sudo","-Hu","akadmin","env","GIT_TERMINAL_PROMPT=0","git","-C",
        "/opt/ak-world-ai-os/current",*args],capture_output=True,timeout=180)
    if result.returncode:raise ValueError("Git operation failed; credentials withheld")
    return result.stdout


def verify_context(manifest):
    if FOLDER.is_symlink() or not FOLDER.is_dir() or FOLDER.stat().st_uid!=0 or FOLDER.stat().st_mode&0o077:
        raise ValueError("Private work folder permissions changed")
    for name,item in manifest["files"].items():
        if Path(name).name!=name or not name.endswith(".py"):raise ValueError("Unexpected script name")
        p=FOLDER/name
        if (p.is_symlink() or not p.is_file() or p.stat().st_uid!=0 or p.stat().st_mode&0o077
            or hashlib.sha256(p.read_bytes()).hexdigest()!=item["sha256"]):
            raise ValueError("Verified script changed")


def worker():
    require_host()
    manifest=checked_manifest((FOLDER/"manifest.private.json").read_bytes())
    verify_context(manifest)
    sys.path.insert(0,str(FOLDER))
    import companion_sign_android_delivery as transport
    token=transport.credential()
    def runs():
        return json.loads(transport.request(f"https://api.github.com/repos/{transport.REPO}/actions/runs?head_sha={SOURCE}&per_page=50",
            token,limit=4*1024*1024))["workflow_runs"]
    wait_for_builds(runs)
    import companion_complete_delivery
    companion_complete_delivery.main(SOURCE)


def resume_failed_github_gate():
    """Resume only the verified pre-rollout GitHub failure; retain its audit log."""
    require_host()
    manifest=checked_manifest((FOLDER/"manifest.private.json").read_bytes())
    verify_context(manifest)
    state=subprocess.run(["systemctl","is-active",UNIT],capture_output=True,text=True,timeout=15).stdout.strip()
    if state in {"active","activating"}:
        raise ValueError("Existing finalization is still active")
    log=FOLDER/"delivery.safe.log"
    expected="STOP=GitHub gate failed; VPS unchanged: Consolidated Companion Candidate"
    if (log.is_symlink() or not log.is_file() or log.stat().st_uid!=0
        or log.stat().st_mode&0o077 or log.read_text().strip()!=expected):
        raise ValueError("Only the known pre-rollout packaging failure can be resumed")
    archived=FOLDER/"delivery.github-gate-failed.safe.log"
    if archived.exists() or archived.is_symlink():
        raise ValueError("Recovery already attempted; inspect retained output")
    log.rename(archived)
    print("PRE_ROLLOUT_FAILURE_RETAINED=YES EXACT_SOURCE_GATES_STILL_REQUIRED=YES",flush=True)
    main()


def main():
    require_host();os.umask(0o077)
    git("fetch","origin","feature/executive-companion-completion-checkpoint-20261015")
    raw=git("show",SOURCE+":scripts/companion_finalization_manifest.json")
    manifest=checked_manifest(raw)
    if FOLDER.is_symlink():raise ValueError("Unexpected work folder symlink")
    if not FOLDER.exists():FOLDER.mkdir(mode=0o700)
    if not FOLDER.is_dir() or FOLDER.stat().st_uid!=0 or FOLDER.stat().st_mode&0o077:
        raise ValueError("Private work folder permissions changed")
    for name,item in manifest["files"].items():
        if Path(name).name!=name or not name.endswith(".py"):raise ValueError("Unexpected script name")
        content=git("show",SOURCE+":"+item["path"])
        if hashlib.sha256(content).hexdigest()!=item["sha256"]:raise ValueError("Script checksum mismatch")
        target=FOLDER/name
        if target.is_symlink():raise ValueError("Unexpected script symlink")
        if target.exists():
            if not target.is_file() or target.stat().st_uid!=0 or target.read_bytes()!=content:raise ValueError("Existing verified script differs")
        else:
            with target.open("xb") as stream:stream.write(content)
        target.chmod(0o700)
    record=FOLDER/"manifest.private.json"
    if record.is_symlink() or (record.exists() and record.read_bytes()!=raw):raise ValueError("Existing manifest differs")
    if not record.exists():
        with record.open("xb") as stream:stream.write(raw)
    verify_context(manifest)
    print("VERIFIED_FINALIZATION_SCRIPTS=PASS",flush=True)
    log=FOLDER/"delivery.safe.log"
    if log.is_symlink():raise ValueError("Unexpected log symlink")
    def active():
        return subprocess.run(["systemctl","is-active",UNIT],capture_output=True,text=True,timeout=15).stdout.strip() in {"active","activating"}
    if not active() and log.exists():
        print(log.read_text(errors="replace")[-12000:],flush=True)
        print("EXISTING_ATTEMPT_SHOWN=YES NOTHING_RERUN=YES")
        return
    if not active():
        result=subprocess.run(["systemd-run","--unit="+UNIT,"--collect","--property=UMask=0077",
            "--property=RuntimeMaxSec=5400","--property=WorkingDirectory="+str(FOLDER),
            "--property=StandardOutput=append:"+str(log),"--property=StandardError=append:"+str(log),
            sys.executable,"-u",str(Path(__file__).resolve()),"--worker"],capture_output=True,timeout=30)
        if result.returncode:raise ValueError("Background finalization could not start; nothing installed")
    print("BACKGROUND_FINALIZATION=RUNNING (Internet disconnect se task nahi rukega)",flush=True)
    offset=0
    while True:
        if log.exists():
            with log.open("r",errors="replace") as stream:
                stream.seek(offset);new=stream.read();offset=stream.tell()
            if new:print(new,end="",flush=True)
        if not active():
            time.sleep(1)
            if log.exists():
                with log.open("r",errors="replace") as stream:stream.seek(offset);print(stream.read(),end="",flush=True)
            break
        time.sleep(2)
    print("OUTPUT_COMPLETE: Yeh output send kar dein.")


if __name__=="__main__":
    try:
        if sys.argv[1:]==["--worker"]:worker()
        elif sys.argv[1:]==["--resume-github-retry"]:resume_failed_github_gate()
        elif not sys.argv[1:]:main()
        else:raise ValueError("Unsupported launcher arguments")
    except Exception as error:
        print("STOP="+(str(error) if isinstance(error,ValueError) else type(error).__name__))
        raise SystemExit(1)
