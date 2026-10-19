"""Owner-run, checksum-pinned adapter for the bounded isolated annual reminder rollout."""
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys

COMMIT='f666fdaca1edbb6e65fcbface1fd7671bb5697ca'
FOLDER=Path('/root/ak_companion_annual_rollout_f666fda')
FILES={
 'companion_milestone_upgrade_policy.py':'95c93a3af83c22571afc69b7b6c0f74f36a0ad0c4ded529da6058673e180493f',
 'companion_prepare_milestone_image.py':'4c0e2f13f7fba07bdb9e060c370cafdb0296a014eb4e488f84d32c7e461a29a6',
 'companion_rollout_milestones.py':'a2b1fa1cada90cb628bcb4198f3f36211a3f04ff1ad5004df2b67130ef85b35a',
 'companion_streaming_upgrade_policy.py':'570553595269bd2dd5c07c65abfc6fdcfb307a54380fa2d244598d8f50b82fe4',
 'companion_runtime_policy.py':'ab0006ca0c06fda104e1ee5bdfbeb181dfb39dd1e2ec8c7d817b417266d37771',
 'companion_activate_runtime.py':'32136c5d370aaf80a15936c87f07bfecb4f2cabd426c8b564cef5744a8e8dd2d',
 'companion_prepare_delivery_image.py':'e3b99d40a9ff2a55599bf92bf47fa7e4c881c84fb2b801b63832c706d02b8740',
}
PROBE='''import json,sys
from sqlalchemy import select,text
from app.core.database import SessionLocal
from app.models import AIEmployee,User,Tenant
from app.services.operating_team import AK_WORLD_OPERATING_TEAM
from app.services.operating_agent_provider_execution import provider_agent_execution_enabled
scope=json.load(sys.stdin)
with SessionLocal() as db:
    db.execute(text("SET TRANSACTION READ ONLY"))
    user=db.get(User,scope['owner_user_id']);tenant=db.get(Tenant,scope['tenant_id'])
    print('SCOPED_OWNER_AND_TENANT='+('ACTIVE' if user and user.is_active and tenant and tenant.status=='active' else 'NOT_READY'))
    for profile in AK_WORLD_OPERATING_TEAM:
        agent=db.scalar(select(AIEmployee).where(AIEmployee.tenant_id==scope['tenant_id'],AIEmployee.agent_key==profile['agent_key']))
        enabled=bool(agent and agent.is_active and agent.status not in {'paused','disabled','inactive'})
        print('SPECIALIST_'+profile['review_type'].upper()+'='+('ENABLED' if enabled else 'NOT_ENABLED'))
    db.rollback()
print('PROVIDER_EXECUTION_CONFIG='+('ENABLED' if provider_agent_execution_enabled() else 'DISABLED'))
print('PROVIDER_LIVE_ANALYSIS=NOT_TESTED CONFIGURATION_CHANGED=NO')
'''

def git(*args):
    result=subprocess.run(['sudo','-Hu','akadmin','env','GIT_TERMINAL_PROMPT=0','git','-C','/opt/ak-world-ai-os/current',*args],capture_output=True,timeout=180)
    if result.returncode:raise ValueError('Git operation failed; credentials withheld')
    return result.stdout


def verify_sources(sources):
    if set(sources)!=set(FILES):raise ValueError('Unexpected script list')
    for name,expected in FILES.items():
        if hashlib.sha256(sources[name]).hexdigest()!=expected:raise ValueError('Script checksum mismatch: '+name)


def main():
    os.umask(0o077)
    if os.geteuid()!=0 or socket.gethostname()!='srv1909543':raise ValueError('Existing owner VPS root terminal required')
    if FOLDER.exists() or FOLDER.is_symlink():raise ValueError('Annual rollout already prepared; nothing overwritten')
    git('fetch','origin','feature/executive-companion-completion-checkpoint-20261015')
    sources={name:git('show',COMMIT+':scripts/'+name) for name in FILES}
    verify_sources(sources)
    FOLDER.mkdir(mode=0o700)
    for name,source in sources.items():(FOLDER/name).write_bytes(source)
    print('VERIFIED_ANNUAL_RUNTIME_SCRIPTS=PASS',flush=True)
    result=subprocess.run([sys.executable,str(FOLDER/'companion_rollout_milestones.py')])
    if result.returncode:return result.returncode
    scope=json.loads(Path('/home/akadmin/AK_COMPANION_PREPARED_ed0db86/isolation-plan.private.json').read_text())['selected_scope']
    result=subprocess.run(['docker','exec','-i','ak-companion-api-df885a1','python','-c',PROBE],input=json.dumps(scope).encode(),capture_output=True,timeout=30)
    if result.returncode:
        print('ACTUAL_SPECIALIST_CONFIGURATION=UNCONFIRMED PRIVATE_DETAILS_WITHHELD')
    else:print(result.stdout.decode(),end='')
    print('FINAL_INSTALLER=NOT_RELEASED PHYSICAL_ACCEPTANCE=NOT_TESTED')
    return 0

if __name__=='__main__':
    try:raise SystemExit(main())
    except Exception as error:
        print('STOP='+(str(error) if isinstance(error,ValueError) else type(error).__name__))
        raise SystemExit(1)
