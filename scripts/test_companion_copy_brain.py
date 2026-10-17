import hashlib
import io
from pathlib import Path
import tempfile
import unittest
from companion_copy_brain import copy_document, target_path

class Source:
    def __init__(self, data=b"document", length=None):
        self.data = data
        self.length = len(data) if length is None else length
        self.gets = []
    def get_object(self, **kwargs):
        self.gets.append(kwargs)
        self.body = io.BytesIO(self.data)
        return {"Body": self.body, "ContentLength": self.length}

class StorageGuards(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.source = Source()
        self.doc = {"storage_path": "tenants/owner/sources/s/documents/d/file.txt",
                    "byte_size": 8, "checksum": hashlib.sha256(b"document").hexdigest()}
    def tearDown(self):
        self.temp.cleanup()
    def test_verified_copy_uses_only_get_and_closes_body(self):
        self.assertEqual(copy_document(self.source, "private", self.doc, self.root, "owner"), 8)
        self.assertEqual((self.root/self.doc["storage_path"]).read_bytes(), b"document")
        self.assertEqual(self.source.gets, [{"Bucket": "private", "Key": self.doc["storage_path"]}])
        self.assertTrue(self.source.body.closed)
    def test_cross_tenant_and_noncanonical_paths_rejected(self):
        for key in ("tenants/other/x", "../x", "/tenants/owner/x",
                    "tenants/owner/../x", "tenants/owner//x", "tenants/owner/./x",
                    "tenants/owner/x\\y", "tenants/owner/x\x00y"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                target_path(self.root, key, "owner")
    def test_symlink_rejected(self):
        (self.root/"tenants").symlink_to(self.root, target_is_directory=True)
        with self.assertRaises(ValueError):
            target_path(self.root, self.doc["storage_path"], "owner")
    def test_checksum_failure_leaves_no_document_or_temp_file(self):
        self.doc["checksum"] = "0"*64
        with self.assertRaises(ValueError):
            copy_document(self.source, "private", self.doc, self.root, "owner")
        self.assertFalse((self.root/self.doc["storage_path"]).exists())
        self.assertEqual(list(self.root.rglob(".copy-*")), [])
        self.assertTrue(self.source.body.closed)
    def test_length_mismatch_rejected(self):
        self.source.length = 9
        with self.assertRaises(ValueError):
            copy_document(self.source, "private", self.doc, self.root, "owner")
        self.assertTrue(self.source.body.closed)
    def test_stream_exceeding_declared_length_rejected(self):
        self.source.data += b"extra"
        with self.assertRaises(ValueError):
            copy_document(self.source, "private", self.doc, self.root, "owner")
        self.assertFalse((self.root/self.doc["storage_path"]).exists())
    def test_short_stream_rejected(self):
        self.source.data = b"short"
        with self.assertRaises(ValueError):
            copy_document(self.source, "private", self.doc, self.root, "owner")
    def test_existing_file_never_overwritten(self):
        dest = target_path(self.root, self.doc["storage_path"], "owner")
        dest.parent.mkdir(parents=True)
        dest.write_bytes(b"existing")
        with self.assertRaises(ValueError):
            copy_document(self.source, "private", self.doc, self.root, "owner")
        self.assertEqual(dest.read_bytes(), b"existing")
        self.assertEqual(self.source.gets, [])
    def test_invalid_checksum_and_size_rejected_before_source_read(self):
        for change in ({"checksum": None}, {"byte_size": -1}, {"byte_size": 65*1024**2}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                copy_document(self.source, "private", dict(self.doc, **change), self.root, "owner")
        self.assertEqual(self.source.gets, [])
    def test_missing_object_is_not_invented(self):
        class Missing:
            def get_object(self, **kwargs):
                raise FileNotFoundError()
        with self.assertRaises(FileNotFoundError):
            copy_document(Missing(), "private", self.doc, self.root, "owner")
        self.assertFalse((self.root/self.doc["storage_path"]).exists())

if __name__ == "__main__":
    unittest.main()
