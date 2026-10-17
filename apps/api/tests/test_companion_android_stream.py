import pytest
from sqlalchemy import select
from starlette.websockets import WebSocketDisconnect
from app.api.routes import device_voice
from app.core.database import SessionLocal
from app.models import DeviceCapabilityGrant

def pair(client,headers,platform="android",grant=True):
    made=client.post("/api/v1/workspaces/ak-world/devices/pairings",headers=headers,json={
        "display_name":"Streaming fixture","platform":platform,"device_type":"mobile",
        "requested_capabilities":["device.microphone.use"] if grant else []})
    assert made.status_code==201,made.text
    claimed=client.post("/api/v1/device-pairing/claim",json={
        "pairing_token":made.json()["pairing_token"],"device_key":"stream-"+platform+"-fixture"})
    assert claimed.status_code==200,claimed.text
    return claimed.json()

@pytest.mark.parametrize("platform",["android","windows"])
def test_paired_stream_sends_pcm_before_finish_and_rechecks_grant(client,auth_headers,monkeypatch,platform):
    monkeypatch.setenv("SPEECH_STREAMING_ENABLED","true")
    item=pair(client,auth_headers,platform)
    frames=[]
    async def recognize(socket,language,authorize):
        await socket.send_json({"type":"ready"})
        message=await socket.receive()
        await authorize()
        frames.append(message["bytes"])
        await socket.send_json({"type":"transcript","text":"owner","final":False})
        message=await socket.receive()
        await authorize()
        assert message["text"]=="finish"
        await socket.send_json({"type":"done","transcript":"owner"})
    monkeypatch.setattr(device_voice,"recognize",recognize)
    headers={"X-AK-Device-Secret":item["device_secret"]}
    caps=client.get("/api/v1/device-voice/capabilities",headers=headers)
    assert caps.status_code==200 and caps.json()["streaming_asr"]
    with client.websocket_connect("/api/v1/device-voice/stream?language=ur-IN",headers=headers) as socket:
        assert socket.receive_json()["type"]=="ready"
        socket.send_bytes(b"\x01\x00"*100)
        assert socket.receive_json()["type"]=="transcript"
        socket.send_text("finish")
        assert socket.receive_json()["transcript"]=="owner"
    assert frames==[b"\x01\x00"*100]

@pytest.mark.parametrize("platform",["android","windows"])
def test_streaming_capability_does_not_bypass_missing_microphone_grant(client,auth_headers,monkeypatch,platform):
    monkeypatch.setenv("SPEECH_STREAMING_ENABLED","true")
    item=pair(client,auth_headers,platform,grant=False)
    headers={"X-AK-Device-Secret":item["device_secret"]}
    caps=client.get("/api/v1/device-voice/capabilities",headers=headers)
    assert caps.status_code==200 and not caps.json()["streaming_asr"]
    called=[]
    async def recognize(*args):
        called.append(True)
    monkeypatch.setattr(device_voice,"recognize",recognize)
    with pytest.raises(WebSocketDisconnect) as failure:
        with client.websocket_connect("/api/v1/device-voice/stream",headers=headers):
            pass
    assert failure.value.code==4403 and called==[]

def test_android_microphone_revocation_stops_next_frame(client,auth_headers,monkeypatch):
    monkeypatch.setenv("SPEECH_STREAMING_ENABLED","true")
    item=pair(client,auth_headers)
    forwarded=[]
    async def recognize(socket,language,authorize):
        await socket.send_json({"type":"ready"})
        frame=await socket.receive()
        await authorize()
        forwarded.append(frame["bytes"])
        await socket.send_json({"type":"transcript","text":"first","final":False})
        await socket.receive()
        await authorize()
        forwarded.append(b"forbidden")
    monkeypatch.setattr(device_voice,"recognize",recognize)
    with client.websocket_connect("/api/v1/device-voice/stream",headers={
        "X-AK-Device-Secret":item["device_secret"]}) as socket:
        assert socket.receive_json()["type"]=="ready"
        socket.send_bytes(b"00")
        assert socket.receive_json()["type"]=="transcript"
        with SessionLocal() as db:
            grant=db.scalar(select(DeviceCapabilityGrant).where(
                DeviceCapabilityGrant.device_id==item["device_id"],
                DeviceCapabilityGrant.capability=="device.microphone.use"))
            grant.allowed=False
            db.commit()
        socket.send_bytes(b"11")
        with pytest.raises(WebSocketDisconnect) as failure:
            socket.receive_json()
        assert failure.value.code==4403
    assert forwarded==[b"00"]
