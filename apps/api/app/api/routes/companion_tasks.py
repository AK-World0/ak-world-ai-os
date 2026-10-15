"""Companion adapters for governed persistent work; existing schema and worker only."""
from __future__ import annotations
from datetime import UTC, datetime
from typing import Literal
from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from app.api.routes.device_push import _authenticate_device
from app.core.dependencies import DbSession
from app.models import ExecutiveDevice, Tenant, User, WorkTask
from app.services.access import get_membership_for_workspace
from app.services.audit import record_audit_event
from app.services.entitlements import tenant_has_module
from app.services.companion_work import PROFILES, create_plan, plan_steps, serialize_plan, cancel_plan

router=APIRouter(tags=['companion-work'])


def owner(db,secret,required):
    device,_=_authenticate_device(db,device_secret=secret)
    user=db.get(User,device.owner_user_id);tenant=db.get(Tenant,device.tenant_id)
    if device.platform not in {'windows','android'} or device.trust_level!='paired' or device.revoked_at is not None or user is None or not user.is_active or tenant is None or tenant.status!='active':
        raise HTTPException(403,'Companion owner/device authorization revoked')
    membership=get_membership_for_workspace(db,user_id=user.id,workspace_slug=tenant.slug)
    if membership is None:raise HTTPException(403,'Workspace access revoked')
    permissions={p.code for p in membership.role.permissions}
    if not user.is_platform_admin and not required.issubset(permissions):raise HTTPException(403,'Required work permission unavailable')
    if not user.is_platform_admin and not tenant_has_module(db,tenant_id=tenant.id,module_key='workflows'):raise HTTPException(403,'Workflow entitlement required')
    return device,user


def owned_plan(db,device,plan_id):
    task=db.scalar(select(WorkTask).where(WorkTask.id==plan_id,WorkTask.tenant_id==device.tenant_id,WorkTask.assignee_type=='user',WorkTask.assignee_id==device.owner_user_id))
    if task is None or (task.task_metadata or {}).get('source')!='executive-companion':raise HTTPException(404,'Companion plan unavailable')
    return task


def permissions_for(reviews):
    required={'jobs.manage','agents.view','projects.manage'}
    for review in reviews:
        if review not in PROFILES:raise HTTPException(409,'Unknown review profile')
        required.update(PROFILES[review]['permission_codes'])
    return required


class PlanRequest(BaseModel):
    model_config={'extra':'forbid'}
    session_id: str|None=Field(default=None,pattern=r'^[a-f0-9-]{36}$')
    objective: str=Field(min_length=3,max_length=2000)
    reviews: list[Literal['operations','lead_research','sales_crm','email_calendar','daily_reporting']]=Field(min_length=1,max_length=5)
    idempotency_key: str=Field(min_length=8,max_length=120,pattern=r'^[A-Za-z0-9_-]+$')


@router.post('/workforce/plans/preview')
def preview(payload:PlanRequest,db:DbSession,x_ak_device_secret:str|None=Header(default=None)):
    device,_=owner(db,x_ak_device_secret,permissions_for(payload.reviews))
    try:
        steps=plan_steps(db,tenant_id=device.tenant_id,reviews=payload.reviews)
        return {'objective':payload.objective,'steps':steps,'requires_owner_confirmation':True,'external_actions':False,'source':'verified_tenant_database'}
    except ValueError as exc:raise HTTPException(409,str(exc)) from exc


