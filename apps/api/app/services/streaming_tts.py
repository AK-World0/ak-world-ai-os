"""Chirp provider streaming output with bounded audio-derived alignment blocks."""
from __future__ import annotations

import asyncio
import base64
import io
import wave

from app.services.speech_alignment import align_audio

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


async def synthesize_stream(websocket, payload: dict, authorize) -> None:
    from app.services.speech_relay_stream import bridge, relay_selected
    if relay_selected():
        return await bridge(websocket, "tts", payload, authorize)
    return await synthesize_google(websocket, payload, authorize)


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
