"""Existing-key signing and private bundle creation, after exact-source rollout qualification.

No installation, publication, pairing reset, replacement key or production changes.
Run only through a reviewed owner VPS launcher with a pinned source SHA.
"""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import socket
import stat
import subprocess
import zipfile
from urllib.parse import quote

import companion_sign_android_delivery as transport
import sign_existing_android as signer

REPO="AK-World0/ak-world-ai-os"
APK="AK-World-Companion-0.4.4-stable-signed.apk"
UNSIGNED="AK-World-Companion-0.4.4-unsigned.apk"
WINDOWS="AK-World-Executive-Companion-0.5.18-x64.exe"
REFERENCE=Path("/home/akadmin/AK_COMPANION_ANDROID_DELIVERY_414f2f5/AK-World-Companion-0.4.3-stable-signed.apk")
ROOT=Path("/home/akadmin/AK_COMPANION_PREPARED_ed0db86")


def sha(path):
    h=hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda:stream.read(1024*1024),b""):h.update(block)
    return h.hexdigest()


def private(path, *, directory=False):
    if (path.is_symlink() or not path.exists() or path.stat().st_uid!=0
        or path.stat().st_mode & 0o077 or (directory and not path.is_dir())):
        raise ValueError("Protected delivery file permissions changed")


def secure_generated_apk(path):
    # Docker's signing process can create a public-mode output despite the host umask.
    # Only restrict the generated regular file; never chmod an input or signing key.
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    try:
        info=os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.geteuid() or info.st_nlink!=1:
            raise ValueError("Generated APK ownership, type or link count changed")
        os.fchmod(fd,0o600)
    finally:
        os.close(fd)


def apk_payload(path):
    """Verify source payload survives signing; signer metadata is the only exclusion."""
    result={};size=0
    with zipfile.ZipFile(path) as z:
        for info in z.infolist():
            if info.is_dir():continue
            upper=info.filename.upper()
            if re.fullmatch(r"META-INF/(?:MANIFEST\.MF|[^/]+\.(?:SF|RSA|DSA|EC))",upper):continue
            size+=info.file_size
            if len(result)>=20000 or size>350*1024*1024 or info.filename in result:
                raise ValueError("APK payload bounds or uniqueness check failed")
            h=hashlib.sha256()
            with z.open(info) as stream:
                for block in iter(lambda:stream.read(1024*1024),b""):h.update(block)
            result[info.filename]=h.hexdigest()
    return result


def require_digest(asset):
    digest=str(asset.get("digest") or "")
    if not re.fullmatch(r"sha256:[0-9a-f]{64}",digest):
        raise ValueError("GitHub asset SHA-256 metadata unavailable")
    return digest[7:]


def download(asset, destination, token, limit):
    expected=require_digest(asset)
    if destination.exists():
        private(destination)
        if sha(destination)!=expected:raise ValueError("Cached delivery input changed")
        return
    body=transport.request(f"https://api.github.com/repos/{REPO}/releases/assets/{int(asset['id'])}",
        token,accept="application/octet-stream",limit=limit)
    if hashlib.sha256(body).hexdigest()!=expected:raise ValueError("Delivery download checksum mismatch")
    with destination.open("xb") as stream:stream.write(body)


def put_once(path, content):
    if path.exists():
        private(path)
        if path.read_bytes()!=content:raise ValueError("Existing delivery record differs; nothing overwritten")
    else:
        with path.open("xb") as stream:stream.write(content)


def upload(path, release, token):
    latest=json.loads(transport.request(f"https://api.github.com/repos/{REPO}/releases/{release['id']}",token,limit=2*1024*1024))
    if latest.get("draft") is not True or latest.get("tag_name")!=release["tag_name"]:
        raise ValueError("Private draft identity changed; no publication allowed")
    old=[a for a in latest.get("assets",[]) if a.get("name")==path.name]
    if old:
        if len(old)!=1 or require_digest(old[0])!=sha(path):raise ValueError("Existing private asset differs")
        return
    body=json.loads(transport.request(f"https://uploads.github.com/repos/{REPO}/releases/{release['id']}/assets?name="+quote(path.name),
        token,data=path.read_bytes(),method="POST",limit=1024*1024))
    if require_digest(body)!=sha(path):raise ValueError("Private upload checksum verification failed")


