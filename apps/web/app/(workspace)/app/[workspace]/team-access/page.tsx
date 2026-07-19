"use client";

import { FormEvent, useCallback, useEffect, useMemo, useState } from "react";
import { useParams } from "next/navigation";
import { CheckCircle } from "@phosphor-icons/react/CheckCircle";
import { Plus } from "@phosphor-icons/react/Plus";
import { ShieldCheck } from "@phosphor-icons/react/ShieldCheck";
import { UserCircleGear } from "@phosphor-icons/react/UserCircleGear";
import { Users } from "@phosphor-icons/react/Users";
import { WarningCircle } from "@phosphor-icons/react/WarningCircle";
import { Badge, Button, Card, CardHeader, EmptyState, Input, Notice, PageHeader, Skeleton } from "@ak-world/ui";
import { useAuth } from "../../../../../components/auth/auth-provider";
import { apiFetch } from "../../../../../lib/api-client";
import type { WorkspaceMemberRead, WorkspaceRoleRead } from "../../../../../lib/api-types";

const selectClass = "h-10 w-full rounded-[var(--radius-md)] border border-[var(--border-strong)] bg-[var(--surface)] px-3 text-sm";

export default function TeamAccessPage() {
  const params = useParams<{ workspace: string }>();
  const workspace = params.workspace ?? "ak-world";
  const { hasPermission, workspace: workspaceContext, user, refresh } = useAuth();
  const canManage = hasPermission("users.manage");
  const base = `/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}`;

  const [members, setMembers] = useState<WorkspaceMemberRead[]>([]);
  const [roles, setRoles] = useState<WorkspaceRoleRead[]>([]);
  const [loading, setLoading] = useState(true);
  const [acting, setActing] = useState<string | null>(null);
  const [showCreate, setShowCreate] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [form, setForm] = useState({
    full_name: "",
    email: "",
    role_code: "member",
    temporary_password: ""
  });

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const memberRows = await apiFetch<WorkspaceMemberRead[]>(`${base}/members`);
      setMembers(memberRows);
      if (canManage) {
        setRoles(await apiFetch<WorkspaceRoleRead[]>(`${base}/roles`));
      } else {
        setRoles([]);
      }
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to load workspace members.");
    } finally {
      setLoading(false);
    }
  }, [base, canManage]);

  useEffect(() => { void load(); }, [load]);

  const activeMembers = useMemo(
    () => members.filter((item) => item.status === "active" && !item.is_platform_admin),
    [members]
  );
  const activeOwners = useMemo(
    () => members.filter((item) => item.status === "active" && item.role_code === "owner"),
    [members]
  );
  const userLimit = workspaceContext.limits.users;

  async function createMember(event: FormEvent) {
    event.preventDefault();
    setActing("create");
    setMessage(null);
    setError(null);
    try {
      const payload: Record<string, string> = {
        full_name: form.full_name,
        email: form.email,
        role_code: form.role_code
      };
      if (form.temporary_password.trim()) payload.temporary_password = form.temporary_password;
      await apiFetch<WorkspaceMemberRead>(`${base}/members`, {
        method: "POST",
        body: JSON.stringify(payload)
      });
      setForm({ full_name: "", email: "", role_code: "member", temporary_password: "" });
      setShowCreate(false);
      setMessage("Workspace member added.");
      await Promise.all([load(), refresh()]);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to add workspace member.");
    } finally {
      setActing(null);
    }
  }

  async function updateMember(item: WorkspaceMemberRead, payload: Record<string, string>) {
    setActing(item.membership_id);
    setMessage(null);
    setError(null);
    try {
      await apiFetch<WorkspaceMemberRead>(`${base}/members/${encodeURIComponent(item.membership_id)}`, {
        method: "PATCH",
        body: JSON.stringify(payload)
      });
      setMessage(`${item.full_name} access updated.`);
      await Promise.all([load(), refresh()]);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to update workspace access.");
    } finally {
      setActing(null);
    }
  }

  if (loading) {
    return <div className="space-y-6"><Skeleton className="h-28" /><Skeleton className="h-[520px]" /></div>;
  }

  return (
    <div className="space-y-6">
      <PageHeader
        badges={<><Badge tone="brand">Team & Access</Badge><Badge tone="success">Live memberships</Badge><Badge>Backend-enforced RBAC</Badge></>}
        title="Workspace Team & Access"
        description="Manage workspace members and built-in roles with plan-aware user limits. Role changes are tenant-scoped and recorded in the audit trail."
        actions={canManage ? <Button onClick={() => setShowCreate((value) => !value)}><Plus size={16} /> Add member</Button> : undefined}
      />

      {message ? <Notice tone="success" icon={<CheckCircle size={19} />} title="Saved">{message}</Notice> : null}
      {error ? <Notice tone="danger" icon={<WarningCircle size={19} />} title="Access update failed">{error}</Notice> : null}
      {!canManage ? <Notice tone="warning" icon={<ShieldCheck size={19} />} title="Read-only team view">Your role can inspect workspace membership but cannot change users or roles.</Notice> : null}

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Card className="p-5"><p className="text-xs uppercase text-[var(--text-tertiary)]">Active plan users</p><p className="mt-2 text-2xl font-bold">{activeMembers.length}/{userLimit ?? "∞"}</p><p className="mt-1 text-xs text-[var(--text-secondary)]">Platform administrators are excluded from client user quota.</p></Card>
        <Card className="p-5"><p className="text-xs uppercase text-[var(--text-tertiary)]">Workspace members</p><p className="mt-2 text-2xl font-bold">{members.length}</p><p className="mt-1 text-xs text-[var(--text-secondary)]">Active and inactive membership records.</p></Card>
        <Card className="p-5"><p className="text-xs uppercase text-[var(--text-tertiary)]">Active owners</p><p className="mt-2 text-2xl font-bold">{activeOwners.length}</p><p className="mt-1 text-xs text-[var(--text-secondary)]">The final active owner cannot be removed.</p></Card>
        <Card className="p-5"><p className="text-xs uppercase text-[var(--text-tertiary)]">Your access</p><p className="mt-2 text-lg font-bold">{workspaceContext.role.replaceAll("_", " ")}</p><p className="mt-1 text-xs text-[var(--text-secondary)]">{user.is_platform_admin ? "AK World platform administrator" : "Workspace-scoped identity"}</p></Card>
      </div>

      {showCreate && canManage ? (
        <Card>
          <CardHeader title="Add workspace member" description="Existing AK World OS users are linked to this tenant. A temporary password is required only when the email is a brand-new account." />
          <form onSubmit={createMember} className="grid gap-4 p-5 md:grid-cols-2 xl:grid-cols-4">
            <label className="text-xs font-semibold">Full name<Input className="mt-2" value={form.full_name} onChange={(event) => setForm((current) => ({ ...current, full_name: event.target.value }))} required /></label>
            <label className="text-xs font-semibold">Email<Input className="mt-2" type="email" value={form.email} onChange={(event) => setForm((current) => ({ ...current, email: event.target.value }))} required /></label>
            <label className="text-xs font-semibold">Role<select className={`${selectClass} mt-2`} value={form.role_code} onChange={(event) => setForm((current) => ({ ...current, role_code: event.target.value }))}>{roles.map((role) => <option key={role.id} value={role.code}>{role.name}</option>)}</select></label>
            <label className="text-xs font-semibold">Temporary password<Input className="mt-2" type="password" minLength={12} value={form.temporary_password} onChange={(event) => setForm((current) => ({ ...current, temporary_password: event.target.value }))} placeholder="Only for a new account" /></label>
            <div className="flex gap-2 md:col-span-2 xl:col-span-4"><Button type="submit" disabled={acting === "create"}>{acting === "create" ? "Adding..." : "Add member"}</Button><Button type="button" variant="secondary" onClick={() => setShowCreate(false)}>Cancel</Button></div>
          </form>
        </Card>
      ) : null}

      <Card>
        <CardHeader title="Members and roles" description="Owner, administrator, manager, member and viewer roles use the server-side permission catalog. Only owners/platform administrators can assign the owner role." action={<Badge tone="success">{activeMembers.length} active plan users</Badge>} />
        {members.length ? (
          <div className="divide-y divide-[var(--border-subtle)]">
            {members.map((item) => (
              <div key={item.membership_id} className="flex flex-col gap-4 p-5 xl:flex-row xl:items-center xl:justify-between">
                <div className="flex min-w-0 items-start gap-3">
                  <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-[var(--ak-brand-50)] text-[var(--ak-brand-600)]"><UserCircleGear size={20} weight="duotone" /></div>
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2"><p className="font-semibold">{item.full_name}</p><Badge tone={item.status === "active" ? "success" : "warning"}>{item.status}</Badge>{item.is_platform_admin ? <Badge tone="brand">Platform admin</Badge> : null}</div>
                    <p className="mt-1 text-xs text-[var(--text-secondary)]">{item.email}</p>
                    <p className="mt-1 text-[11px] text-[var(--text-tertiary)]">Joined {new Date(item.created_at).toLocaleDateString()}</p>
                  </div>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <select className="h-9 rounded-md border border-[var(--border-strong)] bg-[var(--surface)] px-2 text-xs" value={item.role_code} disabled={!canManage || acting === item.membership_id || (item.is_platform_admin && !user.is_platform_admin)} onChange={(event) => void updateMember(item, { role_code: event.target.value })}>
                    {(roles.length ? roles : [{ id: item.role_code, code: item.role_code, name: item.role_name, description: "", permission_codes: [] }]).map((role) => <option key={role.id} value={role.code}>{role.name}</option>)}
                  </select>
                  {item.status === "active" ? <Button size="sm" variant="secondary" disabled={!canManage || acting === item.membership_id || item.user_id === user.id || (item.is_platform_admin && !user.is_platform_admin)} onClick={() => void updateMember(item, { status: "inactive" })}>Deactivate</Button> : <Button size="sm" disabled={!canManage || acting === item.membership_id} onClick={() => void updateMember(item, { status: "active" })}>Reactivate</Button>}
                </div>
              </div>
            ))}
          </div>
        ) : <div className="p-5"><EmptyState icon={<Users size={32} />} title="No workspace members" description="No membership records are available for this workspace." /></div>}
      </Card>

      <Card>
        <CardHeader title="Built-in role policy" description="Permission codes are provisioned consistently for each tenant and enforced by API dependencies." />
        <div className="grid gap-3 p-5 md:grid-cols-2 xl:grid-cols-5">
          {roles.map((role) => <div key={role.id} className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4"><div className="flex items-center justify-between gap-2"><p className="text-sm font-semibold">{role.name}</p><Badge>{role.permission_codes.length} permissions</Badge></div><p className="mt-2 text-xs leading-5 text-[var(--text-secondary)]">{role.description}</p></div>)}
        </div>
      </Card>
    </div>
  );
}
