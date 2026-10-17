"""Policies shared by the isolated VPS runtime driver and disposable CI tests."""
import re
from pathlib import Path, PurePosixPath
from urllib.parse import urlparse

ROLE = "ak_companion_runtime"
DATABASE = "ak_companion_ed0db86"
API = "ak-companion-api-ed0db86"
WORKER = "ak-companion-worker-ed0db86"
REDIS = "ak-companion-redis-ed0db86"
CLAM = "ak-companion-clamav-ed0db86"
QUEUE = "executive-companion-v1"
KEY = "companion-isolated-ed0db86"
BRAIN_ROOT = "/var/lib/ak-companion-brain"

def role_sql(password):
    if not re.fullmatch(r"[A-Za-z0-9_-]{40,100}", password):
        raise ValueError("Invalid generated runtime credential")
    return """
BEGIN;
CREATE ROLE ak_companion_runtime LOGIN PASSWORD '""" + password + """'
    NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
GRANT CONNECT ON DATABASE ak_companion_ed0db86 TO ak_companion_runtime;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO ak_companion_runtime;
DO $grant$
DECLARE item record;
BEGIN
    FOR item IN SELECT tablename FROM pg_tables
        WHERE schemaname='public'
          AND tablename NOT IN ('_ak_companion_staging_guard', 'alembic_version')
    LOOP
        EXECUTE format('GRANT SELECT,INSERT,UPDATE,DELETE ON TABLE public.%I TO ak_companion_runtime', item.tablename);
    END LOOP;
END;
$grant$;
GRANT USAGE,SELECT ON ALL SEQUENCES IN SCHEMA public TO ak_companion_runtime;
REVOKE ALL ON TABLE public._ak_companion_staging_guard FROM PUBLIC,ak_companion_runtime;
REVOKE ALL ON TABLE public.alembic_version FROM PUBLIC,ak_companion_runtime;
GRANT SELECT ON TABLE public.alembic_version TO ak_companion_runtime;
COMMIT;
"""

def runtime_environment(original, password, redis_password):
    for value in (password, redis_password):
        if not re.fullmatch(r"[A-Za-z0-9_-]{40,100}", value):
            raise ValueError("Invalid generated runtime credential")
    relay = urlparse(original.get("SPEECH_RELAY_URL", ""))
    if (relay.scheme != "https" or relay.hostname !=
        "stream-7eb1d87---ak-world-speech-relay-3tbpwfaoda-el.a.run.app"
        or relay.port not in (None, 443) or relay.username or relay.password
        or relay.query or relay.fragment or relay.path not in ("", "/")):
        raise ValueError("Previously verified streaming relay required")
    env = {k: v for k, v in original.items()
           if not k.startswith(("BRAIN_S3_", "MINIO_", "POSTGRES_", "AK_SOURCE_", "AK_DEST_"))}
    env.update({
        "APP_ENV": "staging",
        "DATABASE_URL": "postgresql+psycopg://" + ROLE + ":" + password
            + "@ak-companion-db-ed0db86:5432/" + DATABASE,
        "REDIS_URL": "redis://:" + redis_password + "@" + REDIS + ":6379/0",
        "BRAIN_STORAGE_BACKEND": "local", "BRAIN_STORAGE_ROOT": BRAIN_ROOT,
        "BRAIN_MALWARE_SCANNER": "clamav", "BRAIN_MALWARE_FAIL_CLOSED": "true",
        "BRAIN_CLAMAV_HOST": CLAM, "BRAIN_CLAMAV_PORT": "3310",
        "COMPANION_WORKER_ENABLED": "0", "WORKER_KEY": KEY, "WORKER_QUEUE": QUEUE,
        "SPEECH_STREAMING_ENABLED": "true", "SPEECH_STREAMING_TRANSPORT": "relay",
        "PUBLIC_BASE_URL": "https://staging.akworldservice.com:8443",
        # Production commercial/outbound systems stay inactive in this isolated copy.
        "PAYPAL_ENABLED": "false", "SOCIAL_OUTBOUND_PUBLISH_ENABLED": "false",
        "FINANCE_PAYMENT_EXECUTION_ENABLED": "false",
        "CUSTOMER_COMMUNICATION_OUTBOUND_ENABLED": "false",
        "AUTONOMOUS_COMPANY_EXTERNAL_ACTIONS_ENABLED": "false",
        # FCM fallback remains a separate device acceptance gate.
        "FCM_RELAY_ENABLED": "false",
    })
    for key, value in env.items():
        if not key.replace("_", "").isalnum() or any(c in value for c in ("\n", "\r", "\x00")):
            raise ValueError("Malformed private runtime environment")
    return env

