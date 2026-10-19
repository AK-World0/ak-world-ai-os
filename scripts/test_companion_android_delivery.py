import io
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
import companion_sign_android_delivery as delivery

class DeliveryBoundaryTests(unittest.TestCase):
    def test_failed_context_resume_requires_exact_inputs_and_no_output(self):
        import hashlib
        from pathlib import Path
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);work=root/"work";work.mkdir(mode=0o700)
            reference=root/"historical.apk";reference.write_bytes(b"historical")
            (work/"reference.apk").write_bytes(reference.read_bytes())
            unsigned=work/"unsigned.apk";unsigned.write_bytes(b"pinned-apk")
            wrappers=delivery.sdk_wrappers(work,"sha256:existing-image",("AK_ANDROID_STORE_PASSWORD",))
            for name,text in wrappers.items(): (work/name).write_text(text)
            for p in work.iterdir(): p.chmod(0o600)
            digest=hashlib.sha256(unsigned.read_bytes()).hexdigest()
            with patch.object(delivery,"APK_SHA",digest):
                delivery.verify_cached_work(work,reference,wrappers)
                unsigned.write_bytes(b"changed")
                with self.assertRaises(ValueError): delivery.verify_cached_work(work,reference,wrappers)
                unsigned.write_bytes(b"pinned-apk")
                (work/"aapt").write_text("changed executable")
                with self.assertRaises(ValueError): delivery.verify_cached_work(work,reference,wrappers)
                (work/"aapt").write_text(wrappers["aapt"])
                (work/"signed.apk").write_bytes(b"existing-output")
                with self.assertRaises(ValueError): delivery.verify_cached_work(work,reference,wrappers)

    def test_authorized_private_cli_used_without_git_credential_changes(self):
        with patch.object(delivery,"cli_credential",return_value="browser_token"), patch.object(delivery.subprocess,"run") as run:
            self.assertEqual(delivery.credential(),"browser_token")
            run.assert_not_called()
    def test_existing_https_remote_fallback_is_repository_scoped_and_private(self):
        from types import SimpleNamespace
        def response(text,code=0): return SimpleNamespace(stdout=text,returncode=code)
        for remote in ("https://other.invalid/AK-World0/ak-world-ai-os.git",
                       "https://user:private_token@github.com/other/repository.git"):
            with patch.object(delivery.subprocess,"run",side_effect=[response("",1),response(remote)]):
                with self.assertRaises(ValueError) as error: delivery.credential()
                self.assertNotIn("private_token",str(error.exception))
        with patch.object(delivery.subprocess,"run",side_effect=[response("",1),
            response("https://user:private_token@github.com/AK-World0/ak-world-ai-os.git")]):
            self.assertEqual(delivery.credential(),"private_token")

    def config(self):
        return "AK_ANDROID_KEYSTORE_PASSWORD='literal with spaces'\nAK_ANDROID_KEY_PASSWORD='other # value'\nAK_ANDROID_KEY_ALIAS=existing\n"

    def test_existing_configuration_maps_without_shell_execution(self):
        value=delivery.read_config(self.config())
        self.assertEqual(value["AK_ANDROID_STORE_PASSWORD"],"literal with spaces")
        self.assertEqual(value["AK_ANDROID_KEY_PASSWORD"],"other # value")
        self.assertEqual(delivery.read_config(self.config().replace("existing","'$(do-not-execute)'"))["AK_ANDROID_KEY_ALIAS"],"$(do-not-execute)")

    def test_missing_duplicate_or_unknown_signing_variables_refused(self):
        for text in ("",self.config()+"AK_ANDROID_KEY_ALIAS=duplicate\n",
                     self.config()+"UNEXPECTED=value\n",self.config().replace("existing","")):
            with self.assertRaises(ValueError): delivery.read_config(text)

    def test_untrusted_or_non_https_asset_redirects_refused(self):
        for url in ("http://release-assets.githubusercontent.com/x","https://evil.invalid/x",
            "https://release-assets.githubusercontent.com.evil.invalid/x",
            "https://user@release-assets.githubusercontent.com/x","https://release-assets.githubusercontent.com:444/x"):
            with self.assertRaises(ValueError): delivery.asset_redirect(url)
        self.assertEqual(delivery.asset_redirect("https://release-assets.githubusercontent.com/x?sig=private"),
                         "https://release-assets.githubusercontent.com/x?sig=private")

    def test_repository_credential_destination_and_format_enforced_before_network(self):
        with patch.object(delivery,"build_opener") as opener:
            for url,token in (("https://evil.invalid/x","test_token"),("http://api.github.com/x","test_token"),
                              ("https://api.github.com/x","invalid\nprivate")):
                with self.assertRaises(ValueError) as error: delivery.request(url,token)
                self.assertNotIn("private",str(error.exception))
            opener.assert_not_called()

    def test_private_draft_token_never_forwarded_to_asset_host(self):
        seen=[]
        class Response(io.BytesIO):
            pass
        class Opener:
            def open(self,request,timeout):
                seen.append(request)
                if len(seen)==1:
                    raise HTTPError(request.full_url,302,"redirect",
                        {"Location":"https://release-assets.githubusercontent.com/x?signature=private"},None)
                return Response(b"apk-bytes")
        with patch.object(delivery,"build_opener",return_value=Opener()):
            body=delivery.request("https://api.github.com/release/asset","test_token",accept="application/octet-stream")
        self.assertEqual(body,b"apk-bytes")
        self.assertEqual(seen[0].get_header("Authorization"),"Bearer test_token")
        self.assertIsNone(seen[1].get_header("Authorization"))

    def test_bounded_download_and_second_redirect_refused(self):
        class Opener:
            def open(self,request,timeout): return io.BytesIO(b"too-long")
        with patch.object(delivery,"build_opener",return_value=Opener()):
            with self.assertRaises(ValueError): delivery.request("https://api.github.com/x",limit=2)
        class Redirect:
            def open(self,request,timeout):
                raise HTTPError(request.full_url,302,"redirect",{"Location":"https://release-assets.githubusercontent.com/x"},None)
        with patch.object(delivery,"build_opener",return_value=Redirect()):
            with self.assertRaises(ValueError):
                delivery.request("https://api.github.com/x","test_token",accept="application/octet-stream")

if __name__=="__main__": unittest.main()
