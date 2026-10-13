"""Bounded PCM streaming recognition using workload identity (ADC), not key files."""
from __future__ import annotations

import asyncio
import os
from contextlib import suppress

LANGUAGES = {"en-US", "ur-IN", "hi-IN", "zh-CN"}
MAX_PCM_BYTES = 16000 * 2 * 16


class PCMStreamBudget:
    def __init__(self) -> None:
        self.total = 0

    def accept(self, audio: bytes) -> None:
        if not audio or len(audio) % 2 or len(audio) > 6400:
            raise ValueError("PCM frame must contain 1-3200 signed 16-bit samples")
        self.total += len(audio)
        if self.total > MAX_PCM_BYTES:
            raise ValueError("Streaming utterance exceeds sixteen seconds")


def streaming_enabled() -> bool:
    return os.getenv("SPEECH_STREAMING_ENABLED", "").lower() == "true"


async def recognize_google(websocket, language: str, authorize) -> None:
    # Optional deployment dependency; ordinary relay speech stays available.
    from google.cloud import speech_v1 as speech

    if language not in LANGUAGES:
        raise ValueError("Unsupported streaming speech language")
    client = speech.SpeechAsyncClient()
    budget = PCMStreamBudget()
    queue: asyncio.Queue = asyncio.Queue(maxsize=12)
    config = speech.StreamingRecognitionConfig(
        config=speech.RecognitionConfig(
            encoding=speech.RecognitionConfig.AudioEncoding.LINEAR16,
            sample_rate_hertz=16000, language_code=language,
            enable_automatic_punctuation=True,
        ),
        interim_results=True,
    )

    async def receive() -> None:
        while True:
            message = await asyncio.wait_for(websocket.receive(), timeout=4)
            await authorize()  # Credential/capability revocation applies to each frame.
            if message["type"] == "websocket.disconnect":
                raise ConnectionError("Speech disconnected")
            audio = message.get("bytes")
            if audio is not None:
                budget.accept(audio)
                await asyncio.wait_for(queue.put(audio), timeout=2)
            elif message.get("text") == "finish":
                await queue.put(None)
                return
            else:
                raise ValueError("Expected PCM frame or finish")

    async def requests():
        yield speech.StreamingRecognizeRequest(streaming_config=config)
        while True:
            audio = await queue.get()
            if audio is None:
                return
            yield speech.StreamingRecognizeRequest(audio_content=audio)

    async def respond() -> None:
        responses = await client.streaming_recognize(requests=requests())
        await websocket.send_json({"type": "ready"})
        final = []
        async for response in responses:
            for result in response.results:
                if not result.alternatives:
                    continue
                text = result.alternatives[0].transcript[:4000]
                if result.is_final:
                    final.append(text)
                await websocket.send_json({"type": "transcript", "text": text, "final": result.is_final})
        await authorize()
        await websocket.send_json({"type": "done", "transcript": " ".join(final)[:4000]})

    receiver = asyncio.create_task(receive())
    responder = asyncio.create_task(respond())
    try:
        # FIRST_EXCEPTION stops the peer immediately; provider EOF cannot leave capture hanging.
        done, _ = await asyncio.wait([receiver, responder], timeout=22, return_when=asyncio.FIRST_EXCEPTION)
        if not done:
            raise TimeoutError("Speech deadline")
        for task in done:
            task.result()
        if not all(task.done() for task in [receiver, responder]):
            raise TimeoutError("Speech deadline")
    finally:
        for task in [receiver, responder]:
            task.cancel()
        for task in [receiver, responder]:
            with suppress(asyncio.CancelledError, Exception):
                await task
        await client.transport.close()

"""Chirp provider streaming output with bounded audio-derived alignment blocks."""

import asyncio
import base64
import io
import wave

def align_audio(audio):
    return {"available": False, "reason": "alignment_on_backend"}

RATE = 24000
BLOCK_BYTES = RATE * 2 * 2


def wav_audio(pcm: bytes) -> str:
    if not pcm or len(pcm) % 2:
        raise ValueError("Invalid synthesis PCM")
    output = io.BytesIO()
    with wave.open(output, "wb") as writer:
        writer.setnchannels(1)
        writer.setsampwidth(2)
        writer.setframerate(RATE)
        writer.writeframes(pcm)
    return base64.b64encode(output.getvalue()).decode()


async def synthesize_google(websocket, payload: dict, authorize) -> None:
    from google.cloud import texttospeech as tts

    voice = str(payload.get("voice_name") or "")
    text = str(payload.get("text") or "")
    if "-Chirp3-HD-" not in voice or not text or len(text.encode()) > 15000:
        raise ValueError("Streaming synthesis requires a Chirp HD voice and bounded text")
    client = tts.TextToSpeechAsyncClient()

    async def requests():
        yield tts.StreamingSynthesizeRequest(streaming_config=tts.StreamingSynthesizeConfig(
            voice=tts.VoiceSelectionParams(name=voice, language_code=payload["language_code"]),
            streaming_audio_config=tts.StreamingAudioConfig(audio_encoding=tts.AudioEncoding.PCM,
                                                          sample_rate_hertz=RATE),
        ))
        # Submit text incrementally; no raw internal prompt enters the provider.
        for start in range(0, len(text), 245):
            yield tts.StreamingSynthesizeRequest(input=tts.StreamingSynthesisInput(text=text[start:start + 245]))

    async def credit():
        if await asyncio.wait_for(websocket.receive_text(), timeout=15) != "next":
            raise ValueError("Expected synthesis playback credit")
        await authorize()

    async def send_block(pcm: bytes):
        await credit()
        audio = wav_audio(pcm)
        alignment = await asyncio.to_thread(align_audio, audio)
        await authorize()
        await websocket.send_json({"type": "audio", "audio_base64": audio,
                                   "mime_type": "audio/wav", "alignment": alignment})

    try:
        responses = await client.streaming_synthesize(requests=requests())
        await websocket.send_json({"type": "ready"})
        buffer = bytearray()
        total = 0
        async for response in responses:
            chunk = response.audio_content
            total += len(chunk)
            if total > RATE * 2 * 120 or len(chunk) > 1_000_000:
                raise ValueError("Synthesis audio exceeds playback budget")
            buffer.extend(chunk)
            while len(buffer) >= BLOCK_BYTES:
                await send_block(bytes(buffer[:BLOCK_BYTES]))
                del buffer[:BLOCK_BYTES]
        if buffer:
            await send_block(bytes(buffer))
        await credit()
        await websocket.send_json({"type": "done"})
    finally:
        await client.transport.close()
