"""Exact continuation of the owner-verified 58944e7 isolated streaming deployment."""
from companion_streaming_upgrade_policy import (
    verify_protected_snapshot, host_boot_time, RETIRED_CANDIDATE,
    continuing_environment, verify_active as verify_previous,
)

PRIOR_SOURCE = 'df885a1c29b4f63193181c0792aca8b4b06cea56'
ALLOWED_API_CHANGES = {
    'apps/api/app/services/operating_agent_provider_execution.py',
    'apps/api/tests/test_companion_plans.py',
}

def verify_active(record, api, worker):
    verify_previous(record, api, worker, expected_source=PRIOR_SOURCE)


def verify_change_paths(paths):
    if set(paths) != ALLOWED_API_CHANGES:
        raise ValueError('Specialist update differs from its reviewed API source boundary')
