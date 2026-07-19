"use client";

import { FormEvent, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Key } from "@phosphor-icons/react/Key";
import { LockKey } from "@phosphor-icons/react/LockKey";
import { ShieldCheck } from "@phosphor-icons/react/ShieldCheck";
import { SignOut } from "@phosphor-icons/react/SignOut";
import { WarningCircle } from "@phosphor-icons/react/WarningCircle";
import { Badge, Button, Card, CardHeader, Input, Notice } from "@ak-world/ui";
import { apiFetch } from "../../../../../lib/api-client";
import type { AccountSecurityRead, SecurityActionResponse } from "../../../../../lib/api-types";

export default function AccountSecurityPage() {
  const router = useRouter();
  const [security, setSecurity] = useState<AccountSecurityRead | null>(null);
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [revokePassword, setRevokePassword] = useState("");
  const [acting, setActing] = useState<"password" | "sessions" | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    void apiFetch<AccountSecurityRead>("/api/backend/api/v1/auth/security")
      .then(setSecurity)
      .catch((caught) => setError(caught instanceof Error ? caught.message : "Unable to load account security."));
  }, []);

  async function signOutAfterSecurityChange() {
    await fetch("/api/session/logout", { method: "POST" });
    router.replace("/login");
    router.refresh();
  }

  async function changePassword(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    if (newPassword !== confirmPassword) {
      setError("New password and confirmation do not match.");
      return;
    }
    setActing("password");
    try {
      const result = await apiFetch<SecurityActionResponse>("/api/backend/api/v1/auth/change-password", {
        method: "POST",
        body: JSON.stringify({
          current_password: currentPassword,
          new_password: newPassword
        })
      });
      if (result.reauthentication_required) await signOutAfterSecurityChange();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Password update failed.");
    } finally {
      setActing(null);
    }
  }

  async function revokeSessions(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setActing("sessions");
    try {
      const result = await apiFetch<SecurityActionResponse>("/api/backend/api/v1/auth/revoke-sessions", {
        method: "POST",
        body: JSON.stringify({ current_password: revokePassword })
      });
      if (result.reauthentication_required) await signOutAfterSecurityChange();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Session revocation failed.");
    } finally {
      setActing(null);
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <div className="flex flex-wrap gap-2">
          <Badge tone="brand">Account Security</Badge>
          <Badge tone="success">Backend-enforced session versioning</Badge>
          <Badge>Audit-backed changes</Badge>
        </div>
        <h1 className="mt-3 text-2xl font-bold md:text-3xl">Password & Session Security</h1>
        <p className="mt-2 max-w-3xl text-sm leading-6 text-[var(--text-secondary)]">
          Change your password or invalidate every previously issued access token for this account.
          High-risk actions require your current password and force a fresh sign-in.
        </p>
      </div>

      {error ? (
        <Notice tone="danger" icon={<WarningCircle size={18} />} title="Security action failed">
          {error}
        </Notice>
      ) : null}

      <div className="grid gap-6 xl:grid-cols-2">
        <Card>
          <CardHeader
            title="Change password"
            description="Changing your password revokes all existing sessions, including this browser."
          />
          <form className="space-y-4 p-5 pt-0" onSubmit={changePassword}>
            <div>
              <label htmlFor="current-password" className="mb-2 block text-xs font-semibold">Current password</label>
              <Input id="current-password" type="password" autoComplete="current-password" value={currentPassword} onChange={(event) => setCurrentPassword(event.target.value)} required />
            </div>
            <div>
              <label htmlFor="new-password" className="mb-2 block text-xs font-semibold">New password</label>
              <Input id="new-password" type="password" autoComplete="new-password" minLength={12} value={newPassword} onChange={(event) => setNewPassword(event.target.value)} required />
            </div>
            <div>
              <label htmlFor="confirm-password" className="mb-2 block text-xs font-semibold">Confirm new password</label>
              <Input id="confirm-password" type="password" autoComplete="new-password" minLength={12} value={confirmPassword} onChange={(event) => setConfirmPassword(event.target.value)} required />
            </div>
            <Button type="submit" disabled={acting !== null}>
              <Key size={16} /> {acting === "password" ? "Updating password..." : "Change password"}
            </Button>
          </form>
        </Card>

        <Card>
          <CardHeader
            title="Revoke all sessions"
            description="Invalidates all existing access tokens without changing your password."
          />
          <form className="space-y-4 p-5 pt-0" onSubmit={revokeSessions}>
            <div className="rounded-xl border border-[var(--border-subtle)] p-4">
              <div className="flex items-start gap-3">
                <ShieldCheck size={20} className="mt-0.5 shrink-0" />
                <div>
                  <p className="text-sm font-semibold">Current token lifetime</p>
                  <p className="mt-1 text-xs leading-5 text-[var(--text-secondary)]">
                    {security ? `${security.access_token_minutes} minutes` : "Loading..."}.
                    Revocation uses the account session generation, so previously issued tokens stop authenticating immediately.
                  </p>
                  <p className="mt-2 text-xs text-[var(--text-tertiary)]">
                    Last password change: {security?.password_changed_at ? new Date(security.password_changed_at).toLocaleString() : "Not recorded yet"}
                  </p>
                </div>
              </div>
            </div>
            <div>
              <label htmlFor="revoke-password" className="mb-2 block text-xs font-semibold">Confirm current password</label>
              <Input id="revoke-password" type="password" autoComplete="current-password" value={revokePassword} onChange={(event) => setRevokePassword(event.target.value)} required />
            </div>
            <Button type="submit" variant="secondary" disabled={acting !== null}>
              <SignOut size={16} /> {acting === "sessions" ? "Revoking sessions..." : "Revoke all sessions"}
            </Button>
          </form>
        </Card>
      </div>

      <Card className="p-5">
        <div className="flex items-start gap-3">
          <LockKey size={20} className="mt-0.5 shrink-0" />
          <div>
            <p className="text-sm font-bold">Security boundary</p>
            <p className="mt-1 text-xs leading-5 text-[var(--text-secondary)]">
              Password hashes remain server-side. The browser receives only a secure HttpOnly session cookie.
              Security actions are recorded in the audit ledger and do not expose password material.
            </p>
          </div>
        </div>
      </Card>
    </div>
  );
}
