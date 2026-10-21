import unittest
from unittest.mock import patch
import companion_verified_delivery_launcher as launcher


def rows(source=launcher.SOURCE,status="completed",conclusion="success"):
    return [{"name":name,"head_sha":source,"status":status,"conclusion":conclusion,"id":i} for i,name in enumerate(launcher.NAMES)]


class VerifiedLauncherTests(unittest.TestCase):
    def test_waits_until_all_three_exact_source_gates_pass(self):
        results=iter([rows(status="in_progress",conclusion=None),rows()]);sleeps=[]
        launcher.wait_for_builds(lambda:next(results),sleep=sleeps.append,clock=lambda:0,emit=lambda *a,**k:None)
        self.assertEqual(sleeps,[20])

    def test_another_commits_success_does_not_authorize_rollout(self):
        results=iter([rows(source="a"*40),rows()]);sleeps=[]
        launcher.wait_for_builds(lambda:next(results),sleep=sleeps.append,clock=lambda:0,emit=lambda *a,**k:None)
        self.assertEqual(sleeps,[20])

    def test_failed_build_refuses_without_waiting_or_starting_vps_work(self):
        with self.assertRaises(ValueError):
            launcher.wait_for_builds(lambda:rows(conclusion="failure"),sleep=lambda _:self.fail("must fail immediately"),clock=lambda:0,emit=lambda *a,**k:None)

    def test_wrong_host_and_modified_manifest_are_refused(self):
        with patch.object(launcher.os,"geteuid",return_value=0),patch.object(launcher.socket,"gethostname",return_value="wrong-host"):
            with self.assertRaises(ValueError):launcher.main()
        with self.assertRaises(ValueError):launcher.checked_manifest(b'{"schema":1}')

    def test_resume_refuses_active_worker(self):
        from types import SimpleNamespace
        with patch.object(launcher,"require_host"),patch.object(launcher,"checked_manifest"),patch.object(launcher,"verify_context"),patch.object(launcher.Path,"read_bytes",return_value=b""),patch.object(launcher.subprocess,"run",return_value=SimpleNamespace(stdout="active")):
            with self.assertRaisesRegex(ValueError,"still active"):
                launcher.resume_failed_github_gate()

    def test_resume_preserves_known_failure_but_refuses_other_logs(self):
        import tempfile, os
        from pathlib import Path
        from types import SimpleNamespace
        for content,allowed in [("STOP=GitHub gate failed; VPS unchanged: Consolidated Companion Candidate\n",True),("STOP=Rollout failed\n",False)]:
            with tempfile.TemporaryDirectory() as folder:
                root=Path(folder);(root/"manifest.private.json").write_bytes(b"x")
                log=root/"delivery.safe.log";log.write_text(content);log.chmod(0o600)
                original_stat=Path.stat
                def root_stat(path,*args,**kwargs):
                    values=list(original_stat(path,*args,**kwargs));values[4]=0
                    return os.stat_result(values)
                with patch.object(Path,"stat",root_stat),patch.object(launcher,"FOLDER",root),patch.object(launcher,"require_host"),patch.object(launcher,"checked_manifest"),patch.object(launcher,"verify_context"),patch.object(launcher.os,"geteuid",return_value=0),patch.object(launcher.subprocess,"run",return_value=SimpleNamespace(stdout="inactive")),patch.object(launcher,"main") as main:
                    if allowed:
                        launcher.resume_failed_github_gate()
                        self.assertEqual((root/"delivery.github-gate-failed.safe.log").read_text(),content)
                        main.assert_called_once()
                    else:
                        with self.assertRaisesRegex(ValueError,"known pre-rollout"):
                            launcher.resume_failed_github_gate()
                        main.assert_not_called();self.assertEqual(log.read_text(),content)


if __name__=="__main__":unittest.main()
