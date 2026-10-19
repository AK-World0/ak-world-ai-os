import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import sign_existing_android as signer


class ExistingSignerTests(unittest.TestCase):
    def exercise_historical_reference(self, *, candidate_debug=False, output_debug=False,
                                      allow_reference=True):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            unsigned,reference,key=[root/name for name in ("unsigned.apk","reference.apk","key.jks")]
            for p in (unsigned,reference,key): p.write_bytes(b"unchanged-input")
            output=root/"signed.apk"
            signed_calls=[]
            def tool(args):
                if args[0]=="aapt":
                    apk=Path(args[-1])
                    old=apk==reference
                    debug=old or (candidate_debug if apk==unsigned else output_debug)
                    return f"package: name='{signer.PACKAGE}' versionCode='{4 if old else 8}'\n"+("application-debuggable" if debug else "")
                if args[1]=="verify":
                    return "Signer #1 certificate SHA-256 digest: "+signer.CERTIFICATE
                signed_calls.append(args)
                Path(args[args.index("--out")+1]).write_bytes(b"new-signed-release")
                return ""
            env={"AK_ANDROID_STORE_PASSWORD":"never-in-arguments",
                 "AK_ANDROID_KEY_PASSWORD":"never-in-arguments","AK_ANDROID_KEY_ALIAS":"owner"}
            with patch.dict(os.environ,env),patch.object(signer,"run_tool",side_effect=tool):
                if candidate_debug or output_debug or not allow_reference:
                    with self.assertRaises(ValueError):
                        signer.sign_update(unsigned,reference,output,keystore=key,
                            allow_debug_reference=allow_reference)
                    self.assertFalse(output.exists())
                    if candidate_debug or not allow_reference: self.assertFalse(signed_calls)
                else:
                    self.assertEqual(signer.sign_update(unsigned,reference,output,keystore=key,
                        allow_debug_reference=True),8)
                    self.assertEqual(output.read_bytes(),b"new-signed-release")
            for p in (unsigned,reference,key): self.assertEqual(p.read_bytes(),b"unchanged-input")
            self.assertNotIn("never-in-arguments",str(signed_calls))

    def test_historical_debug_reference_opt_in_accepts_only_new_release(self):
        self.exercise_historical_reference()

    def test_historical_debug_reference_remains_rejected_by_default(self):
        self.exercise_historical_reference(allow_reference=False)

    def test_debug_candidate_refused_even_with_historical_reference_opt_in(self):
        self.exercise_historical_reference(candidate_debug=True)

    def test_debug_signed_output_never_published(self):
        self.exercise_historical_reference(output_debug=True)

    def test_wrong_certificate_is_rejected(self):
        with patch.object(signer, "run_tool", return_value="Signer #1 certificate SHA-256 digest: " + "b" * 64):
            with self.assertRaises(ValueError):
                signer.certificate("apksigner", "existing.apk")

    def test_multisigner_and_debug_apks_are_rejected(self):
        report = "\n".join(f"Signer #{n} certificate SHA-256 digest: {signer.CERTIFICATE}" for n in (1, 2))
        with patch.object(signer, "run_tool", return_value=report):
            with self.assertRaises(ValueError):
                signer.certificate("apksigner", "existing.apk")
        report = f"package: name='{signer.PACKAGE}' versionCode='6'\napplication-debuggable"
        with patch.object(signer, "run_tool", return_value=report):
            with self.assertRaises(ValueError):
                signer.manifest("aapt", "debug.apk")

    def test_same_version_never_invokes_signing(self):
        with tempfile.TemporaryDirectory() as folder:
            paths = [Path(folder) / name for name in ("unsigned.apk", "installed.apk", "existing.jks")]
            for p in paths:
                p.write_bytes(b"fixture")
            env = {"AK_ANDROID_STORE_PASSWORD": "fixture-password-never-argv", "AK_ANDROID_KEY_PASSWORD": "fixture-password-never-argv", "AK_ANDROID_KEY_ALIAS": "existing-owner-key"}
            with patch.dict(os.environ, env), patch.object(signer, "certificate"), patch.object(signer, "manifest", return_value=5), patch.object(signer, "run_tool") as command:
                with self.assertRaises(ValueError):
                    signer.sign_update(paths[0], paths[1], Path(folder) / "out.apk", keystore=paths[2])
                command.assert_not_called()

    def test_signature_failure_never_publishes_or_overwrites_inputs(self):
        with tempfile.TemporaryDirectory() as folder:
            unsigned, installed, key = [Path(folder) / name for name in ("unsigned.apk", "installed.apk", "existing.jks")]
            for p in (unsigned, installed, key):
                p.write_bytes(b"unchanged")
            output = Path(folder) / "release.apk"
            env = {"AK_ANDROID_STORE_PASSWORD": "fixture-password-never-argv", "AK_ANDROID_KEY_PASSWORD": "fixture-password-never-argv", "AK_ANDROID_KEY_ALIAS": "existing-owner-key"}
            calls = []
            def fake_command(args):
                calls.append(args)
                Path(args[args.index("--out") + 1]).write_bytes(b"signed-fixture")
                return ""
            with patch.dict(os.environ, env), patch.object(signer, "certificate", side_effect=[None, ValueError("wrong signer")]), patch.object(signer, "manifest", side_effect=[5, 6]), patch.object(signer, "run_tool", side_effect=fake_command):
                with self.assertRaises(ValueError):
                    signer.sign_update(unsigned, installed, output, keystore=key)
            self.assertFalse(output.exists())
            self.assertEqual(key.read_bytes(), b"unchanged")
            self.assertEqual(installed.read_bytes(), b"unchanged")
            self.assertNotIn("fixture-password-never-argv", str(calls[0]))

    def test_existing_output_is_never_replaced(self):
        with tempfile.TemporaryDirectory() as folder:
            paths = [Path(folder) / name for name in ("unsigned.apk", "installed.apk", "existing.jks", "out.apk")]
            for p in paths:
                p.write_bytes(b"unchanged")
            with self.assertRaises(ValueError):
                signer.sign_update(paths[0], paths[1], paths[3], keystore=paths[2])
            self.assertEqual(paths[3].read_bytes(), b"unchanged")


if __name__ == "__main__":
    unittest.main()
