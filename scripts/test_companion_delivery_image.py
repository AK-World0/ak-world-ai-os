"""Regression for inherited root-owned packaging artifacts and guarded source recovery."""
import io
import os
from pathlib import Path
import subprocess
import tarfile
import tempfile
import unittest

from companion_prepare_delivery_image import (
    dockerfile_text, legacy_dockerfile_text, verify_source_context,
)

class SourceRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name)
        self.path=self.root/"apps/api/app/module.py"
        self.path.parent.mkdir(parents=True)
        self.path.write_bytes(b"TESTED=True\n")
        data=io.BytesIO()
        with tarfile.open(fileobj=data,mode="w") as archive:
            info=tarfile.TarInfo("apps/api/app/module.py")
            info.size=len(self.path.read_bytes())
            archive.addfile(info,io.BytesIO(self.path.read_bytes()))
        self.archive=data.getvalue()
        (self.root/"Dockerfile").write_text("confirmed-old")
    def tearDown(self):
        self.temp.cleanup()
    def test_exact_prepared_source_can_be_recovered(self):
        verify_source_context(self.root,self.archive)
    def test_changed_tested_source_refuses_permission_only_recovery(self):
        self.path.write_bytes(b"CHANGED=True\n")
        with self.assertRaises(ValueError):
            verify_source_context(self.root,self.archive)
    def test_added_untracked_source_refuses_recovery(self):
        self.path.with_name("extra.py").write_text("untracked")
        with self.assertRaises(ValueError):
            verify_source_context(self.root,self.archive)
    def test_symlink_refuses_recovery(self):
        self.path.unlink()
        self.path.symlink_to(self.root/"Dockerfile")
        with self.assertRaises(ValueError):
            verify_source_context(self.root,self.archive)

@unittest.skipUnless(os.environ.get("AK_RUNTIME_DOCKER_TEST")=="1","Requires disposable Docker fixture")
class RootOwnedArtifactDockerTest(unittest.TestCase):
    def test_reproduces_failure_then_builds_and_runs_without_root(self):
        def run(*args,check=True):
            return subprocess.run(args,capture_output=True,text=True,timeout=120,check=check)
        prefix="ak-permission-fixture-"+str(os.getpid())
        base,fixed=prefix+"-base",prefix+"-fixed"
        try:
            with tempfile.TemporaryDirectory() as directory:
                root=Path(directory)
                (root/"Dockerfile").write_text(
                    "FROM busybox:1.36\n"
                    "RUN mkdir -p /app/apps/api/build/lib/app /app/apps/api/ak_world_ai_os_api.egg-info\n"
                    "RUN printf 'root-owned-fixture' > /app/apps/api/build/lib/app/companion_worker.py\n"
                    "RUN printf 'fixture-metadata' > /app/apps/api/ak_world_ai_os_api.egg-info/PKG-INFO\n"
                    "RUN printf 'akworld:x:999:999:fixture:/tmp:/bin/sh\\n' >> /etc/passwd\n"
                    "RUN printf 'akworld:x:999:\\n' >> /etc/group\n"
                    "USER akworld\n")
                run("docker","build","--network","none","-t",base,str(root))
                before=run("docker","image","inspect","--format","{{.Id}}",base).stdout
                source=root/"apps/api/app"
                source.mkdir(parents=True)
                (source/"new-module.txt").write_text("new-source")
                (root/"Dockerfile").write_text(legacy_dockerfile_text(base))
                failure=run("docker","build","--network","none","-t",prefix+"-legacy",str(root),check=False)
                self.assertNotEqual(failure.returncode,0)
                self.assertIn("Operation not permitted",failure.stdout+failure.stderr)
                (root/"Dockerfile").write_text(dockerfile_text(base))
                run("docker","build","--network","none","-t",fixed,str(root))
                result=run("docker","run","--rm","--network","none","--read-only",
                    "--cap-drop","ALL","--security-opt","no-new-privileges:true",fixed,"id","-u")
                self.assertEqual(result.stdout.strip(),"999")
                content=run("docker","run","--rm","--network","none","--read-only",
                    "--cap-drop","ALL","--security-opt","no-new-privileges:true",fixed,
                    "cat","/app/apps/api/build/lib/app/companion_worker.py")
                self.assertEqual(content.stdout,"root-owned-fixture")
                self.assertEqual(run("docker","image","inspect","--format","{{.Config.User}}",fixed).stdout.strip(),"akworld")
                self.assertEqual(run("docker","image","inspect","--format","{{.Id}}",base).stdout,before)
        finally:
            for image in (fixed,base,prefix+"-legacy"):
                run("docker","image","rm",image,check=False)

if __name__=="__main__":
    unittest.main()
