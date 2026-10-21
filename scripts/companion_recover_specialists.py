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
WORK=build.WORK/"recovery-openai-v2-20261021"
FAILED=build.WORK/"rollout"
ROUTE_ATTEMPTED=False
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
    global CREATED, OLD_WORKER_STOPPED, SUCCESS, AGENTS_ACTIVATION_ATTEMPTED, ROUTE_ATTEMPTED
    os.umask(0o077)
    if os.geteuid()!=0 or socket.gethostname()!="srv1909543":
        raise ValueError("Existing owner VPS required")
    if WORK.exists() or WORK.is_symlink():
        raise ValueError("Recovery already attempted; inspect its result before retry")
    preflight_existing_image()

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
    if API not in names or WORKER in names:
        raise ValueError("Expected stopped API and absent specialist worker required")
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
    saved_api=guard.read_env(FAILED/"api.private.env")
    saved_worker=guard.read_env(FAILED/"worker.private.env")
    if saved_api!=env or saved_worker!=worker_env:
        raise ValueError("Failed candidate environment differs from verified continuation")
    validate_candidate(guard.inspect(API),image,env,old_api)
    (WORK/"candidate.before.private.json").write_text(json.dumps(guard.inspect(API),indent=2))
    guard.run(["docker","start",API])
    if not guard.health("http://127.0.0.1:18086/api/v1/health/ready",attempts=20):
        raise ValueError("New isolated API not ready; existing route retained")
    source_check=("import hashlib,os; from pathlib import Path; "
        "import app.services.operating_agent_provider_execution as module; "
        "assert os.getuid()==999; "
        "assert hashlib.sha256(Path(module.__file__).read_bytes()).hexdigest()=="+repr(image['source_sha256']))
    guard.run(['docker','exec',API,'python','-c',source_check],timeout=30,log=WORK/'module-source.private.log')
    print("SPECIALIST_API_READINESS=PASS",flush=True)
    from companion_specialist_activation import PROVIDER_PROBE, AGENT_PROBE
    # Fresh idempotency key: never reuse the earlier failed qualification.
    PROVIDER_PROBE=PROVIDER_PROBE.replace("max_output_tokens=64", "max_output_tokens=128").replace("companion-specialist-qualification-9e62adb",
        "companion-specialist-recovery-20261021")
    route_before=json.loads(guard.run(['docker','exec','-i',API,'python','-c',ROUTE_PROBE],
        payload=json.dumps({'mode':'inspect','scope':plan}).encode(),timeout=30,
        log=WORK/'route-inspect.private.log'))
    (WORK/'route.before.private.json').write_text(json.dumps({'scope':plan,'before':route_before},indent=2))
    ROUTE_ATTEMPTED=True
    guard.run(['docker','exec','-i',API,'python','-c',ROUTE_PROBE],
        payload=json.dumps({'mode':'activate','scope':plan,'before':route_before}).encode(),
        timeout=30,log=WORK/'route-activation.private.log')
    print('QUALIFIED_OPENAI_SPECIALIST_ROUTE=ACTIVE ISOLATED_ONLY=YES',flush=True)
    scope_payload=json.dumps(plan).encode()
    guard.run(['docker','exec','-i',API,'python','-c',PROVIDER_PROBE],payload=scope_payload,
        timeout=180,log=WORK/'provider-qualification.private.log')
    print('SPECIALIST_RECOVERY_PROVIDER_TRANSPORT=PASS ISOLATED_ROUTE_REPAIRED=YES',flush=True)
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

def require_private(path):
    if path.is_symlink() or path.stat().st_uid!=0 or path.stat().st_mode & 0o077:
        raise ValueError('Private recovery artifact ownership or permissions changed')


def preflight_existing_image():
    for folder in (ROOT,build.WORK,FAILED):require_private(folder)
    prior=build.WORK/'recovery-openai-20261021'
    require_private(prior)
    log=prior/'route-inspect.private.log'
    require_private(log)
    if ('Expected disabled missing-key specialist route changed' not in log.read_text(errors='replace')
        or any((prior/name).exists() for name in ('route.before.private.json','route-activation.private.log','agents.before.private.json','runtime-ready.private.json'))):
        raise ValueError('Previous recovery is not the verified pre-activation failure')
    for filename in ('image-ready.private.json','baseline.private.json'):
        require_private(build.WORK/filename)
    ready=json.loads((build.WORK/'image-ready.private.json').read_text())
    if (ready['source_commit']!=SOURCE or ready['image']!=build.IMAGE
        or ready['active_runtime_changed'] or ready['fcm_settings_changed']):
        raise ValueError('Previously verified candidate image record changed')
    image=guard.inspect(build.IMAGE)
    if image['Id']!=ready['image_id'] or image.get('Config',{}).get('Labels',{}).get('ak.source')!=SOURCE:
        raise ValueError('Candidate image identity changed')
    expected=hashlib.sha256(build.git('show',SOURCE+':apps/api/app/services/operating_agent_provider_execution.py')).hexdigest()
    if ready['source_sha256']!=expected:
        raise ValueError('Candidate source hash differs from pinned application')
    if (FAILED/'runtime-ready.private.json').exists() or (FAILED/'agents.before.private.json').exists():
        raise ValueError('Failure progressed beyond expected provider qualification checkpoint')
    require_private(FAILED/'api.private.env');require_private(FAILED/'worker.private.env')
    # The app module check executes inside the candidate immediately after health.
    print('EXISTING_SPECIALIST_IMAGE_VERIFIED=PASS REBUILD=NO',flush=True)


