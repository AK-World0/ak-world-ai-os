"use client";

import { Suspense, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { CheckCircle, CircleNotch, WarningCircle } from "@phosphor-icons/react";
import { Badge, Card, Notice } from "@ak-world/ui";
import { apiFetch } from "../../../lib/api-client";

interface StoredOAuthSession {
  workspace: string;
  connectionId: string;
  state: string;
  codeVerifier: string;
  expiresAt: string;
  providerKey?: string;
  providerLabel?: string;
}

function GoogleOAuthCallbackContent() {
  const params = useSearchParams();
  const router = useRouter();
  const [status, setStatus] = useState<"working" | "success" | "error">("working");
  const [providerLabel, setProviderLabel] = useState("Google");
  const [message, setMessage] = useState("Verifying Google OAuth state and storing the encrypted read-only token reference.");

  useEffect(() => {
    let active = true;
    async function complete() {
      const error = params.get("error");
      const code = params.get("code");
      const state = params.get("state");
      if (error) throw new Error(`Google authorization returned: ${error}`);
      if (!code || !state) throw new Error("OAuth callback is missing code or state.");
      const raw = sessionStorage.getItem("ak-google-oauth") ?? sessionStorage.getItem("ak-gmail-oauth");
      if (!raw) throw new Error("OAuth session was not found in this browser tab.");
      const stored = JSON.parse(raw) as StoredOAuthSession;
      const currentProviderLabel = stored.providerLabel || (stored.providerKey === "google_calendar" ? "Google Calendar" : "Gmail");
      setProviderLabel(currentProviderLabel);
      if (stored.state !== state) throw new Error("OAuth state mismatch. Authorization was stopped safely.");
      if (new Date(stored.expiresAt).getTime() <= Date.now()) throw new Error("OAuth session expired. Start the connection again.");
      await apiFetch(`/api/backend/api/v1/workspaces/${stored.workspace}/integrations/connections/${stored.connectionId}/oauth/callback`, {
        method: "POST",
        body: JSON.stringify({ state, code_verifier: stored.codeVerifier, authorization_code: code })
      });
      sessionStorage.removeItem("ak-google-oauth");
      sessionStorage.removeItem("ak-gmail-oauth");
      if (!active) return;
      setStatus("success");
      setMessage(`${currentProviderLabel} read-only authorization completed. Returning to Integrations.`);
      window.setTimeout(() => router.replace(`/app/${stored.workspace}/integrations`), 1200);
    }
    void complete().catch((caught) => {
      if (!active) return;
      setStatus("error");
      setMessage(caught instanceof Error ? caught.message : "Google read-only authorization could not be completed.");
    });
    return () => { active = false; };
  }, [params, router]);

  return (
    <main className="flex min-h-screen items-center justify-center bg-[var(--surface-page)] p-6">
      <Card className="w-full max-w-xl p-6">
        <div className="flex items-center justify-between gap-4">
          <div>
            <Badge tone="brand">AK World AI OS</Badge>
            <h1 className="mt-4 text-2xl font-bold">{providerLabel} read-only connection</h1>
          </div>
          {status === "working" ? <CircleNotch size={32} className="animate-spin text-[var(--ak-brand-600)]" /> : status === "success" ? <CheckCircle size={32} className="text-[var(--status-success)]" /> : <WarningCircle size={32} className="text-[var(--status-danger)]" />}
        </div>
        <div className="mt-6">
          <Notice tone={status === "error" ? "danger" : status === "success" ? "success" : "info"} title={status === "working" ? "Authorization in progress" : status === "success" ? "Connected safely" : "Authorization stopped"}>{message}</Notice>
        </div>
        <p className="mt-5 text-xs leading-5 text-[var(--text-tertiary)]">Only the approved provider read-only scope is accepted. Email sending and Calendar create, update or delete actions remain disabled.</p>
      </Card>
    </main>
  );
}


function CallbackFallback() {
  return (
    <main className="flex min-h-screen items-center justify-center bg-[var(--surface-page)] p-6">
      <Card className="w-full max-w-xl p-6">
        <div className="flex items-center gap-4">
          <CircleNotch size={32} className="animate-spin text-[var(--ak-brand-600)]" />
          <div>
            <Badge tone="brand">AK World AI OS</Badge>
            <p className="mt-3 text-sm text-[var(--text-secondary)]">Preparing the secure OAuth callback...</p>
          </div>
        </div>
      </Card>
    </main>
  );
}

export default function GoogleOAuthCallbackPage() {
  return (
    <Suspense fallback={<CallbackFallback />}>
      <GoogleOAuthCallbackContent />
    </Suspense>
  );
}
