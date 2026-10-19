from datetime import UTC,datetime,timedelta
from uuid import uuid4
from sqlalchemy import select
from app.core.database import SessionLocal
from app.models import JobRun,OperatingNotification,WorkTask
from app.services import companion_reminders,job_runtime
from test_companion_plans import setup_owner


def test_reminder_persists_edits_and_cancel_does_not_fake_task_completion(client,auth_headers):
    headers,_=setup_owner(client,auth_headers);due=datetime.now(UTC)+timedelta(hours=1)
    payload={'title':'Upload owner video','due_at':due.isoformat(),'timezone':'Asia/Karachi','idempotency_key':'reminder_safe_001'}
    response=client.post('/api/v1/device-voice/reminders',headers=headers,json=payload)
    assert response.status_code==200,response.text
    item=response.json();assert item['status']=='scheduled' and item['task_status']=='todo' and not item['delivery_confirmed']
    with SessionLocal() as db:assert db.get(JobRun,item['id']).queue_name=='executive-companion-v1'
    again=client.post('/api/v1/device-voice/reminders',headers=headers,json=payload)
    assert again.json()['id']==item['id'] and again.json()['duplicate']
    edit={k:v for k,v in payload.items() if k!='idempotency_key'};edit['title']='Review owner video'
    edited=client.patch('/api/v1/device-voice/reminders/'+item['id'],headers=headers,json=edit)
    assert edited.status_code==200,edited.text
    assert edited.json()['title']=='Review owner video'
    cancelled=client.post('/api/v1/device-voice/reminders/'+item['id']+'/cancel',headers=headers)
    assert cancelled.status_code==200,cancelled.text
    assert cancelled.json()['status']=='cancelled' and cancelled.json()['task_status']=='todo'
    assert client.post('/api/v1/device-voice/reminders/'+str(uuid4())+'/cancel',headers=headers).status_code==404
    assert client.post('/api/v1/device-voice/reminders',headers=headers,json={**payload,'due_at':'2026-01-01T09:00:00'}).status_code==422
    assert client.post('/api/v1/device-voice/reminders',headers=headers,json={**payload,'timezone':'Not/AZone'}).status_code==422
    blocked=client.post('/api/v1/workspaces/ak-world/jobs',headers=auth_headers,json={'job_key':'unsafe-reminder','name':'Unsafe','handler_key':'companion.reminder'})
    assert blocked.status_code==400,blocked.text


def test_firing_and_ack_are_distinct_from_task_completion_and_real_device_receipt(client,auth_headers,monkeypatch):
    headers,_=setup_owner(client,auth_headers);due=datetime.now(UTC)+timedelta(minutes=5)
    payload={'title':'Owner task','due_at':due.isoformat(),'timezone':'UTC','idempotency_key':'reminder_due_001'}
    created=client.post('/api/v1/device-voice/reminders',headers=headers,json=payload)
    assert created.status_code==200,created.text
    item=created.json();future=due+timedelta(seconds=2)
    class Clock(datetime):
        @classmethod
        def now(cls,tz=None):return future
    monkeypatch.setattr(companion_reminders,'datetime',Clock)
    from app.services import companion_queue
    monkeypatch.setattr(companion_queue,'datetime',Clock)
    monkeypatch.setattr(job_runtime,'utc_now',lambda:future)
    with SessionLocal() as db:
        result=companion_queue.run_companion_cycle(db,'reminder-regression')
        assert result is not None and result.id==item['id']
        assert result.status=='completed',result.error_message
        notification_id=result.result['notification_id'];assert result.result['delivery_confirmed'] is False
        task=db.get(WorkTask,result.run_metadata['task_id']);assert task.status=='todo'
    ack=client.post('/api/v1/device-voice/reminders/'+item['id']+'/acknowledge',headers=headers)
    assert ack.status_code==200,ack.text
    assert ack.json()['owner_acknowledged'] and not ack.json()['delivery_confirmed'] and ack.json()['task_status']=='todo'
    with SessionLocal() as db:
        job=db.get(JobRun,item['id']);again=companion_reminders.deliver_reminder(db,job);db.commit()
        assert again['notification_id']==notification_id
        assert len(db.scalars(select(OperatingNotification).where(OperatingNotification.source_id==job.id)).all())==1
        # An idempotent retry remains valid even after the reminder due time.
        _,duplicate=companion_reminders.create_reminder(db,tenant_id=job.tenant_id,user_id=job.owner_id,
            device_id=job.run_metadata['requested_from_device'],**payload|{'due_at':due})
        assert duplicate
    done=client.post('/api/v1/device-voice/reminders/'+item['id']+'/complete',headers=headers)
    assert done.status_code==200,done.text
    assert done.json()['task_status']=='done'


