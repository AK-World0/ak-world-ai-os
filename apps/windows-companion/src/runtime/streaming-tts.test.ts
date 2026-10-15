import test from "node:test";
import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";
import { WebSocketServer } from "ws";
import { StreamingTTS } from "./streaming-tts";

test("main synthesis transport binds credentials, owner and playback credit; Stop rejects pending audio", async () => {
  const server=new WebSocketServer({host:"127.0.0.1",port:0});
  await new Promise<void>(resolve=>server.once("listening",resolve));
  const address=server.address();assert.ok(address&&typeof address!=="string");
  let requests=0;
  server.on("connection",(socket,request)=>{
    assert.equal(request.headers["x-ak-device-secret"],"device-test");
    let pulls=0;
    socket.on("message",data=>{
      if(data.toString()==="next") {
        if(++pulls===1)socket.send(JSON.stringify({type:"audio",audio_base64:"AA==",mime_type:"audio/wav",alignment:{available:false}}));
        // Deliberately leave the second request pending to exercise Stop.
      } else {requests++;socket.send(JSON.stringify({type:"ready"}));}
    });
  });
  const manager=new StreamingTTS();
  const identity={deviceKey:"test",apiBaseUrl:`http://127.0.0.1:${address.port}/api/v1`,createdAt:"test"};
  const payload={text:"owner reply",preferred_language:"en"};
  try {
    const token=await manager.start(1,identity,"device-test",payload,randomUUID());
    await assert.rejects(manager.next(2,token));
    assert.equal((await manager.next(1,token)).type,"audio");
    const pending=manager.next(1,token);const rejected=assert.rejects(pending);
    manager.cancel(1,token);await rejected;
    const next=await manager.start(1,identity,"device-test",payload,randomUUID());
    manager.cancel(1,token);assert.equal((await manager.next(1,next)).type,"audio");
    assert.equal(requests,2);
  } finally {manager.cancelAll();for(const socket of server.clients)socket.terminate();await new Promise<void>(r=>server.close(()=>r()));}
});
