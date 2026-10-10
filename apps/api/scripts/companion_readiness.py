"""Run within the authorized staging service, never as evidence of physical acceptance."""
import asyncio
import json
import os
import shutil

from app.services.streaming_speech import streaming_enabled


async def main():
    checks = {"streaming_enabled": streaming_enabled(),
              "ffmpeg": bool(shutil.which(os.getenv("SPEECH_FFMPEG_BIN", ""))),
              "phonetic_analyzer": bool(shutil.which(os.getenv("SPEECH_RHUBARB_BIN", "")))}
    # No credential values, tokens, device secrets or environment dumps enter output.
    try:
        import google.auth
        from google.cloud import speech_v1 as speech
        from google.cloud import texttospeech as tts
        credentials, _ = google.auth.default()
        checks["workload_identity"] = credentials is not None
        client = tts.TextToSpeechAsyncClient()
        try:
            voices = await client.list_voices(request={"language_code": "ur-IN"}, timeout=10)
            names = {voice.name for voice in voices.voices}
            checks["configured_chirp_voices"] = {
                "ur-IN-Chirp3-HD-Aoede", "ur-IN-Chirp3-HD-Achird",
            }.issubset(names)
        finally:
            await client.transport.close()
        client = speech.SpeechAsyncClient()
        try:
            # Only silence is sent. Auth/stream transport probe; no mic or tenant content.
            async def requests():
                yield speech.StreamingRecognizeRequest(streaming_config=speech.StreamingRecognitionConfig(
                    config=speech.RecognitionConfig(encoding=speech.RecognitionConfig.AudioEncoding.LINEAR16,
                                                   sample_rate_hertz=16000, language_code="ur-IN")))
                yield speech.StreamingRecognizeRequest(audio_content=b"\x00" * 3200)
            async with asyncio.timeout(12):
                responses = await client.streaming_recognize(requests=requests())
                async for _ in responses:
                    pass
            checks["streaming_recognition_auth"] = True
        finally:
            await client.transport.close()
    except Exception as error:
        checks["provider_ready"] = False
        checks["provider_error_type"] = type(error).__name__
    ready = all(value is True for key, value in checks.items() if key != "provider_error_type")
    print(json.dumps({"status": "READY_FOR_DEVICE_TEST" if ready else "BLOCKED", "checks": checks,
                      "physical_acceptance": "NOT_TESTED", "speech_content_probe": "NOT_TESTED"}))
    return 0 if ready else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
