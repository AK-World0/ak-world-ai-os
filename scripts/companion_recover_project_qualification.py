"""Recover only the known synthetic-grants preflight failure; reuse tested binaries."""
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
import fcntl

SOURCE = "776d5398bf7464775f8c55429c050622e10fab8c"
UNIT = "ak-companion-project-qualification-recovery"
FOLDER = Path(__file__).resolve().parent


def require_known_failure(text):
    errors = [line for line in text.splitlines() if line.startswith("ValueError:")]
    expected = "ValueError: Existing paired Windows file read/write and browser grants required"
    if errors != [expected] or "LIVE_PROJECT_PROVIDER_PROPOSAL=PASS" in text:
        raise ValueError("Only the recorded synthetic-grants preflight failure can be recovered")


def worker():
    import companion_sign_android_delivery as transport
    import companion_verified_delivery_launcher as launcher
    token = transport.credential()
    launcher.wait_for_builds(lambda: json.loads(transport.request(
        f"https://api.github.com/repos/{transport.REPO}/actions/runs?head_sha={SOURCE}&per_page=50",
        token, limit=4*1024*1024))["workflow_runs"])
    import companion_prepare_project_image as build
    build.SOURCE = SOURCE
    build.WORK = build.ROOT / ("project-image-" + SOURCE[:7])
    build.IMAGE = "ak-companion-api-candidate:" + SOURCE[:7]
    import companion_rollout_projects as rollout
    import companion_activate_runtime as guard
    from companion_project_upgrade_policy import verify_active, verify_protected_snapshot, host_boot_time
    work = build.WORK / "rollout"
    failed = build.WORK / "rollout.synthetic-grants-failed"
    with (FOLDER / "recovery.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if failed.exists() or work.is_symlink() or not work.is_dir():
            raise ValueError("Recovery already attempted or rollout evidence missing")
        require_known_failure((work / "project-provider-qualification.private.log").read_text())
        if (work / "runtime-ready.private.json").exists():
            raise ValueError("Successful rollout exists; recovery refused")
        before = json.loads((work / "baseline.private.json").read_text())
        ready = json.loads((build.PRIOR / "runtime-ready.private.json").read_text())
        verify_active(ready, guard.inspect(build.API), guard.inspect(build.WORKER))
        verify_protected_snapshot(before, {name: guard.inspect(name) for name in before}, host_boot_time())
        proxy = guard.inspect(rollout.PROXY)
        from companion_runtime_policy import proxy_config_location
        config, _ = proxy_config_location(proxy, "/home/akadmin/AK_COMPANION_CANDIDATE_3a316e3/https")
        if config.read_bytes() != (work / "Caddyfile.before").read_bytes():
            raise ValueError("Existing isolated routing changed")
        names = guard.run(["docker", "ps", "-a", "--format", "{{.Names}}"] ).decode().splitlines()
        if rollout.WORKER in names or rollout.API + "-synthetic-grants-failed" in names:
            raise ValueError("Unexpected recovery container state")
        candidate = guard.inspect(rollout.API)
        image = json.loads((build.WORK / "image-ready.private.json").read_text())
        if (candidate["State"]["Running"] or candidate["State"]["Status"] != "exited"
            or candidate["Image"] != image["image_id"]
            or candidate["Config"].get("Labels", {}).get("ak.source") != SOURCE
            or candidate["Config"].get("Labels", {}).get("ak.scope") != "executive-companion-scoped-delivery"):
            raise ValueError("Stopped failed candidate identity changed")
        # Retain failed container and all logs. Never delete, restart or alter protected services.
        guard.run(["docker", "rename", rollout.API, rollout.API + "-synthetic-grants-failed"])
        work.rename(failed)
        print("KNOWN_PREFLIGHT_EVIDENCE_PRESERVED=PASS DEVICE_GRANTS_CHANGED=NO", flush=True)
        rollout.execute(reuse_image=True)
        import companion_finalize_delivery
        companion_finalize_delivery.main(SOURCE)


def main():
    os.umask(0o077)
    if os.geteuid() != 0 or socket.gethostname() != "srv1909543":
        raise ValueError("Existing owner VPS root terminal required")
    if sys.argv[1:] == ["--worker"]:
        worker()
        return
    if sys.argv[1:]:
        raise ValueError("Unsupported recovery arguments")
    log = FOLDER / "recovery.safe.log"
    if log.exists() or log.is_symlink():
        raise ValueError("Recovery already started; inspect retained safe log")
    result = subprocess.run(["systemd-run", "--unit="+UNIT, "--collect", "--property=UMask=0077",
        "--property=RuntimeMaxSec=5400", "--property=WorkingDirectory="+str(FOLDER),
        "--property=StandardOutput=append:"+str(log), "--property=StandardError=append:"+str(log),
        sys.executable, "-u", str(Path(__file__).resolve()), "--worker"], capture_output=True, timeout=30)
    if result.returncode:
        raise ValueError("Background recovery could not start")
    print("BACKGROUND_TARGETED_RECOVERY=RUNNING", flush=True)
    offset = 0
    while True:
        active = subprocess.run(["systemctl", "is-active", UNIT], capture_output=True, text=True, timeout=15).stdout.strip() in {"active", "activating"}
        if not active:
            time.sleep(1)
        if log.exists():
            with log.open(errors="replace") as stream:
                stream.seek(offset); text = stream.read(); offset = stream.tell()
            if text:
                print(text, end="", flush=True)
        if not active:
            break
        time.sleep(2)
    print("OUTPUT_COMPLETE: Yeh output send kar dein.")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print("STOP="+(str(error) if isinstance(error, (ValueError, RuntimeError)) else type(error).__name__), flush=True)
        raise SystemExit(1)
