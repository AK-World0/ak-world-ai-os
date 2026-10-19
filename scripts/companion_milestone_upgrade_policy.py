"""Exact continuation of the owner-verified 58944e7 isolated streaming deployment."""
from companion_streaming_upgrade_policy import (
    verify_protected_snapshot, host_boot_time, RETIRED_CANDIDATE,
    continuing_environment, verify_active as verify_previous,
)

PRIOR_SOURCE = '58944e785ad688d934984e98e5d0c64ccc58d8af'
ALLOWED_API_CHANGES = {
    'apps/api/app/services/companion_reminders.py',
    'apps/api/app/api/routes/companion_tasks.py',
    'apps/api/tests/test_companion_reminders.py',
}

def verify_active(record, api, worker):
    verify_previous(record, api, worker, expected_source=PRIOR_SOURCE)


def verify_change_paths(paths):
    if set(paths) != ALLOWED_API_CHANGES:
        raise ValueError('Annual update differs from its reviewed API source boundary')
