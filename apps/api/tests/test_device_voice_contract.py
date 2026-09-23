from app.api.routes import device_voice


def test_voice_language_contract():
    assert device_voice._speech_code("en") == "en-US"
    assert device_voice._speech_code("hi") == "hi-IN"
    assert device_voice.DEFAULT_PROFILE["voice_gender"] == "female"
    assert device_voice.DEFAULT_PROFILE["use_company_brain"] is True


def test_voice_routes_are_mounted():
    paths = {route.path for route in device_voice.router.routes}
    assert "/device-voice/profile" in paths
    assert "/device-voice/transcribe" in paths
    assert "/device-voice/synthesize" in paths
    assert "/device-voice/turn" in paths
