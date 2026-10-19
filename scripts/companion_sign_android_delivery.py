"""Sign the pinned draft APK on the existing owner VPS; never install or publish a release."""
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import socket
import subprocess
import sys
from urllib.error import HTTPError
from urllib.parse import urlparse, quote, unquote
from urllib.request import Request, build_opener, HTTPRedirectHandler, ProxyHandler

REPO = "AK-World0/ak-world-ai-os"
SOURCE = "414f2f5eeb19a63a8e3a7be2e5a0951ad4861183"
RELEASE = 417056770
ASSET = 655688892
APK_SHA = "c9e8855437f570a382b939efe6a80f7400cb87e5dbdc9d365e2e1da3cebb388b"
KEY = Path("/root/ak-world-android-signing/ak-world-executive-companion-release.jks")
CONFIG = KEY.parent / "signing.env"
REFERENCE = Path("/home/akadmin/AK_EXECUTIVE_COMPANION_PHASE1_SIGN_FINAL_20260925T075719Z/AK-World-Executive-Companion-Android-0.4.0-stable-signed.apk")
WORK = Path("/home/akadmin/AK_COMPANION_ANDROID_DELIVERY_414f2f5")
MAX_APK = 25 * 1024 * 1024

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

def read_config(text):
    result = {}
    for line in text.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        match = re.fullmatch(r"\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)", line)
        if not match:
            raise ValueError("Unsupported protected signing configuration syntax")
        name, raw = match.groups()
        values = shlex.split(raw, comments=True)
        if len(values) != 1 or name in result:
            raise ValueError("Ambiguous protected signing configuration")
        result[name] = values[0]
    mapping = {"AK_ANDROID_STORE_PASSWORD":"AK_ANDROID_KEYSTORE_PASSWORD",
               "AK_ANDROID_KEY_PASSWORD":"AK_ANDROID_KEY_PASSWORD",
               "AK_ANDROID_KEY_ALIAS":"AK_ANDROID_KEY_ALIAS"}
    if set(result) != set(mapping.values()) or not all(result.values()):
        raise ValueError("Expected existing signing configuration required")
    return {target:result[source] for target,source in mapping.items()}

def asset_redirect(url):
    value = urlparse(url)
    if (value.scheme != "https" or value.hostname not in
        {"release-assets.githubusercontent.com", "objects.githubusercontent.com"}
        or value.username or value.password or value.fragment or value.port not in (None,443)):
        raise ValueError("Unexpected GitHub asset redirect")
    return url

def request(url, token=None, *, data=None, accept="application/vnd.github+json", method=None, limit=MAX_APK, allow_redirect=True):
    parsed = urlparse(url)
    if token and (parsed.scheme != "https" or parsed.hostname not in {"api.github.com","uploads.github.com"}):
        raise ValueError("Credential destination refused")
    if token and not re.fullmatch(r"[A-Za-z0-9_]+",token):
        raise ValueError("Invalid existing GitHub credential format; value withheld")
    headers = {"Accept":accept,"User-Agent":"AK-Companion-Existing-Signer"}
    if token:
        headers["Authorization"] = "Bearer " + token
    if data is not None:
        headers["Content-Type"] = "application/octet-stream"
    opener = build_opener(ProxyHandler({}), NoRedirect())
    try:
        response = opener.open(Request(url,headers=headers,data=data,method=method),timeout=120)
    except HTTPError as error:
        if allow_redirect and error.code in (301,302,303,307,308) and accept == "application/octet-stream" and data is None:
            target = asset_redirect(error.headers.get("Location", ""))
            error.close()
            # Never forward the repository credential to the signed asset host.
            return request(target,accept=accept,limit=limit,allow_redirect=False)
        error.close()
        raise ValueError("GitHub request failed; private diagnostics withheld") from None
    with response:
        body = response.read(limit+1)
        if len(body)>limit:
            raise ValueError("GitHub response exceeds bounded size")
        return body

