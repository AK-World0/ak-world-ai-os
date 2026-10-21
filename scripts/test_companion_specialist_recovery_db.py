import contextlib
import io
import json
from types import SimpleNamespace
import pytest
from sqlalchemy import select
from app.core.database import SessionLocal
from app.models import AIProvider,AIModelCatalog,AIRoutePolicy,AIExecution,Tenant,User
import companion_recover_specialists as recovery


def setup_route(monkeypatch):
    import app.core.config as config
    import app.services.ai_gateway as gateway
    actual=config.get_settings()
    monkeypatch.setattr(config,'get_settings',lambda:actual.model_copy(update={'database_url':'postgresql://ak_companion_runtime@ak-companion-db-ed0db86/ak_companion_ed0db86'}))
    settings=SimpleNamespace(ai_external_providers_enabled=True,openai_enabled=True,openai_api_key='disposable-fixture',openai_api_base_url='https://api.openai.com/v1',openai_model='recovery-test-model',bluesminds_api_key='')
    monkeypatch.setattr(gateway,'runtime_settings',lambda db:settings)
    with SessionLocal() as db:
        tenant=db.scalar(select(Tenant).where(Tenant.slug=='ak-world'))
        user=db.scalar(select(User).where(User.email=='owner@example.com'))
        oldp=AIProvider(provider_key='recovery-disabled-fixture',display_name='Disabled fixture',adapter_type='bluesminds_chat_completions',status='active',external_execution=True)
        newp=AIProvider(provider_key='recovery-openai-fixture',display_name='Qualified fixture',adapter_type='openai_responses',status='active',external_execution=True)
        db.add_all([oldp,newp]);db.flush()
        old=AIModelCatalog(provider_id=oldp.id,model_key='recovery-disabled-model',display_name='Disabled fixture',capability_class='text',status='disabled')
        target=AIModelCatalog(provider_id=newp.id,model_key=settings.openai_model,display_name='Qualified fixture',capability_class='text',status='active')
        db.add_all([old,target]);db.flush()
        route=db.scalar(select(AIRoutePolicy).where(AIRoutePolicy.tenant_id==tenant.id,AIRoutePolicy.task_type=='text.agent_operational_review'))
        if not route:
            route=AIRoutePolicy(tenant_id=tenant.id,task_type='text.agent_operational_review',capability_class='text',primary_model_id=old.id);db.add(route)
        route.primary_model_id=old.id;route.enabled=True;route.fallback_model_ids=[]
        proof=AIExecution(tenant_id=tenant.id,provider_id=newp.id,model_id=target.id,task_type=route.task_type,idempotency_key='companion-credit-recheck-fixture',status='completed',input_hash='a'*64,output_text='AK_COMPANION_READY',cost_microusd=1)
        db.add(proof);db.commit()
        return {'tenant_id':tenant.id,'owner_user_id':user.id},route.id,old.id,target.id,proof.id


def rpc(monkeypatch,request):
    import app.core.database as database
    original=database.SessionLocal
    class FixtureSession:
        def __enter__(self):self.db=original();return self
        def __exit__(self,*args):self.db.close()
        def execute(self,statement,*a,**k):
            if str(statement)=='SET TRANSACTION READ ONLY':return None
            return self.db.execute(statement,*a,**k)
        def __getattr__(self,name):return getattr(self.db,name)
    with monkeypatch.context() as p:
        p.setattr(database,'SessionLocal',FixtureSession)
        p.setattr('sys.stdin',io.StringIO(json.dumps(request)))
        output=io.StringIO()
        with contextlib.redirect_stdout(output):
            try:exec(recovery.ROUTE_PROBE,{'__name__':'route_fixture'})
            except SystemExit as e:assert e.code==0
        return output.getvalue()


def test_qualified_route_activation_and_idempotent_restore(monkeypatch):
    scope,rid,old,target,_=setup_route(monkeypatch)
    before=json.loads(rpc(monkeypatch,{'mode':'inspect','scope':scope}))
    assert before['route']['primary_model_id']==old
    assert 'PASS' in rpc(monkeypatch,{'mode':'activate','scope':scope,'before':before})
    with SessionLocal() as db:
        assert db.get(AIRoutePolicy,rid).primary_model_id==target
        assert db.get(AIRoutePolicy,rid).max_cost_microusd==before['route']['max_cost_microusd']
    assert 'RESTORED=PASS' in rpc(monkeypatch,{'mode':'restore','scope':scope,'before':before})
    assert 'ALREADY_ORIGINAL' in rpc(monkeypatch,{'mode':'restore','scope':scope,'before':before})


def test_no_successful_provider_proof_refused(monkeypatch):
    scope,_,_,_,proof=setup_route(monkeypatch)
    with SessionLocal() as db:db.get(AIExecution,proof).status='failed';db.commit()
    with pytest.raises(ValueError,match='qualification record'):
        rpc(monkeypatch,{'mode':'inspect','scope':scope})


def test_concurrent_policy_change_blocks_activation_and_restore(monkeypatch):
    scope,rid,_,_,_=setup_route(monkeypatch)
    before=json.loads(rpc(monkeypatch,{'mode':'inspect','scope':scope}))
    with SessionLocal() as db:db.get(AIRoutePolicy,rid).max_cost_microusd+=1;db.commit()
    with pytest.raises(ValueError,match='changed concurrently'):
        rpc(monkeypatch,{'mode':'activate','scope':scope,'before':before})
    with pytest.raises(ValueError,match='automatic restore refused'):
        rpc(monkeypatch,{'mode':'restore','scope':scope,'before':before})


def test_revoked_owner_and_wrong_database_refused(monkeypatch):
    scope,_,_,_,_=setup_route(monkeypatch)
    with SessionLocal() as db:db.get(User,scope['owner_user_id']).is_active=False;db.commit()
    with pytest.raises(ValueError,match='scope changed'):
        rpc(monkeypatch,{'mode':'inspect','scope':scope})
    import app.core.config as config
    settings=config.get_settings().model_copy(update={'database_url':'postgresql://ak_companion_runtime@original-database/production'})
    monkeypatch.setattr(config,'get_settings',lambda:settings)
    with pytest.raises(ValueError,match='Isolated limited database'):
        rpc(monkeypatch,{'mode':'inspect','scope':scope})


def test_already_qualified_target_is_accepted_and_restore_preserves_it(monkeypatch):
    scope,rid,_,target,_=setup_route(monkeypatch)
    with SessionLocal() as db:db.get(AIRoutePolicy,rid).primary_model_id=target;db.commit()
    before=json.loads(rpc(monkeypatch,{'mode':'inspect','scope':scope}))
    assert before['route']['primary_model_id']==target
    assert 'PASS' in rpc(monkeypatch,{'mode':'activate','scope':scope,'before':before})
    assert 'ALREADY_ORIGINAL' in rpc(monkeypatch,{'mode':'restore','scope':scope,'before':before})
    with SessionLocal() as db:assert db.get(AIRoutePolicy,rid).primary_model_id==target


def test_unrelated_active_primary_is_not_accepted(monkeypatch):
    scope,rid,old,_,_=setup_route(monkeypatch)
    with SessionLocal() as db:db.get(AIModelCatalog,old).status='active';db.commit()
    with pytest.raises(ValueError,match='neither the qualified target'):
        rpc(monkeypatch,{'mode':'inspect','scope':scope})
