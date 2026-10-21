"""Continue only the owner-verified 9e62adb isolated specialist runtime."""
from companion_streaming_upgrade_policy import (
    verify_protected_snapshot, host_boot_time, RETIRED_CANDIDATE,
    continuing_environment, verify_active as verify_previous,
)

PRIOR_SOURCE="9e62adb8d389db037f1b7649f3ff0133f33b5da9"
ALLOWED_API_CHANGES={
    "apps/api/app/api/routes/device_voice.py",
    "apps/api/app/services/agent_spend_governor.py",
    "apps/api/app/services/companion_project.py",
    "apps/api/tests/test_companion_project.py",
    "apps/api/tests/test_companion_project_contract.py",
}


def verify_active(record,api,worker):
    verify_previous(record,api,worker,expected_source=PRIOR_SOURCE)


def verify_change_paths(paths):
    if set(paths)!=ALLOWED_API_CHANGES:
        raise ValueError("Project update differs from its reviewed API boundary")