def credential():
    browser_token=cli_credential()
    if browser_token:
        return browser_token
    result = subprocess.run(["sudo","-Hu","akadmin","env","GIT_TERMINAL_PROMPT=0",
        "git","-C","/opt/ak-world-ai-os/current","credential","fill"],
        input="protocol=https\nhost=github.com\npath=AK-World0/ak-world-ai-os.git\n\n",
        capture_output=True,text=True,timeout=20)
    values = dict(line.split("=",1) for line in result.stdout.splitlines() if "=" in line)
    if result.returncode==0 and values.get("password"):
        return values["password"]
    # Some existing checkouts keep the HTTPS credential in their protected remote URL.
    # Capture it privately and accept only this exact repository on github.com.
    remote=subprocess.run(["sudo","-Hu","akadmin","env","GIT_TERMINAL_PROMPT=0",
        "git","-C","/opt/ak-world-ai-os/current","remote","get-url","origin"],
        capture_output=True,text=True,timeout=15)
    url=urlparse(remote.stdout.strip())
    if (remote.returncode==0 and url.scheme=="https" and url.hostname=="github.com"
        and url.path.rstrip("/") in ("/"+REPO,"/"+REPO+".git")
        and url.password and not url.query and not url.fragment and url.port in (None,443)):
        return unquote(url.password)
    raise ValueError("Existing GitHub credential cannot download private draft; no token printed")

def cli_credential():
    if os.geteuid()!=0:
        return None
    root=Path("/root/ak-world-github-cli")
    binary=root/"bin/gh"
    if not binary.exists():
        return None
    for path in (root,root/"bin",root/"config",binary):
        if path.is_symlink() or path.stat().st_uid!=0 or path.stat().st_mode & 0o077:
            raise ValueError("Private GitHub browser-login permissions changed")
    result=subprocess.run([str(binary),"auth","token","--hostname","github.com"],
        env=dict(os.environ,GH_CONFIG_DIR=str(root/"config")),capture_output=True,text=True,timeout=15)
    if result.returncode or not re.fullmatch(r"[A-Za-z0-9_]+",result.stdout.strip()):
        raise ValueError("GitHub browser authorization incomplete; no token printed")
    return result.stdout.strip()

def checked(args):
    result = subprocess.run(args,capture_output=True,text=True,timeout=120)
    if result.returncode:
        raise ValueError("Existing signing tool operation failed; private diagnostics withheld")
    return result.stdout

def sdk_wrappers(work,image,names):
    result={}
    for tool in ("aapt","apksigner"):
        args=["docker","run","--rm","--network","none","--pull","never","--read-only",
            "--user","0:0","--cap-drop","ALL","--security-opt","no-new-privileges:true",
            "--tmpfs","/tmp:rw,nosuid,size=64m","--memory","768m","--cpus","1",
            "--mount",f"type=bind,src={work},dst={work}",
            "--mount",f"type=bind,src={KEY},dst={KEY},readonly"]
        for name in names:
            args.extend(["--env",name])
        shell='tool=$(find "${ANDROID_SDK_ROOT:-${ANDROID_HOME:-/opt/android-sdk-linux}}/build-tools" -type f -name "$1" | sort -V | tail -n 1); shift; test -n "$tool" || exit 1; exec "$tool" "$@"'
        args.extend(["--entrypoint","/bin/sh",image,"-c",shell,"sh",tool])
        result[tool]="#!/bin/sh\nexec "+shlex.join(args)+' "$@"\n'
    return result

def verify_cached_work(work,reference,wrappers):
    if (work.is_symlink() or not work.is_dir() or work.stat().st_uid!=os.geteuid()
        or work.stat().st_mode & 0o077):
        raise ValueError("Protected failed signing context changed")
    expected={"unsigned.apk","reference.apk",*wrappers}
    if {p.name for p in work.iterdir()}!=expected:
        raise ValueError("Signing context advanced or contains unexpected files")
    for p in work.iterdir():
        if p.is_symlink() or not p.is_file() or p.stat().st_uid!=os.geteuid() or p.stat().st_mode & 0o077:
            raise ValueError("Protected signing input permissions changed")
    if hashlib.sha256((work/"unsigned.apk").read_bytes()).hexdigest()!=APK_SHA:
        raise ValueError("Cached unsigned APK differs from pinned draft")
    if (work/"reference.apk").read_bytes()!=reference.read_bytes():
        raise ValueError("Historical owner reference APK changed")
    for tool,text in wrappers.items():
        if (work/tool).read_text()!=text:
            raise ValueError("Cached SDK wrapper or image differs")

