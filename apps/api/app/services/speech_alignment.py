"""Audio-derived phonetic mouth cues. No guessed timings from text length."""
from __future__ import annotations

import base64
import json
import math
import os
import subprocess
import tempfile
from pathlib import Path


def validate_cues(value: object) -> list[dict]:
    if not isinstance(value, list) or len(value) > 4096:
        raise ValueError("Invalid mouth cue track")
    previous = 0.0
    result = []
    for cue in value:
        if not isinstance(cue, dict):
            raise ValueError("Invalid mouth cue")
        start, end = float(cue["start"]), float(cue["end"])
        shape = cue["value"]
        if (not math.isfinite(start) or not math.isfinite(end) or
                start < previous or end <= start or end > 120 or shape not in {"A", "B", "C", "D", "E", "F", "G", "H", "X"}):
            raise ValueError("Invalid mouth cue timing/shape")
        result.append({"start": start, "end": end, "value": shape})
        previous = end
    return result


def align_audio(audio_base64: str) -> dict:
    rhubarb = os.getenv("SPEECH_RHUBARB_BIN", "").strip()
    ffmpeg = os.getenv("SPEECH_FFMPEG_BIN", "").strip()
    if not rhubarb or not ffmpeg:
        return {"available": False, "reason": "alignment_not_configured"}
    try:
        audio = base64.b64decode(audio_base64, validate=True)
        if not audio or len(audio) > 8_000_000:
            raise ValueError("Audio size outside alignment limits")
        with tempfile.TemporaryDirectory(prefix="ak-mouth-") as folder:
            source = Path(folder) / "speech.audio"
            wav = Path(folder) / "speech.wav"
            output = Path(folder) / "cues.json"
            source.write_bytes(audio)
            subprocess.run(
                [ffmpeg, "-nostdin", "-v", "error", "-i", str(source), "-t", "120",
                 "-ac", "1", "-ar", "16000", "-f", "wav", str(wav)],
                check=True, timeout=3, capture_output=True,
            )
            # The phonetic recognizer works without an English-only transcript model.
            subprocess.run(
                [rhubarb, "--threads", "2", "-r", "phonetic", "-f", "json", "-o", str(output), str(wav)],
                check=True, timeout=8, capture_output=True,
            )
            if output.stat().st_size > 500_000:
                raise ValueError("Oversized mouth cue track")
            cues = validate_cues(json.loads(output.read_text())["mouthCues"])
        return {"available": True, "source": "rhubarb_phonetic_audio", "mouth_cues": cues}
    except (ValueError, OSError, KeyError, TypeError, subprocess.SubprocessError):
        # TTS remains usable; missing alignment is explicit rather than invented.
        return {"available": False, "reason": "alignment_failed"}