@router.post('/workforce/plans')
def submit(payload:PlanRequest,db:DbSession,x_ak_device_secret:str|None=Header(default=None)):
    device,_=owner(db,x_ak_device_secret,permissions_for(payload.reviews))
    device=db.scalar(select(ExecutiveDevice).where(ExecutiveDevice.id==device.id).with_for_update().execution_options(populate_existing=True))
    if not payload.session_id or (device.device_metadata or {}).get('companion_work_session')!=payload.session_id:raise HTTPException(409,'Work session stopped or unavailable')
    args=dict(tenant_id=device.tenant_id,user_id=device.owner_user_id,device_id=device.id,objective=payload.objective,reviews=payload.reviews,idempotency_key=payload.idempotency_key,session_id=payload.session_id)
    try:
        try:task,duplicate=create_plan(db,**args);db.commit()
        except IntegrityError:db.rollback();task,duplicate=create_plan(db,**args);db.commit()
        record_audit_event(db,tenant_id=device.tenant_id,actor_user_id=device.owner_user_id,action='companion.plan.requested',resource_type='work_task',resource_id=task.id,metadata={'duplicate':duplicate,'reviews':payload.reviews,'external_actions':False})
        db.commit();return {**serialize_plan(db,task),'duplicate':duplicate}
    except ValueError as exc:db.rollback();raise HTTPException(409,str(exc)) from exc


@router.get('/workforce/plans')
def list_plans(db:DbSession,x_ak_device_secret:str|None=Header(default=None)):
    device,user=owner(db,x_ak_device_secret,{'jobs.view','agents.view','projects.view'})
    tasks=db.scalars(select(WorkTask).where(WorkTask.tenant_id==device.tenant_id,WorkTask.assignee_type=='user',WorkTask.assignee_id==user.id).order_by(WorkTask.created_at.desc()).limit(100)).all()
    plans=[]
    for task in tasks:
        if (task.task_metadata or {}).get('source')!='executive-companion':continue
        try:owner(db,x_ak_device_secret,permissions_for(task.task_metadata.get('reviews',[])))
        except HTTPException:continue
        plans.append(serialize_plan(db,task))
    return {'plans':plans}


@router.get('/workforce/plans/{plan_id}')
def read(plan_id:str,db:DbSession,x_ak_device_secret:str|None=Header(default=None)):
    device,_=owner(db,x_ak_device_secret,{'jobs.view','agents.view','projects.view'})
    task=owned_plan(db,device,plan_id)
    owner(db,x_ak_device_secret,permissions_for(task.task_metadata.get('reviews',[])))
    return serialize_plan(db,task)


@router.post('/workforce/plans/{plan_id}/cancel')
def cancel(plan_id:str,db:DbSession,x_ak_device_secret:str|None=Header(default=None)):
    device,_=owner(db,x_ak_device_secret,{'jobs.manage','projects.manage'})
    task=owned_plan(db,device,plan_id);result=cancel_plan(db,task)
    record_audit_event(db,tenant_id=device.tenant_id,actor_user_id=device.owner_user_id,action='companion.plan.cancel_requested',resource_type='work_task',resource_id=task.id,metadata={'status':result['status'],'in_flight_call_may_finish':True})
    db.commit();return result


class WorkSession(BaseModel):
    model_config={'extra':'forbid'}
    session_id:str=Field(pattern=r'^[a-f0-9-]{36}$')


@router.post('/workforce/session/{action}')
def session(action:Literal['start','stop'],payload:WorkSession,db:DbSession,x_ak_device_secret:str|None=Header(default=None)):
    device,_=owner(db,x_ak_device_secret,{'jobs.manage','projects.manage'} if action=='start' else set())
    device=db.scalar(select(ExecutiveDevice).where(ExecutiveDevice.id==device.id).with_for_update().execution_options(populate_existing=True))
    meta=dict(device.device_metadata or {});revoked=list(meta.get('companion_revoked_work_sessions') or [])[-31:]
    if action=='stop':
        if payload.session_id not in revoked:revoked.append(payload.session_id)
        if meta.get('companion_work_session')==payload.session_id:meta.pop('companion_work_session',None)
        meta['companion_revoked_work_sessions']=revoked
    else:
        if payload.session_id in revoked:raise HTTPException(409,'This work session was stopped')
        meta['companion_work_session']=payload.session_id
    device.device_metadata=meta;db.commit()
    return {'session_id':payload.session_id,'active':action=='start'}
