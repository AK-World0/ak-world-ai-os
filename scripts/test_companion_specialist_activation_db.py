import contextlib
import io
import json
from types import SimpleNamespace
import pytest
from sqlalchemy import select
from app.core.database import SessionLocal
from app.models import AIEmployee,JobSchedule,JobRun,Tenant,User
from app.services.operating_team import ensure_ak_world_operating_team
import companion_specialist_activation as activation


def scope_and_agents():
    with SessionLocal() as db:
        tenant=db.scalar(select(Tenant).where(Tenant.slug=='ak-world'))
        user=db.scalar(select(User).where(User.email=='owner@example.com'))
        ensure_ak_world_operating_team(db,tenant);db.commit()
        return {'tenant_id':tenant.id,'owner_user_id':user.id}


def rpc(monkeypatch,request):
    import app.core.database as database
    original=database.SessionLocal
    class ReadonlySQLiteAdapter:
        # SQLite has no SET TRANSACTION READ ONLY; production uses PostgreSQL.
        # All SELECT/UPDATE/COMMIT paths below use the actual isolated fixture DB.
        def __enter__(self):
            self.db=original();return self
        def __exit__(self,*args):self.db.close()
        def execute(self,statement,*args,**kwargs):
            if str(statement)=='SET TRANSACTION READ ONLY':return None
            return self.db.execute(statement,*args,**kwargs)
        def __getattr__(self,name):return getattr(self.db,name)
    with monkeypatch.context() as patch:
        patch.setattr(database,'SessionLocal',ReadonlySQLiteAdapter)
        patch.setattr('sys.stdin',io.StringIO(json.dumps(request)))
        output=io.StringIO()
        with contextlib.redirect_stdout(output):
            try:exec(activation.AGENT_PROBE,{'__name__':'activation_probe'})
            except SystemExit as e:assert e.code==0
        return output.getvalue()


def test_actual_scoped_activation_and_restore_leave_all_background_schedules_disabled(monkeypatch):
    scope=scope_and_agents()
    before=json.loads(rpc(monkeypatch,{'mode':'inspect','scope':scope}))
    assert len(before)==5 and not any(a['is_active'] for a in before.values())
    assert 'ACTIVATE=PASS' in rpc(monkeypatch,{'mode':'activate','scope':scope,'before':before})
    with SessionLocal() as db:
        assert all(a.is_active and a.status=='idle' for a in db.scalars(select(AIEmployee)).all())
        assert not any(s.enabled for s in db.scalars(select(JobSchedule)).all())
    assert 'RESTORE=PASS' in rpc(monkeypatch,{'mode':'restore','scope':scope,'before':before})
    assert json.loads(rpc(monkeypatch,{'mode':'inspect','scope':scope}))==before
    assert 'ALREADY_ORIGINAL' in rpc(monkeypatch,{'mode':'restore','scope':scope,'before':before})


def test_activation_refuses_pending_work_and_concurrent_owner_changes(monkeypatch):
    scope=scope_and_agents();before=json.loads(rpc(monkeypatch,{'mode':'inspect','scope':scope}))
    with SessionLocal() as db:
        job=JobRun(tenant_id=scope['tenant_id'],job_key='quarantine-check',handler_key='internal.agent_operational_review',name='Pending copied work',status='queued',queue_name='executive-companion-v1')
        db.add(job);db.commit();job_id=job.id
    with pytest.raises(ValueError,match='replayed'):
        rpc(monkeypatch,{'mode':'activate','scope':scope,'before':before})
    with SessionLocal() as db:
        assert not any(a.is_active for a in db.scalars(select(AIEmployee)).all())
        db.get(JobRun,job_id).status='cancelled';db.commit()
    rpc(monkeypatch,{'mode':'activate','scope':scope,'before':before})
    with SessionLocal() as db:
        agent=db.scalar(select(AIEmployee));agent.current_work='New owner change';db.commit()
    with pytest.raises(ValueError,match='automatic restore refused'):
        rpc(monkeypatch,{'mode':'restore','scope':scope,'before':before})


def test_enabled_background_schedule_or_revoked_scope_is_refused(monkeypatch):
    scope=scope_and_agents()
    with SessionLocal() as db:
        db.scalar(select(JobSchedule)).enabled=True;db.commit()
    with pytest.raises(ValueError,match='Recurring'):
        rpc(monkeypatch,{'mode':'inspect','scope':scope})
    with SessionLocal() as db:
        for s in db.scalars(select(JobSchedule)).all():s.enabled=False
        db.get(User,scope['owner_user_id']).is_active=False;db.commit()
    with pytest.raises(ValueError,match='Scope revoked'):
        rpc(monkeypatch,{'mode':'inspect','scope':scope})


def test_provider_qualification_has_bounded_cost_and_output_and_never_changes_route(monkeypatch):
    import app.core.config as config
    import app.services.ai_gateway as gateway
    scope=scope_and_agents();calls=[]
    settings=config.get_settings().model_copy(update={'ai_agent_provider_execution_enabled':True,'ai_agent_spend_governor_enabled':True,'ai_agent_max_calls_per_run':3,'ai_agent_max_total_cost_microusd':5000})
    monkeypatch.setattr(config,'get_settings',lambda:settings)
    primary=SimpleNamespace(id='original',model_key='existing');other=SimpleNamespace(id='fallback',model_key='other')
    provider=SimpleNamespace(external_execution=True)
    monkeypatch.setattr(gateway,'select_route_candidates',lambda *a,**k:[(None,primary,provider),(None,other,provider)])
    def execute(*args,**kwargs):
        calls.append(kwargs)
        return SimpleNamespace(status='completed',output_text='AK_COMPANION_READY',cost_microusd=1),primary,provider
    monkeypatch.setattr(gateway,'execute_safe_text_analysis',execute)
    monkeypatch.setattr('sys.stdin',io.StringIO(json.dumps(scope)))
    output=io.StringIO()
    with contextlib.redirect_stdout(output):exec(activation.PROVIDER_PROBE,{'__name__':'provider_probe'})
    assert 'TRANSPORT=PASS' in output.getvalue() and len(calls)==1
    assert calls[0]['max_output_tokens']==64 and calls[0]['request_cost_ceiling_microusd']==5000
    assert calls[0]['request_metadata']['excluded_model_keys']==['other']
    assert 'tenant' not in calls[0]['input_text'].lower()
    with SessionLocal() as db:assert not any(a.is_active for a in db.scalars(select(AIEmployee)).all())
