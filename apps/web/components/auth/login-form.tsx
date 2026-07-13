"use client";

import { FormEvent, useState } from "react";
import { useRouter } from "next/navigation";
import { LockKey } from "@phosphor-icons/react/LockKey";
import { Sparkle } from "@phosphor-icons/react/Sparkle";
import { WarningCircle } from "@phosphor-icons/react/WarningCircle";
import { Button, Input, Notice } from "@ak-world/ui";
import { apiFetch } from "../../lib/api-client";
import type { SessionResponse } from "../../lib/api-types";

export function LoginForm() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      const session = await apiFetch<SessionResponse>("/api/session/login", {
        method: "POST",
        body: JSON.stringify({ email, password })
      });
      const workspace = session.workspaces[0];
      if (!workspace) throw new Error("This account has no active workspace membership.");
      router.replace(`/app/${workspace.slug}/home`);
      router.refresh();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Sign-in failed.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <form className="mt-6 space-y-4" onSubmit={submit}>
      {error ? <Notice tone="danger" icon={<WarningCircle size={18} />} title="Unable to sign in">{error}</Notice> : null}
      <div>
        <label htmlFor="email" className="mb-2 block text-xs font-semibold">Email</label>
        <Input id="email" name="email" type="email" autoComplete="email" value={email} onChange={(event) => setEmail(event.target.value)} required placeholder="name@company.com" />
      </div>
      <div>
        <label htmlFor="password" className="mb-2 block text-xs font-semibold">Password</label>
        <Input id="password" name="password" type="password" autoComplete="current-password" value={password} onChange={(event) => setPassword(event.target.value)} required placeholder="••••••••" />
      </div>
      <Button type="submit" className="w-full" disabled={submitting}>
        {submitting ? <LockKey size={16} className="animate-pulse" /> : <Sparkle size={16} weight="fill" />}
        {submitting ? "Creating secure session..." : "Sign in to workspace"}
      </Button>
      <p className="text-center text-[11px] leading-5 text-[var(--text-tertiary)]">Use the owner account configured through <code>AK_ADMIN_EMAIL</code> and <code>AK_ADMIN_PASSWORD</code> in the API environment.</p>
    </form>
  );
}
