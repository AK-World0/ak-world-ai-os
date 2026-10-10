"""CI check: real phonetic analyzer and installed Google async contract; no paid API call."""
import asyncio
import base64
import os
import subprocess
import tempfile
from pathlib import Path

from app.services.speech_alignment import align_audio


async def check_provider_contract():
    from google.auth.credentials import AnonymousCredentials
    from google.cloud import speech_v1 as speech

    config = speech.StreamingRecognitionConfig(config=speech.RecognitionConfig(
        encoding=speech.RecognitionConfig.AudioEncoding.LINEAR16,
        sample_rate_hertz=16000, language_code="ur-IN"), interim_results=True)
    assert speech.StreamingRecognizeRequest(streaming_config=config).streaming_config.interim_results
    assert speech.StreamingRecognizeRequest(audio_content=b"00").audio_content == b"00"
    client = speech.SpeechAsyncClient(credentials=AnonymousCredentials())
    await client.transport.close()
    from google.cloud import texttospeech as tts
    config = tts.StreamingSynthesizeConfig(
        voice=tts.VoiceSelectionParams(name="ur-IN-Chirp3-HD-Aoede", language_code="ur-IN"),
        streaming_audio_config=tts.StreamingAudioConfig(audio_encoding=tts.AudioEncoding.PCM, sample_rate_hertz=24000),
    )
    assert tts.StreamingSynthesizeRequest(streaming_config=config).streaming_config.streaming_audio_config.sample_rate_hertz == 24000
    client = tts.TextToSpeechAsyncClient(credentials=AnonymousCredentials())
    await client.transport.close()


if __name__ == "__main__":
    asyncio.run(check_provider_contract())
    with tempfile.TemporaryDirectory() as folder:
        wav = Path(folder) / "speech.wav"
        subprocess.run([os.environ["SPEECH_FFMPEG_BIN"], "-nostdin", "-v", "error",
                        "-f", "lavfi", "-i", "flite=text=Hello owner your executive companion is ready",
                        "-ac", "1", "-ar", "16000", str(wav)], check=True, timeout=15)
        result = align_audio(base64.b64encode(wav.read_bytes()).decode())
        assert result["available"], result
        assert any(cue["value"] not in {"A", "X"} for cue in result["mouth_cues"]), result
        print(f"Real phonetic audio analysis passed: {len(result['mouth_cues'])} timed cues; Google async contract passed. No live provider call.")
