import unittest
from types import SimpleNamespace
import companion_specialist_activation as activation
import companion_specialist_upgrade_policy as policy
import companion_prepare_specialist_image as build
import companion_rollout_specialists as rollout

class SpecialistActivationBoundaries(unittest.TestCase):
    def test_environment_changes_only_specialist_flag_and_preserves_originals(self):
        api={'DATABASE_URL':'private','AI_AGENT_PROVIDER_EXECUTION_ENABLED':'false'}
        worker={**api,'COMPANION_DELIVERY_NOT_BEFORE':'original-cutoff'}
        a,b=activation.enabled_environment(api,worker)
        self.assertEqual(a,{**api,'AI_AGENT_PROVIDER_EXECUTION_ENABLED':'true'})
        self.assertEqual(b,{**worker,'AI_AGENT_PROVIDER_EXECUTION_ENABLED':'true'})
        self.assertEqual(api['AI_AGENT_PROVIDER_EXECUTION_ENABLED'],'false')
        with self.assertRaises(ValueError):activation.enabled_environment(a,worker)

    def settings(self):
        return SimpleNamespace(ai_agent_spend_governor_enabled=True,ai_agent_max_calls_per_run=3,
            ai_agent_max_total_cost_microusd=100000,ai_agent_global_daily_budget_microusd=200000,
            ai_agent_global_monthly_budget_microusd=1000000,ai_agent_per_agent_daily_budget_microusd=50000)

    def test_probe_ceiling_never_raises_existing_budgets(self):
        s=self.settings();self.assertEqual(activation.qualification_ceiling(s),10000)
        s.ai_agent_max_total_cost_microusd=50;self.assertEqual(activation.qualification_ceiling(s),50)
        for name in ('ai_agent_max_total_cost_microusd','ai_agent_global_daily_budget_microusd','ai_agent_global_monthly_budget_microusd','ai_agent_per_agent_daily_budget_microusd'):
            s=self.settings();setattr(s,name,0)
            with self.assertRaises(ValueError):activation.qualification_ceiling(s)
        s=self.settings();s.ai_agent_spend_governor_enabled=False
        with self.assertRaises(ValueError):activation.qualification_ceiling(s)
        s=self.settings();s.ai_agent_max_calls_per_run=2
        with self.assertRaises(ValueError):activation.qualification_ceiling(s)

    def test_exact_prior_source_and_candidate_are_separate(self):
        self.assertEqual(policy.PRIOR_SOURCE,'df885a1c29b4f63193181c0792aca8b4b06cea56')
        self.assertEqual(build.SOURCE,'9e62adb8d389db037f1b7649f3ff0133f33b5da9')
        self.assertEqual(build.API,'ak-companion-api-df885a1')
        self.assertEqual(rollout.API,'ak-companion-api-9e62adb')
        policy.verify_change_paths({'apps/api/app/services/operating_agent_provider_execution.py','apps/api/tests/test_companion_plans.py'})
        with self.assertRaises(ValueError):policy.verify_change_paths({'apps/api/pyproject.toml'})
        self.assertFalse(rollout.AGENTS_ACTIVATION_ATTEMPTED)
        for name in ('PROVIDER_PROBE','AGENT_PROBE'):compile(getattr(activation,name),name,'exec')

class SpecialistBootstrapBoundaries(unittest.TestCase):
    def test_all_deployment_modules_are_pinned_before_execution(self):
        import hashlib
        from pathlib import Path
        import companion_install_specialist_upgrade as driver
        self.assertEqual(driver.COMMIT,'ec7f4f7e7500d7c2999fc2046b44ccdde27c6285')
        expected={'companion_specialist_activation.py','companion_specialist_upgrade_policy.py','companion_prepare_specialist_image.py','companion_rollout_specialists.py','companion_streaming_upgrade_policy.py','companion_runtime_policy.py','companion_activate_runtime.py','companion_prepare_delivery_image.py'}
        self.assertEqual(set(driver.FILES),expected)
        # Actual source bytes, not hand-built fixture hashes.
        import importlib
        sources={name:Path(importlib.import_module(name[:-3]).__file__).read_bytes() for name in expected}
        driver.verify_sources(sources)
        sources['companion_rollout_specialists.py']+=b'changed'
        with self.assertRaises(ValueError):driver.verify_sources(sources)
