import asyncio
import json
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from app.services.gui_workflow import validate_gui_plan
from app.services.speech_alignment import align_audio, validate_cues
from app.services.streaming_speech import PCMStreamBudget, recognize


class CompanionSpeechTests(unittest.TestCase):
    def test_alignment_validates_real_cues_and_rejects_fabricated_or_unbounded_tracks(self):
        self.assertEqual(validate_cues([{"start": 0, "end": .2, "value": "X"}])[0]["value"], "X")
        for cues in [[{"start": 0, "end": float("nan"), "value": "D"}],
                     [{"start": 0, "end": .2, "value": "bad"}],
                     [{"start": .2, "end": .4, "value": "D"}, {"start": .3, "end": .5, "value": "X"}]]:
            with self.assertRaises(ValueError):
                validate_cues(cues)
        with patch.dict("os.environ", {"SPEECH_RHUBARB_BIN": "", "SPEECH_FFMPEG_BIN": ""}):
            self.assertFalse(align_audio("AA==")["available"])

    def test_alignment_consumes_audio_and_cleans_temporary_files(self):
        paths = []

        def run(args, **kwargs):
            paths.append(Path(args[-1]).parent)
            self.assertNotIn("shell", kwargs)
            if args[0] == "rhubarb":
                self.assertEqual(args[3:5], ["-r", "phonetic"])
                Path(args[args.index("-o") + 1]).write_text(json.dumps({
                    "mouthCues": [{"start": 0, "end": .2, "value": "D"}]}))
        with patch.dict("os.environ", {"SPEECH_RHUBARB_BIN": "rhubarb", "SPEECH_FFMPEG_BIN": "ffmpeg"}):
            with patch("app.services.speech_alignment.subprocess.run", side_effect=run):
                result = align_audio("AA==")
        self.assertTrue(result["available"])
        self.assertTrue(all(not p.exists() for p in paths))

    def test_pcm_frames_and_total_audio_are_bounded(self):
        for invalid in [b"", b"a", b"0" * 6402]:
            with self.assertRaises(ValueError):
                PCMStreamBudget().accept(invalid)
        budget = PCMStreamBudget()
        for _ in range(80):
            budget.accept(b"0" * 6400)
        with self.assertRaises(ValueError):
            budget.accept(b"00")

    def test_gui_permissions_follow_operations_and_reject_arbitrary_automation(self):
        plan = {"steps": [{"app": "notepad", "pid": 45, "process_start_ms": 1800000000000, "window_title": "Untitled - Notepad", "operation": "set_value",
                          "control_type": "Edit", "text": "owner note"}]}
        self.assertEqual(validate_gui_plan(plan), {"device.commands.execute", "device.keyboard.control"})
        for change in [{"app": "browser"}, {"pid": True}, {"operation": "invoke"}, {"shell": "cmd"}]:
            with self.assertRaises(ValueError):
                validate_gui_plan({"steps": [{**plan["steps"][0], **change}]})

    def test_provider_receives_pcm_before_finish_and_returns_interim_then_final(self):
        received = []
        authorized = []
        closed = []
        class Config:
            class AudioEncoding:
                LINEAR16 = 1
            def __init__(self, **kwargs):
                self.__dict__.update(kwargs)
        class Client:
            transport = types.SimpleNamespace(close=None)
            def __init__(self):
                async def close():
                    closed.append(True)
                self.transport = types.SimpleNamespace(close=close)
            async def streaming_recognize(self, requests):
                async def responses():
                    async for request in requests:
                        if hasattr(request, "audio_content"):
                            received.append(request.audio_content)
                            yield types.SimpleNamespace(results=[types.SimpleNamespace(
                                alternatives=[types.SimpleNamespace(transcript="owner words")], is_final=False)])
                    yield types.SimpleNamespace(results=[types.SimpleNamespace(
                        alternatives=[types.SimpleNamespace(transcript="owner words")], is_final=True)])
                return responses()
        fake = types.SimpleNamespace(SpeechAsyncClient=Client, RecognitionConfig=Config,
                                     StreamingRecognitionConfig=Config, StreamingRecognizeRequest=Config)
        class Socket:
            def __init__(self):
                self.frames = asyncio.Queue()
                self.output = []
            async def receive(self):
                return await self.frames.get()
            async def send_json(self, message):
                self.output.append(message)
                if message["type"] == "ready":
                    await self.frames.put({"type": "websocket.receive", "bytes": b"00"})
                if message["type"] == "transcript" and not message["final"]:
                    # Finish is deliberately sent only after provider consumed the frame.
                    await self.frames.put({"type": "websocket.receive", "text": "finish"})
        async def run():
            socket = Socket()
            async def authorize():
                authorized.append(True)
            await recognize(socket, "ur-IN", authorize)
            self.assertEqual(socket.output[-1], {"type": "done", "transcript": "owner words"})
        with patch.dict(sys.modules, {"google": types.ModuleType("google"),
            "google.cloud": types.SimpleNamespace(speech_v1=fake)}):
            asyncio.run(run())
        self.assertEqual(received, [b"00"])
        self.assertEqual(len(authorized), 3)
        self.assertEqual(closed, [True])
