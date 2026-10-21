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


if __name__=="__main__":unittest.main()