def test_paired_android_reads_windows_reminders_and_confirms_own_task(client,auth_headers):
    windows,_=setup_owner(client,auth_headers)
    payload={'title':'Cross-device owner task','due_at':(datetime.now(UTC)+timedelta(hours=1)).isoformat(),'timezone':'Asia/Karachi','idempotency_key':'cross_device_0001'}
    created=client.post('/api/v1/device-voice/reminders',headers=windows,json=payload)
    assert created.status_code==200,created.text
    made=client.post('/api/v1/workspaces/ak-world/devices/pairings',headers=auth_headers,json={
        'display_name':'Existing owner phone','platform':'android','device_type':'mobile','requested_capabilities':[]})
    assert made.status_code==201,made.text
    paired=client.post('/api/v1/device-pairing/claim',json={'pairing_token':made.json()['pairing_token'],'device_key':uuid4().hex})
    assert paired.status_code==200,paired.text
    phone={'X-AK-Device-Secret':paired.json()['device_secret']}
    listed=client.get('/api/v1/device-voice/reminders',headers=phone)
    assert listed.status_code==200,listed.text
    assert created.json()['id'] in {item['id'] for item in listed.json()['reminders']}
    done=client.post('/api/v1/device-voice/reminders/'+created.json()['id']+'/complete',headers=phone)
    assert done.status_code==200,done.text
    assert done.json()['task_status']=='done' and not done.json()['delivery_confirmed']
    assert client.get('/api/v1/device-voice/reminders').status_code in {401,403}


def test_companion_worker_does_not_execute_default_queue_or_materialize_other_schedules(client,auth_headers,monkeypatch):
    from app.services.companion_queue import run_companion_cycle
    from app.models import Tenant
    setup_owner(client,auth_headers)
    with SessionLocal() as db:
        tenant=db.scalar(select(Tenant).where(Tenant.slug=='ak-world'))
        default=JobRun(tenant_id=tenant.id,job_key='unchanged-default',handler_key='internal.workspace_snapshot',name='Default job',status='queued',queue_name='default')
        db.add(default);db.commit();job_id=default.id
        assert run_companion_cycle(db,'isolated-companion-test') is None
        assert db.get(JobRun,job_id).status=='queued'
    reserved=client.post('/api/v1/workspaces/ak-world/jobs',headers=auth_headers,json={
        'job_key':'reserved-queue','name':'Unrelated job','handler_key':'internal.workspace_snapshot','queue_name':'executive-companion-v1'})
    assert reserved.status_code==400,reserved.text



def test_annual_reminder_occurrences_retry_and_cancel_entire_series(client,auth_headers,monkeypatch):
    import pytest
    headers,_=setup_owner(client,auth_headers)
    now=datetime(2028,1,1,tzinfo=UTC)
    class Clock(datetime):
        @classmethod
        def now(cls,tz=None):return now
    monkeypatch.setattr(companion_reminders,'datetime',Clock)
    payload={'title':'Owner approved birthday','due_at':'2028-02-29T09:00:00+05:00','timezone':'Asia/Karachi',
        'idempotency_key':'annual_confirmed_0001','recurrence':{'frequency':'yearly','kind':'birthday','leap_day_policy':'february_28'}}
    response=client.post('/api/v1/device-voice/reminders',headers=headers,json=payload)
    assert response.status_code==200,response.text
    root=response.json();assert root['series_active'] and not root['can_edit']
    again=client.post('/api/v1/device-voice/reminders',headers=headers,json=payload)
    assert again.json()['duplicate']
    changed=client.post('/api/v1/device-voice/reminders',headers=headers,json={**payload,'recurrence':{**payload['recurrence'],'kind':'milestone'}})
    assert changed.status_code==422
    edited=client.patch('/api/v1/device-voice/reminders/'+root['id'],headers=headers,json={k:v for k,v in payload.items() if k not in {'recurrence','idempotency_key'}})
    assert edited.status_code==409
    now=datetime(2028,2,29,4,0,2,tzinfo=UTC)
    with SessionLocal() as db:
        job=db.get(JobRun,root['id'])
        first=companion_reminders.deliver_reminder(db,job)
        retry=companion_reminders.deliver_reminder(db,job)
        assert first['notification_id']==retry['notification_id']
        job.status='completed';db.commit()
        jobs=db.scalars(select(JobRun).where(JobRun.handler_key==companion_reminders.HANDLER)).all()
        assert len(jobs)==2
        successor=next(j for j in jobs if j.id!=root['id'])
        assert successor.next_run_at.replace(tzinfo=UTC)==datetime(2029,2,28,4,tzinfo=UTC)
        assert successor.run_metadata['series_task_id']==job.run_metadata['task_id']
        successor_id=successor.id
    cancelled=client.post('/api/v1/device-voice/reminders/'+root['id']+'/cancel',headers=headers)
    assert cancelled.status_code==200,cancelled.text
    assert not cancelled.json()['series_active'] and cancelled.json()['task_status']=='todo'
    with SessionLocal() as db:
        successor=db.get(JobRun,successor_id);assert successor.status=='cancelled'
        now=datetime(2029,2,28,4,0,2,tzinfo=UTC)
        with pytest.raises(ValueError,match='cancelled'):
            companion_reminders.deliver_reminder(db,successor)
        assert len(db.scalars(select(OperatingNotification).where(OperatingNotification.category=='companion_reminder')).all())==1