def private_build_release(source, token):
    # Draft releases are absent from the published-release-by-tag endpoint.
    tag="companion-consolidated-"+source[:12]
    matches=[]
    for page in range(1,11):
        rows=json.loads(transport.request(
            f"https://api.github.com/repos/{REPO}/releases?per_page=100&page={page}",
            token,limit=8*1024*1024))
        if not isinstance(rows,list):raise ValueError("Unexpected release inventory")
        matches.extend(row for row in rows if row.get("tag_name")==tag)
        if len(rows)<100:break
    else:
        raise ValueError("Release inventory bound exceeded")
    if len(matches)!=1:raise ValueError("Unique exact-source private build draft required")
    release=json.loads(transport.request(
        f"https://api.github.com/repos/{REPO}/releases/{int(matches[0]['id'])}",
        token,limit=2*1024*1024))
    if (release.get("draft") is not True or release.get("target_commitish")!=source
        or release.get("tag_name")!=tag or release.get("id")!=matches[0]["id"]):
        raise ValueError("Exact-source private build draft required")
    return release


def main(source):
    os.umask(0o077)
    if os.geteuid()!=0 or socket.gethostname()!="srv1909543" or not re.fullmatch(r"[0-9a-f]{40}",source):
        raise ValueError("Pinned source and existing owner VPS root terminal required")
    ready_path=ROOT/("project-image-"+source[:7])/"rollout/runtime-ready.private.json"
    private(ready_path)
    ready=json.loads(ready_path.read_text())
    if ready.get("source_commit")!=source or ready.get("project_provider_qualification")!="PASS":
        raise ValueError("Matching isolated rollout and live project provider qualification required")
    for role in ("api","worker"):
        name="ak-companion-"+role+"-"+source[:7]
        current=json.loads(transport.checked(["docker","inspect",name]))[0]
        if current["Id"]!=ready.get(role+"_id") or not current["State"]["Running"]:
            raise ValueError("Qualified isolated runtime changed")
    for path in (transport.KEY,transport.CONFIG):private(path)
    if not REFERENCE.is_file() or REFERENCE.is_symlink():raise ValueError("Verified existing stable reference APK required")
    key_before={p:sha(p) for p in (transport.KEY,transport.CONFIG)}
    token=transport.credential()
    tag="companion-consolidated-"+source[:12]
    release=private_build_release(source,token)
    assets={a["name"]:a for a in release.get("assets",[])}
    if not {UNSIGNED,WINDOWS,"SOURCE-COMMIT.txt"}<=assets.keys():raise ValueError("Build inputs are not complete")
    runs=json.loads(transport.request(f"https://api.github.com/repos/{REPO}/actions/runs?head_sha={source}&per_page=50",token,limit=4*1024*1024))["workflow_runs"]
    for name in ("Executive Companion Engineering Acceptance Gates","Consolidated Companion Candidate","Companion Delivery Tools"):
        relevant=sorted([r for r in runs if r["name"]==name],key=lambda r:r["id"])
        if not relevant or relevant[-1]["status"]!="completed" or relevant[-1]["conclusion"]!="success":
            raise ValueError("Successful exact-source engineering and packaging runs required")
    work=Path("/home/akadmin/AK_COMPANION_FINAL_DELIVERY_"+source[:7])
    if not work.exists():work.mkdir(mode=0o700)
    private(work,directory=True)
    with (work/"delivery.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        unsigned=work/UNSIGNED;windows=work/WINDOWS
        download(assets[UNSIGNED],unsigned,token,96*1024*1024)
        download(assets[WINDOWS],windows,token,256*1024*1024)
        download(assets["SOURCE-COMMIT.txt"],work/"SOURCE-COMMIT.txt",token,1024)
        if (work/"SOURCE-COMMIT.txt").read_text().strip()!=source:raise ValueError("Build source differs from rollout")
        image=json.loads(transport.checked(["docker","image","inspect","ghcr.io/cirruslabs/android-sdk:36"]))[0]["Id"]
        secrets=transport.read_config(transport.CONFIG.read_text())
        for tool,content in transport.sdk_wrappers(work,image,secrets).items():
            wrapper=work/tool;put_once(wrapper,content.encode());wrapper.chmod(0o700)
        saved={name:os.environ.get(name) for name in secrets}
        signed=work/APK
        try:
            os.environ.update(secrets)
            aapt=str(work/"aapt");apksigner=str(work/"apksigner")
            # Wrapper mounts are deliberately limited: copy the public reference APK into work.
            # No debug-reference exception is permitted for this delivery.
            reference=work/"reference.apk";put_once(reference,REFERENCE.read_bytes())
            signer.certificate(apksigner,reference)
            if signer.manifest(aapt,reference)!=8 or signer.manifest(aapt,unsigned)!=9:
                raise ValueError("Expected existing code 8 reference and code 9 release update required")
            if not signed.exists():
                if signer.sign_update(unsigned,reference,signed,aapt=aapt,apksigner=apksigner,keystore=str(transport.KEY))!=9:
                    raise ValueError("Unexpected signed update version")
            secure_generated_apk(signed)
            private(signed);signer.certificate(apksigner,signed)
            if signer.manifest(aapt,signed)!=9 or apk_payload(unsigned)!=apk_payload(signed):
                raise ValueError("Signed APK payload/version differs from verified build input")
        finally:
            for name,value in saved.items():
                if value is None:os.environ.pop(name,None)
                else:os.environ[name]=value
        if any(sha(p)!=value for p,value in key_before.items()):raise ValueError("Protected signing files changed unexpectedly")
        put_once(work/"SIGNED-ANDROID-SHA256SUMS.txt",(sha(signed)+"  "+APK+"\n").encode())
        put_once(work/"WINDOWS-SHA256SUMS.txt",(sha(windows)+"  "+WINDOWS+"\n").encode())
        status={"source_commit":source,"engineering":"PASS","isolated_rollout":"PASS",
            "project_provider_qualification":"PASS","android_certificate":signer.CERTIFICATE,
            "android_version_code":9,"pairing_reset":False,"key_changed":False,
            "physical_acceptance":"NOT_TESTED","actual_push_display":"NOT_TESTED",
            "windows_authenticode_signed":False,"project_scope":"static HTML/CSS/JavaScript copy editing and DOM postconditions"}
        put_once(work/"DELIVERY-STATUS.json",(json.dumps(status,indent=2)+"\n").encode())
        readme=("Existing apps ko update karein; Android uninstall/data clear/pairing reset na karein.\n"
            "Endpoint: https://staging.akworldservice.com:8443\nDashboard se explicitly Make Live karein.\n"
            "One combined Windows + paired Android device acceptance round remains.\n"
            "Check voice/wake/lip-sync/interruption, reminders/quiet mode, actual specialist results, remote actions, visible notifications and Emergency Stop.\n"
            "Website work supports reviewed HTML/CSS/JavaScript copies and listed DOM tests, not arbitrary shell/project execution.\n")
        put_once(work/"READ-ME-FIRST.txt",readme.encode())
        files=[windows,signed,work/"SOURCE-COMMIT.txt",work/"WINDOWS-SHA256SUMS.txt",work/"SIGNED-ANDROID-SHA256SUMS.txt",work/"DELIVERY-STATUS.json",work/"READ-ME-FIRST.txt"]
        bundle=work/"AK-World-Companion-Device-Acceptance-Package.zip"
        if not bundle.exists():
            with zipfile.ZipFile(bundle,"x",compression=zipfile.ZIP_STORED) as z:
                for p in files:z.write(p,p.name)
        private(bundle)
        with zipfile.ZipFile(bundle) as z:
            if set(z.namelist())!={p.name for p in files} or any(hashlib.sha256(z.read(p.name)).hexdigest()!=sha(p) for p in files):
                raise ValueError("Consolidated bundle verification failed")
        sums=work/"PACKAGE-SHA256SUMS.txt";put_once(sums,(sha(bundle)+"  "+bundle.name+"\n").encode())
        for p in [signed,work/"SIGNED-ANDROID-SHA256SUMS.txt",work/"DELIVERY-STATUS.json",bundle,sums]:upload(p,release,token)
        print("EXISTING_KEY_SIGNING_AND_SOURCE_PAYLOAD=PASS VERSION_CODE=9")
        print("MATCHING_ISOLATED_BACKEND_AND_PROJECT_PROVIDER=PASS")
        print("CONSOLIDATED_PRIVATE_DOWNLOAD=READY")
        print("DOWNLOAD="+release["html_url"])
        print("APK_INSTALLED=NO PAIRING_RESET=NO KEY_CHANGED=NO PRODUCTION_CHANGED=NO SECRET_PRINTED=NO")
        print("PHYSICAL_ACCEPTANCE=NOT_TESTED ACTUAL_PUSH_DISPLAY=NOT_TESTED")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--source",required=True)
    args=parser.parse_args()
    try:main(args.source)
    except Exception as error:
        print("STOP="+(str(error) if isinstance(error,ValueError) else type(error).__name__))
        raise SystemExit(1)
