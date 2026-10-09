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
    assert "/device-voice/workforce" in paths
    assert "/device-voice/workforce/jobs" in paths



def test_v18_webm_opus_rate_normalization() -> None:
    normalized = device_voice._normalize_stt_payload(
        {
            "audio_base64": "AA==",
            "encoding": "WEBM_OPUS",
            "sample_rate_hertz": 0,
            "language_code": "en-US",
        }
    )
    assert normalized["sample_rate_hertz"] == 48000

    valid = device_voice._normalize_stt_payload(
        {
            "audio_base64": "AA==",
            "encoding": "WEBM_OPUS",
            "sample_rate_hertz": 24000,
            "language_code": "en-US",
        }
    )
    assert valid["sample_rate_hertz"] == 24000


def test_v18_chirp_defaults_and_payload_contract() -> None:
    assert device_voice._default_voice_name("roman_ur", "female") == "ur-IN-Chirp3-HD-Aoede"
    assert device_voice._default_voice_name("roman_ur", "male") == "ur-IN-Chirp3-HD-Achird"

    payload = device_voice._tts_payload(
        text="Assalam o Alaikum Boss",
        language="roman_ur",
        profile={
            "voice_gender": "female",
            "voice_name": "",
            "speaking_rate": 1.0,
        },
    )
    assert payload["voice_name"] == "ur-IN-Chirp3-HD-Aoede"
    assert "speaking_rate" not in payload


def test_v18_legacy_default_voice_migrates_to_chirp() -> None:
    payload = device_voice._tts_payload(
        text="Hello Boss",
        language="en",
        profile={
            "voice_gender": "female",
            "voice_name": "en-US-Wavenet-F",
            "speaking_rate": 1.0,
        },
    )
    assert payload["voice_name"] == "en-US-Chirp3-HD-Aoede"
    assert "speaking_rate" not in payload
