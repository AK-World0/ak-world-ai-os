"""Identity-bound specialist plans using existing WorkTask and JobRun records."""
from __future__ import annotations
from app.services.companion_queue import COMPANION_QUEUE
from datetime import UTC, datetime
from uuid import NAMESPACE_URL, uuid5
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models import AIEmployee, ExecutiveDevice, JobRun, Tenant, User, WorkTask
from app.services.access import get_membership_for_workspace
from app.services.operating_team import AK_WORLD_OPERATING_TEAM

PROFILES = {str(item['review_type']):item for item in AK_WORLD_OPERATING_TEAM}
TERMINAL = {'completed','failed','cancelled','expired'}
COUNTERS = {'projects','tasks','pending_approvals','active_jobs','leads','revenue_signals','accounts','opportunities','followups','proposals','conversations','upcoming_calendar_events','brain_sources','ai_employees','audit_events'}


def plan_steps(db: Session, *, tenant_id: str, reviews: list[str]) -> list[dict]:
    if not reviews or len(reviews)>5 or len(set(reviews))!=len(reviews):
        raise ValueError('Choose one to five distinct review areas')
    steps=[]
    for review in reviews:
        definition=PROFILES.get(review)
        if definition is None: raise ValueError('Unsupported review area')
        agent=db.scalar(select(AIEmployee).where(AIEmployee.tenant_id==tenant_id,AIEmployee.agent_key==definition['agent_key']))
        if agent is None or not agent.is_active or agent.status in {'paused','disabled','inactive'}:
            raise ValueError(f"{definition['display_name']} is not enabled; no specialist was invented or activated")
        steps.append({'review_type':review,'agent_id':agent.id,'agent_key':agent.agent_key,'agent_name':agent.display_name,
                      'quality_mode':definition['quality_mode'],'required_permissions':definition['permission_codes']})
    return steps


def create_plan(db: Session, *, tenant_id: str,user_id: str,device_id: str,objective: str,
                reviews: list[str],idempotency_key: str,session_id: str) -> tuple[WorkTask,bool]:
    plan_id=str(uuid5(NAMESPACE_URL,f'ak-companion-plan:{tenant_id}:{user_id}:{idempotency_key}'))
    old=db.get(WorkTask,plan_id)
    if old is not None:
        if old.tenant_id!=tenant_id or old.assignee_id!=user_id or (old.task_metadata or {}).get('reviews')!=reviews or old.description!=objective:
            raise ValueError('Idempotency key already belongs to a different plan')
        return old,True
    steps=plan_steps(db,tenant_id=tenant_id,reviews=reviews)
    task=WorkTask(id=plan_id,tenant_id=tenant_id,title=objective[:240],description=objective,status='in_progress',
                  assignee_type='user',assignee_id=user_id,labels=['companion','governed-review'],task_metadata={})
    db.add(task);db.flush()
    jobs=[]
    for step in steps:
        job=JobRun(queue_name=COMPANION_QUEUE,tenant_id=tenant_id,job_key=f"companion-plan:{plan_id}:{step['review_type']}",
          handler_key='internal.agent_operational_review',name=f"{step['agent_name']} · owner-requested review",
          owner_type='ai_employee',owner_id=step['agent_id'],status='queued',max_attempts=2,
          idempotency_key=f"companion-plan:{plan_id}:{step['review_type']}",
          run_metadata={'agent_key':step['agent_key'],'review_type':step['review_type'],'quality_mode':step['quality_mode'],
          'companion_plan_id':plan_id,'requested_by_user_id':user_id,'requested_from_device':device_id,
          'work_session_id':session_id,'owner_objective':objective,'required_permissions':step['required_permissions'],
          'external_execution':False,'outbound_enabled':False})
        db.add(job);db.flush()
        jobs.append({k:v for k,v in step.items() if k!='required_permissions'}|{'job_id':job.id})
    task.task_metadata={'source':'executive-companion','reviews':reviews,'steps':jobs,'requested_from_device':device_id,
                        'external_actions':False,'created_at':datetime.now(UTC).isoformat()}
    return task,False


