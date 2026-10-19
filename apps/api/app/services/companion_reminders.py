"""Durable reminders reuse scheduled jobs, user tasks and existing device notifications."""
from __future__ import annotations
from app.services.companion_queue import COMPANION_QUEUE
from datetime import UTC,datetime,timedelta
from uuid import NAMESPACE_URL,uuid5
from zoneinfo import ZoneInfo
from sqlalchemy import select
from app.models import ExecutiveDevice,JobRun,NotificationDelivery,OperatingNotification,Tenant,User,WorkTask
from app.services.access import get_membership_for_workspace
from app.services.notifications import create_notification,transition_notification,validate_notification_content
HANDLER='companion.reminder'


def content(title,due_at,timezone):
    title=title.strip()
    if not 1<=len(title)<=220 or due_at.tzinfo is None:raise ValueError('Title and timezone-aware due time are required')
    ZoneInfo(timezone);validate_notification_content(title=title,message=title,metadata={})
    return title,due_at.astimezone(UTC)


def validate_reminder(title,due_at,timezone):
    title,due=content(title,due_at,timezone);now=datetime.now(UTC)
    if due<=now+timedelta(seconds=5) or due>now+timedelta(days=366):raise ValueError('Choose a future time within the next year')
    return title,due


def create_reminder(db,*,tenant_id,user_id,device_id,title,due_at,timezone,idempotency_key,recurrence=None):
    title,due=content(title,due_at,timezone)
    recurrence=validate_recurrence(recurrence,due,timezone)
    key=f'companion-reminder:{user_id}:{idempotency_key}'
    old=db.scalar(select(JobRun).where(JobRun.tenant_id==tenant_id,JobRun.idempotency_key==key))
    if old is not None:
        meta=old.run_metadata or {}
        if old.owner_id!=user_id or meta.get('title')!=title or meta.get('due_at')!=due.isoformat() or meta.get('timezone')!=timezone or meta.get('recurrence')!=recurrence:raise ValueError('Idempotency key belongs to another reminder')
        return old,True
    validate_reminder(title,due,timezone)
    task_id=str(uuid5(NAMESPACE_URL,f'ak-reminder:{tenant_id}:{key}'))
    task=WorkTask(id=task_id,tenant_id=tenant_id,title=title,assignee_type='user',assignee_id=user_id,due_at=due,
                  labels=['companion-reminder'],task_metadata={'source':'companion-reminder'})
    db.add(task);db.flush()
    job=JobRun(queue_name=COMPANION_QUEUE,tenant_id=tenant_id,job_key=f'reminder:{task_id}',handler_key=HANDLER,name=title,status='scheduled',
        owner_type='user',owner_id=user_id,next_run_at=due,max_attempts=3,idempotency_key=key,
        run_metadata={'title':title,'due_at':due.isoformat(),'timezone':timezone,'task_id':task_id,
          'requested_from_device':device_id,'requested_by_user_id':user_id,'source':'executive-companion','external_actions':False,'recurrence':recurrence})
    db.add(job);db.flush()
    if recurrence:
        task.task_metadata={**task.task_metadata,'recurrence_active':True,'recurrence':recurrence}
        job.run_metadata={**job.run_metadata,'series_task_id':task.id}
    return job,False


def serialize_reminder(db,job):
    meta=job.run_metadata or {}
    notification=db.scalar(select(OperatingNotification).where(OperatingNotification.tenant_id==job.tenant_id,
      OperatingNotification.recipient_user_id==job.owner_id,OperatingNotification.dedupe_key==f'companion-reminder:{job.id}'))
    task=db.get(WorkTask,meta.get('task_id'))
    delivered=False
    if notification is not None:
        delivered=db.scalar(select(NotificationDelivery.id).where(NotificationDelivery.notification_id==notification.id,
          NotificationDelivery.channel=='device',NotificationDelivery.status=='delivered',NotificationDelivery.device_id.is_not(None)).limit(1)) is not None
    series=series_task(db,job)
    return {'recurrence':meta.get('recurrence'),'series_active':bool(series and series.task_metadata.get('recurrence_active')),'can_cancel_series':bool(series and series.task_metadata.get('recurrence_active')),'id':job.id,'title':meta.get('title'),'due_at':meta.get('due_at'),'timezone':meta.get('timezone'),
      'status':job.status,'task_status':task.status if task else 'unavailable',
      'notification_id':notification.id if notification else None,'notification_status':notification.status if notification else None,
      'owner_acknowledged':bool(notification and notification.acknowledged_at),'delivery_confirmed':delivered,
      'can_edit':job.status=='scheduled' and not meta.get('recurrence'),'can_cancel':job.status in {'scheduled','queued'},'source':'verified_tenant_database'}


