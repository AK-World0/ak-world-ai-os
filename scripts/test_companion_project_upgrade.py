from pathlib import Path
import hashlib
import json
import unittest
from unittest.mock import patch
import companion_project_upgrade_policy as policy
import companion_complete_delivery as delivery


class ProjectUpgradeGuards(unittest.TestCase):
    def test_finalization_manifest_pins_every_imported_helper(self):
        root=Path(__file__).resolve().parents[1]
        manifest=json.loads((root/'scripts/companion_finalization_manifest.json').read_text())
        self.assertEqual(manifest['entrypoint'],'companion_complete_delivery.py')
        self.assertEqual(len(manifest['files']),12)
        for name,item in manifest['files'].items():
            self.assertEqual(Path(item['path']).name,name)
            self.assertEqual(hashlib.sha256((root/item['path']).read_bytes()).hexdigest(),item['sha256'])

    def test_only_reviewed_api_paths_are_allowed(self):
        policy.verify_change_paths(policy.ALLOWED_API_CHANGES)
        for change in [{"apps/api/alembic/versions/new.py"},{"apps/api/pyproject.toml"},set()]:
            with self.assertRaises(ValueError):policy.verify_change_paths(policy.ALLOWED_API_CHANGES|change if change else change)

    def test_active_source_continuity_uses_the_qualified_specialist_checkpoint(self):
        with patch.object(policy,"verify_previous") as verify:
            policy.verify_active({"fixture":True},{"api":True},{"worker":True})
            self.assertEqual(verify.call_args.kwargs["expected_source"],"9e62adb8d389db037f1b7649f3ff0133f33b5da9")

    def test_wrong_host_is_refused_before_credentials_or_docker(self):
        with patch.object(delivery.os,"geteuid",return_value=0),patch.object(delivery.socket,"gethostname",return_value="not-owner-vps"):
            with self.assertRaises(ValueError):delivery.main("a"*40)

    def test_rollout_retains_protected_guards_and_does_not_reactivate_agents(self):
        source=(Path(__file__).parent/"companion_rollout_projects.py").read_text()
        for required in ["verify_protected_snapshot(baseline", "guard.guarded_route_switch", "SHARED_PROXY_RESTARTED=NO",
                         "continuing_environment(record", "project_provider_qualification", "18087"]:
            self.assertIn(required,source)
        self.assertNotIn("'mode':'activate'",source)
        self.assertNotIn("enabled_environment(env",source)


if __name__=="__main__":unittest.main()
