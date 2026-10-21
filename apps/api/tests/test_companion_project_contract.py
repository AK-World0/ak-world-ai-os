import json
import pytest
from types import SimpleNamespace
from uuid import uuid4
from sqlalchemy import select
from app.core.database import SessionLocal
from app.models import DeviceCapabilityGrant, JobRun


def pair(client,auth_headers,name="project-contract",platform="windows"):
    created=client.post("/api/v1/workspaces/ak-world/devices/pairings",headers=auth_headers,json={
        "display_name":name,"platform":platform,"device_type":"desktop" if platform=="windows" else "phone",
        "requested_capabilities":["device.files.read","device.files.write","device.browser.control"]})
    assert created.status_code==201,created.text
    result=client.post("/api/v1/device-pairing/claim",json={"pairing_token":created.json()["pairing_token"],"device_key":name}).json()
    return result,{"X-AK-Device-Secret":result["device_secret"]}


def test_project_permission_revocation_precedes_provider_call(client,auth_headers,monkeypatch):
    claimed,headers=pair(client,auth_headers)
    path="/api/v1/device-voice/projects"
    assert client.get(path+"/permissions").status_code==401
    permissions=client.get(path+"/permissions",headers=headers)
    assert permissions.status_code==200,permissions.text
    assert permissions.json()=={"read":True,"write":True,"browser":True}
    called=[]
    monkeypatch.setattr("app.api.routes.device_voice.execute_project_proposal",lambda *a,**k:called.append(k) or {"proposal":{}})
    body={"objective":"Fix title","files":[{"path":"index.html","content":"<h1>Old</h1>"}],"idempotency_key":str(uuid4())}
    assert client.post(path+"/propose",headers=headers,json=body).status_code==200
    assert len(called)==1
    with SessionLocal() as db:
        grant=db.scalar(select(DeviceCapabilityGrant).where(DeviceCapabilityGrant.device_id==claimed["device_id"],DeviceCapabilityGrant.capability=="device.files.read"))
        grant.allowed=False;db.commit()
    assert client.post(path+"/propose",headers=headers,json={**body,"idempotency_key":str(uuid4())}).status_code==403
    assert len(called)==1
    _,phone=pair(client,auth_headers,"project-phone-refused","android")
    assert client.post(path+"/propose",headers=phone,json=body).status_code==403
    assert len(called)==1


@pytest.mark.parametrize("daily_budget", [10000000, 100000])
def test_project_real_job_records_bounded_repairs_and_idempotency(client,auth_headers,monkeypatch,daily_budget):
    from app.core.config import get_settings
    import app.services.ai_gateway as gateway
    import app.services.agent_spend_governor as governor
    settings=get_settings().model_copy(update={"ai_agent_provider_execution_enabled":True,
        "ai_agent_spend_governor_enabled":True,"ai_agent_max_total_cost_microusd":1000000,
        "ai_agent_global_daily_budget_microusd":10000000,"ai_agent_global_monthly_budget_microusd":10000000,
        "ai_agent_per_agent_daily_budget_microusd":daily_budget,"ai_agent_min_paid_run_interval_seconds":0,
        "ai_agent_skip_unchanged_evidence":False})
    monkeypatch.setattr("app.core.config.get_settings",lambda:settings)
    monkeypatch.setattr(governor,"get_settings",lambda:settings)
    model=SimpleNamespace(max_output_tokens=4096,input_cost_microusd_per_1k=5000,output_cost_microusd_per_1k=30000)
    provider=SimpleNamespace(external_execution=True)
    monkeypatch.setattr(gateway,"select_route",lambda *a,**k:(SimpleNamespace(max_output_tokens=4096,max_cost_microusd=1000000),model,provider))
    proposal={"summary":"Heading repair","changes":[{"path":"index.html","content":"<h1>New</h1>"}],
        "tests":[{"page":"index.html","selector":"h1","expected_text":"New"}]}
    calls=[]
    def transport(*a,**kw):
        calls.append(kw)
        return SimpleNamespace(id=str(uuid4()),status="completed",output_text=json.dumps(proposal),cost_microusd=10),model,provider
    monkeypatch.setattr(gateway,"execute_safe_text_analysis",transport)
    _,headers=pair(client,auth_headers,"project-job-records")
    endpoint="/api/v1/device-voice/projects/propose"
    body={"objective":"Fix heading","files":[{"path":"index.html","content":"<h1>Old</h1>"}],"idempotency_key":str(uuid4())}
    first=client.post(endpoint,headers=headers,json=body)
    assert first.status_code==200,first.text
    parent=first.json()["proposal_id"]
    assert first.json()["execution_kind"]=="proposal_only"
    assert client.post(endpoint,headers=headers,json=body).json()["proposal_id"]==parent
    assert len(calls)==1
    assert client.post(endpoint,headers=headers,json={**body,"objective":"Different objective"}).status_code==409
    repair={**body,"repair_of":parent,"repair_paths":["index.html"],"tests":proposal["tests"],"failures":["Observed DOM failure"]}
    for _ in range(2):
        response=client.post(endpoint,headers=headers,json={**repair,"idempotency_key":str(uuid4())})
        assert response.status_code==200,response.text
    assert client.post(endpoint,headers=headers,json={**repair,"idempotency_key":str(uuid4())}).status_code==409
    assert len(calls)==3
    with SessionLocal() as db:
        job=db.get(JobRun,parent)
        assert job.status=="completed" and job.result["files_modified"] is False and job.result["tests_executed"] is False
        assert job.run_metadata["ai_spend_governor"]["reservation_recorded"] is True
    assert all(0 < c["request_cost_ceiling_microusd"] <= min(250000,daily_budget) for c in calls)
    if daily_budget==100000:
        assert [c["request_cost_ceiling_microusd"] for c in calls]==[100000,99990,99980]
        assert all(c["max_output_tokens"] < 4096 for c in calls)
