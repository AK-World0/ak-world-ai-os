"""Synthetic source only; one real bounded proposal, no desktop action or file mutation."""
PROJECT_PROBE=r'''
import json,sys
from uuid import uuid4
from urllib.parse import urlparse
from sqlalchemy import select
from app.core.config import get_settings
from app.core.database import SessionLocal
from app.models import User,Tenant,ExecutiveDevice
from app.services.access import get_membership_for_workspace
from app.services.companion_project import ProjectRequest,execute_project_proposal
scope=json.load(sys.stdin)
if urlparse(str(get_settings().database_url)).hostname!='ak-companion-db-ed0db86':
    raise ValueError('Isolated database required')
with SessionLocal() as db:
    tenant=db.get(Tenant,scope['tenant_id']);owner=db.get(User,scope['owner_user_id'])
    if not tenant or tenant.status!='active' or not owner or not owner.is_active:
        raise ValueError('Selected owner and tenant unavailable')
    membership=get_membership_for_workspace(db,user_id=owner.id,workspace_slug=tenant.slug)
    codes={p.code for p in membership.role.permissions} if membership else set()
    if not membership or (not owner.is_platform_admin and not {'devices.commands.manage','ai.execute'}<=codes):
        raise ValueError('Selected owner project permissions unavailable')
    devices=db.scalars(select(ExecutiveDevice).where(ExecutiveDevice.tenant_id==tenant.id,
        ExecutiveDevice.owner_user_id==owner.id,ExecutiveDevice.platform=='windows',ExecutiveDevice.trust_level=='paired')).all()
    if len(devices)!=1:raise ValueError('Unique paired owner Windows device required')
    # Synthetic text only: no local source read, file write, browser or device command.
    # Real project routes retain their existing device-grant checks.
    request=ProjectRequest(objective='Change the h1 heading from Before to Ready. Return a complete local HTML page and an exact h1 DOM text postcondition for Ready. No external assets.',
        files=[{'path':'index.html','content':'<!doctype html><html><body><h1>Before</h1></body></html>'}],idempotency_key=str(uuid4()))
    result=execute_project_proposal(db,tenant_id=tenant.id,user_id=owner.id,device_id=devices[0].id,request=request)
    if result.get('execution_kind')!='proposal_only' or not result.get('execution_id'):
        raise ValueError('Actual provider proposal execution required')
    proposal=result['proposal']
    if not any(f['path']=='index.html' and 'Ready' in f['content'] for f in proposal['changes']):
        raise ValueError('Live project proposal did not satisfy synthetic source qualification')
    if not any(t['page']=='index.html' and t['selector']=='h1' and t['expected_text']=='Ready' for t in proposal['tests']):
        raise ValueError('Live project proposal omitted the exact synthetic postcondition')
print('LIVE_PROJECT_PROVIDER_PROPOSAL=PASS SYNTHETIC_SOURCE_ONLY=YES LOCAL_FILES_CHANGED=NO TESTS_EXECUTED=NO')
'''
