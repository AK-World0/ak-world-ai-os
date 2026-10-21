"""Owner VPS entry point: matching isolated rollout, existing-key signing, private bundle.

All application source and scripts must first be checksum-pinned by the owner launcher.
Never changes main, original runtime/DB/storage, shared Caddy, pairing or production.
"""
import argparse
import fcntl
import json
import os
from pathlib import Path
import re
import socket


def main(source):
    os.umask(0o077)
    if os.geteuid()!=0 or socket.gethostname()!="srv1909543" or not re.fullmatch(r"[0-9a-f]{40}",source):
        raise ValueError("Existing owner VPS and pinned exact source required")
    import companion_sign_android_delivery as transport
    token=transport.credential()
    runs=json.loads(transport.request(f"https://api.github.com/repos/{transport.REPO}/actions/runs?head_sha={source}&per_page=50",token,limit=4*1024*1024))["workflow_runs"]
    for name in ("Executive Companion Engineering Acceptance Gates","Consolidated Companion Candidate","Companion Delivery Tools"):
        relevant=sorted([r for r in runs if r["name"]==name],key=lambda r:r["id"])
        if not relevant or relevant[-1]["status"]!="completed" or relevant[-1]["conclusion"]!="success":
            raise ValueError("Exact-source engineering and complete private build inputs must pass before rollout")
    import companion_prepare_project_image as build
    build.SOURCE=source
    build.WORK=build.ROOT/("project-image-"+source[:7])
    build.IMAGE="ak-companion-api-candidate:"+source[:7]
    lock_path=Path(__file__).resolve().parent/"complete-delivery.lock"
    if lock_path.is_symlink():raise ValueError("Unexpected lock symlink")
    with lock_path.open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        ready=build.WORK/"rollout/runtime-ready.private.json"
        if ready.exists():
            if ready.is_symlink() or ready.stat().st_uid!=0 or ready.stat().st_mode&0o077:
                raise ValueError("Private rollout record changed")
            record=json.loads(ready.read_text())
            if record.get("source_commit")!=source or record.get("project_provider_qualification")!="PASS":
                raise ValueError("Incomplete rollout requires targeted recovery; nothing overwritten")
            print("MATCHING_ISOLATED_ROLLOUT_RECORD=FOUND REBUILD=NO",flush=True)
        else:
            import companion_rollout_projects as rollout
            rollout.execute()
        import companion_finalize_delivery
        companion_finalize_delivery.main(source)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--source",required=True)
    args=parser.parse_args()
    try:main(args.source)
    except Exception as error:
        print("STOP="+(str(error) if isinstance(error,(ValueError,RuntimeError)) else type(error).__name__))
        raise SystemExit(1)
