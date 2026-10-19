"""Upgrade only the isolated companion runtime after the pinned image preparation."""
from datetime import UTC, datetime
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import socket
import subprocess
import tempfile

import companion_prepare_specialist_image as build
from companion_specialist_upgrade_policy import (
    verify_active, continuing_environment, verify_protected_snapshot, host_boot_time,
)
import companion_activate_runtime as guard
from companion_runtime_policy import proxy_config_location, validation_mounts

SOURCE=build.SOURCE
ROOT=build.ROOT
WORK=build.WORK/"rollout"
API="ak-companion-api-9e62adb"
WORKER="ak-companion-worker-9e62adb"
KEY="companion-isolated-9e62adb"
PROXY=guard.OLD_PROXY
NETWORK=guard.NETWORK
FRONT=guard.FRONT
AGENTS_ACTIVATION_ATTEMPTED=False
CREATED=False
OLD_WORKER_STOPPED=False
SUCCESS=False

def main():
    global CREATED, OLD_WORKER_STOPPED, SUCCESS, AGENTS_ACTIVATION_ATTEMPTED
    os.umask(0o077)
    if os.geteuid()!=0 or socket.gethostname()!="srv1909543":
        raise ValueError("Existing owner VPS required")
    if build.WORK.exists():
        raise ValueError("Streaming preparation exists; nothing overwritten")
    build.main()
    print('SPECIALIST_ROLLOUT=STARTING',flush=True)
    image=json.loads((build.WORK/"image-ready.private.json").read_text())
    old_api,old_worker=guard.inspect(build.API),guard.inspect(build.WORKER)
    record=json.loads((build.PRIOR/"runtime-ready.private.json").read_text())
    verify_active(record,old_api,old_worker)
    baseline=json.loads((ROOT/"isolated-runtime/protected-baseline.private.json").read_text())
    protected={name:guard.inspect(name) for name in baseline}
    verify_protected_snapshot(baseline,protected,host_boot_time())
    shared_hash=hashlib.sha256(guard.SHARED_CONFIG.read_bytes()).hexdigest()
    proxy=guard.inspect(PROXY)
    if (not proxy["State"]["Running"] or
        proxy["Config"].get("Labels",{}).get("ak.scope")!="executive-companion-isolated-https"):
        raise ValueError("Existing isolated HTTPS proxy changed")
    ports=[binding.get("HostPort") for bindings in (proxy["HostConfig"].get("PortBindings") or {}).values()
           for binding in (bindings or [])]
    if not ports or set(ports)!={"8443"}:
        raise ValueError("Only existing isolated HTTPS port 8443 may be switched")
    db_ready=json.loads((ROOT/"isolated-db/database-ready.private.json").read_text())
    database=guard.inspect(guard.PG)
    if database["Id"]!=db_ready["database_container_id"] or database["HostConfig"].get("PortBindings"):
        raise ValueError("Existing isolated database identity or ports changed")
    config,runtime=proxy_config_location(proxy,"/home/akadmin/AK_COMPANION_CANDIDATE_3a316e3/https")
    original=config.read_bytes()
    old=build.API+":8000"
    lines=original.decode().splitlines(keepends=True)
    matches=[i for i,line in enumerate(lines) if re.fullmatch(r"\s*reverse_proxy "+re.escape(old)+r"\s*",line)]
    if len(matches)!=1 or original.decode().count(old)!=1:
        raise ValueError("Current isolated upstream differs from verified activation")
    lines[matches[0]]=lines[matches[0]].replace(old,API+":8000")
    updated="".join(lines).encode()
    with tempfile.TemporaryDirectory(prefix="ak-companion-delivery-check-",dir="/root") as folder:
        candidate=Path(folder)/"Caddyfile"
        candidate.write_bytes(updated)
        candidate.chmod(0o644)
        args=["docker","run","--rm","--network","none","--read-only","--cap-drop","ALL",
            "--tmpfs","/tmp:rw,nosuid,size=16m","--security-opt","no-new-privileges:true",
            "--entrypoint","/usr/bin/caddy"]
        args+=validation_mounts(proxy["Mounts"],candidate,runtime)
        args+=[proxy["Image"],"validate","--config",runtime,"--adapter","caddyfile"]
        guard.run(args,log=build.WORK/"https-preflight.private.log")
    names=guard.run(["docker","ps","-a","--format","{{.Names}}"]).decode().splitlines()
    if API in names or WORKER in names:
        raise ValueError("Delivery runtime name already exists")
    with socket.socket() as probe:
        probe.bind(("127.0.0.1",18086))
    plan=json.loads((ROOT/"isolation-plan.private.json").read_text())["selected_scope"]
    env=guard.read_env(build.PRIOR/"api.private.env")
    from urllib.parse import urlparse
    frozen=dict(value.split("=",1) for value in old_api["Config"]["Env"])
    for name,value in env.items():
        if value!=frozen.get(name):
            raise ValueError("Protected runtime settings differ from active isolated API")
    connection=urlparse(env["DATABASE_URL"])
    if (connection.hostname!=guard.PG or connection.username!="ak_companion_runtime"
        or connection.path!="/ak_companion_ed0db86" or env["BRAIN_STORAGE_BACKEND"]!="local"):
        raise ValueError("Verified isolated database/storage settings required")
    relay=urlparse(env.get("FCM_RELAY_URL",""))
    if (relay.scheme!="https" or relay.hostname!="ak-world-fcm-relay-3tbpwfaoda-el.a.run.app"
        or relay.username or relay.password or relay.query or relay.fragment or relay.path not in ("","/")):
        raise ValueError("Existing FCM relay configuration required")
    previous_worker_env=guard.read_env(build.PRIOR/"worker.private.env")
    actual_worker=dict(value.split("=",1) for value in old_worker["Config"]["Env"])
    for name,value in previous_worker_env.items():
        if actual_worker.get(name)!=value:
            raise ValueError("Saved worker settings differ from active scoped worker")
    env,worker_env,cutoff=continuing_environment(record,env,previous_worker_env,plan,KEY)
    from companion_specialist_activation import enabled_environment
    env,worker_env=enabled_environment(env,worker_env)

    WORK.mkdir(mode=0o700)
    CREATED=True
    guard.private_env(WORK/"api.private.env",env)
    guard.private_env(WORK/"worker.private.env",worker_env)
    (WORK/"Caddyfile.before").write_bytes(original)
    (WORK/"baseline.private.json").write_text(json.dumps({**protected,build.API:old_api,build.WORKER:old_worker,PROXY:proxy},indent=2))
    labels=["--label","ak.scope=executive-companion-scoped-delivery","--label","ak.source="+SOURCE]
    common=["--network",NETWORK,"--restart","unless-stopped","--read-only",
        "--tmpfs","/tmp:rw,nosuid,size=128m,mode=1777","--cap-drop","ALL",
        "--security-opt","no-new-privileges:true","--pids-limit","160",
        "--log-opt","max-size=10m","--log-opt","max-file=3",*labels]
    mounts=[]
    expected={"/var/lib/ak-companion-brain":("volume",True),
              "/run/secrets/ak_fcm_relay_hmac":("bind",False)}
    found=set()
    for mount in old_api["Mounts"]:
        destination=mount["Destination"]
        if destination not in expected:
            if mount["Type"]=="tmpfs" and destination=="/tmp":
                continue
            raise ValueError("Unexpected active isolated API mount")
        if (mount["Type"],mount.get("RW",False))!=expected[destination]:
            raise ValueError("Active isolated API mount permissions changed")
        found.add(destination)
        source=mount["Name"] if mount["Type"]=="volume" else mount["Source"]
        mounts+=["--mount","type="+mount["Type"]+",src="+source+",dst="+destination+
                 ("" if mount.get("RW") else ",readonly")]
    if found!=set(expected):
        raise ValueError("Expected isolated storage/secret mounts missing")
    guard.run(["docker","create","--name",API,"--env-file",str(WORK/"api.private.env"),
        "--memory","768m","--cpus","1","-p","127.0.0.1:18086:8000",*common,*mounts,
        image["image"],"uvicorn","app.main:app","--host","0.0.0.0","--port","8000","--workers","1","--access-log"])
    guard.run(["docker","network","connect",FRONT,API])
    guard.run(["docker","start",API])
    if not guard.health("http://127.0.0.1:18086/api/v1/health/ready",attempts=20):
        raise ValueError("New isolated API not ready; existing route retained")
    print("SPECIALIST_API_READINESS=PASS",flush=True)
    from companion_specialist_activation import PROVIDER_PROBE, AGENT_PROBE
    scope_payload=json.dumps(plan).encode()
    guard.run(['docker','exec','-i',API,'python','-c',PROVIDER_PROBE],payload=scope_payload,
        timeout=180,log=WORK/'provider-qualification.private.log')
    print('EXISTING_SPECIALIST_PROVIDER_TRANSPORT=PASS NO_ROUTE_CHANGED=YES',flush=True)
    before_agents=json.loads(guard.run(['docker','exec','-i',API,'python','-c',AGENT_PROBE],
        payload=json.dumps({'mode':'inspect','scope':plan}).encode(),timeout=30))
    (WORK/'agents.before.private.json').write_text(json.dumps({'scope':plan,'before':before_agents},indent=2))

    guard.run(["docker","exec",API,"python","scripts/companion_readiness.py"],
        timeout=60,log=WORK/"speech-readiness.private.log")
    print("EXISTING_SPEECH_RELAY_SIGNED_STREAM_READINESS=PASS",flush=True)
    check=("import httpx; from pathlib import Path; from app.core.config import get_settings; "
        "s=get_settings(); assert s.fcm_relay_enabled; "
        "assert len(Path(s.fcm_relay_hmac_file).read_bytes().strip())>=32; "
        "r=httpx.get(s.fcm_relay_url.rstrip('/')+'/health',timeout=10); r.raise_for_status(); "
        "print('EXISTING_FCM_RELAY_TRANSPORT=READY')")
    guard.run(["docker","exec",API,"python","-c",check],timeout=30,log=WORK/"fcm-transport.private.log")
    # A separate interpreter validates the actual PostgreSQL query, with sending disabled.
    query_probe = """from datetime import UTC,datetime
from app.core.config import get_settings
from app.core.database import SessionLocal
from app.services.companion_delivery import DeliveryScope,process_companion_fallbacks
from app.services import device_push
import json
def forbidden_send(*args,**kwargs):
    raise RuntimeError('Probe must never send')
device_push.send_fcm_delivery=forbidden_send
scope_values=json.loads(open('/run/ak-delivery-scope.json').read())
now=datetime.now(UTC)
scope=DeliveryScope(scope_values['tenant_id'],scope_values['owner_user_id'],now)
settings=get_settings().model_copy(update={'fcm_fallback_after_seconds':30})
with SessionLocal() as db:
    assert process_companion_fallbacks(db,scope,settings=settings,now=now)==0
print('SCOPED_FALLBACK_POSTGRES_QUERY=PASS NO_PUSH_SENT=YES')
"""
    # Pass the scope over stdin; no IDs or credentials in process arguments/output.
    inline_probe=query_probe.replace("scope_values=json.loads(open('/run/ak-delivery-scope.json').read())",
        "import sys; scope_values=json.load(sys.stdin)")
    guard.run(["docker","exec","-i",API,"python","-c",inline_probe],
        payload=json.dumps(plan).encode(),timeout=30,log=WORK/"query-probe.private.log")
    print("SPECIALIST_POSTGRES_QUERY=PASS NO_TEST_PUSH_SENT=YES",flush=True)
    guard.run(["docker","create","--name",WORKER,"--env-file",str(WORK/"worker.private.env"),
        "--memory","512m","--cpus","0.5","--no-healthcheck",*common,*mounts,
        image["image"],"python","-m","app.companion_worker"])
    guard.run(["docker","network","connect",FRONT,WORKER])
    guard.run(["docker","stop","-t","15",build.WORKER],timeout=30)
    OLD_WORKER_STOPPED=True
    AGENTS_ACTIVATION_ATTEMPTED=True
    guard.run(['docker','exec','-i',API,'python','-c',AGENT_PROBE],
        payload=json.dumps({'mode':'activate','scope':plan,'before':before_agents}).encode(),
        timeout=30,log=WORK/'agent-activation.private.log')
    print('FIVE_SCOPED_SPECIALISTS_ENABLED=PASS BACKGROUND_SCHEDULES_ENABLED=NO',flush=True)

    guard.run(["docker","start",WORKER])
    heartbeat=guard.WORKER_PROBE.replace("companion-isolated-ed0db86",KEY)
    import time
    for _ in range(20):
        result=subprocess.run(["docker","exec",API,"python","-c",heartbeat],capture_output=True,timeout=15)
        if result.returncode==0:
            break
        time.sleep(1)
    else:
        raise ValueError("Scoped companion worker heartbeat not ready")
    print('SPECIALIST_WORKER_HEARTBEAT=PASS',flush=True)
    for name in (API,WORKER):
        value=guard.inspect(name)
        if (value["Image"]!=image["image_id"] or not value["State"]["Running"]
            or set(value["NetworkSettings"]["Networks"])!={NETWORK,FRONT}):
            raise ValueError("New isolated runtime image or network mismatch")
    def unchanged():
        return (all(guard.fingerprint(value)==guard.fingerprint(guard.inspect(name))
            for name,value in protected.items()) and
            hashlib.sha256(guard.SHARED_CONFIG.read_bytes()).hexdigest()==shared_hash)
    if not unchanged() or guard.fingerprint(guard.inspect(PROXY))!=guard.fingerprint(proxy):
        raise ValueError("Protected runtime changed before route switch")
    def activate():
        if guard.run(["docker","exec",PROXY,"cat",runtime])!=updated:
            raise ValueError("Isolated mounted config mismatch")
        guard.run(["docker","restart",PROXY],timeout=60)
        nonce=secrets.token_hex(16)
        if not guard.health("https://staging.akworldservice.com:8443/api/v1/health/ready?ak_stage_probe="+nonce,attempts=8):
            raise ValueError("TLS readiness failed after isolated switch")
        guard.run(["docker","logs","--tail","100",API],log=WORK/"route-proof.private.log")
        if nonce.encode() not in (WORK/"route-proof.private.log").read_bytes() or not unchanged():
            raise ValueError("Routing proof or protected runtime verification failed")
        with (WORK/"runtime-ready.private.json").open("x") as handle:
            json.dump({"source_commit":SOURCE,"api_id":guard.inspect(API)["Id"],
                "worker_id":guard.inspect(WORKER)["Id"],"fcm_enabled":True,
                "notification_cutoff":cutoff,"previous_source_commit":record["source_commit"],"replays_copied_history":False,
                "actual_push_send":"NOT_TESTED","physical_acceptance":"NOT_TESTED"},handle,indent=2)
    def rollback():
        guard.run(["docker","restart",PROXY],timeout=60)
        if (guard.run(["docker","exec",PROXY,"cat",runtime])!=original or
            not guard.health("https://staging.akworldservice.com:8443/api/v1/health/ready",attempts=8)):
            raise RuntimeError("Isolated route rollback verification failed")
    print('ISOLATED_HTTPS_ROLLOUT=RUNNING',flush=True)
    guard.guarded_route_switch(config,original,updated,activate,rollback)
    SUCCESS=True
    print("ISOLATED_OWNER_REQUESTED_SPECIALIST_RUNTIME=ACTIVE")
    print("EXISTING_RELAY_TRANSPORT=READY NO_TEST_PUSH_SENT=YES")
    print("COPIED_NOTIFICATION_REPLAY=BLOCKED ORIGINAL_DELIVERY_CUTOFF=PRESERVED")
    print("PROTECTED_RUNTIME_UNCHANGED=PASS SHARED_PROXY_RESTARTED=NO")
    print("PAIRING_RESET=NO SIGNING_KEY_CHANGED=NO DATABASE_MIGRATION=NO SECRET_PRINTED=NO")
    print("ACTUAL_PUSH_DISPLAY=NOT_TESTED PHYSICAL_ACCEPTANCE=NOT_TESTED FINAL_INSTALLER=NOT_RELEASED")