def serialize_plan(db: Session,task: WorkTask) -> dict:
    steps=[]
    for step in (task.task_metadata or {}).get('steps',[]):
        job=db.scalar(select(JobRun).where(JobRun.id==step['job_id'],JobRun.tenant_id==task.tenant_id,JobRun.owner_id==step['agent_id']))
        status=job.status if job else 'unavailable'
        record=dict(job.result or {}) if job else {}
        intelligence=record.get('intelligence') or {};provider=intelligence.get('provider') or {}
        analysis=str(provider.get('final_text') or '')[:8000] if status=='completed' else ''
        mode='provider_analysis' if provider.get('provider_execution') is True and provider.get('quality_passed') is True and analysis else 'database_evidence'
        counts={k:v for k,v in (record.get('evidence') or {}).items() if k in COUNTERS and type(v) is int and v>=0}
        steps.append({**step,'status':status,'progress':int(job.progress or 0) if job else 0,'execution_mode':mode,
                      'analysis':analysis if mode=='provider_analysis' else '', 'evidence':counts,
                      'quality_passed':intelligence.get('quality_passed') is True,'provider_execution':provider.get('provider_execution') is True})
    statuses=[s['status'] for s in steps]
    if (task.task_metadata or {}).get('cancel_requested'):
        status='cancelling' if any(s not in TERMINAL for s in statuses) else 'cancelled'
    elif statuses and all(s=='completed' for s in statuses): status='completed'
    elif statuses and all(s=='cancelled' for s in statuses): status='cancelled'
    elif any(s in {'failed','unavailable','cancelled','expired'} for s in statuses):
        status='failed' if all(s in TERMINAL or s=='unavailable' for s in statuses) else 'partial'
    else: status='running' if 'running' in statuses else 'queued'
    return {'id':task.id,'objective':task.description,'status':status,'steps':steps,
            'progress':sum(s['progress'] for s in steps)//max(1,len(steps)),
            'source':'verified_tenant_database','external_actions':False}


def sync_plan(db: Session,job: JobRun) -> None:
    plan_id=(job.run_metadata or {}).get('companion_plan_id')
    if not plan_id:return
    task=db.scalar(select(WorkTask).where(WorkTask.id==plan_id,WorkTask.tenant_id==job.tenant_id))
    if task is None:return
    state=serialize_plan(db,task)
    task.status={'completed':'done','failed':'blocked','cancelled':'cancelled'}.get(state['status'],'in_progress')
    task.progress=state['progress']


def cancel_plan(db: Session,task: WorkTask) -> dict:
    task.task_metadata={**(task.task_metadata or {}),'cancel_requested':True}
    for step in task.task_metadata.get('steps',[]):
        job=db.scalar(select(JobRun).where(JobRun.id==step['job_id'],JobRun.tenant_id==task.tenant_id).with_for_update())
        if job is not None and job.status in {'queued','scheduled','waiting_approval','retry_wait'}:
            job.status='cancelled';job.completed_at=datetime.now(UTC);job.last_enqueued_at=None
    db.flush()
    result=serialize_plan(db,task)
    task.status='cancelled' if result['status']=='cancelled' else 'in_progress'
    return result


def companion_job_allowed(db: Session,job: JobRun) -> bool:
    meta=job.run_metadata or {};plan_id=meta.get('companion_plan_id')
    if not plan_id:return True
    task=db.scalar(select(WorkTask).where(WorkTask.id==plan_id,WorkTask.tenant_id==job.tenant_id).execution_options(populate_existing=True))
    if task is None or (task.task_metadata or {}).get('cancel_requested'):return False
    if task.assignee_id!=meta.get('requested_by_user_id') or not any(s.get('job_id')==job.id and s.get('agent_id')==job.owner_id for s in (task.task_metadata or {}).get('steps',[])):return False
    device=db.scalar(select(ExecutiveDevice).where(ExecutiveDevice.id==meta.get('requested_from_device')).execution_options(populate_existing=True))
    if device is None or device.tenant_id!=job.tenant_id or device.owner_user_id!=task.assignee_id or device.status!='trusted' or device.revoked_at is not None or (device.device_metadata or {}).get('companion_work_session')!=meta.get('work_session_id'):return False
    try:
        expires=datetime.fromisoformat(str((device.device_metadata or {}).get('companion_work_expires_at')))
        if expires.tzinfo is None or expires<=datetime.now(UTC):return False
    except (ValueError,TypeError):return False
    user=db.scalar(select(User).where(User.id==task.assignee_id).execution_options(populate_existing=True))
    tenant=db.scalar(select(Tenant).where(Tenant.id==job.tenant_id).execution_options(populate_existing=True))
    if user is None or not user.is_active or tenant is None or tenant.status!='active':return False
    membership=get_membership_for_workspace(db,user_id=user.id,workspace_slug=tenant.slug)
    if membership is None:return False
    db.expire(membership.role,['permissions'])
    permissions={p.code for p in membership.role.permissions}
    from app.services.entitlements import tenant_has_module
    if not user.is_platform_admin and not tenant_has_module(db,tenant_id=tenant.id,module_key='workflows'):return False
    required=set(meta.get('required_permissions') or [])|{'jobs.manage','projects.manage','agents.view'}
    agent=db.scalar(select(AIEmployee).where(AIEmployee.id==job.owner_id).execution_options(populate_existing=True))
    return bool((user.is_platform_admin or required.issubset(permissions)) and agent is not None and agent.tenant_id==job.tenant_id and agent.is_active and agent.status not in {'paused','inactive','disabled'})
