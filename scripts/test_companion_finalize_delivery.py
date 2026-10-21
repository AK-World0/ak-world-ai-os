import hashlib
from pathlib import Path
import sys
import tempfile
import unittest
import zipfile
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"apps/android-companion/scripts"))
import companion_finalize_delivery as delivery


class FinalDeliveryTests(unittest.TestCase):
    def test_signed_payload_comparison_excludes_only_signature_metadata(self):
        with tempfile.TemporaryDirectory() as folder:
            unsigned=Path(folder)/"unsigned.apk";signed=Path(folder)/"signed.apk"
            for path,signature in [(unsigned,False),(signed,True)]:
                with zipfile.ZipFile(path,"w") as z:
                    z.writestr("classes.dex",b"same compiled source")
                    z.writestr("META-INF/library.kotlin_module",b"must remain")
                    if signature:z.writestr("META-INF/SIGNER.RSA",b"certificate block")
            self.assertEqual(delivery.apk_payload(unsigned),delivery.apk_payload(signed))
            with zipfile.ZipFile(signed,"a") as z:z.writestr("classes2.dex",b"unexpected code")
            self.assertNotEqual(delivery.apk_payload(unsigned),delivery.apk_payload(signed))

    def test_asset_digest_is_required_before_reusing_or_downloading(self):
        for asset in [{},{"digest":"md5:123"},{"digest":"sha256:"+"G"*64}]:
            with self.assertRaises(ValueError):delivery.require_digest(asset)
        self.assertEqual(delivery.require_digest({"digest":"sha256:"+"a"*64}),"a"*64)

    def test_existing_private_asset_is_never_overwritten(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/"candidate.apk";p.write_bytes(b"verified")
            latest={"draft":True,"tag_name":"pinned-tag","assets":[{"name":p.name,"digest":"sha256:"+"a"*64}]}
            import json
            with patch.object(delivery.transport,"request",return_value=json.dumps(latest).encode()) as request:
                with self.assertRaises(ValueError):delivery.upload(p,{"id":1,"tag_name":"pinned-tag"},"fixture")
                self.assertEqual(request.call_count,1)

    def test_published_release_is_refused(self):
        import json
        latest={"draft":False,"tag_name":"pinned-tag","assets":[]}
        with patch.object(delivery.transport,"request",return_value=json.dumps(latest).encode()):
            with self.assertRaises(ValueError):delivery.upload(Path("unused.apk"),{"id":1,"tag_name":"pinned-tag"},"fixture")

    def test_private_draft_is_resolved_by_inventory_and_id_not_published_tag(self):
        import json
        source="a"*40
        draft={"id":42,"draft":True,"tag_name":"companion-consolidated-"+source[:12],"target_commitish":source}
        calls=[]
        def request(url,*args,**kwargs):
            calls.append(url)
            return json.dumps([draft] if "?per_page=" in url else draft).encode()
        with patch.object(delivery.transport,"request",side_effect=request):
            self.assertEqual(delivery.private_build_release(source,"fixture"),draft)
        self.assertEqual(len(calls),2)
        self.assertTrue(calls[-1].endswith('/releases/42'))
        self.assertFalse(any('/tags/' in url for url in calls))
        for wrong in ({**draft,"draft":False},{**draft,"target_commitish":"b"*40},{**draft,"id":43}):
            with patch.object(delivery.transport,"request",side_effect=[json.dumps([draft]).encode(),json.dumps(wrong).encode()]):
                with self.assertRaises(ValueError):delivery.private_build_release(source,"fixture")
        with patch.object(delivery.transport,"request",return_value=json.dumps([draft,draft]).encode()):
            with self.assertRaises(ValueError):delivery.private_build_release(source,"fixture")

    def test_docker_signed_output_is_private_without_changing_payload(self):
        import os,stat
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/"signed.apk";p.write_bytes(b"signed payload");p.chmod(0o644)
            delivery.secure_generated_apk(p)
            self.assertEqual(stat.S_IMODE(p.stat().st_mode),0o600)
            self.assertEqual(p.read_bytes(),b"signed payload")
            p.chmod(0o644)
            link=Path(folder)/"link.apk";link.symlink_to(p)
            with self.assertRaises(OSError):delivery.secure_generated_apk(link)
            self.assertEqual(stat.S_IMODE(p.stat().st_mode),0o644)
            hard=Path(folder)/"hard.apk";os.link(p,hard)
            with self.assertRaises(ValueError):delivery.secure_generated_apk(hard)
            self.assertEqual(stat.S_IMODE(p.stat().st_mode),0o644)


if __name__=="__main__":unittest.main()
