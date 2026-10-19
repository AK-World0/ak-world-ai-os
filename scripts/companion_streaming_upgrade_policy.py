"""Fail-closed continuity checks for the already-active scoped FCM runtime."""
from datetime import datetime

PRIOR_SOURCE = "d035dcf5c4e76da3ec65556a0d79abf8bc453c1c"

def verify_active(record, api, worker):
    if (record.get("source_commit") != PRIOR_SOURCE or record.get("fcm_enabled") is not True
        or record.get("replays_copied_history") is not False
        or record.get("api_id") != api["Id"] or record.get("worker_id") != worker["Id"]):
        raise ValueError("Verified active scoped-delivery checkpoint changed")
    for value in (api, worker):
        if (not value["State"]["Running"] or
            value["Config"].get("Labels", {}).get("ak.source") != PRIOR_SOURCE):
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
