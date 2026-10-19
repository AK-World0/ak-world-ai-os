"""Sign an update with the existing owner key; never create keys or install APKs."""
import argparse
import os
from pathlib import Path
import re
import subprocess
import tempfile

PACKAGE = "com.akworld.executivecompanion"
CERTIFICATE = "a20128ef4d08c6ae79ca25e13eb1c332022e5a133f7f5988c98b990ed4dd84ed"
KEYSTORE = "/root/ak-world-android-signing/ak-world-executive-companion-release.jks"


def run_tool(args):
    result = subprocess.run(args, text=True, capture_output=True, timeout=120)
    if result.returncode:
        # Tool stderr may contain sensitive signing diagnostics. Do not echo it.
        raise ValueError(f"{Path(args[0]).name} failed; no accepted release produced.")
    return result.stdout


def certificate(apksigner, apk):
    output = run_tool([apksigner, "verify", "--print-certs", str(apk)])
    digests = re.findall(r"Signer #\d+ certificate SHA-256 digest:\s*([0-9a-fA-F:]+)", output)
    if len(digests) != 1 or digests[0].replace(":", "").lower() != CERTIFICATE:
        raise ValueError("Signing certificate does not match the existing owner identity.")


def manifest(aapt, apk, *, allow_debug=False):
    output = run_tool([aapt, "dump", "badging", str(apk)])
    match = re.search(r"^package: name='([^']+)' versionCode='(\d+)'", output, re.M)
    if not match or match.group(1) != PACKAGE:
        raise ValueError("APK package does not match the existing Companion.")
    if "application-debuggable" in output and not allow_debug:
        raise ValueError("Debug APKs cannot be accepted as stable release updates.")
    return int(match.group(2))


def sign_update(unsigned, installed, output, *, aapt="aapt", apksigner="apksigner", keystore=KEYSTORE,
                allow_debug_reference=False):
    unsigned, installed, output, keystore = map(Path, (unsigned, installed, output, keystore))
    if not unsigned.is_file() or not installed.is_file() or not keystore.is_file():
        raise ValueError("Existing APKs and existing protected keystore are required.")
    if output.exists() or output.is_symlink() or not output.parent.is_dir():
        raise ValueError("Output must be a new file in an existing directory.")
    if output.resolve() in {unsigned.resolve(), installed.resolve(), keystore.resolve()}:
        raise ValueError("Output cannot replace an input or signing identity.")
    for name in ("AK_ANDROID_STORE_PASSWORD", "AK_ANDROID_KEY_PASSWORD", "AK_ANDROID_KEY_ALIAS"):
        if not os.environ.get(name):
            raise ValueError("Protected signing environment is not configured.")
    certificate(apksigner, installed)
    # A historical owner-signed debug build may prove the existing identity/version.
    # New input/output APKs always retain the strict non-debug release requirement.
    current = manifest(aapt, installed, allow_debug=allow_debug_reference)
    candidate = manifest(aapt, unsigned)
    if candidate <= current:
        raise ValueError("Update versionCode must exceed the installed versionCode.")
    with tempfile.TemporaryDirectory(prefix="ak-existing-signer-", dir=output.parent) as folder:
        signed = Path(folder) / "verified-update.apk"
        run_tool([
            apksigner, "sign", "--ks", str(keystore),
            "--ks-key-alias", os.environ["AK_ANDROID_KEY_ALIAS"],
            "--ks-pass", "env:AK_ANDROID_STORE_PASSWORD",
            "--key-pass", "env:AK_ANDROID_KEY_PASSWORD",
            "--out", str(signed), str(unsigned),
        ])
        certificate(apksigner, signed)
        if manifest(aapt, signed) != candidate:
            raise ValueError("Signed APK version changed unexpectedly.")
        # Same filesystem, atomic and exclusive: never overwrite an existing release.
        os.link(signed, output)
    return candidate


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--unsigned-apk", required=True)
    parser.add_argument("--installed-apk", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--aapt", default="aapt")
    parser.add_argument("--apksigner", default="apksigner")
    parser.add_argument("--keystore", default=KEYSTORE)
    args = parser.parse_args()
    try:
        version = sign_update(args.unsigned_apk, args.installed_apk, args.output,
                              aapt=args.aapt, apksigner=args.apksigner, keystore=args.keystore)
    except (ValueError, OSError, subprocess.SubprocessError):
        parser.exit(1, "Stable update not produced: preflight/signature/version verification failed.\n")
    print(f"EXISTING_SIGNER_VERIFIED=YES VERSION_CODE={version} APK_INSTALLED=NO PAIRING_CHANGED=NO")


if __name__ == "__main__":
    main()
