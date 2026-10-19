"""Bounded probes for existing-route qualification and explicitly scoped agent activation."""
EXPECTED_KEYS=('ak-operations-manager','ak-lead-research','ak-sales-crm','ak-email-calendar','ak-daily-reporting')
ENABLED_WORK='Ready for owner-confirmed companion reviews; recurring schedules remain disabled.'


def enabled_environment(api,worker):
    result=[]
    for old in (api,worker):
        if old.get('AI_AGENT_PROVIDER_EXECUTION_ENABLED','false').lower() not in {'false','0',''}:
            raise ValueError('Prior specialist flag changed')
        value=dict(old);value['AI_AGENT_PROVIDER_EXECUTION_ENABLED']='true';result.append(value)
    return tuple(result)


def qualification_ceiling(settings):
    names=('ai_agent_max_total_cost_microusd','ai_agent_global_daily_budget_microusd','ai_agent_global_monthly_budget_microusd','ai_agent_per_agent_daily_budget_microusd')
    if not settings.ai_agent_spend_governor_enabled or settings.ai_agent_max_calls_per_run<3:
        raise ValueError('Existing governor and three-pass allowance required')
    limits=[getattr(settings,k) for k in names]
    if any(type(v) is not int or v<=0 for v in limits):raise ValueError('Existing positive spend limits required')
    return min(10000,*limits)


PROVIDER_PROBE='''import json,sys
from app.core.config import get_settings
from app.core.database import SessionLocal
from app.services.ai_gateway import select_route_candidates,execute_safe_text_analysis
from app.models import User,Tenant
scope=json.load(sys.stdin)
s=get_settings()
if not s.ai_agent_provider_execution_enabled or not s.ai_agent_spend_governor_enabled or s.ai_agent_max_calls_per_run<3:
    raise ValueError('Specialist execution/governor gates unavailable')
limits=[s.ai_agent_max_total_cost_microusd,s.ai_agent_global_daily_budget_microusd,s.ai_agent_global_monthly_budget_microusd,s.ai_agent_per_agent_daily_budget_microusd]
if any(type(v) is not int or v<=0 for v in limits):raise ValueError('Existing positive spend limits required')
ceiling=min(10000,*limits)
with SessionLocal() as db:
    user=db.get(User,scope['owner_user_id']);tenant=db.get(Tenant,scope['tenant_id'])
    if not user or not user.is_active or not tenant or tenant.status!='active':raise ValueError('Scope revoked')
    candidates=select_route_candidates(db,tenant_id=tenant.id,task_type='text.agent_operational_review')
    if not candidates or not candidates[0][2].external_execution:raise ValueError('Existing external specialist route unavailable')
    primary=candidates[0][1]
    excluded=list({model.model_key for _,model,_ in candidates if model.model_key!=primary.model_key})
    execution,model,provider=execute_safe_text_analysis(db,tenant_id=tenant.id,user_id=user.id,
        task_type='text.agent_operational_review',input_text='Engineering connectivity check only. Return exactly AK_COMPANION_READY.',
        instruction='Return only AK_COMPANION_READY. Do not use tools or perform any external action.',
        idempotency_key='companion-specialist-qualification-9e62adb',max_output_tokens=64,
        request_cost_ceiling_microusd=ceiling,request_metadata={'surface':'executive-companion-qualification','external_actions':False,'outbound_enabled':False,'excluded_model_keys':excluded})
    db.commit()
    if execution.status!='completed' or str(execution.output_text or '').strip().strip('"')!='AK_COMPANION_READY':
        raise ValueError('Existing specialist provider response failed qualification')
    if model.id!=primary.id or not provider.external_execution or execution.cost_microusd>ceiling:
        raise ValueError('Provider qualification route or ceiling mismatch')
print('EXISTING_SPECIALIST_PROVIDER_TRANSPORT=PASS')
print('REAL_SPECIALIST_REVIEW=NOT_TESTED PROVIDER_CHANGED=NO')
'''

