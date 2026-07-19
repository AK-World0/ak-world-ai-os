"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { Badge, Button, Card, CardHeader, Notice, Skeleton } from "@ak-world/ui";
import { useAuth } from "../../../../../components/auth/auth-provider";
import { apiFetch } from "../../../../../lib/api-client";
import type { PlatformTenantRead, SubscriptionEventRead, SubscriptionPlanRead } from "../../../../../lib/api-types";

const statuses = ["trialing", "active", "past_due", "suspended", "cancelled"] as const;

export default function PlatformAdminPage() {
  const params = useParams<{ workspace: string }>();
  const workspace = params.workspace ?? "ak-world";
  const router = useRouter();
  const { user, refresh } = useAuth();
  const [tenants, setTenants] = useState<PlatformTenantRead[]>([]);
  const [plans, setPlans] = useState<SubscriptionPlanRead[]>([]);
  const [events, setEvents] = useState<SubscriptionEventRead[]>([]);
  const [loading, setLoading] = useState(true);
  const [acting, setActing] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const base = `/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/billing`;
  const load = useCallback(async () => {
    setLoading(true); setError(null);
    try {
      const [tenantRows, planRows, eventRows] = await Promise.all([
        apiFetch<PlatformTenantRead[]>(`${base}/admin/tenants`),
        apiFetch<SubscriptionPlanRead[]>(`${base}/plans`),
        apiFetch<SubscriptionEventRead[]>(`${base}/admin/events?limit=25`)
      ]);
      setTenants(tenantRows); setPlans(planRows); setEvents(eventRows);
    } catch (caught) { setError(caught instanceof Error ? caught.message : "Unable to load platform control plane."); }
    finally { setLoading(false); }
  }, [base]);

  useEffect(() => { void load(); }, [load]);
  const clientCount = useMemo(() => tenants.filter((item) => item.slug !== "ak-world").length, [tenants]);

  async function updateTenant(item: PlatformTenantRead, planCode: string, status: string) {
    setActing(item.id); setMessage(null); setError(null);
    try {
      await apiFetch<PlatformTenantRead>(`${base}/admin/tenants/${item.id}/subscription`, {
        method: "POST", body: JSON.stringify({ plan_code: planCode, status, billing_cycle: item.billing_cycle ?? "manual", cancel_at_period_end: item.cancel_at_period_end, note: "Platform control plane update" })
      });
      await Promise.all([load(), refresh()]);
      setMessage(`${item.name} subscription updated.`);
    } catch (caught) { setError(caught instanceof Error ? caught.message : "Unable to update client subscription."); }
    finally { setActing(null); }
  }

  if (!user.is_platform_admin) return <Notice tone="danger" title="Platform administrator access required">This control plane is restricted to the AK World platform owner.</Notice>;
  if (loading) return <div className="space-y-6"><Skeleton className="h-36" /><Skeleton className="h-[520px]" /></div>;

  return <div className="space-y-6">
    <div><div className="flex flex-wrap gap-2"><Badge tone="brand">Platform Admin</Badge><Badge tone="success">Tenant isolation active</Badge><Badge tone="warning">PayPal verification pending</Badge></div><h1 className="mt-3 text-2xl font-bold md:text-3xl">Client SaaS Control Plane</h1><p className="mt-2 max-w-3xl text-sm leading-6 text-[var(--text-secondary)]">Manage client workspaces, plans, subscription states and quota evidence from one owner-only control plane. Live PayPal events remain disabled until signature verification is connected.</p></div>
    {message ? <Notice tone="success" title="Saved">{message}</Notice> : null}
    {error ? <Notice tone="danger" title="Action failed">{error}</Notice> : null}
    <div className="grid gap-4 md:grid-cols-4"><Card className="p-5"><p className="text-xs uppercase text-[var(--text-tertiary)]">Client tenants</p><p className="mt-2 text-2xl font-bold">{clientCount}</p></Card><Card className="p-5"><p className="text-xs uppercase text-[var(--text-tertiary)]">Total workspaces</p><p className="mt-2 text-2xl font-bold">{tenants.length}</p></Card><Card className="p-5"><p className="text-xs uppercase text-[var(--text-tertiary)]">Active subscriptions</p><p className="mt-2 text-2xl font-bold">{tenants.filter((item) => item.subscription_status === "active").length}</p></Card><Card className="p-5"><p className="text-xs uppercase text-[var(--text-tertiary)]">Lifecycle events</p><p className="mt-2 text-2xl font-bold">{events.length}</p></Card></div>
    <Card><CardHeader title="Client workspace management" description="Plan and subscription changes are backend-enforced. Suspended and cancelled tenants retain only safe fallback modules." /><div className="divide-y divide-[var(--border-subtle)]">{tenants.map((item) => <div key={item.id} className="p-5"><div className="flex flex-col gap-4 xl:flex-row xl:items-start xl:justify-between"><div><div className="flex flex-wrap items-center gap-2"><p className="font-bold">{item.name}</p>{item.slug === "ak-world" ? <Badge tone="brand">Internal</Badge> : <Badge>Client</Badge>}<Badge tone={item.subscription_status === "active" ? "success" : "warning"}>{item.subscription_status}</Badge></div><p className="mt-1 text-xs text-[var(--text-secondary)]">{item.tenant_number} · {item.owner_email ?? "No owner email"} · {item.allowed_module_count} module surfaces</p><p className="mt-2 text-xs text-[var(--text-tertiary)]">Users {item.quotas.usage.users}/{item.quotas.limits.users ?? "∞"} · Agents {item.quotas.usage.agents}/{item.quotas.limits.agents ?? "∞"} · Integrations {item.quotas.usage.integrations}/{item.quotas.limits.integrations ?? "∞"} · AI credits {item.quotas.usage.ai_credits_monthly}/{item.quotas.limits.ai_credits_monthly ?? "∞"}</p></div><div className="flex flex-wrap gap-2"><select className="h-9 rounded-md border border-[var(--border-strong)] bg-[var(--surface)] px-2 text-xs" value={item.plan_code ?? "starter"} onChange={(event) => void updateTenant(item, event.target.value, item.subscription_status)} disabled={acting === item.id}>{plans.map((plan) => <option key={plan.code} value={plan.code}>{plan.name}</option>)}</select><select className="h-9 rounded-md border border-[var(--border-strong)] bg-[var(--surface)] px-2 text-xs" value={item.subscription_status} onChange={(event) => void updateTenant(item, item.plan_code ?? "starter", event.target.value)} disabled={acting === item.id}>{statuses.map((value) => <option key={value} value={value}>{value}</option>)}</select><Button size="sm" variant="secondary" onClick={() => router.push(`/app/${encodeURIComponent(item.slug)}/home`)}>Open workspace</Button></div></div></div>)}</div></Card>
    <Card><CardHeader title="Subscription lifecycle event ledger" description="Idempotent provider-event evidence is ready. Real PayPal webhooks will use this ledger only after verified webhook signatures are implemented." /><div className="divide-y divide-[var(--border-subtle)]">{events.length ? events.map((event) => <div key={event.id} className="flex flex-col gap-1 p-4 text-xs md:flex-row md:items-center md:justify-between"><div><span className="font-semibold">{event.event_type}</span><span className="ml-2 text-[var(--text-tertiary)]">{event.provider}</span></div><div className="flex gap-2"><Badge>{event.processing_status}</Badge><span className="text-[var(--text-tertiary)]">{new Date(event.created_at).toLocaleString()}</span></div></div>) : <p className="p-5 text-sm text-[var(--text-secondary)]">No lifecycle events recorded yet.</p>}</div></Card>
    <Notice tone="info" title="Payment boundary">PayPal checkout, renewals and webhook-driven activation are not presented as live until credentials, PayPal plan IDs and signature verification are configured. The lifecycle engine and event ledger are ready for that provider adapter.</Notice>
  </div>;
}
