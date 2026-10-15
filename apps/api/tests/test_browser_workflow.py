import pytest
from app.services.gui_workflow import validate_gui_plan

BASE = {'app': 'browser', 'session_id': '12345678-1234-1234-1234-123456789abc', 'page_url': 'https://example.test/'}


def test_browser_steps_require_existing_screen_keyboard_pointer_grants():
    assert validate_gui_plan({'steps': [dict(BASE, operation='read', selector='#report')]}) == {'device.commands.execute', 'device.screen.read'}
    assert 'device.keyboard.control' in validate_gui_plan({'steps': [dict(BASE, operation='fill', selector='#query', text='Owner text')]})
    assert 'device.pointer.control' in validate_gui_plan({'steps': [dict(BASE, operation='navigate', url='https://example.test/next')]})
    assert 'device.pointer.control' in validate_gui_plan({'steps': [dict(BASE, operation='click', selector='#tab', expected_selector='#heading', expected_text='Report', after_url='https://example.test/report')]})


@pytest.mark.parametrize('patch', [
    {'page_url': 'file:///private'}, {'page_url': 'https://user:password@example.test/'},
    {'page_url': 'https://example.test/?access_token=secret'}, {'session_id': '../../outside'},
    {'script': 'sendSecret()'}, {'selector': ''}, {'text': 'x' * 2001},
])
def test_browser_invalid_scopes_and_arbitrary_programs_are_rejected(patch):
    with pytest.raises(ValueError):
        validate_gui_plan({'steps': [dict(BASE, operation='fill', selector='#query', text='Approved') | patch]})


def test_browser_click_cannot_be_approved_without_exact_observable_result():
    with pytest.raises(ValueError):
        validate_gui_plan({'steps': [dict(BASE, operation='click', selector='#tab')]})
    for field in ['url', 'after_url']:
        step = dict(BASE, operation='navigate', url='https://other.test/') if field == 'url' else dict(BASE, operation='click', selector='#tab', expected_selector='#heading', expected_text='Report', after_url='https://other.test/')
        with pytest.raises(ValueError):
            validate_gui_plan({'steps': [step]})


def test_browser_workflow_uses_real_approval_idempotency_and_revocable_leases(client, auth_headers):
    from sqlalchemy import select
    from app.core.database import SessionLocal
    from app.models import ApprovalRequest, DeviceCapabilityGrant, DeviceCommand
    made=client.post('/api/v1/workspaces/ak-world/devices/pairings',headers=auth_headers,json={
        'display_name':'Browser workflow owner','platform':'windows','device_type':'desktop',
        'requested_capabilities':['device.commands.execute','device.screen.read','device.keyboard.control','device.pointer.control']})
    assert made.status_code==201,made.text
    claimed=client.post('/api/v1/device-pairing/claim',json={'pairing_token':made.json()['pairing_token'],'device_key':'browser-owner-fixture'}).json()
    headers={'X-AK-Device-Secret':claimed['device_secret']}
    body={'steps':[dict(BASE,operation='fill',selector='#query',text='Owner query'),
        dict(BASE,operation='click',selector='#apply',expected_selector='#result',expected_text='Applied',after_url=BASE['page_url'])],
        'idempotency_key':'browser_approval_0001'}
    endpoint='/api/v1/device-voice/gui/workflows'
    created=client.post(endpoint,headers=headers,json=body)
    assert created.status_code==200,created.text
    item=created.json();assert item['status']=='waiting_approval' and item['approval_required']
    assert client.post(endpoint,headers=headers,json=body).json()['id']==item['id']
    lease='/api/v1/device-voice/gui/'+item['id']+'/lease'
    assert not client.post(lease,headers=headers,json={'session_id':'leased-owner'}).json()['allowed']
    with SessionLocal() as db:
        command=db.get(DeviceCommand,item['id']);command.status='acknowledged';command.execution_session_id='leased-owner'
        approval=db.get(ApprovalRequest,item['approval_request_id']);assert approval.evidence['gui_plan']=={'steps':body['steps']}
        approval.status='approved';db.commit()
    assert client.post(lease,headers=headers,json={'session_id':'leased-owner'}).json()['allowed']
    with SessionLocal() as db:
        grant=db.scalar(select(DeviceCapabilityGrant).where(DeviceCapabilityGrant.device_id==claimed['device_id'],DeviceCapabilityGrant.capability=='device.pointer.control'))
        grant.allowed=False;db.commit()
    assert not client.post(lease,headers=headers,json={'session_id':'leased-owner'}).json()['allowed']
    assert client.post(endpoint,headers=headers,json=body|{'idempotency_key':'revoked_browser_0002'}).status_code==403