def test_annual_wall_clock_leap_anchor_dst_gap_and_missed_years():
    from zoneinfo import ZoneInfo
    next_due=companion_reminders.next_annual_due
    anchor=datetime(2028,2,29,9,tzinfo=ZoneInfo('Asia/Karachi'))
    assert next_due(anchor,'Asia/Karachi','march_1',datetime(2028,3,1,tzinfo=UTC))==datetime(2029,3,1,4,tzinfo=UTC)
    assert next_due(anchor,'Asia/Karachi','february_28',datetime(2031,3,1,tzinfo=UTC))==datetime(2032,2,29,4,tzinfo=UTC)
    gap_anchor=datetime(2023,3,10,2,30,tzinfo=ZoneInfo('America/New_York'))
    assert next_due(gap_anchor,'America/New_York','march_1',datetime(2024,1,1,tzinfo=UTC))==datetime(2024,3,10,7,30,tzinfo=UTC)
    assert next_due(gap_anchor,'America/New_York','march_1',datetime(2025,1,1,tzinfo=UTC))==datetime(2025,3,10,6,30,tzinfo=UTC)


def test_annual_requires_explicit_bounded_owner_schedule(client,auth_headers):
    headers,_=setup_owner(client,auth_headers)
    payload={'title':'A date','due_at':(datetime.now(UTC)+timedelta(days=3)).replace(second=0,microsecond=0).isoformat(),
        'timezone':'UTC','idempotency_key':'annual_invalid_001'}
    for recurrence in ({'frequency':'yearly','kind':'birthday'},
        {'frequency':'daily','kind':'birthday','leap_day_policy':'march_1'},
        {'frequency':'yearly','kind':'birthday','leap_day_policy':'march_1','auto_delete':True}):
        assert client.post('/api/v1/device-voice/reminders',headers=headers,json={**payload,'recurrence':recurrence}).status_code==422


def test_annual_successor_failure_rolls_back_notification_and_allows_clean_retry(client,auth_headers,monkeypatch):
    import pytest
    headers,_=setup_owner(client,auth_headers)
    now=datetime(2028,1,1,tzinfo=UTC)
    class Clock(datetime):
        @classmethod
        def now(cls,tz=None):return now
    monkeypatch.setattr(companion_reminders,'datetime',Clock)
    response=client.post('/api/v1/device-voice/reminders',headers=headers,json={
        'title':'Annual company review','due_at':'2028-01-02T09:00:00+00:00','timezone':'UTC','idempotency_key':'annual_atomic_0001',
        'recurrence':{'frequency':'yearly','kind':'milestone','leap_day_policy':'march_1'}})
    assert response.status_code==200,response.text
    now=datetime(2028,1,2,9,0,2,tzinfo=UTC)
    original=companion_reminders.schedule_next_occurrence
    def fail_after_successor(*args):
        original(*args)
        raise ValueError('Injected successor failure')
    monkeypatch.setattr(companion_reminders,'schedule_next_occurrence',fail_after_successor)
    with SessionLocal() as db:
        job=db.get(JobRun,response.json()['id'])
        with pytest.raises(ValueError,match='Injected'):
            companion_reminders.deliver_reminder(db,job)
        db.commit() # The worker also commits its retry status after a handler error.
        assert db.scalar(select(OperatingNotification).where(OperatingNotification.source_id==job.id)) is None
        assert len(db.scalars(select(JobRun).where(JobRun.handler_key==companion_reminders.HANDLER)).all())==1
        monkeypatch.setattr(companion_reminders,'schedule_next_occurrence',original)
        companion_reminders.deliver_reminder(db,job);db.commit()
        assert len(db.scalars(select(JobRun).where(JobRun.handler_key==companion_reminders.HANDLER)).all())==2