if __name__=="__main__":
    import sys
    if sys.argv[1:]:
        raise SystemExit("STOP: Unsupported recovery arguments")
    try:
        main()
    except Exception as error:
        if CREATED and not SUCCESS:
            for name in (WORKER,API):
                try:
                    value=guard.inspect(name)
                    if value["Config"].get("Labels",{}).get("ak.scope")=="executive-companion-scoped-delivery":
                        guard.run(["docker","stop","-t","10",name],timeout=20)
                except Exception:
                    pass
            if AGENTS_ACTIVATION_ATTEMPTED:
                try:
                    from companion_specialist_activation import AGENT_PROBE
                    restore=json.loads((WORK/'agents.before.private.json').read_text())
                    guard.run(['docker','exec','-i',build.API,'python','-c',AGENT_PROBE],
                        payload=json.dumps({'mode':'restore',**restore}).encode(),timeout=30,
                        log=WORK/'agent-restore.private.log')
                    print('PRIOR_SCOPED_SPECIALIST_STATE_RESTORED=YES')
                except Exception:
                    print('PRIOR_SCOPED_SPECIALIST_STATE_RESTORE=BLOCKED')
            if OLD_WORKER_STOPPED:
                try:
                    guard.run(["docker","start",build.WORKER])
                    print("PRIOR_COMPANION_WORKER_RESTORED=YES")
                except Exception:
                    print("PRIOR_COMPANION_WORKER_RESTORE=BLOCKED")
        print("STOP="+(str(error) if isinstance(error,(ValueError,RuntimeError)) else type(error).__name__))
        raise SystemExit(1)