def deliver_reminder(db,job):
    # The worker records errors in its outer transaction. Keep each occurrence atomic.
    with db.begin_nested():
        return _deliver_reminder(db,job)


def _deliver_reminder(db,job):
    meta=job.run_metadata or {};user=db.get(User,job.owner_id);tenant=db.get(Tenant,job.tenant_id)
    device=db.get(ExecutiveDevice,meta.get('requested_from_device'))
    if job.owner_type!='user' or meta.get('requested_by_user_id')!=job.owner_id or user is None or not user.is_active or tenant is None or tenant.status!='active' or device is None or device.tenant_id!=job.tenant_id or device.owner_user_id!=job.owner_id or device.status!='trusted' or device.revoked_at is not None:raise ValueError('Reminder owner/device authorization revoked')
    membership=get_membership_for_workspace(db,user_id=user.id,workspace_slug=tenant.slug)
    if membership is None or not user.is_platform_admin and 'notifications.manage' not in {p.code for p in membership.role.permissions}:raise ValueError('Reminder permission revoked')
    due=datetime.fromisoformat(str(meta.get('due_at')))
    if due.tzinfo is None or due>datetime.now(UTC):raise ValueError('Reminder is not due')
    task=db.scalar(select(WorkTask).where(WorkTask.id==meta.get('task_id'),WorkTask.tenant_id==job.tenant_id,WorkTask.assignee_id==user.id))
    if task is None or (task.task_metadata or {}).get('source')!='companion-reminder':raise ValueError('Reminder task unavailable')
    series=series_task(db,job,lock=True)
    if meta.get('recurrence') and (series is None or not series.task_metadata.get('recurrence_active')):
        raise ValueError('Recurring reminder was cancelled')
    key=f'companion-reminder:{job.id}'
    notification=db.scalar(select(OperatingNotification).where(OperatingNotification.tenant_id==job.tenant_id,OperatingNotification.dedupe_key==key))
    if notification is None:
        notification,_=create_notification(db,tenant_id=job.tenant_id,recipient_user_id=user.id,category='companion_reminder',
          priority='P2',title='Reminder',message=meta['title'],source_type='companion_reminder',source_id=job.id,
          dedupe_key=key,actor_user_id=user.id,metadata={'reminder_id':job.id,'due_at':meta['due_at']})
    task.task_metadata={**(task.task_metadata or {}),'reminder_triggered':True}
    if series is not None:
        schedule_next_occurrence(db,job,series)
    # Firing a reminder does not complete the user's actual task.
    return {'notification_id':notification.id,'notification_status':notification.status,'delivery_confirmed':False,'external_actions':False}


