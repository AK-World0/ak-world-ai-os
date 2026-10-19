"""Private, checksum-pinned GitHub CLI setup for owner browser authorization only."""
import hashlib
import io
import json
import os
from pathlib import Path
import platform
import socket
import tarfile
from urllib.request import urlopen

URL="https://github.com/cli/cli/releases/download/v2.102.0/gh_2.102.0_linux_amd64.tar.gz"
SHA="bb766f710eef8ede859c18578c72c327597cd4c8a85b06001b1f3843c6019386"
MEMBER="gh_2.102.0_linux_amd64/bin/gh"
ROOT=Path("/root/ak-world-github-cli")

def install_cli(root, archive):
    if hashlib.sha256(archive).hexdigest()!=SHA:
        raise ValueError("Official GitHub CLI archive checksum mismatch")
    with tarfile.open(fileobj=io.BytesIO(archive),mode="r:gz") as tar:
        member=tar.getmember(MEMBER)
        if not member.isfile() or member.size>60*1024*1024:
            raise ValueError("Expected GitHub CLI binary missing")
        data=tar.extractfile(member).read()
    for path in (root,root/"bin",root/"config"):
        if path.is_symlink(): raise ValueError("Private CLI path is a symlink")
        path.mkdir(mode=0o700,exist_ok=True)
        if path.stat().st_uid!=os.geteuid() or path.stat().st_mode & 0o077:
            raise ValueError("Private CLI directory permissions changed")
    binary=root/"bin/gh"
    if binary.is_symlink() or (binary.exists() and binary.read_bytes()!=data):
        raise ValueError("Existing CLI differs; nothing overwritten")
    if not binary.exists():
        with binary.open("xb") as handle: handle.write(data)
    binary.chmod(0o700)
    return binary

def main():
    os.umask(0o077)
    if os.geteuid()!=0 or socket.gethostname()!="srv1909543" or platform.machine()!="x86_64":
        raise ValueError("Existing x86_64 owner VPS root terminal required")
    with urlopen(URL,timeout=90) as response:
        archive=response.read(25*1024*1024+1)
    if len(archive)>25*1024*1024:
        raise ValueError("CLI download exceeds expected size")
    binary=install_cli(ROOT,archive)
    print("OFFICIAL_GITHUB_CLI_CHECKSUM=PASS",flush=True)
    print("SYSTEM_PACKAGES_CHANGED=NO SIGNING_KEY_ACCESSED=NO",flush=True)
    print("AUTHORIZE_ON_GITHUB_DEVICE_PAGE_ONLY; DO_NOT_SHARE_CODE_OR_TOKEN",flush=True)
    env=dict(os.environ,GH_CONFIG_DIR=str(ROOT/"config"))
    # The parent Python program arrived through a here-document; restore terminal input.
    with open("/dev/tty","rb",buffering=0) as terminal:
        os.dup2(terminal.fileno(),0)
    os.execve(binary,[str(binary),"auth","login","--hostname","github.com",
        "--git-protocol","https","--web","--skip-ssh-key"],env)

if __name__=="__main__":
    try: main()
    except Exception as error:
        print("STOP="+(str(error) if isinstance(error,ValueError) else type(error).__name__))
        raise SystemExit(1)
