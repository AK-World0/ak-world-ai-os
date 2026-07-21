"use client";

import { useEffect, useState } from "react";

export default function SsoConsumePage() {
  const [message, setMessage] = useState("Opening your Business OS workspace...");

  useEffect(() => {
    const fragment = new URLSearchParams(window.location.hash.replace(/^#/, ""));
    const ticket = fragment.get("ticket") ?? "";
    const workspace = fragment.get("workspace") ?? "";
    // Remove the bearer ticket from browser history immediately after reading it.
    window.history.replaceState(null, "", window.location.pathname);

    if (!ticket || !workspace) {
      setMessage("The Business OS handoff link is incomplete.");
      return;
    }

    let active = true;
    async function exchange() {
      try {
        const response = await fetch("/api/astra/sso/exchange", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ ticket }),
          cache: "no-store"
        });
        const payload = await response.json().catch(() => null);
        if (!response.ok) throw new Error(payload?.detail ?? "SSO handoff failed");
        if (active) window.location.replace(`/app/${encodeURIComponent(workspace)}/home`);
      } catch (caught) {
        if (active) setMessage(caught instanceof Error ? caught.message : "Business OS handoff failed safely.");
      }
    }
    void exchange();
    return () => { active = false; };
  }, []);

  return (
    <main style={{ minHeight: "100vh", display: "grid", placeItems: "center", padding: 24, fontFamily: "Inter, sans-serif" }}>
      <div style={{ textAlign: "center", maxWidth: 520 }}>
        <div style={{ fontSize: 32, marginBottom: 14 }}>✦</div>
        <h1 style={{ margin: 0, fontSize: 22 }}>AK World AI Business OS</h1>
        <p style={{ marginTop: 10, lineHeight: 1.6, opacity: 0.72 }}>{message}</p>
      </div>
    </main>
  );
}
