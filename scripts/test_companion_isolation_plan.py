import importlib.util
from pathlib import Path
import unittest
spec = importlib.util.spec_from_file_location("plan", Path(__file__).with_name("companion_isolation_plan.py"))
plan = importlib.util.module_from_spec(spec)
spec.loader.exec_module(plan)

class IsolationGuardTests(unittest.TestCase):
    def test_two_devices_from_different_owners_do_not_form_a_pair(self):
        rows = [{"tenant_id":"t", "owner_user_id":"one", "platform":"windows", "devices":1},
                {"tenant_id":"t", "owner_user_id":"two", "platform":"android", "devices":1}]
        self.assertEqual(plan.paired_scopes(rows), {})
    def test_different_workspaces_do_not_form_a_pair(self):
        rows = [{"tenant_id":"a", "owner_user_id":"one", "platform":"windows", "devices":1},
                {"tenant_id":"b", "owner_user_id":"one", "platform":"android", "devices":1}]
        self.assertEqual(plan.paired_scopes(rows), {})
    def test_multiple_valid_pairs_stay_ambiguous(self):
        rows = [{"tenant_id":t, "owner_user_id":"one", "platform":p, "devices":1}
                for t in ("a","b") for p in ("windows","android")]
        self.assertEqual(len(plan.paired_scopes(rows)), 2)
    def test_single_valid_scope_and_restarted_container(self):
        rows = [{"tenant_id":"t", "owner_user_id":"one", "platform":p, "devices":2}
                for p in ("windows","android","ios")]
        self.assertEqual(plan.paired_scopes(rows), {("t","one"):{"windows":2,"android":2}})
        before={"Id":"x","Image":"i","State":{"StartedAt":"old"}}
        after={"Id":"x","Image":"i","State":{"StartedAt":"new"}}
        self.assertNotEqual(plan.fingerprint(before),plan.fingerprint(after))

if __name__ == "__main__":
    unittest.main()