def reminder_action(db,job,action):
    task=db.get(WorkTask,(job.run_metadata or {}).get('task_id'))
    if action=='cancel':
        series=series_task(db,job,lock=True)
        if series is not None:
            series.task_metadata={**series.task_metadata,'recurrence_active':False}
            pending=db.scalars(select(JobRun).where(JobRun.tenant_id==job.tenant_id,JobRun.owner_id==job.owner_id,JobRun.handler_key==HANDLER,JobRun.status.in_(['scheduled','queued']))).all()
            for occurrence in pending:
                if (occurrence.run_metadata or {}).get('series_task_id')==series.id:
                    occurrence.status='cancelled';occurrence.completed_at=datetime.now(UTC)
            db.flush();return serialize_reminder(db,job)
        if job.status not in {'scheduled','queued'}:raise ValueError('Reminder is already delivering or terminal')
        job.status='cancelled';job.completed_at=datetime.now(UTC)
    elif action=='acknowledge':
        item=db.scalar(select(OperatingNotification).where(OperatingNotification.tenant_id==job.tenant_id,
          OperatingNotification.recipient_user_id==job.owner_id,OperatingNotification.dedupe_key==f'companion-reminder:{job.id}'))
        if item is None:raise ValueError('No reminder notification to acknowledge')
        if item.status=='open':transition_notification(db,item=item,action='acknowledge',actor_user_id=job.owner_id)
    elif action=='complete':
        if task is None or task.tenant_id!=job.tenant_id:raise ValueError('Owner task unavailable')
        task.status='done';task.progress=100;task.task_metadata={**(task.task_metadata or {}),'completion_source':'owner_confirmation'}
        if job.status in {'scheduled','queued'} and not (job.run_metadata or {}).get('recurrence'):job.status='cancelled';job.completed_at=datetime.now(UTC)
    else:raise ValueError('Unsupported reminder action')
    db.flush();return serialize_reminder(db,job)



def validate_recurrence(value,due,timezone):
    if value is None:return None
    if not isinstance(value,dict) or set(value)!={'frequency','kind','leap_day_policy'} or value.get('frequency')!='yearly' or value.get('kind') not in {'birthday','milestone'} or value.get('leap_day_policy') not in {'february_28','march_1'}:
        raise ValueError('Choose an annual birthday/milestone and explicit leap-day policy')
    local=due.astimezone(ZoneInfo(timezone))
    if local.second or local.microsecond:raise ValueError('Annual reminders require a whole local minute')
    return dict(value)


def series_task(db,job,lock=False):
    series_id=(job.run_metadata or {}).get('series_task_id')
    if not series_id:return None
    query=select(WorkTask).where(WorkTask.id==series_id,WorkTask.tenant_id==job.tenant_id,WorkTask.assignee_type=='user',WorkTask.assignee_id==job.owner_id)
    if lock:query=query.with_for_update().execution_options(populate_existing=True)
    return db.scalar(query)


def next_annual_due(anchor,timezone,policy,after):
    # Preserve the original wall-clock date, including a Feb 29 anchor. Never replay missed years.
    from calendar import isleap
    zone=ZoneInfo(timezone);local=anchor.astimezone(zone)
    year=max(local.year+1,after.astimezone(zone).year)
    for year in range(year,year+9):
        month,day=local.month,local.day
        if (month,day)==(2,29) and not isleap(year):
            month,day=(2,28) if policy=='february_28' else (3,1)
        candidate=local.replace(year=year,month=month,day=day)
        utc=candidate.astimezone(UTC)
        # For a DST gap, zoneinfo round-trip advances by the gap; the original anchor stays unchanged.
        if utc>after+timedelta(seconds=5):return utc
    raise ValueError('No valid annual occurrence found')


def schedule_next_occurrence(db,job,series):
    meta=job.run_metadata;recurrence=meta['recurrence']
    anchor=datetime.fromisoformat(str((series.task_metadata or {}).get('anchor_due_at') or meta['due_at']))
    if not series.task_metadata.get('anchor_due_at'):
        series.task_metadata={**series.task_metadata,'anchor_due_at':anchor.isoformat()}
    due=next_annual_due(anchor,meta['timezone'],recurrence['leap_day_policy'],datetime.now(UTC))
    key=f'annual_{series.id}_{due.year}'
    # Each occurrence has its own durable notification/task receipt; retries reuse the same key.
    next_job,duplicate=create_reminder(db,tenant_id=job.tenant_id,user_id=job.owner_id,
        device_id=meta['requested_from_device'],title=meta['title'],due_at=due,timezone=meta['timezone'],
        idempotency_key=key,recurrence=recurrence)
    next_job.run_metadata={**next_job.run_metadata,'series_task_id':series.id}
    if not duplicate:
        next_task=db.get(WorkTask,next_job.run_metadata['task_id'])
        next_task.task_metadata={**next_task.task_metadata,'recurrence_active':False}
