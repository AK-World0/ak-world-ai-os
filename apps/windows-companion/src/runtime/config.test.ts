import assert from "node:assert/strict";
import test from "node:test";
import { realtimeUrl } from "./config";

test("realtimeUrl maps staging HTTPS API to secure WSS route", () => {
  assert.equal(
    realtimeUrl("https://staging.akworldservice.com/api/v1"),
    "wss://staging.akworldservice.com/api/v1/device-realtime/connect",
  );
});
