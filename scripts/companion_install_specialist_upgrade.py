"""Owner-run, checksum-pinned adapter for the bounded isolated owner-requested specialist rollout."""
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys

COMMIT='ec7f4f7e7500d7c2999fc2046b44ccdde27c6285'
FOLDER=Path('/root/ak_companion_specialists_ec7f4f7')
FILES={
 'companion_specialist_upgrade_policy.py':'3a86f7b57f77b80ea9445f638b1ab4fe8c03c8315c402f1743a66aa519921da0',
 'companion_specialist_activation.py':'13c48828b853dac09f7770d63eaf6175c780476e305613352aaa5f7465b4caae',
 'companion_prepare_specialist_image.py':'79bfedc160a0f68823c93389e849aa6d5839d9672e14dc011bd27e865b4ec333',
 'companion_rollout_specialists.py':'869696435f4ec3a7f7478e81af5a4b1a24385104c0553cf3e3b30034381dbbc4',
 'companion_streaming_upgrade_policy.py':'570553595269bd2dd5c07c65abfc6fdcfb307a54380fa2d244598d8f50b82fe4',
 'companion_runtime_policy.py':'ab0006ca0c06fda104e1ee5bdfbeb181dfb39dd1e2ec8c7d817b417266d37771',
 'companion_activate_runtime.py':'32136c5d370aaf80a15936c87f07bfecb4f2cabd426c8b564cef5744a8e8dd2d',
 'companion_prepare_delivery_image.py':'e3b99d40a9ff2a55599bf92bf47fa7e4c881c84fb2b801b63832c706d02b8740',
}
PROBE='import json,sys\nfrom sqlalchemy import select,text\nfrom app.core.database import SessionLocal\nfrom app.models import AIEmployee,User,Tenant\nfrom app.services.operating_team import AK_WORLD_OPERATING_TEAM\nfrom app.services.operating_agent_provider_execution import provider_agent_execution_enabled\nscope=json.load(sys.stdin)\nwith SessionLocal() as db:\n    db.execute(text("SET TRANSACTION READ ONLY"))\n    user=db.get(User,scope[\'owner_user_id\']);tenant=db.get(Tenant,scope[\'tenant_id\'])\n    print(\'SCOPED_OWNER_AND_TENANT=\'+(\'ACTIVE\' if user and user.is_active and tenant and tenant.status==\'active\' else \'NOT_READY\'))\n    for profile in AK_WORLD_OPERATING_TEAM:\n        agent=db.scalar(select(AIEmployee).where(AIEmployee.tenant_id==scope[\'tenant_id\'],AIEmployee.agent_key==profile[\'agent_key\']))\n        enabled=bool(agent and agent.is_active and agent.status not in {\'paused\',\'disabled\',\'inactive\'})\n        print(\'SPECIALIST_\'+profile[\'review_type\'].upper()+\'=\'+(\'ENABLED\' if enabled else \'NOT_ENABLED\'))\n    db.rollback()\nprint(\'PROVIDER_EXECUTION_CONFIG=\'+(\'ENABLED\' if provider_agent_execution_enabled() else \'DISABLED\'))\nprint(\'PROVIDER_LIVE_ANALYSIS=NOT_TESTED CONFIGURATION_CHANGED=NO\')\n'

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
    if FOLDER.exists() or FOLDER.is_symlink():raise ValueError('Specialist rollout already prepared; nothing overwritten')
    git('fetch','origin','feature/executive-companion-completion-checkpoint-20261015')
    sources={name:git('show',COMMIT+':scripts/'+name) for name in FILES}
    verify_sources(sources)
    FOLDER.mkdir(mode=0o700)
    for name,source in sources.items():(FOLDER/name).write_bytes(source)
    print('VERIFIED_SPECIALIST_RUNTIME_SCRIPTS=PASS',flush=True)
    result=subprocess.run([sys.executable,str(FOLDER/'companion_rollout_specialists.py')])
    if result.returncode:return result.returncode
    scope=json.loads(Path('/home/akadmin/AK_COMPANION_PREPARED_ed0db86/isolation-plan.private.json').read_text())['selected_scope']
    result=subprocess.run(['docker','exec','-i','ak-companion-api-9e62adb','python','-c',PROBE],input=json.dumps(scope).encode(),capture_output=True,timeout=30)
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