def validate_candidate(value,image,env,old_api):
    config=value['Config'];host=value['HostConfig']
    if value['State']['Running'] or value['State']['Status']!='exited':
        raise ValueError('Only the stopped failed candidate can be resumed')
    if value['Image']!=image['image_id']:
        raise ValueError('Stopped candidate image changed')
    labels=config.get('Labels') or {}
    if labels.get('ak.source')!=SOURCE or labels.get('ak.scope')!='executive-companion-scoped-delivery':
        raise ValueError('Stopped candidate labels changed')
    actual=dict(item.split('=',1) for item in config['Env'])
    image_env=dict(item.split('=',1) for item in guard.inspect(image['image_id'])['Config'].get('Env',[]))
    if actual!={**image_env,**env}:
        raise ValueError('Stopped candidate environment changed')
    command=['uvicorn','app.main:app','--host','0.0.0.0','--port','8000','--workers','1','--access-log']
    if config.get('Cmd')!=command or config.get('User')!=old_api['Config'].get('User'):
        raise ValueError('Stopped candidate command or runtime user changed')
    if (not host.get('ReadonlyRootfs') or host.get('Privileged') or host.get('CapAdd')
        or host.get('CapDrop')!=['ALL'] or host.get('SecurityOpt')!=['no-new-privileges:true']
        or host.get('Memory')!=768*1024**2 or host.get('NanoCpus')!=1000000000
        or host.get('PidsLimit')!=160 or host.get('RestartPolicy',{}).get('Name')!='unless-stopped'
        or set(value['NetworkSettings']['Networks'])!={NETWORK,FRONT}
        or host.get('PortBindings')!={'8000/tcp':[{'HostIp':'127.0.0.1','HostPort':'18086'}]}):
        raise ValueError('Stopped candidate security, resources, ports or networks changed')
    def mounted(d):
        return sorted((m['Type'],m.get('Name',m['Source']) if m['Type']=='volume' else m['Source'],
                       m['Destination'],m.get('RW',False)) for m in d['Mounts'] if m['Type']!='tmpfs')
    if mounted(value)!=mounted(old_api):
        raise ValueError('Stopped candidate storage or secret mount changed')
    if host.get('Tmpfs')!={'/tmp':'rw,nosuid,size=128m,mode=1777'}:
        raise ValueError('Stopped candidate temporary filesystem changed')


