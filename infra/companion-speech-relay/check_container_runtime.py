"""Verify the actual non-root container boots and speaks the WebSocket protocol.

CI only: localhost, generated test secret, no Google provider call.
"""
import asyncio
import json
import time
import urllib.request

from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed


async def main():
    ready = False
    for _ in range(30):
        try:
            with urllib.request.urlopen("http://127.0.0.1:18080/health", timeout=1) as response:
                if json.load(response).get("status") == "ok":
                    ready = True
                    break
        except Exception:
            await asyncio.sleep(0.5)
    if not ready:
        raise RuntimeError("Non-root relay container did not boot")
    with urllib.request.urlopen("http://127.0.0.1:18080/stream/capabilities", timeout=2) as response:
        if json.load(response).get("protocol") != "ak_hmac_stream_v1":
            raise RuntimeError("Streaming runtime was not loaded")
    async with connect("ws://127.0.0.1:18080/stream/stt", proxy=None, open_timeout=2) as socket:
        await socket.send("{}")
        try:
            await asyncio.wait_for(socket.recv(), 2)
            raise RuntimeError("Unauthenticated stream was accepted")
        except ConnectionClosed as error:
            if error.code != 4403:
                raise RuntimeError("Unexpected stream authentication close") from error
    print("AK_NONROOT_PRIVATE_SOURCE_CONTAINER_BOOT=PASS")


if __name__ == "__main__":
    asyncio.run(main())
