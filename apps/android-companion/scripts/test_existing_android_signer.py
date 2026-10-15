import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import sign_existing_android as signer


class ExistingSignerTests(unittest.TestCase):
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