ROUTE_PROBE='''import json,sys
from urllib.parse import urlparse
from sqlalchemy import select,text
from app.core.config import get_settings
from app.core.database import SessionLocal
from app.models import Tenant,User,AIRoutePolicy,AIModelCatalog,AIProvider,AIExecution
from app.services.ai_gateway import runtime_settings
from app.services.access import get_membership_for_workspace
from app.services.audit import record_audit_event
request=json.load(sys.stdin);mode=request['mode'];scope=request['scope']
if mode not in {'inspect','activate','restore'}:raise ValueError('Unsupported route action')
url=urlparse(str(get_settings().database_url))
if url.hostname!='ak-companion-db-ed0db86' or url.username!='ak_companion_runtime':
    raise ValueError('Isolated limited database required')
with SessionLocal() as db:
    if mode=='inspect':db.execute(text('SET TRANSACTION READ ONLY'))
    user=db.get(User,scope['owner_user_id']);tenant=db.get(Tenant,scope['tenant_id'])
    if not user or not user.is_active or not tenant or tenant.slug!='ak-world' or tenant.status!='active':
        raise ValueError('Owner or tenant scope changed')
    membership=get_membership_for_workspace(db,user_id=user.id,workspace_slug=tenant.slug)
    if not membership or not user.is_platform_admin and 'agents.manage' not in {p.code for p in membership.role.permissions}:
        raise ValueError('Owner management permission required')
    query=select(AIRoutePolicy).where(AIRoutePolicy.tenant_id==tenant.id,AIRoutePolicy.task_type=='text.agent_operational_review')
    if mode!='inspect':query=query.with_for_update(nowait=True)
    route=db.scalar(query)
    if not route or not route.enabled:raise ValueError('Enabled specialist route required')
    columns=('id','tenant_id','task_type','capability_class','primary_model_id','fallback_model_ids','max_input_chars','max_output_tokens','max_cost_microusd','enabled','policy_metadata')
    def snapshot():return {name:getattr(route,name) for name in columns}
    current=snapshot()
    if mode=='restore':
        before=request['before'];original=before['route'];target=before['target_id']
        if current==original:
            db.rollback();print('PROVIDER_ROUTE_RESTORE=ALREADY_ORIGINAL');raise SystemExit(0)
        expected={**original,'primary_model_id':target}
        if current!=expected:raise ValueError('Concurrent route change; automatic restore refused')
        route.primary_model_id=original['primary_model_id']
        record_audit_event(db,tenant_id=tenant.id,actor_user_id=user.id,action='companion.specialist_route.restore',resource_type='ai_route_policy',resource_id=route.id,metadata={'isolated_only':True})
        db.commit();print('PROVIDER_ROUTE_RESTORED=PASS');raise SystemExit(0)
    settings=runtime_settings(db)
    if not settings.ai_external_providers_enabled or not settings.openai_enabled or not settings.openai_api_key or urlparse(settings.openai_api_base_url).hostname!='api.openai.com':
        raise ValueError('Qualified existing OpenAI configuration changed')
    found=db.execute(select(AIModelCatalog,AIProvider).join(AIProvider,AIModelCatalog.provider_id==AIProvider.id).where(AIModelCatalog.model_key==settings.openai_model,AIModelCatalog.status=='active',AIProvider.adapter_type=='openai_responses',AIProvider.status=='active',AIProvider.external_execution.is_(True))).all()
    if len(found)!=1:raise ValueError('Unique active configured model required')
    target,provider=found[0]
    proof=db.scalar(select(AIExecution).where(AIExecution.tenant_id==tenant.id,AIExecution.idempotency_key.like('companion-credit-recheck-%'),AIExecution.status=='completed',AIExecution.model_id==target.id,AIExecution.provider_id==provider.id).order_by(AIExecution.created_at.desc()).limit(1))
    if not proof or str(proof.output_text or '').strip().strip('"')!='AK_COMPANION_READY' or not 0<=proof.cost_microusd<=10000:
        raise ValueError('Actual successful bounded qualification record required')
    old=db.get(AIModelCatalog,route.primary_model_id);old_provider=db.get(AIProvider,old.provider_id) if old else None
    already_qualified=route.primary_model_id==target.id
    old_disabled=(old and old_provider and old.status=='disabled' and old_provider.adapter_type=='bluesminds_chat_completions' and not settings.bluesminds_api_key)
    if not already_qualified and not old_disabled:
        raise ValueError('Route is neither the qualified target nor the expected disabled provider')
    if mode=='inspect':
        db.rollback();print(json.dumps({'route':current,'target_id':target.id,'proof_id':proof.id}));raise SystemExit(0)
    before=request['before']
    if before['route']!=current or before['target_id']!=target.id or before['proof_id']!=proof.id:
        raise ValueError('Qualification or specialist route changed concurrently')
    route.primary_model_id=target.id
    record_audit_event(db,tenant_id=tenant.id,actor_user_id=user.id,action='companion.specialist_route.qualify',resource_type='ai_route_policy',resource_id=route.id,metadata={'isolated_only':True,'qualification_execution_id':proof.id,'background_schedules_enabled':False})
    db.commit()
print('QUALIFIED_SCOPED_PROVIDER_ROUTE=PASS')
'''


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
            if ROUTE_ATTEMPTED:
                try:
                    restore=json.loads((WORK/'route.before.private.json').read_text())
                    guard.run(['docker','exec','-i',build.API,'python','-c',ROUTE_PROBE],
                        payload=json.dumps({'mode':'restore',**restore}).encode(),timeout=30,
                        log=WORK/'route-restore.private.log')
                    print('ORIGINAL_SCOPED_PROVIDER_ROUTE_RESTORED=YES')
                except Exception:
                    print('ORIGINAL_SCOPED_PROVIDER_ROUTE_RESTORE=BLOCKED')
            if OLD_WORKER_STOPPED:
                try:
                    guard.run(["docker","start",build.WORKER])
                    print("PRIOR_COMPANION_WORKER_RESTORED=YES")
                except Exception:
                    print("PRIOR_COMPANION_WORKER_RESTORE=BLOCKED")
        print("STOP="+(str(error) if isinstance(error,(ValueError,RuntimeError)) else type(error).__name__))
        raise SystemExit(1)


