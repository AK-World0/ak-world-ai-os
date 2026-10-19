import hashlib
import io
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest.mock import patch
import companion_github_login as login

class PrivateCliTests(unittest.TestCase):
    def archive(self,symlink=False):
        output=io.BytesIO()
        with tarfile.open(fileobj=output,mode="w:gz") as tar:
            member=tarfile.TarInfo(login.MEMBER)
            if symlink:
                member.type=tarfile.SYMTYPE;member.linkname="/etc/passwd"
                tar.addfile(member)
            else:
                data=b"verified-disposable-binary"
                member.size=len(data)
                tar.addfile(member,io.BytesIO(data))
        return output.getvalue()
    def test_checksum_failure_creates_nothing(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)/"cli"
            with self.assertRaises(ValueError): login.install_cli(root,b"untrusted")
            self.assertFalse(root.exists())
    def test_only_binary_extracted_and_existing_login_preserved(self):
        archive=self.archive()
        with tempfile.TemporaryDirectory() as folder, patch.object(login,"SHA",hashlib.sha256(archive).hexdigest()):
            root=Path(folder)/"cli"
            binary=login.install_cli(root,archive)
            config=root/"config/hosts.yml";config.write_text("private-test-login")
            self.assertEqual(login.install_cli(root,archive),binary)
            self.assertEqual(config.read_text(),"private-test-login")
            self.assertEqual(binary.stat().st_mode & 0o777,0o700)
            self.assertEqual({p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()},
                             {"bin/gh","config/hosts.yml"})
    def test_archive_symlink_refused(self):
        archive=self.archive(True)
        with tempfile.TemporaryDirectory() as folder,patch.object(login,"SHA",hashlib.sha256(archive).hexdigest()):
            with self.assertRaises(ValueError): login.install_cli(Path(folder)/"cli",archive)
    def test_existing_binary_never_silently_replaced(self):
        archive=self.archive()
        with tempfile.TemporaryDirectory() as folder,patch.object(login,"SHA",hashlib.sha256(archive).hexdigest()):
            root=Path(folder)/"cli";binary=login.install_cli(root,archive)
            binary.write_bytes(b"different-existing-file")
            with self.assertRaises(ValueError): login.install_cli(root,archive)
            self.assertEqual(binary.read_bytes(),b"different-existing-file")

if __name__=="__main__": unittest.main()
