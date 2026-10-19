import copy
import unittest
from pathlib import Path
import companion_milestone_upgrade_policy as policy
import companion_prepare_milestone_image as build
import companion_rollout_milestones as rollout

class AnnualDeploymentBoundary(unittest.TestCase):
    def fixture(self):
        source=policy.PRIOR_SOURCE
        record={'source_commit':source,'fcm_enabled':True,'replays_copied_history':False,'api_id':'api','worker_id':'worker'}
        def container(name):return {'Id':name,'State':{'Running':True},'Config':{'Labels':{'ak.source':source}}}
        return record,container('api'),container('worker')

    def test_only_owner_verified_streaming_source_is_a_valid_prior(self):
        values=self.fixture();policy.verify_active(*values)
        for index in range(3):
            changed=copy.deepcopy(values)
            if index==0:changed[index]['source_commit']='d035dcf5c4e76da3ec65556a0d79abf8bc453c1c'
            else:changed[index]['Config']['Labels']['ak.source']='different'
            with self.assertRaises(ValueError):policy.verify_active(*changed)

    def test_stopped_or_replaced_prior_is_refused(self):
        for field in ('id','running'):
            record,api,worker=self.fixture()
            if field=='id':worker['Id']='replacement'
            else:api['State']['Running']=False
            with self.assertRaises(ValueError):policy.verify_active(record,api,worker)

    def test_only_the_three_reviewed_api_paths_may_change(self):
        policy.verify_change_paths(policy.ALLOWED_API_CHANGES)
        for paths in (set(),policy.ALLOWED_API_CHANGES|{'apps/api/pyproject.toml'},policy.ALLOWED_API_CHANGES-{'apps/api/tests/test_companion_reminders.py'}):
            with self.assertRaises(ValueError):policy.verify_change_paths(paths)

    def test_source_images_paths_and_loopback_port_are_pinned(self):
        self.assertEqual(build.SOURCE,'df885a1c29b4f63193181c0792aca8b4b06cea56')
        self.assertEqual(build.API,'ak-companion-api-58944e7')
        self.assertEqual(build.WORKER,'ak-companion-worker-58944e7')
        self.assertEqual(build.IMAGE,'ak-companion-api-candidate:df885a1')
        self.assertEqual(rollout.API,'ak-companion-api-df885a1')
        self.assertEqual(rollout.WORKER,'ak-companion-worker-df885a1')
        self.assertTrue(str(build.PRIOR).endswith('streaming-image-58944e7/rollout'))
        self.assertTrue(str(build.WORK).endswith('annual-image-df885a1'))
        text=Path(rollout.__file__).read_text()
        self.assertIn('127.0.0.1:18085:8000',text)
        self.assertNotIn('18084',text)
        self.assertIn('COPIED_NOTIFICATION_REPLAY=BLOCKED ORIGINAL_DELIVERY_CUTOFF=PRESERVED',text)

    def test_no_host_or_docker_operation_occurs_on_import(self):
        self.assertFalse(rollout.CREATED)
        self.assertFalse(rollout.OLD_WORKER_STOPPED)
        self.assertFalse(rollout.SUCCESS)

if __name__=='__main__':unittest.main()

class BootstrapBoundary(unittest.TestCase):
    def test_bootstrap_sources_are_hashed_before_any_write(self):
        import hashlib
        from unittest.mock import patch
        import companion_install_milestone_upgrade as driver
        sources={'fixture.py':b'checked'}
        with patch.object(driver,'FILES',{'fixture.py':hashlib.sha256(b'checked').hexdigest()}):
            driver.verify_sources(sources)
            with self.assertRaises(ValueError):driver.verify_sources({'fixture.py':b'changed'})
            with self.assertRaises(ValueError):driver.verify_sources({'extra.py':b'checked'})

    def test_configuration_probe_is_read_only_and_does_not_execute_agents(self):
        import companion_install_milestone_upgrade as driver
        compile(driver.PROBE,'scope-probe','exec')
        self.assertIn('SET TRANSACTION READ ONLY',driver.PROBE)
        self.assertIn('PROVIDER_LIVE_ANALYSIS=NOT_TESTED',driver.PROBE)
        self.assertNotIn('create_plan(',driver.PROBE)
        self.assertNotIn('send_fcm',driver.PROBE)
