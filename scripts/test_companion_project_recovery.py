import ast
from pathlib import Path
import unittest
from unittest.mock import patch
import companion_recover_project_qualification as recovery
from companion_project_qualification import PROJECT_PROBE


class ProjectRecoveryTests(unittest.TestCase):
    def test_only_known_pre_provider_failure_is_recoverable(self):
        recovery.require_known_failure('Traceback:\nValueError: Existing paired Windows file read/write and browser grants required\n')
        for text in ('ValueError: provider failed', 'ValueError: Existing paired Windows file read/write and browser grants required\nLIVE_PROJECT_PROVIDER_PROPOSAL=PASS', ''):
            with self.assertRaises(ValueError):
                recovery.require_known_failure(text)

    def test_synthetic_probe_has_no_device_actions_or_grant_mutations(self):
        tree=ast.parse(PROJECT_PROBE)
        calls=[ast.unparse(n.func) for n in ast.walk(tree) if isinstance(n,ast.Call)]
        self.assertIn('execute_project_proposal',calls)
        self.assertNotIn('DeviceCapabilityGrant',PROJECT_PROBE)
        for forbidden in ('db.add','db.delete','subprocess.run','open','Path'):
            self.assertNotIn(forbidden,calls)
        self.assertIn('get_membership_for_workspace',PROJECT_PROBE)
        self.assertIn("devices[0].id",PROJECT_PROBE)
        self.assertIn("'ai.execute'",PROJECT_PROBE)

    def test_real_device_routes_still_check_grants(self):
        route=(Path(__file__).resolve().parents[1]/'apps/api/app/api/routes/device_voice.py').read_text()
        self.assertIn('device.files.read',route)
        self.assertIn('device.files.write',route)
        self.assertIn('device.browser.control',route)

    def test_recovery_refuses_wrong_host_before_any_docker_or_provider_call(self):
        with patch.object(recovery.os,'geteuid',return_value=0),patch.object(recovery.socket,'gethostname',return_value='wrong'):
            with self.assertRaisesRegex(ValueError,'Existing owner'):
                recovery.main()

    def test_preserves_failed_evidence_and_checks_image_and_active_scope(self):
        script=Path(recovery.__file__).read_text()
        for required in ('verify_active(', 'verify_protected_snapshot(', 'Caddyfile.before', 'candidate["Image"] != image["image_id"]', '"docker", "rename"','work.rename(failed)', 'rollout.execute(reuse_image=True)'):
            self.assertIn(required,script)
        self.assertNotIn('"docker", "rm"',script)
        self.assertNotIn('"docker", "restart"',script)

if __name__=='__main__':unittest.main()
