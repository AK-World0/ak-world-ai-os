from uuid import uuid4
from sqlalchemy import select
from app.core.database import SessionLocal
from app.models import JobRun,Tenant,WorkTask
from app.services.job_runtime import execute_job_once
from app.services.companion_work import companion_job_allowed


def setup_owner(client,auth_headers,platform="windows"):
    made=client.post('/api/v1/workspaces/ak-world/devices/pairings',headers=auth_headers,json={
        'display_name':'Plan regression','platform':platform,'device_type':'mobile' if platform=='android' else 'desktop','requested_capabilities':[]})
    assert made.status_code==201,made.text
    paired=client.post('/api/v1/device-pairing/claim',json={'pairing_token':made.json()['pairing_token'],'device_key':uuid4().hex})
    assert paired.status_code==200,paired.text
    headers={'X-AK-Device-Secret':paired.json()['device_secret']};sid=str(uuid4())
    started=client.post('/api/v1/device-voice/workforce/session/start',headers=headers,json={'session_id':sid})
    assert started.status_code==200,started.text
    return headers,sid


def enable_agents():
    from app.services.operating_team import ensure_ak_world_operating_team
    with SessionLocal() as db:
        tenant=db.scalar(select(Tenant).where(Tenant.slug=='ak-world'))
        agents,_=ensure_ak_world_operating_team(db,tenant)
        for agent in agents:agent.is_active=True;agent.status='idle'
        db.commit()


def test_plan_uses_real_worker_records_and_truthful_modes(client,auth_headers):
    headers,sid=setup_owner(client,auth_headers);enable_agents()
    payload={'session_id':sid,'objective':'Review projects and sales evidence','reviews':['operations','sales_crm'],'idempotency_key':'verified_plan_0001'}
    preview=client.post('/api/v1/device-voice/workforce/plans/preview',headers=headers,json=payload)
    assert preview.status_code==200,preview.text
    assert preview.json()['requires_owner_confirmation']
    with SessionLocal() as db:assert not db.scalars(select(JobRun).where(JobRun.job_key.like('companion-plan:%'))).all()
    created=client.post('/api/v1/device-voice/workforce/plans',headers=headers,json=payload)
    assert created.status_code==200,created.text
    plan=created.json();assert len(plan['steps'])==2
    duplicate=client.post('/api/v1/device-voice/workforce/plans',headers=headers,json=payload)
    assert duplicate.json()['duplicate'] and duplicate.json()['id']==plan['id']
    conflict=client.post('/api/v1/device-voice/workforce/plans',headers=headers,json={**payload,'objective':'Different plan'})
    assert conflict.status_code==409
    for step in plan['steps']:
        with SessionLocal() as db:
            job=db.get(JobRun,step['job_id']);assert job.owner_id==step['agent_id']
            result=execute_job_once(db,job.id,'isolated-plan-test')
            assert result.status=='completed',result.error_message
    result=client.get('/api/v1/device-voice/workforce/plans/'+plan['id'],headers=headers)
    assert result.status_code==200,result.text
    assert result.json()['status']=='completed'
    assert all(s['execution_mode']=='database_evidence' and not s['analysis'] for s in result.json()['steps'])
    with SessionLocal() as db:assert db.get(WorkTask,plan['id']).status=='done'


def test_inactive_agents_and_stopped_sessions_fail_closed(client,auth_headers):
    headers,sid=setup_owner(client,auth_headers)
    payload={'session_id':sid,'objective':'Operations review','reviews':['operations'],'idempotency_key':'cancel_plan_0001'}
    assert client.post('/api/v1/device-voice/workforce/plans',headers=headers,json=payload).status_code==409
    enable_agents()
    created=client.post('/api/v1/device-voice/workforce/plans',headers=headers,json=payload)
    assert created.status_code==200,created.text
    plan=created.json()
    stopped=client.post('/api/v1/device-voice/workforce/session/stop',headers=headers,json={'session_id':sid})
    assert stopped.status_code==200
    with SessionLocal() as db:
        job=db.get(JobRun,plan['steps'][0]['job_id']);assert not companion_job_allowed(db,job)
        assert execute_job_once(db,job.id,'stopped-plan-test').status=='cancelled'
    stopped_plan=client.get('/api/v1/device-voice/workforce/plans/'+plan['id'],headers=headers)
    assert stopped_plan.json()['status']=='cancelled'
    assert client.post('/api/v1/device-voice/workforce/session/start',headers=headers,json={'session_id':sid}).status_code==409
    assert client.post('/api/v1/device-voice/workforce/plans',headers=headers,json={**payload,'idempotency_key':'late_request_0001'}).status_code==409


def test_stop_before_start_and_cancelled_plan_block_future_phases(client,auth_headers):
    headers,sid=setup_owner(client,auth_headers);enable_agents()
    late=str(uuid4())
    assert client.post('/api/v1/device-voice/workforce/session/stop',headers=headers,json={'session_id':late}).status_code==200
    assert client.post('/api/v1/device-voice/workforce/session/start',headers=headers,json={'session_id':late}).status_code==409
    payload={'session_id':sid,'objective':'Operations review','reviews':['operations'],'idempotency_key':'cancel_plan_0002'}
    created=client.post('/api/v1/device-voice/workforce/plans',headers=headers,json=payload)
    assert created.status_code==200,created.text
    plan=created.json()
    with SessionLocal() as db:
        job=db.get(JobRun,plan['steps'][0]['job_id']);job.status='running';db.commit()
    cancelled=client.post('/api/v1/device-voice/workforce/plans/'+plan['id']+'/cancel',headers=headers)
    assert cancelled.status_code==200 and cancelled.json()['status']=='cancelling'
    with SessionLocal() as db:assert not companion_job_allowed(db,db.get(JobRun,plan['steps'][0]['job_id']))


