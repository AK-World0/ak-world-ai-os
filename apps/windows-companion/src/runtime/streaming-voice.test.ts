import test from "node:test";
import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";
import { WebSocketServer } from "ws";
import { StreamingVoice } from "./streaming-voice";

test("authenticated main transport streams PCM, binds owner/token and closes on Stop", async () => {
  const server = new WebSocketServer({ host: "127.0.0.1", port: 0 });
  await new Promise<void>(resolve => server.once("listening", resolve));
  const address = server.address(); assert.ok(address && typeof address !== "string");
  const frames: Buffer[] = [];
  server.on("connection", (socket, request) => {
    assert.equal(request.headers["x-ak-device-secret"], "test-device-secret");
    socket.send(JSON.stringify({type:"ready"}));
    socket.on("message", (data, binary) => {
      if (binary) frames.push(Buffer.from(data as Buffer));
      else if (data.toString() === "finish") socket.send(JSON.stringify({type:"done",transcript:"owner words"}));
    });
  });
  const manager = new StreamingVoice();
  const identity = {deviceKey:"test",apiBaseUrl:`http://127.0.0.1:${address.port}/api/v1`,createdAt:"test"};
  try {
    const token = await manager.start(12, identity, "test-device-secret", "en-US", randomUUID());
    assert.throws(() => manager.push(13, token, new Uint8Array([0,0])));
    assert.throws(() => manager.push(12, "wrong-token", new Uint8Array([0,0])));
    manager.push(12, token, new Uint8Array([1,0]));
    assert.equal(await manager.finish(12, token), "owner words");
    assert.deepEqual([...frames[0]], [1,0]);
    const cancelled = randomUUID(); manager.cancel(12, cancelled);
    await assert.rejects(manager.start(12, identity, "test-device-secret", "en-US", cancelled));
    const next = await manager.start(12, identity, "test-device-secret", "en-US", randomUUID());
    manager.cancel(12, token); // Late cleanup cannot revoke the new stream.
    manager.push(12, next, new Uint8Array([2,0]));
    manager.cancelAll(); assert.throws(() => manager.push(12, next, new Uint8Array([3,0])));
  } finally {
    manager.cancelAll(); for (const client of server.clients) client.terminate();
    await new Promise<void>(resolve => server.close(() => resolve()));
  }
});