def main(*,resume_debug_reference=False):
    os.umask(0o077)
    if os.geteuid()!=0 or socket.gethostname()!="srv1909543":
        raise ValueError("Existing owner VPS root terminal required")
    for path in (KEY, CONFIG):
        if path.is_symlink() or not path.is_file() or path.stat().st_uid!=0 or path.stat().st_mode & 0o077:
            raise ValueError("Existing protected signing files required")
    if not REFERENCE.is_file() or REFERENCE.is_symlink() or WORK.is_symlink() or (WORK.exists() != resume_debug_reference):
        raise ValueError("Existing reference APK and new delivery folder required")
    secrets = read_config(CONFIG.read_text())
    original = {p:hashlib.sha256(p.read_bytes()).hexdigest() for p in (KEY,CONFIG)}
    token = credential()
    release = json.loads(request(f"https://api.github.com/repos/{REPO}/releases/{RELEASE}",token,limit=1024*1024))
    if release.get("draft") is not True or release.get("tag_name")!="companion-consolidated-414f2f5eeb19":
        raise ValueError("Pinned private draft changed")
    signed_name = "AK-World-Companion-0.4.3-stable-signed.apk"
    if any(a.get("name")==signed_name for a in release.get("assets",[])):
        raise ValueError("Signed delivery asset already exists; nothing overwritten")
    image = json.loads(checked(["docker","image","inspect","ghcr.io/cirruslabs/android-sdk:36"]))[0]["Id"]
    unsigned=WORK/"unsigned.apk"
    reference=WORK/"reference.apk"
    if not resume_debug_reference:
        apk=request(f"https://api.github.com/repos/{REPO}/releases/assets/{ASSET}",token,accept="application/octet-stream")
        if hashlib.sha256(apk).hexdigest()!=APK_SHA:
            raise ValueError("Pinned Android APK checksum mismatch")
        WORK.mkdir(mode=0o700)
        unsigned.write_bytes(apk)
        reference.write_bytes(REFERENCE.read_bytes())
    wrappers=sdk_wrappers(WORK,image,secrets)
    if resume_debug_reference:
        verify_cached_work(WORK,REFERENCE,wrappers)
        print("PINNED_FAILED_REFERENCE_CONTEXT=VERIFIED",flush=True)
    else:
        for tool,text in wrappers.items():
            wrapper=WORK/tool
            wrapper.write_text(text)
            wrapper.chmod(0o700)
    import sign_existing_android as signer
    previous = {name:os.environ.get(name) for name in secrets}
    try:
        os.environ.update(secrets)
        output = WORK / signed_name
        version = signer.sign_update(unsigned,reference,output,aapt=str(WORK/"aapt"),
            apksigner=str(WORK/"apksigner"),keystore=str(KEY),
            allow_debug_reference=resume_debug_reference)
        if version!=8:
            raise ValueError("Expected Android versionCode 8 required")
    finally:
        for name,value in previous.items():
            if value is None: os.environ.pop(name,None)
            else: os.environ[name]=value
    if any(hashlib.sha256(p.read_bytes()).hexdigest()!=digest for p,digest in original.items()):
        raise ValueError("Protected signing files changed unexpectedly")
    digest = hashlib.sha256(output.read_bytes()).hexdigest()
    print("EXISTING_CERTIFICATE_AND_VERSION=PASS VERSION_CODE=8",flush=True)
    print("KEY_AND_SIGNING_CONFIG_UNCHANGED=PASS",flush=True)
    print("SIGNED_APK="+str(output),flush=True)
    # Upload to the existing PRIVATE DRAFT only. Do not publish or install.
    base=f"https://uploads.github.com/repos/{REPO}/releases/{RELEASE}/assets?name="
    uploaded=json.loads(request(base+quote(signed_name),token,data=output.read_bytes(),method="POST",limit=1024*1024))
    if uploaded.get("digest")!="sha256:"+digest:
        raise ValueError("Draft signed asset checksum verification failed")
    checks=(digest+"  "+signed_name+"\n").encode()
    request(base+"SIGNED-ANDROID-SHA256SUMS.txt",token,data=checks,method="POST",limit=1024*1024)
    print("SIGNED_ANDROID_PRIVATE_DRAFT_UPLOAD=PASS")
    print("APK_INSTALLED=NO PAIRING_CHANGED=NO KEY_CREATED=NO SECRET_PRINTED=NO")
    print("REFERENCE_APK_VERIFIED=YES CURRENT_PHONE_VERSION=NOT_OBSERVED PHYSICAL_ACCEPTANCE=NOT_TESTED")

if __name__=="__main__":
    if sys.argv[1:] not in ([],["--resume-debug-reference"]):
        raise SystemExit("STOP: Unsupported signing recovery arguments")
    try:
        main(resume_debug_reference=bool(sys.argv[1:]))
    except Exception as error:
        print("STOP="+(str(error) if isinstance(error,ValueError) else type(error).__name__))
        raise SystemExit(1)