def test_expired_lease_cannot_be_renewed_or_used_for_late_work(client,auth_headers):
    from datetime import UTC,datetime,timedelta
    from app.models import ExecutiveDevice
    headers,sid=setup_owner(client,auth_headers);enable_agents()
    with SessionLocal() as db:
        device=db.scalar(select(ExecutiveDevice).where(ExecutiveDevice.display_name=='Plan regression'))
        device.device_metadata={**device.device_metadata,'companion_work_expires_at':(datetime.now(UTC)-timedelta(seconds=1)).isoformat()}
        db.commit()
    assert client.post('/api/v1/device-voice/workforce/session/renew',headers=headers,json={'session_id':sid}).status_code==409
    assert client.post('/api/v1/device-voice/workforce/session/start',headers=headers,json={'session_id':sid}).status_code==409
    response=client.post('/api/v1/device-voice/workforce/plans',headers=headers,json={
        'session_id':sid,'objective':'Operations review','reviews':['operations'],'idempotency_key':'expired_lease_0001'})
    assert response.status_code==409


def test_android_voice_owner_plan_preview_dispatch_status_and_stop_use_real_backend(client,auth_headers):
    phone,sid=setup_owner(client,auth_headers,platform='android');enable_agents()
    payload={'session_id':sid,'objective':'Review company projects from paired phone','reviews':['operations'],'idempotency_key':'android_voice_plan_0001'}
    preview=client.post('/api/v1/device-voice/workforce/plans/preview',headers=phone,json=payload)
    assert preview.status_code==200,preview.text
    assert preview.json()['requires_owner_confirmation'] and preview.json()['steps'][0]['agent_id']
    made=client.post('/api/v1/device-voice/workforce/plans',headers=phone,json=payload)
    assert made.status_code==200,made.text
    plan=made.json();assert plan['status']=='queued' and plan['source']=='verified_tenant_database'
    assert client.post('/api/v1/device-voice/workforce/plans',headers=phone,json=payload).json()['id']==plan['id']
    assert client.get('/api/v1/device-voice/workforce/plans/'+plan['id'],headers=phone).json()['status']=='queued'
    assert client.post('/api/v1/device-voice/workforce/session/stop',headers=phone,json={'session_id':sid}).status_code==200
    with SessionLocal() as db:
        job=execute_job_once(db,plan['steps'][0]['job_id'],'android-voice-stop-test')
        assert job.status=='cancelled'
    assert client.get('/api/v1/device-voice/workforce/plans/'+plan['id'],headers=phone).json()['status']=='cancelled'



def test_owner_plan_provider_gate_does_not_require_enabling_background_schedule(client,auth_headers):
    from app.models import JobSchedule
    from app.services.operating_agent_provider_execution import _owner_enabled_for_agent
    headers,sid=setup_owner(client,auth_headers);enable_agents()
    made=client.post('/api/v1/device-voice/workforce/plans',headers=headers,json={
        'session_id':sid,'objective':'Owner requested isolated review','reviews':['operations'],
        'idempotency_key':'provider_schedule_off_001'})
    assert made.status_code==200,made.text
    with SessionLocal() as db:
        job=db.get(JobRun,made.json()['steps'][0]['job_id'])
        schedules=db.scalars(select(JobSchedule).where(JobSchedule.tenant_id==job.tenant_id)).all()
        assert schedules and not any(s.enabled for s in schedules)
        args=dict(tenant_id=job.tenant_id,agent_key='ak-operations-manager')
        assert not _owner_enabled_for_agent(db,**args)
        assert _owner_enabled_for_agent(db,**args,job_id=job.id)
        assert not _owner_enabled_for_agent(db,tenant_id=job.tenant_id,agent_key='ak-sales-crm',job_id=job.id)
        assert not _owner_enabled_for_agent(db,**args,job_id=str(uuid4()))
        assert not any(s.enabled for s in schedules)
    assert client.post('/api/v1/device-voice/workforce/session/stop',headers=headers,json={'session_id':sid}).status_code==200
    with SessionLocal() as db:
        job=db.get(JobRun,made.json()['steps'][0]['job_id'])
        assert not _owner_enabled_for_agent(db,tenant_id=job.tenant_id,agent_key='ak-operations-manager',job_id=job.id)


def test_owner_plan_provider_gate_rechecks_lease_agent_and_plan_cancellation(client,auth_headers):
    from app.models import AIEmployee,ExecutiveDevice
    from datetime import UTC,datetime,timedelta
    from app.services.operating_agent_provider_execution import _owner_enabled_for_agent
    headers,sid=setup_owner(client,auth_headers);enable_agents()
    made=client.post('/api/v1/device-voice/workforce/plans',headers=headers,json={
        'session_id':sid,'objective':'Provider authorization regression','reviews':['operations'],
        'idempotency_key':'provider_gate_recheck_001'})
    assert made.status_code==200,made.text
    with SessionLocal() as db:
        job=db.get(JobRun,made.json()['steps'][0]['job_id'])
        args=dict(tenant_id=job.tenant_id,agent_key='ak-operations-manager',job_id=job.id)
        agent=db.get(AIEmployee,job.owner_id);agent.is_active=False;db.commit()
        assert not _owner_enabled_for_agent(db,**args)
        agent.is_active=True;db.commit()
        device=db.get(ExecutiveDevice,job.run_metadata['requested_from_device'])
        device.device_metadata={**device.device_metadata,'companion_work_expires_at':(datetime.now(UTC)-timedelta(seconds=1)).isoformat()};db.commit()
        assert not _owner_enabled_for_agent(db,**args)