AGENT_PROBE='''import json,sys
from sqlalchemy import select,text
from app.core.database import SessionLocal
from app.models import AIEmployee,JobSchedule,JobRun,User,Tenant
from app.services.access import get_membership_for_workspace
from app.services.audit import record_audit_event
request=json.load(sys.stdin);scope=request['scope'];mode=request['mode']
keys=('ak-operations-manager','ak-lead-research','ak-sales-crm','ak-email-calendar','ak-daily-reporting')
work='Ready for owner-confirmed companion reviews; recurring schedules remain disabled.'
if mode not in {'inspect','activate','restore'}:raise ValueError('Unsupported scope action')
with SessionLocal() as db:
    if mode=='inspect':db.execute(text('SET TRANSACTION READ ONLY'))
    user=db.get(User,scope['owner_user_id']);tenant=db.get(Tenant,scope['tenant_id'])
    if not user or not user.is_active or not tenant or tenant.status!='active':raise ValueError('Scope revoked')
    membership=get_membership_for_workspace(db,user_id=user.id,workspace_slug=tenant.slug)
    if not membership or not user.is_platform_admin and 'agents.manage' not in {p.code for p in membership.role.permissions}:
        raise ValueError('Owner agent management permission required')
    query=select(AIEmployee).where(AIEmployee.tenant_id==tenant.id,AIEmployee.agent_key.in_(keys)).order_by(AIEmployee.agent_key)
    if mode!='inspect':query=query.with_for_update()
    agents=list(db.scalars(query).all())
    if {a.agent_key for a in agents}!=set(keys):raise ValueError('Five existing specialists required; no agents are provisioned')
    schedules=list(db.scalars(select(JobSchedule).where(JobSchedule.tenant_id==tenant.id,JobSchedule.handler_key=='internal.agent_operational_review')).all())
    if any(s.enabled for s in schedules):raise ValueError('Recurring reviews must remain disabled')
    def snapshot():return {a.agent_key:{'id':a.id,'is_active':a.is_active,'status':a.status,'current_work':a.current_work} for a in agents}
    current=snapshot()
    if mode=='inspect':
        if any(a.is_active or a.status not in {'paused','disabled','inactive'} for a in agents):raise ValueError('Expected disabled specialist checkpoint changed')
        db.rollback();print(json.dumps(current));raise SystemExit(0)
    before=request['before']
    if set(before)!=set(keys):raise ValueError('Incomplete specialist recovery record')
    if mode=='activate':
        if current!=before:raise ValueError('Specialist configuration changed concurrently')
        pending=db.scalar(select(JobRun.id).where(JobRun.tenant_id==tenant.id,JobRun.queue_name=='executive-companion-v1',JobRun.handler_key=='internal.agent_operational_review',JobRun.status.not_in(['completed','failed','cancelled','expired'])).limit(1))
        if pending:raise ValueError('Pending copied or owner work must not be replayed during activation')
        for agent in agents:agent.is_active=True;agent.status='idle';agent.current_work=work
    else:
        if current==before:
            db.rollback();print('SCOPED_SPECIALISTS_RESTORE=ALREADY_ORIGINAL');raise SystemExit(0)
        for agent in agents:
            old=before[agent.agent_key]
            if agent.id!=old['id'] or not agent.is_active or agent.status!='idle' or agent.current_work!=work:
                raise ValueError('Specialist changed after activation; automatic restore refused')
        for agent in agents:
            old=before[agent.agent_key];agent.is_active=old['is_active'];agent.status=old['status'];agent.current_work=old['current_work']
    record_audit_event(db,tenant_id=tenant.id,actor_user_id=user.id,action='companion.specialists.'+mode,
        resource_type='tenant',resource_id=tenant.id,metadata={'agent_keys':list(keys),'recurring_schedules_enabled':False,'outbound_enabled':False})
    db.commit()
print('SCOPED_SPECIALISTS_'+mode.upper()+'=PASS RECURRING_SCHEDULES_ENABLED=NO')
'''
