"use client";

import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import { useParams, useRouter } from "next/navigation";
import { CheckCircle } from "@phosphor-icons/react/CheckCircle";
import { CreditCard } from "@phosphor-icons/react/CreditCard";
import { LockKey } from "@phosphor-icons/react/LockKey";
import { Plus } from "@phosphor-icons/react/Plus";
import { WarningCircle } from "@phosphor-icons/react/WarningCircle";
import { Badge, Button, Card, CardHeader, Input, Notice, Skeleton } from "@ak-world/ui";
import { useAuth } from "../../../../../components/auth/auth-provider";
import { apiFetch } from "../../../../../lib/api-client";
import { moduleLabel } from "../../../../../lib/entitlements";
import type { BillingSummaryRead, RefundRequestRead, SubscriptionPlanRead, WorkspaceSummary } from "../../../../../lib/api-types";

function priceLabel(cents: number | null, cycle: "month" | "year") {
  if (cents == null) return "Pricing to be configured";
  return `${new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" }).format(cents / 100)}/${cycle}`;
}

export default function BillingPage() {
  const params = useParams<{ workspace: string }>();
  const workspace = params.workspace ?? "ak-world";
  const router = useRouter();
  const { user, workspace: workspaceContext, workspaces, refresh } = useAuth();

  const [summary, setSummary] = useState<BillingSummaryRead | null>(null);
  const [plans, setPlans] = useState<SubscriptionPlanRead[]>([]);
  const [refundRequests, setRefundRequests] = useState<RefundRequestRead[]>([]);
  const [refundReason, setRefundReason] = useState("");
  const [loading, setLoading] = useState(true);
  const [acting, setActing] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [onboard, setOnboard] = useState({
    company_name: "",
    slug: "",
    owner_email: "",
    owner_name: "",
    temporary_password: "",
    plan_code: "starter"
  });

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [summaryValue, planValues, refundRows] = await Promise.all([
        apiFetch<BillingSummaryRead>(`/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/billing/summary`),
        apiFetch<SubscriptionPlanRead[]>(`/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/billing/plans`),
        apiFetch<RefundRequestRead[]>(`/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/billing/refund-requests`)
      ]);
      setSummary(summaryValue);
      setPlans(planValues);
      setRefundRequests(refundRows);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to load subscription details.");
    } finally {
      setLoading(false);
    }
  }, [workspace]);

  useEffect(() => {
    void load();
  }, [load]);

  async function assignPlan(planCode: string) {
    setActing(planCode);
    setMessage(null);
    setError(null);
    try {
      const updated = await apiFetch<BillingSummaryRead>(
        `/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/billing/admin/subscription`,
        {
          method: "POST",
          body: JSON.stringify({ plan_code: planCode, status: "active", billing_cycle: "manual" })
        }
      );
      setSummary(updated);
      await refresh();
      setMessage(`Subscription updated to ${updated.plan?.name ?? planCode}.`);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to update the subscription.");
    } finally {
      setActing(null);
    }
  }

  function beginPaypalCheckout() {
    window.location.assign("https://astraai.pro");
  }

  async function cancelSubscription() {
    if (!summary?.subscription?.provider_subscription_id) return;
    if (!window.confirm("Cancel future renewals? This does not automatically refund the current paid period.")) return;
    setActing("cancel-subscription");
    setMessage(null);
    setError(null);
    try {
      await apiFetch(`/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/billing/subscription/paypal/cancel`, {
        method: "POST",
        body: JSON.stringify({ reason: "Customer requested cancellation from billing dashboard" })
      });
      await load();
      setMessage("Future renewal cancelled. No automatic refund was issued; access continues through the verified paid period end.");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to cancel the subscription.");
    } finally {
      setActing(null);
    }
  }

  async function submitRefundRequest() {
    const reason = refundReason.trim();
    if (reason.length < 10) {
      setError("Please explain the refund request in at least 10 characters.");
      return;
    }
    setActing("refund-request");
    setMessage(null);
    setError(null);
    try {
      await apiFetch<RefundRequestRead>(`/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/billing/refund-requests`, {
        method: "POST",
        body: JSON.stringify({ reason })
      });
      setRefundReason("");
      await load();
      setMessage("Refund request submitted for manual owner review. No refund was issued automatically.");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to submit the refund request.");
    } finally {
      setActing(null);
    }
  }

  async function onboardWorkspace(event: FormEvent) {
    event.preventDefault();
    setActing("onboard");
    setMessage(null);
    setError(null);
    try {
      const created = await apiFetch<WorkspaceSummary>("/api/backend/api/v1/workspaces/onboard", {
        method: "POST",
        body: JSON.stringify(onboard)
      });
      await refresh();
      setMessage(`${created.name} created on the ${created.plan_name ?? created.plan_code ?? "selected"} plan.`);
      setOnboard({
        company_name: "",
        slug: "",
        owner_email: "",
        owner_name: "",
        temporary_password: "",
        plan_code: "starter"
      });
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to create the client workspace.");
    } finally {
      setActing(null);
    }
  }

  if (loading) {
    return <div className="space-y-6"><Skeleton className="h-36" /><Skeleton className="h-[420px]" /></div>;
  }

  return (
    <div className="space-y-6">
      <div>
        <div className="flex flex-wrap items-center gap-2">
          <Badge tone="brand">Commercial SaaS</Badge>
          <Badge tone="success">Plan access enforced</Badge>
          <Badge tone={summary?.live_checkout_available ? "success" : "warning"}>PayPal {summary?.live_checkout_available ? "ready" : "pending"}</Badge>
        </div>
        <h1 className="mt-3 text-2xl font-bold tracking-tight md:text-3xl">Plan & Billing</h1>
        <p className="mt-2 max-w-3xl text-sm leading-6 text-[var(--text-secondary)]">
          Review the current workspace subscription, module entitlements and PayPal readiness. Live checkout activates only when approved PayPal credentials, verified webhook configuration and plan IDs are present.
        </p>
      </div>

      {message ? <Notice tone="success" icon={<CheckCircle size={19} />} title="Saved">{message}</Notice> : null}
      {error ? <Notice tone="danger" icon={<WarningCircle size={19} />} title="Action failed">{error}</Notice> : null}

      {user.is_platform_admin ? <Notice tone="info" title="Platform owner access">
        {user.email} is a platform administrator. No customer subscription purchase is required for owner access.
      </Notice> : null}

      <div className="grid gap-4 md:grid-cols-3">
        <Card className="p-5">
          <p className="text-xs font-semibold uppercase tracking-wide text-[var(--text-tertiary)]">Current plan</p>
          <p className="mt-3 text-2xl font-bold">{summary?.plan?.name ?? workspaceContext.plan_name ?? "Unconfigured"}</p>
          <p className="mt-2 text-sm text-[var(--text-secondary)]">Status: {summary?.subscription?.status ?? workspaceContext.subscription_status}</p>
        </Card>
        <Card className="p-5">
          <p className="text-xs font-semibold uppercase tracking-wide text-[var(--text-tertiary)]">Enabled modules</p>
          <p className="mt-3 text-2xl font-bold">{summary?.allowed_modules.filter((item) => !item.endsWith("_api")).length ?? 0}</p>
          <p className="mt-2 text-sm text-[var(--text-secondary)]">Navigation and backend access use the same subscription evidence.</p>
        </Card>
        <Card className="p-5">
          <p className="text-xs font-semibold uppercase tracking-wide text-[var(--text-tertiary)]">Payment provider</p>
          <p className="mt-3 text-2xl font-bold">PayPal</p>
          <p className="mt-2 text-sm text-[var(--text-secondary)]">{summary?.paypal_configured ? "Credentials configured" : "Credentials not configured yet"}</p>
        </Card>
      </div>

      <Card>
        <CardHeader title="Plan usage & limits" description="Usage is calculated from tenant-isolated records. One AI execution currently counts as one commercial AI credit." action={user.is_platform_admin ? <Button size="sm" variant="secondary" onClick={() => router.push(`/app/${encodeURIComponent(workspace)}/platform-admin`)}>Open Platform Admin</Button> : undefined} />
        <div className="grid gap-3 p-5 sm:grid-cols-2 xl:grid-cols-5">
          {[
            ["Users", "users"], ["AI agents", "agents"], ["Integrations", "integrations"], ["AI credits this month", "ai_credits_monthly"], ["Storage (MB)", "storage_mb"]
          ].map(([label, key]) => {
            const used = summary?.quotas.usage[key] ?? 0;
            const limit = summary?.quotas.limits[key] ?? null;
            return <div key={key} className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4"><p className="text-xs text-[var(--text-tertiary)]">{label}</p><p className="mt-2 text-lg font-bold">{used} / {limit ?? "∞"}</p></div>;
          })}
        </div>
      </Card>

      <Card>
        <CardHeader title="Available subscription plans" description="Module access is live. Public pricing remains intentionally unconfigured until AK World approves launch prices." />
        <div className="grid gap-4 p-5 xl:grid-cols-5">
          {plans.map((plan) => {
            const current = summary?.plan?.code === plan.code;
            return (
              <div key={plan.code} className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4">
                <div className="flex items-center justify-between gap-2">
                  <h2 className="font-bold">{plan.name}</h2>
                  {current ? <Badge tone="success">Current</Badge> : null}
                </div>
                <p className="mt-2 min-h-20 text-xs leading-5 text-[var(--text-secondary)]">{plan.description}</p>
                <p className="mt-4 text-sm font-semibold">{priceLabel(plan.monthly_price_cents, "month")}</p>
                <p className="mt-1 text-xs text-[var(--text-tertiary)]">{plan.allowed_modules.filter((item) => !item.endsWith("_api")).length} enabled module surfaces</p>
                {user.is_platform_admin ? (
                  <Button className="mt-4 w-full" variant={current ? "secondary" : undefined} disabled={current || acting === plan.code} onClick={() => void assignPlan(plan.code)}>
                    {acting === plan.code ? "Updating..." : current ? "Current plan" : "Assign for testing"}
                  </Button>
                ) : (
                  <Button
                    className="mt-4 w-full"
                    disabled={!summary?.live_checkout_available || acting === `paypal-${plan.code}-monthly`}
                    onClick={() => beginPaypalCheckout()}
                  >
                    {summary?.live_checkout_available ? "Open secure checkout" : "PayPal setup pending"}
                  </Button>
                )}
              </div>
            );
          })}
        </div>
      </Card>

      <Card>
        <CardHeader title="Cancellation & refund policy" description="Cancellation and refund are separate actions." />
        <div className="grid gap-5 p-5 lg:grid-cols-2">
          <div className="space-y-3 text-sm leading-6 text-[var(--text-secondary)]">
            <p><strong className="text-[var(--text-primary)]">Cancel renewal:</strong> future automatic charges stop. The payment already made is not automatically returned, and verified access continues through the paid period end.</p>
            <Button
              variant="secondary"
              disabled={!summary?.subscription?.provider_subscription_id || summary?.subscription?.cancel_at_period_end || acting === "cancel-subscription"}
              onClick={() => void cancelSubscription()}
            >
              {summary?.subscription?.cancel_at_period_end ? "Renewal already cancelled" : acting === "cancel-subscription" ? "Cancelling..." : "Cancel future renewal"}
            </Button>
            {summary?.subscription?.current_period_end ? <p className="text-xs text-[var(--text-tertiary)]">Paid access period ends: {new Date(summary.subscription.current_period_end).toLocaleString()}</p> : null}
          </div>
          <div className="space-y-3">
            <p className="text-sm leading-6 text-[var(--text-secondary)]"><strong className="text-[var(--text-primary)]">Request refund:</strong> the platform owner reviews the request before any full refund is sent through PayPal.</p>
            <textarea
              className="min-h-28 w-full rounded-[var(--radius-md)] border border-[var(--border-strong)] bg-[var(--surface)] p-3 text-sm"
              placeholder="Explain why you are requesting a refund"
              value={refundReason}
              maxLength={1000}
              onChange={(event) => setRefundReason(event.target.value)}
            />
            <Button disabled={acting === "refund-request"} onClick={() => void submitRefundRequest()}>
              {acting === "refund-request" ? "Submitting..." : "Submit refund request"}
            </Button>
          </div>
        </div>
        <div className="border-t border-[var(--border-subtle)]">
          {refundRequests.length ? refundRequests.map((item) => <div key={item.id} className="flex flex-col gap-2 border-b border-[var(--border-subtle)] p-4 text-sm last:border-b-0 md:flex-row md:items-center md:justify-between">
            <div><p className="font-semibold">{new Intl.NumberFormat("en-US", { style: "currency", currency: item.currency }).format(item.amount_cents / 100)} refund request</p><p className="text-xs text-[var(--text-secondary)]">{item.reason}</p>{item.owner_note ? <p className="mt-1 text-xs text-[var(--text-tertiary)]">Owner note: {item.owner_note}</p> : null}</div>
            <Badge tone={item.status === "approved" ? "success" : item.status === "rejected" || item.status === "failed" ? "danger" : "warning"}>{item.status}</Badge>
          </div>) : <p className="p-4 text-sm text-[var(--text-secondary)]">No refund requests submitted.</p>}
        </div>
      </Card>

      <div className="grid gap-6 xl:grid-cols-[1.4fr_1fr]">
        <Card>
          <CardHeader title="Current module access" description="These module keys are returned by the backend subscription entitlement service." />
          <div className="flex flex-wrap gap-2 p-5">
            {(summary?.allowed_modules ?? []).filter((item) => !item.endsWith("_api")).map((item) => (
              <Badge key={item} tone="info">{moduleLabel(item)}</Badge>
            ))}
          </div>
        </Card>

        <Card>
          <CardHeader title="PayPal activation boundary" description="Payment credentials are not required for this development batch." />
          <div className="space-y-3 p-5 text-sm leading-6 text-[var(--text-secondary)]">
            <div className="flex items-start gap-3"><CreditCard size={19} className="mt-1 shrink-0" /><p>Environment: {summary?.paypal_environment ?? "sandbox"}</p></div>
            <div className="flex items-start gap-3"><LockKey size={19} className="mt-1 shrink-0" /><p>Live checkout: {summary?.live_checkout_available ? "available" : "disabled until credentials, webhook verification and PayPal plan IDs are configured"}</p></div>
          </div>
        </Card>
      </div>

      {user.is_platform_admin ? (
        <Card>
          <CardHeader title="Create client workspace" description="Platform-admin onboarding foundation for a separate tenant, owner account and subscription plan." action={<Badge tone="warning">Manual activation until PayPal goes live</Badge>} />
          <form onSubmit={onboardWorkspace} className="grid gap-4 p-5 md:grid-cols-2 xl:grid-cols-3">
            <label className="text-xs font-semibold">Company name<Input className="mt-2" value={onboard.company_name} onChange={(event) => setOnboard((current) => ({ ...current, company_name: event.target.value }))} required /></label>
            <label className="text-xs font-semibold">Workspace slug<Input className="mt-2" value={onboard.slug} onChange={(event) => setOnboard((current) => ({ ...current, slug: event.target.value.toLowerCase().replace(/[^a-z0-9-]/g, "") }))} placeholder="example-company" required /></label>
            <label className="text-xs font-semibold">Owner name<Input className="mt-2" value={onboard.owner_name} onChange={(event) => setOnboard((current) => ({ ...current, owner_name: event.target.value }))} required /></label>
            <label className="text-xs font-semibold">Owner email<Input className="mt-2" type="email" value={onboard.owner_email} onChange={(event) => setOnboard((current) => ({ ...current, owner_email: event.target.value }))} required /></label>
            <label className="text-xs font-semibold">Temporary password<Input className="mt-2" type="password" minLength={12} value={onboard.temporary_password} onChange={(event) => setOnboard((current) => ({ ...current, temporary_password: event.target.value }))} required /></label>
            <label className="text-xs font-semibold">Plan
              <select className="mt-2 h-10 w-full rounded-[var(--radius-md)] border border-[var(--border-strong)] bg-[var(--surface)] px-3 text-sm" value={onboard.plan_code} onChange={(event) => setOnboard((current) => ({ ...current, plan_code: event.target.value }))}>
                {plans.map((plan) => <option key={plan.code} value={plan.code}>{plan.name}</option>)}
              </select>
            </label>
            <div className="md:col-span-2 xl:col-span-3">
              <Button type="submit" disabled={acting === "onboard"}><Plus size={16} /> {acting === "onboard" ? "Creating workspace..." : "Create client workspace"}</Button>
            </div>
          </form>
        </Card>
      ) : null}

      {user.is_platform_admin ? (
        <Card>
          <CardHeader
            title="Client workspace management"
            description="Switch between tenant-isolated client workspaces and review each workspace plan without mixing company data."
            action={<Badge tone="info">{workspaces.length} accessible workspaces</Badge>}
          />
          <div className="divide-y divide-[var(--border-subtle)]">
            {workspaces.map((item) => (
              <div key={item.id} className="flex flex-col gap-3 p-5 md:flex-row md:items-center md:justify-between">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <p className="text-sm font-bold">{item.name}</p>
                    {item.slug === "ak-world" ? <Badge tone="brand">Internal company</Badge> : <Badge>Client tenant</Badge>}
                    <Badge tone={item.subscription_status === "active" ? "success" : "warning"}>{item.subscription_status}</Badge>
                  </div>
                  <p className="mt-1 text-xs text-[var(--text-secondary)]">
                    {item.tenant_number} · {item.plan_name ?? "Unconfigured plan"} · {item.allowed_modules.filter((key) => !key.endsWith("_api")).length} module surfaces
                  </p>
                </div>
                <Button
                  size="sm"
                  variant={item.slug === workspace ? "secondary" : undefined}
                  disabled={item.slug === workspace}
                  onClick={() => router.push(`/app/${encodeURIComponent(item.slug)}/home`)}
                >
                  {item.slug === workspace ? "Current workspace" : "Open workspace"}
                </Button>
              </div>
            ))}
          </div>
        </Card>
      ) : null}

      <Card>
        <CardHeader title="Commercial safety boundary" description="This batch activates plan-aware access and onboarding foundations without fabricating payment success." />
        <div className="p-5 text-sm leading-6 text-[var(--text-secondary)]">
          Subscription lifecycle states, quota evidence and the provider-event ledger are active. The server-side PayPal checkout and verified webhook flow are wired but remain configuration-gated; no payment-driven entitlement change occurs before a verified provider event is processed.
        </div>
      </Card>
    </div>
  );
}