def replace_upstream(content):
    old = "ak-companion-api-candidate-3a316e3:8000"
    lines = content.splitlines(keepends=True)
    indexes = [i for i, line in enumerate(lines)
               if re.fullmatch(r"\s*reverse_proxy " + re.escape(old) + r"\s*", line)]
    if len(indexes) != 1 or content.count(old) != 1:
        raise ValueError("Isolated HTTPS upstream does not match expected rollback baseline")
    index = indexes[0]
    lines[index] = lines[index].replace(old, API + ":8000")
    return "".join(lines)

def proxy_config_location(proxy, allowed):
    """Resolve the actual --config path through a read-only bind file or directory."""
    args = proxy["Config"].get("Cmd") or []
    values = []
    for index, value in enumerate(args):
        if value in ("--config", "-c"):
            if index + 1 >= len(args):
                raise ValueError("Missing isolated Caddy config argument")
            values.append(args[index + 1])
        elif value.startswith("--config="):
            values.append(value.split("=", 1)[1])
    if len(values) != 1:
        raise ValueError("Exactly one explicit isolated Caddy config required")
    runtime = PurePosixPath(values[0])
    if not runtime.is_absolute() or ".." in runtime.parts:
        raise ValueError("Invalid isolated Caddy config path")
    candidates = []
    for mount in proxy["Mounts"]:
        destination = PurePosixPath(mount["Destination"])
        if runtime == destination or runtime.is_relative_to(destination):
            candidates.append(mount)
    if not candidates:
        raise ValueError("Isolated Caddy config has no bind mount")
    mount = max(candidates, key=lambda item: len(PurePosixPath(item["Destination"]).parts))
    if mount["Type"] != "bind" or mount.get("RW") is not False:
        raise ValueError("Isolated Caddy config must use a read-only bind")
    source = Path(mount["Source"])
    relative = runtime.relative_to(PurePosixPath(mount["Destination"]))
    host = source if str(relative) == "." else source.joinpath(*relative.parts)
    allowed = Path(allowed).resolve(strict=True)
    if host.is_symlink() or not host.resolve(strict=True).is_relative_to(allowed):
        raise ValueError("Isolated Caddy config outside expected HTTPS folder")
    if not host.is_file():
        raise ValueError("Isolated Caddy config is not a regular file")
    return host, str(runtime)

def validation_mounts(mounts, candidate, runtime):
    """Keep certificate/binary paths, overlay only the candidate config, all read-only."""
    result = []
    replaced = False
    for mount in mounts:
        if mount["Type"] not in ("bind", "volume"):
            raise ValueError("Unexpected isolated HTTPS mount type")
        if mount["Destination"] == runtime:
            kind, source = "bind", str(candidate)
            replaced = True
        else:
            kind = mount["Type"]
            source = mount["Name"] if kind == "volume" else mount["Source"]
        if any("," in value or "\\n" in value for value in (source, mount["Destination"])):
            raise ValueError("Invalid isolated validation mount path")
        result += ["--mount", "type=" + kind + ",src=" + source +
                   ",dst=" + mount["Destination"] + ",readonly"]
    if not replaced:
        result += ["--mount", "type=bind,src=" + str(candidate) + ",dst=" + runtime + ",readonly"]
    return result
