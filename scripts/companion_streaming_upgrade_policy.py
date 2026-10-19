"""Fail-closed continuity checks for the already-active scoped FCM runtime."""
from datetime import datetime
import json
from pathlib import Path

PRIOR_SOURCE = "d035dcf5c4e76da3ec65556a0d79abf8bc453c1c"
RETIRED_CANDIDATE = "ak-companion-api-candidate-3a316e3"
CONFIRMED_BOOT = datetime.fromisoformat("2026-10-17T20:59:39+00:00")

def host_boot_time():
    from datetime import timezone
    for line in Path("/proc/stat").read_text().splitlines():
        if line.startswith("btime "):
            return datetime.fromtimestamp(int(line.split()[1]), timezone.utc)
    raise ValueError("Verified host boot timestamp unavailable")

def verify_protected_snapshot(baseline, current, boot):
    """Accept only the owner-observed reboot, not new images/settings or arbitrary restarts."""
    if boot != CONFIRMED_BOOT or set(baseline) != set(current):
        raise ValueError("Protected reboot checkpoint differs from observed evidence")
    for name, old in baseline.items():
        now = current[name]
        if any(now.get(key) != old.get(key) for key in ("Id", "Image", "Config")):
            raise ValueError("Protected identity, image or configuration changed")
        def host_config(value):
            result = dict(value["HostConfig"])
            for key in ("Dns", "DnsOptions", "DnsSearch"):
                if result.get(key) is None:
                    result[key] = []
            return result
        if host_config(now) != host_config(old):
            raise ValueError("Protected host settings changed beyond empty DNS normalization")
        def mounts(value):
            return sorted(json.dumps(m, sort_keys=True) for m in value.get("Mounts", []))
        if mounts(now) != mounts(old):
            raise ValueError("Protected mounts changed beyond ordering")
        if set(now["NetworkSettings"]["Networks"]) != set(old["NetworkSettings"]["Networks"]):
            raise ValueError("Protected network membership changed")
        state = now["State"]
        retired = name == RETIRED_CANDIDATE and state.get("Status") == "exited"
        if state.get("OOMKilled") or (not state.get("Running") and not retired):
            raise ValueError("Protected service unavailable")
        if state["StartedAt"] != old["State"]["StartedAt"]:
            started = datetime.fromisoformat(state["StartedAt"].replace("Z", "+00:00"))
            previous = datetime.fromisoformat(old["State"]["StartedAt"].replace("Z", "+00:00"))
            if previous >= boot or not 0 <= (started-boot).total_seconds() <= 120:
                raise ValueError("Protected restart differs from confirmed host boot")

def verify_active(record, api, worker, *, expected_source=PRIOR_SOURCE):
    if (record.get("source_commit") != expected_source or record.get("fcm_enabled") is not True
        or record.get("replays_copied_history") is not False
        or record.get("api_id") != api["Id"] or record.get("worker_id") != worker["Id"]):
        raise ValueError("Verified active scoped-delivery checkpoint changed")
    for value in (api, worker):
        if (not value["State"]["Running"] or
            value["Config"].get("Labels", {}).get("ak.source") != expected_source):
            raise ValueError("Active scoped runtime source or running state changed")

def continuing_environment(record, api_env, worker_env, plan, key):
    cutoff = record.get("notification_cutoff", "")
    try:
        instant = datetime.fromisoformat(cutoff)
        if instant.tzinfo is None or instant.utcoffset() is None:
            raise ValueError()
    except (TypeError, ValueError):
        raise ValueError("Persisted notification cutoff unavailable") from None
    required = {
        "COMPANION_NOTIFICATION_DELIVERY_ENABLED": "1",
        "COMPANION_DELIVERY_TENANT_ID": plan["tenant_id"],
        "COMPANION_DELIVERY_OWNER_ID": plan["owner_user_id"],
        "COMPANION_DELIVERY_NOT_BEFORE": cutoff,
        "COMPANION_WORKER_ENABLED": "1",
    }
    if any(worker_env.get(name) != value for name, value in required.items()):
        raise ValueError("Active worker delivery scope or history fence changed")
    if (api_env.get("COMPANION_NOTIFICATION_DELIVERY_ENABLED") != "0" or
        any(env.get("FCM_RELAY_ENABLED", "").lower() != "true" for env in (api_env, worker_env))):
        raise ValueError("Verified scoped FCM activation settings changed")
    for name in ("DATABASE_URL", "REDIS_URL", "BRAIN_STORAGE_BACKEND", "BRAIN_STORAGE_ROOT",
                 "BRAIN_CLAMAV_HOST", "BRAIN_MALWARE_FAIL_CLOSED", "FCM_RELAY_URL",
                 "FCM_RELAY_HMAC_FILE", "JWT_SECRET", "INTEGRATION_SECRET_KEY"):
        if not api_env.get(name) or api_env.get(name) != worker_env.get(name):
            raise ValueError("Active isolated API and worker settings differ")
    api, worker = dict(api_env), dict(worker_env)
    api["WORKER_KEY"] = worker["WORKER_KEY"] = key
    return api, worker, cutoff
