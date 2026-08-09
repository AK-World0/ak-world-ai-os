"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { Badge, Button, Card, CardHeader, Notice, Skeleton } from "@ak-world/ui";
import { useAuth } from "../../../../../components/auth/auth-provider";
import { apiFetch } from "../../../../../lib/api-client";
import type {
  CommercialFraudRiskRead,
  CommercialOverviewRead,
  CommercialPaymentTransactionRead,
  CommercialPlanControlRead,
  CommercialProviderControlRead,
  CommercialProviderModelDiscoveryRead,
  CommercialRoutingControlRead,
  CommercialRuntimeRead,
  CommercialSystemHealthRead,
  CommercialPayPalBootstrapRead,
  CommercialSecretStateRead,
  CommercialSettlementRead,
  LiveAcceptanceRead,
  OwnerAccountRead,
  PlatformTenantRead,
  RefundRequestRead,
  SubscriptionEventRead,
  SubscriptionPlanRead
} from "../../../../../lib/api-types";

type Tab = "overview" | "billing" | "providers" | "security" | "customers" | "health";
type SecretDrafts = Record<string, string>;

const tenantStatuses = ["trialing", "active", "past_due", "suspended", "cancelled"] as const;
const paidPrimaryOptions = ["agentrouter", "nara", "bluesminds", "openai", "anthropic", "google", "groq", "cloudflare", "openrouter", "internal"];
const inputClass =
  "h-10 w-full rounded-md border border-[var(--border-strong)] bg-[var(--surface)] px-3 text-sm text-[var(--text-primary)] outline-none focus:border-[var(--ak-brand-500)]";
const checkboxClass = "h-4 w-4 rounded border-[var(--border-strong)]";
const commercialPlanCodes = new Set(["astra_free", "astra_pro", "astra_max", "astra_business_os"]);

function money(cents: number, currency = "USD") {
  return new Intl.NumberFormat("en-US", { style: "currency", currency }).format(cents / 100);
}

function dateLabel(value: string | null) {
  if (!value) return "Never";
  return new Date(value).toLocaleString();
}

function statusTone(value: string): "neutral" | "brand" | "success" | "warning" | "danger" | "info" {
  const normalized = value.toLowerCase();
  if (["active", "passed", "approved", "confirmed", "ready", "completed"].includes(normalized)) return "success";
  if (["failed", "blocked", "reversed", "disputed", "danger"].includes(normalized)) return "danger";
  if (["pending", "review_required", "past_due", "suspended", "untested"].includes(normalized)) return "warning";
  if (["sandbox", "info"].includes(normalized)) return "info";
  return "neutral";
}

function MetricCard({ label, value, note }: { label: string; value: string; note?: string }) {
  return <Card className="p-5">
    <p className="text-xs font-semibold uppercase tracking-wide text-[var(--text-tertiary)]">{label}</p>
    <p className="mt-2 text-2xl font-bold text-[var(--text-primary)]">{value}</p>
    {note ? <p className="mt-1 text-xs text-[var(--text-secondary)]">{note}</p> : null}
  </Card>;
}

function SectionTabs({ tab, onChange }: { tab: Tab; onChange: (value: Tab) => void }) {
  const tabs: Array<[Tab, string]> = [
    ["overview", "Overview"],
    ["billing", "Plans & Billing"],
    ["providers", "AI Providers"],
    ["security", "Security & Fraud"],
    ["customers", "Customers"],
    ["health", "System Health"]
  ];
  return <div className="flex flex-wrap gap-2">
    {tabs.map(([value, label]) => <Button
      key={value}
      size="sm"
      variant={tab === value ? "primary" : "secondary"}
      onClick={() => onChange(value)}
    >{label}</Button>)}
  </div>;
}

export default function PlatformAdminPage() {
  const params = useParams<{ workspace: string }>();
  const workspace = params.workspace ?? "ak-world";
  const router = useRouter();
  const { user, refresh } = useAuth();

  const billingBase = `/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/billing`;
  const commercialBase = `/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/commercial-admin`;

  const [tab, setTab] = useState<Tab>("overview");
  const [overview, setOverview] = useState<CommercialOverviewRead | null>(null);
  const [runtime, setRuntime] = useState<CommercialRuntimeRead | null>(null);
  const [plans, setPlans] = useState<CommercialPlanControlRead[]>([]);
  const [catalogPlans, setCatalogPlans] = useState<SubscriptionPlanRead[]>([]);
  const [providers, setProviders] = useState<CommercialProviderControlRead[]>([]);
  const [routing, setRouting] = useState<CommercialRoutingControlRead | null>(null);
  const [secrets, setSecrets] = useState<CommercialSecretStateRead[]>([]);
  const [transactions, setTransactions] = useState<CommercialPaymentTransactionRead[]>([]);
  const [settlements, setSettlements] = useState<CommercialSettlementRead[]>([]);
  const [risks, setRisks] = useState<CommercialFraudRiskRead[]>([]);
  const [tenants, setTenants] = useState<PlatformTenantRead[]>([]);
  const [events, setEvents] = useState<SubscriptionEventRead[]>([]);
  const [health, setHealth] = useState<CommercialSystemHealthRead | null>(null);
  const [ownerAccount, setOwnerAccount] = useState<OwnerAccountRead | null>(null);
  const [refundRequests, setRefundRequests] = useState<RefundRequestRead[]>([]);
  const [liveAcceptance, setLiveAcceptance] = useState<LiveAcceptanceRead | null>(null);
  const [loading, setLoading] = useState(true);
  const [acting, setActing] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [secretDrafts, setSecretDrafts] = useState<SecretDrafts>({});
  const [paypalPlanDrafts, setPaypalPlanDrafts] = useState<Record<string, { product: string; monthly: string; annual: string }>>({});
  const [settlementAmount, setSettlementAmount] = useState("");
  const [settlementReference, setSettlementReference] = useState("");
  const [settlementNote, setSettlementNote] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [
        overviewRow,
        runtimeRow,
        planRows,
        catalogRows,
        providerRows,
        routingRow,
        secretRows,
        transactionRows,
        settlementRows,
        riskRows,
        tenantRows,
        eventRows,
        healthRow,
        ownerAccountRow,
        refundRequestRows,
        liveAcceptanceRow
      ] = await Promise.all([
        apiFetch<CommercialOverviewRead>(`${commercialBase}/overview`),
        apiFetch<CommercialRuntimeRead>(`${commercialBase}/runtime`),
        apiFetch<CommercialPlanControlRead[]>(`${commercialBase}/plans`),
        apiFetch<SubscriptionPlanRead[]>(`${billingBase}/plans`),
        apiFetch<CommercialProviderControlRead[]>(`${commercialBase}/providers`),
        apiFetch<CommercialRoutingControlRead>(`${commercialBase}/routing`),
        apiFetch<CommercialSecretStateRead[]>(`${commercialBase}/secrets`),
        apiFetch<CommercialPaymentTransactionRead[]>(`${commercialBase}/transactions?limit=100`),
        apiFetch<CommercialSettlementRead[]>(`${commercialBase}/settlements`),
        apiFetch<CommercialFraudRiskRead[]>(`${commercialBase}/risks?limit=100`),
        apiFetch<PlatformTenantRead[]>(`${billingBase}/admin/tenants`),
        apiFetch<SubscriptionEventRead[]>(`${billingBase}/admin/events?limit=50`),
        apiFetch<CommercialSystemHealthRead>(`${commercialBase}/health`),
        apiFetch<OwnerAccountRead>(`${commercialBase}/owner-account`),
        apiFetch<RefundRequestRead[]>(`${commercialBase}/refund-requests?limit=100`),
        apiFetch<LiveAcceptanceRead>(`${commercialBase}/paypal/live-acceptance`)
      ]);
      setOverview(overviewRow);
      setRuntime(runtimeRow);
      setPlans(planRows);
      setCatalogPlans(catalogRows);
      setProviders(providerRows);
      setRouting(routingRow);
      setSecrets(secretRows);
      setTransactions(transactionRows);
      setSettlements(settlementRows);
      setRisks(riskRows);
      setTenants(tenantRows);
      setEvents(eventRows);
      setHealth(healthRow);
      setOwnerAccount(ownerAccountRow);
      setRefundRequests(refundRequestRows);
      setLiveAcceptance(liveAcceptanceRow);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to load the owner control center.");
    } finally {
      setLoading(false);
    }
  }, [billingBase, commercialBase]);

  useEffect(() => { void load(); }, [load]);

  const clientCount = useMemo(() => tenants.filter((item) => item.slug !== "ak-world").length, [tenants]);
  const commercialPlans = useMemo(() => plans.filter((item) => commercialPlanCodes.has(item.code)), [plans]);

  async function perform(key: string, action: () => Promise<void>, success: string) {
    setActing(key);
    setMessage(null);
    setError(null);
    try {
      await action();
      await load();
      setMessage(success);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Action failed.");
    } finally {
      setActing(null);
    }
  }

  async function saveRuntime() {
    if (!runtime) return;
    await perform("runtime", async () => {
      await apiFetch<CommercialRuntimeRead>(`${commercialBase}/runtime`, {
        method: "PUT",
        body: JSON.stringify(runtime)
      });
    }, "Commercial runtime settings saved.");
  }

  async function savePlan(plan: CommercialPlanControlRead) {
    await perform(`plan:${plan.code}`, async () => {
      await apiFetch(`${commercialBase}/plans/${encodeURIComponent(plan.code)}`, {
        method: "PUT",
        body: JSON.stringify({
          monthly_price_cents: plan.monthly_price_cents ?? 0,
          annual_price_cents: plan.annual_price_cents,
          ai_credits_monthly: plan.ai_credits_monthly,
          user_limit: plan.user_limit,
          agent_limit: plan.agent_limit,
          integration_limit: plan.integration_limit,
          storage_mb: plan.storage_mb,
          is_public: plan.is_public,
          status: plan.status,
          target_all_in_cost_cents: plan.target_all_in_cost_cents,
          target_ai_cost_cents: plan.target_ai_cost_cents,
          target_margin_bps: plan.target_margin_bps
        })
      });
    }, `${plan.name} pricing and limits saved.`);
  }

  async function savePayPalPlan(plan: CommercialPlanControlRead) {
    const draft = paypalPlanDrafts[plan.code] ?? { product: "", monthly: "", annual: "" };
    await perform(`paypal-plan:${plan.code}`, async () => {
      await apiFetch(`${commercialBase}/plans/${encodeURIComponent(plan.code)}/paypal`, {
        method: "PUT",
        body: JSON.stringify({ product_id: draft.product, monthly_plan_id: draft.monthly, annual_plan_id: draft.annual })
      });
    }, `${plan.name} PayPal plan IDs saved securely.`);
  }

  async function bootstrapPayPal() {
    if (!runtime) return;
    const environment = runtime.paypal_environment;
    const confirmed = window.confirm(
      `Set up and repair PayPal ${environment}: verify OAuth, normalize the webhook, and create/reuse all three monthly products and plans?`
    );
    if (!confirmed) return;
    await perform(`paypal-bootstrap:${environment}`, async () => {
      const result = await apiFetch<CommercialPayPalBootstrapRead>(
        `${commercialBase}/paypal/${environment}/bootstrap`,
        { method: "POST" }
      );
      setMessage(result.message);
    }, `PayPal ${environment} webhook, products and monthly plans are ready.`);
  }

  async function saveProvider(provider: CommercialProviderControlRead) {
    await perform(`provider:${provider.provider_key}`, async () => {
      await apiFetch(`${commercialBase}/providers/${encodeURIComponent(provider.provider_key)}`, {
        method: "PUT",
        body: JSON.stringify({
          enabled: provider.owner_enabled,
          model_key: provider.model_key ?? "not-configured",
          api_base_url: provider.api_base_url ?? "https://api.example.invalid",
          context_window: provider.context_window,
          max_output_tokens: provider.max_output_tokens,
          input_cost_microusd_per_1k: provider.input_cost_microusd_per_1k,
          output_cost_microusd_per_1k: provider.output_cost_microusd_per_1k
        })
      });
    }, `${provider.display_name} settings saved.`);
  }

  async function testProvider(provider: CommercialProviderControlRead) {
    await perform(`provider-test:${provider.provider_key}`, async () => {
      await apiFetch(`${commercialBase}/providers/${encodeURIComponent(provider.provider_key)}/test`, { method: "POST" });
    }, `${provider.display_name} connection test completed.`);
  }

  async function discoverProviderModels(provider: CommercialProviderControlRead) {
    await perform(`provider-models:${provider.provider_key}`, async () => {
      const result = await apiFetch<CommercialProviderModelDiscoveryRead>(
        `${commercialBase}/providers/${encodeURIComponent(provider.provider_key)}/discover-models`,
        { method: "POST" }
      );
      if (!result.ok) throw new Error(result.message);
    }, `${provider.display_name} model discovery completed.`);
  }

  async function saveRouting() {
    if (!routing) return;
    await perform("routing", async () => {
      await apiFetch(`${commercialBase}/routing`, {
        method: "PUT",
        body: JSON.stringify(routing)
      });
    }, "Provider routing saved.");
  }

  async function saveSecret(item: CommercialSecretStateRead) {
    const draftKey = `${item.scope}/${item.key}`;
    const value = (secretDrafts[draftKey] ?? "").trim();
    if (!value) {
      setError("Enter a new value before rotating this secret.");
      return;
    }
    const kind =
      item.key.includes("secret") ? "client_secret"
        : item.key.includes("client_id") || item.key === "client_id" ? "client_id"
          : item.key.includes("webhook") ? "webhook_id"
            : item.key.includes("merchant") ? "merchant_id"
              : item.key.includes("account") ? "account_id"
                : item.key.includes("site") ? "site_key"
                  : item.key.includes("token") ? "api_token"
                    : "api_key";
    await perform(`secret:${draftKey}`, async () => {
      await apiFetch(`${commercialBase}/secrets/${encodeURIComponent(item.scope)}/${encodeURIComponent(item.key)}`, {
        method: "PUT",
        body: JSON.stringify({ value, kind })
      });
      setSecretDrafts((current) => ({ ...current, [draftKey]: "" }));
    }, `${item.scope} ${item.key} rotated. Existing plaintext was never returned.`);
  }

  async function testSecretScope(scope: string) {
    await perform(`secret-test:${scope}`, async () => {
      await apiFetch(`${commercialBase}/secrets/${encodeURIComponent(scope)}/test`, { method: "POST" });
    }, `${scope} configuration test completed.`);
  }

  async function addSettlement() {
    const cents = Math.round(Number(settlementAmount) * 100);
    if (!Number.isFinite(cents) || cents <= 0 || settlementReference.trim().length < 3) {
      setError("Enter a valid settlement amount and transfer reference.");
      return;
    }
    await perform("settlement", async () => {
      await apiFetch(`${commercialBase}/settlements`, {
        method: "POST",
        body: JSON.stringify({
          amount_cents: cents,
          currency: runtime?.paypal_settlement_currency ?? "USD",
          transfer_reference: settlementReference.trim(),
          transferred_at: new Date().toISOString(),
          note: settlementNote.trim()
        })
      });
      setSettlementAmount("");
      setSettlementReference("");
      setSettlementNote("");
    }, "Friend-to-AK World settlement recorded.");
  }

  async function reviewRisk(item: CommercialFraudRiskRead, status: "approved" | "confirmed" | "dismissed" | "resolved", activate = false) {
    const note = window.prompt("Owner review note:", status === "approved" ? "Verified payment reviewed by platform owner" : "Reviewed by platform owner");
    if (!note || note.trim().length < 3) return;
    await perform(`risk:${item.id}`, async () => {
      await apiFetch(`${commercialBase}/risks/${item.id}/review`, {
        method: "POST",
        body: JSON.stringify({ status, note: note.trim(), activate_subscription: activate })
      });
    }, "Fraud-risk review saved.");
  }

  async function verifySandboxAcceptance() {
    await perform("live-acceptance", async () => {
      await apiFetch<LiveAcceptanceRead>(`${commercialBase}/paypal/live-acceptance`, { method: "POST" });
    }, "Verified Sandbox buyer payment found. PayPal Live switch is now unlocked for controlled activation.");
  }

  async function reviewRefund(item: RefundRequestRead, decision: "approve" | "reject") {
    const actionLabel = decision === "approve" ? "approve and issue the full PayPal refund" : "reject this refund request";
    if (!window.confirm(`Are you sure you want to ${actionLabel}?`)) return;
    const defaultNote = decision === "approve" ? "Reviewed and approved by AK World platform owner" : "Reviewed and rejected by AK World platform owner";
    const note = window.prompt("Owner review note:", defaultNote);
    if (!note || note.trim().length < 3) return;
    await perform(`refund:${item.id}`, async () => {
      await apiFetch<RefundRequestRead>(`${commercialBase}/refund-requests/${item.id}/review`, {
        method: "POST",
        body: JSON.stringify({ decision, note: note.trim() })
      });
    }, decision === "approve" ? "Full PayPal refund issued and paid access suspended." : "Refund request rejected.");
  }

  async function updateTenant(item: PlatformTenantRead, planCode: string, status: string) {
    await perform(`tenant:${item.id}`, async () => {
      await apiFetch<PlatformTenantRead>(`${billingBase}/admin/tenants/${item.id}/subscription`, {
        method: "POST",
        body: JSON.stringify({
          plan_code: planCode,
          status,
          billing_cycle: item.billing_cycle ?? "manual",
          cancel_at_period_end: item.cancel_at_period_end,
          note: "Platform control center update"
        })
      });
      await refresh();
    }, `${item.name} subscription updated.`);
  }

  if (!user.is_platform_admin) {
    return <Notice tone="danger" title="Platform administrator access required">
      This owner control center is restricted to the AK World platform owner.
    </Notice>;
  }
  if (loading) {
    return <div className="space-y-6"><Skeleton className="h-40" /><Skeleton className="h-[620px]" /></div>;
  }

  return <div className="space-y-6">
    <div>
      <div className="flex flex-wrap gap-2">
        <Badge tone="brand">Owner Control Center</Badge>
        <Badge tone={overview?.readiness.paypal_ready ? "success" : "warning"}>
          PayPal {overview?.readiness.paypal_environment ?? "sandbox"} {overview?.readiness.paypal_ready ? "ready" : "attention"}
        </Badge>
        <Badge tone={overview?.readiness.google_auth_configured ? "success" : "warning"}>
          Google {overview?.readiness.google_auth_configured ? "configured" : "pending"}
        </Badge>
        <Badge tone={overview?.readiness.turnstile_configured ? "success" : "warning"}>
          Turnstile {overview?.readiness.turnstile_configured ? "configured" : "pending"}
        </Badge>
      </div>
      <h1 className="mt-3 text-2xl font-bold md:text-3xl">AK World Commercial & AI Operations</h1>
      <p className="mt-2 max-w-4xl text-sm leading-6 text-[var(--text-secondary)]">
        Manage pricing, PayPal subscriptions, AI providers, encrypted credentials, fraud reviews, customer access,
        revenue, provider cost, profit and the amount still owed from the UAE merchant account.
      </p>
    </div>

    {message ? <Notice tone="success" title="Saved">{message}</Notice> : null}
    {error ? <Notice tone="danger" title="Action failed">{error}</Notice> : null}
    <SectionTabs tab={tab} onChange={setTab} />

    {tab === "overview" && overview ? <>
      <Card>
        <CardHeader title="Platform owner access" description="Owner authorization is independent from customer subscriptions." />
        <div className="grid gap-4 p-5 md:grid-cols-2 xl:grid-cols-4">
          <div><p className="text-xs uppercase text-[var(--text-tertiary)]">Owner email</p><p className="mt-1 font-bold">{ownerAccount?.email ?? "Not found"}</p></div>
          <div><p className="text-xs uppercase text-[var(--text-tertiary)]">Admin status</p><Badge tone={ownerAccount?.is_platform_admin ? "success" : "danger"}>{ownerAccount?.is_platform_admin ? "Full platform admin" : "Attention"}</Badge></div>
          <div><p className="text-xs uppercase text-[var(--text-tertiary)]">Astra owner plan</p><p className="mt-1 font-bold">{ownerAccount?.astra_plan_code ?? "Missing"}</p></div>
          <div><p className="text-xs uppercase text-[var(--text-tertiary)]">Subscription purchase</p><Badge tone={ownerAccount && !ownerAccount.subscription_purchase_required ? "success" : "danger"}>{ownerAccount && !ownerAccount.subscription_purchase_required ? "Not required" : "Attention"}</Badge></div>
        </div>
        <div className="border-t border-[var(--border-subtle)] p-4">
          <Badge tone={ownerAccount?.access_status === "ready" ? "success" : "warning"}>{ownerAccount?.access_status === "ready" ? "Owner access ready" : "Owner access needs attention"}</Badge>
          <span className="ml-2 text-xs text-[var(--text-secondary)]">Internal plan: {ownerAccount?.internal_workspace_plan ?? "missing"} · Astra workspace: {ownerAccount?.astra_workspace_slug ?? "missing"}</span>
        </div>
      </Card>

      <Card>
        <CardHeader title="PayPal Live safety lock" description="Live cannot be selected until the system finds a real fake-money Sandbox buyer approval followed by a verified completed-payment webhook." action={<Button size="sm" variant="secondary" onClick={() => void verifySandboxAcceptance()} disabled={Boolean(liveAcceptance?.unlocked) || acting === "live-acceptance"}>{liveAcceptance?.unlocked ? "Live unlocked" : acting === "live-acceptance" ? "Checking..." : "Verify Sandbox acceptance"}</Button>} />
        <div className="flex flex-col gap-2 p-5 text-sm text-[var(--text-secondary)] md:flex-row md:items-center md:justify-between">
          <p>{liveAcceptance?.message ?? "Loading acceptance status..."}</p>
          <Badge tone={liveAcceptance?.unlocked ? "success" : "warning"}>{liveAcceptance?.unlocked ? "Unlocked" : "Locked"}</Badge>
        </div>
        {liveAcceptance?.provider_transaction_id ? <p className="border-t border-[var(--border-subtle)] p-4 text-xs text-[var(--text-tertiary)]">Sandbox transaction: {liveAcceptance.provider_transaction_id} · verified {dateLabel(liveAcceptance.verified_at)}</p> : null}
      </Card>

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <MetricCard label="Gross revenue" value={money(overview.metrics.gross_revenue_cents, overview.metrics.currency)} note={`${overview.metrics.transaction_count} recorded transactions`} />
        <MetricCard label="Net received" value={money(overview.metrics.net_received_cents, overview.metrics.currency)} note={`PayPal fees ${money(overview.metrics.paypal_fees_cents, overview.metrics.currency)}`} />
        <MetricCard label="Provider cost" value={money(overview.metrics.provider_cost_cents, overview.metrics.currency)} note="AI usage ledger" />
        <MetricCard label="Gross profit" value={money(overview.metrics.gross_profit_cents, overview.metrics.currency)} note={`${(overview.metrics.gross_margin_bps / 100).toFixed(1)}% margin`} />
        <MetricCard label="Settled to AK World" value={money(overview.metrics.settled_to_ak_world_cents, overview.metrics.currency)} />
        <MetricCard label="Outstanding from friend" value={money(overview.metrics.outstanding_from_merchant_cents, overview.metrics.currency)} />
        <MetricCard label="Refunds & chargebacks" value={money(overview.metrics.refunds_cents + overview.metrics.chargebacks_cents, overview.metrics.currency)} />
        <MetricCard label="Open risk cases" value={String(overview.metrics.open_risk_count)} />
      </div>

      <div className="grid gap-6 xl:grid-cols-2">
        <Card>
          <CardHeader title="Launch readiness" description="Live billing remains off until every security boundary is configured and tested." />
          <div className="grid gap-3 p-5 sm:grid-cols-2">
            {[
              ["PayPal credentials", overview.readiness.paypal_credentials_configured],
              ["PayPal merchant ID", overview.readiness.paypal_merchant_id_configured],
              ["PayPal plan mappings", overview.readiness.paypal_plan_count >= 3],
              ["Sandbox external acceptance", Boolean(liveAcceptance?.unlocked)],
              ["Verified webhook gate", overview.readiness.webhook_verification_ready],
              ["Google OAuth", overview.readiness.google_auth_configured],
              ["Cloudflare Turnstile", overview.readiness.turnstile_configured],
              ["Encrypted secret vault", overview.readiness.secret_storage_ready],
              ["Password signup disabled", !overview.readiness.password_registration_enabled]
            ].map(([label, ready]) => <div key={String(label)} className="flex items-center justify-between rounded-md border border-[var(--border-subtle)] p-3">
              <span className="text-sm">{String(label)}</span>
              <Badge tone={ready ? "success" : "warning"}>{ready ? "Ready" : "Pending"}</Badge>
            </div>)}
          </div>
        </Card>
        <Card>
          <CardHeader title="Subscription status" description="Backend-enforced subscription lifecycle across all workspaces." />
          <div className="grid grid-cols-2 gap-3 p-5 sm:grid-cols-3">
            {Object.entries(overview.metrics.subscriptions).map(([key, value]) => <div key={key} className="rounded-md bg-[var(--surface-muted)] p-4">
              <p className="text-xs uppercase text-[var(--text-tertiary)]">{key}</p>
              <p className="mt-1 text-xl font-bold">{value}</p>
            </div>)}
          </div>
        </Card>
      </div>

      <Card>
        <CardHeader title="Commercial runtime switches" description="Credentials must pass readiness checks before billing, Google or Turnstile can be enabled." action={<Button size="sm" onClick={() => void saveRuntime()} disabled={acting === "runtime"}>Save runtime</Button>} />
        {runtime ? <div className="grid gap-5 p-5 md:grid-cols-2 xl:grid-cols-3">
          <label className="space-y-2"><span className="text-xs font-semibold">PayPal environment</span><select className={inputClass} value={runtime.paypal_environment} onChange={(e) => setRuntime({ ...runtime, paypal_environment: e.target.value as "sandbox" | "live" })}><option value="sandbox">Sandbox</option><option value="live">Live</option></select></label>
          <label className="space-y-2"><span className="text-xs font-semibold">Merchant label</span><input className={inputClass} value={runtime.paypal_merchant_label} onChange={(e) => setRuntime({ ...runtime, paypal_merchant_label: e.target.value })} /></label>
          <label className="space-y-2"><span className="text-xs font-semibold">Settlement currency</span><input className={inputClass} maxLength={3} value={runtime.paypal_settlement_currency} onChange={(e) => setRuntime({ ...runtime, paypal_settlement_currency: e.target.value.toUpperCase() })} /></label>
          {[
            ["paypal_enabled", "Enable PayPal billing"],
            ["google_auth_enabled", "Enable verified Google sign-in"],
            ["turnstile_enabled", "Enable Turnstile security"],
            ["require_google_identity_for_free", "Require Google identity for Free"],
            ["require_google_identity_for_payment", "Require Google identity for payment"],
            ["password_registration_enabled", "Allow password registration"]
          ].map(([key, label]) => <label key={key} className="flex items-center gap-3 rounded-md border border-[var(--border-subtle)] p-3 text-sm">
            <input className={checkboxClass} type="checkbox" checked={Boolean(runtime[key as keyof CommercialRuntimeRead])} onChange={(e) => setRuntime({ ...runtime, [key]: e.target.checked })} />
            {label}
          </label>)}
        </div> : null}
      </Card>
    </> : null}

    {tab === "billing" ? <>
      <Card>
        <CardHeader title="Customer refund requests" description="Cancellation stops future renewal but never returns money automatically. Only the platform owner can approve a full PayPal refund." action={<Badge tone={refundRequests.some((item) => item.status === "pending" || item.status === "failed") ? "warning" : "success"}>{refundRequests.filter((item) => item.status === "pending" || item.status === "failed").length} need review</Badge>} />
        <div className="max-h-[560px] divide-y divide-[var(--border-subtle)] overflow-auto">
          {refundRequests.length ? refundRequests.map((item) => <div key={item.id} className="p-5">
            <div className="flex flex-col gap-3 lg:flex-row lg:items-start lg:justify-between">
              <div>
                <div className="flex flex-wrap items-center gap-2"><p className="font-bold">{item.tenant_name ?? item.tenant_id}</p><Badge tone={statusTone(item.status)}>{item.status}</Badge><Badge>{item.paypal_environment}</Badge></div>
                <p className="mt-2 text-sm text-[var(--text-secondary)]">{item.reason}</p>
                <p className="mt-2 text-xs text-[var(--text-tertiary)]">{money(item.amount_cents, item.currency)} · PayPal sale {item.provider_transaction_id} · requested {dateLabel(item.created_at)}</p>
                {item.owner_note ? <p className="mt-2 text-xs text-[var(--text-secondary)]">Owner note: {item.owner_note}</p> : null}
                {item.provider_refund_id ? <p className="mt-1 text-xs text-[var(--text-tertiary)]">Refund ID: {item.provider_refund_id} · {item.provider_refund_state ?? "submitted"}</p> : null}
              </div>
              <div className="flex flex-wrap gap-2">
                <Button size="sm" variant="secondary" disabled={!["pending", "failed"].includes(item.status) || acting === `refund:${item.id}`} onClick={() => void reviewRefund(item, "reject")}>Reject</Button>
                <Button size="sm" variant="danger" disabled={!["pending", "failed"].includes(item.status) || acting === `refund:${item.id}`} onClick={() => void reviewRefund(item, "approve")}>{acting === `refund:${item.id}` ? "Processing..." : "Approve full refund"}</Button>
              </div>
            </div>
          </div>) : <p className="p-5 text-sm text-[var(--text-secondary)]">No customer refund requests have been submitted.</p>}
        </div>
      </Card>

      <Card>
        <CardHeader
          title={`Astra launch plans · ${runtime?.paypal_environment ?? "sandbox"}`}
          description="Manage pricing and environment-specific PayPal product/plan mappings. Setup & Repair safely creates or reuses the webhook and all three monthly plans."
          action={<Button size="sm" onClick={() => void bootstrapPayPal()} disabled={!runtime || acting === `paypal-bootstrap:${runtime?.paypal_environment}`}>PayPal Setup & Repair</Button>}
        />
        <div className="divide-y divide-[var(--border-subtle)]">
          {commercialPlans.map((plan) => <div key={plan.code} className="p-5">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div><div className="flex gap-2"><h3 className="font-bold">{plan.name}</h3><Badge tone={plan.status === "active" ? "success" : "warning"}>{plan.status}</Badge></div><p className="mt-1 text-xs text-[var(--text-secondary)]">{plan.description}</p></div>
              <Button size="sm" onClick={() => void savePlan(plan)} disabled={acting === `plan:${plan.code}`}>Save plan</Button>
            </div>
            <div className="mt-5 grid gap-4 sm:grid-cols-2 xl:grid-cols-5">
              {[
                ["Monthly price (cents)", "monthly_price_cents"],
                ["Annual price (cents)", "annual_price_cents"],
                ["Astra Credits", "ai_credits_monthly"],
                ["All-in cost ceiling", "target_all_in_cost_cents"],
                ["AI cost reserve", "target_ai_cost_cents"]
              ].map(([label, key]) => <label key={key} className="space-y-2"><span className="text-xs font-semibold">{label}</span><input className={inputClass} type="number" min={0} value={plan[key as keyof CommercialPlanControlRead] == null ? "" : String(plan[key as keyof CommercialPlanControlRead])} onChange={(e) => setPlans((rows) => rows.map((row) => row.code === plan.code ? { ...row, [key]: e.target.value === "" ? null : Number(e.target.value) } : row))} /></label>)}
              {[
                ["Users", "user_limit"],
                ["Agents", "agent_limit"],
                ["Integrations", "integration_limit"],
                ["Storage MB", "storage_mb"],
                ["Target margin bps", "target_margin_bps"]
              ].map(([label, key]) => <label key={key} className="space-y-2"><span className="text-xs font-semibold">{label}</span><input className={inputClass} type="number" min={0} value={plan[key as keyof CommercialPlanControlRead] == null ? "" : String(plan[key as keyof CommercialPlanControlRead])} onChange={(e) => setPlans((rows) => rows.map((row) => row.code === plan.code ? { ...row, [key]: e.target.value === "" ? null : Number(e.target.value) } : row))} /></label>)}
            </div>
            <div className="mt-4 flex flex-wrap gap-4">
              <label className="flex items-center gap-2 text-sm"><input className={checkboxClass} type="checkbox" checked={plan.is_public} onChange={(e) => setPlans((rows) => rows.map((row) => row.code === plan.code ? { ...row, is_public: e.target.checked } : row))} /> Public plan</label>
              <select className="h-9 rounded-md border border-[var(--border-strong)] bg-[var(--surface)] px-3 text-sm" value={plan.status} onChange={(e) => setPlans((rows) => rows.map((row) => row.code === plan.code ? { ...row, status: e.target.value } : row))}><option value="active">Active</option><option value="disabled">Disabled</option></select>
              <span className="text-xs text-[var(--text-secondary)]">Minimum approved monthly price: {money(plan.target_all_in_cost_cents * 4)}</span>
            </div>
            {plan.code !== "astra_free" ? <div className="mt-5 rounded-md border border-[var(--border-subtle)] bg-[var(--surface-muted)] p-4">
              <div className="flex flex-wrap items-center justify-between gap-2"><div><p className="text-sm font-semibold">PayPal {plan.paypal_environment} mapping</p><p className="text-xs text-[var(--text-secondary)]">Write-only IDs · product {plan.paypal_product_configured ? "configured" : "missing"} · monthly {plan.paypal_monthly_plan_configured ? "configured" : "missing"}.</p></div><Button size="sm" variant="secondary" onClick={() => void savePayPalPlan(plan)} disabled={acting === `paypal-plan:${plan.code}`}>Save PayPal IDs</Button></div>
              <div className="mt-3 grid gap-3 md:grid-cols-3">
                <input className={inputClass} placeholder="PayPal Product ID" value={paypalPlanDrafts[plan.code]?.product ?? ""} onChange={(e) => setPaypalPlanDrafts((current) => ({ ...current, [plan.code]: { product: e.target.value, monthly: current[plan.code]?.monthly ?? "", annual: current[plan.code]?.annual ?? "" } }))} />
                <input className={inputClass} placeholder="Monthly PayPal Plan ID" value={paypalPlanDrafts[plan.code]?.monthly ?? ""} onChange={(e) => setPaypalPlanDrafts((current) => ({ ...current, [plan.code]: { product: current[plan.code]?.product ?? "", monthly: e.target.value, annual: current[plan.code]?.annual ?? "" } }))} />
                <input className={inputClass} placeholder="Annual PayPal Plan ID (optional)" value={paypalPlanDrafts[plan.code]?.annual ?? ""} onChange={(e) => setPaypalPlanDrafts((current) => ({ ...current, [plan.code]: { product: current[plan.code]?.product ?? "", monthly: current[plan.code]?.monthly ?? "", annual: e.target.value } }))} />
              </div>
            </div> : null}
          </div>)}
        </div>
      </Card>

      <div className="grid gap-6 xl:grid-cols-2">
        <Card>
          <CardHeader title="Merchant settlement ledger" description="Record transfers received from the UAE PayPal account owner. Outstanding balance updates automatically." />
          <div className="space-y-3 p-5">
            <div className="grid gap-3 sm:grid-cols-2"><input className={inputClass} type="number" min="0.01" step="0.01" placeholder="Amount received" value={settlementAmount} onChange={(e) => setSettlementAmount(e.target.value)} /><input className={inputClass} placeholder="Bank/transfer reference" value={settlementReference} onChange={(e) => setSettlementReference(e.target.value)} /></div>
            <input className={inputClass} placeholder="Note (optional)" value={settlementNote} onChange={(e) => setSettlementNote(e.target.value)} />
            <Button onClick={() => void addSettlement()} disabled={acting === "settlement"}>Record settlement</Button>
            <div className="divide-y divide-[var(--border-subtle)]">{settlements.slice(0, 10).map((item) => <div key={item.id} className="flex items-center justify-between gap-4 py-3 text-xs"><div><p className="font-semibold">{item.transfer_reference}</p><p className="text-[var(--text-tertiary)]">{dateLabel(item.transferred_at)} · {item.merchant_label}</p></div><strong>{money(item.amount_cents, item.currency)}</strong></div>)}</div>
          </div>
        </Card>
        <Card>
          <CardHeader title="Recent PayPal transaction evidence" description="Access is granted only after a verified completed payment and exact merchant/plan/amount match." />
          <div className="max-h-[500px] divide-y divide-[var(--border-subtle)] overflow-auto">
            {transactions.length ? transactions.map((item) => <div key={item.id} className="p-4 text-xs"><div className="flex items-center justify-between gap-3"><div className="flex gap-2"><Badge tone={statusTone(item.transaction_type)}>{item.transaction_type}</Badge><Badge tone={statusTone(item.risk_status)}>{item.risk_status}</Badge></div><strong>{money(item.net_amount_cents, item.currency)}</strong></div><p className="mt-2 font-semibold">{item.tenant_name ?? "Unmatched workspace"}</p><p className="mt-1 break-all text-[var(--text-tertiary)]">{item.provider_transaction_id} · {dateLabel(item.occurred_at ?? item.created_at)}</p></div>) : <p className="p-5 text-sm text-[var(--text-secondary)]">No verified PayPal transactions yet.</p>}
          </div>
        </Card>
      </div>
    </> : null}

    {tab === "providers" ? <>
      <Card>
        <CardHeader title="Provider routing" description="Free routing keeps verified new providers first while preserving the legacy fallback chain. Paid primary should stay on a provider that has passed its connection test." action={<Button size="sm" onClick={() => void saveRouting()} disabled={acting === "routing"}>Save routing</Button>} />
        {routing ? <div className="grid gap-5 p-5 md:grid-cols-2"><div><p className="text-xs font-semibold">Free provider order</p><div className="mt-3 flex flex-wrap gap-2">{routing.free_provider_order.map((item, index) => <Badge key={item} tone="brand">{index + 1}. {item}</Badge>)}</div></div><label className="space-y-2"><span className="text-xs font-semibold">Paid primary provider</span><select className={inputClass} value={routing.paid_primary_provider} onChange={(e) => setRouting({ ...routing, paid_primary_provider: e.target.value })}>{paidPrimaryOptions.map((item) => <option key={item} value={item}>{item}</option>)}</select></label></div> : null}
      </Card>
      <div className="grid gap-5 xl:grid-cols-2">
        {providers.map((provider) => <Card key={provider.provider_key}>
          <CardHeader title={provider.display_name} description={`${provider.adapter_type} · ${provider.usage_count_30d} calls / 30 days · $${(provider.cost_microusd_30d / 1_000_000).toFixed(4)} cost`} action={<div className="flex flex-wrap gap-2"><Button size="sm" variant="secondary" onClick={() => void discoverProviderModels(provider)} disabled={acting === `provider-models:${provider.provider_key}`}>Discover models</Button><Button size="sm" variant="secondary" onClick={() => void testProvider(provider)} disabled={acting === `provider-test:${provider.provider_key}`}>Test</Button><Button size="sm" onClick={() => void saveProvider(provider)} disabled={acting === `provider:${provider.provider_key}`}>Save</Button></div>} />
          <div className="space-y-4 p-5">
            <div className="flex flex-wrap gap-2"><Badge tone={provider.configured ? "success" : "warning"}>{provider.configured ? "Configured" : "Missing credentials"}</Badge><Badge tone={statusTone(provider.last_test_status)}>{provider.last_test_status}</Badge><Badge tone={statusTone(provider.health_state)}>{provider.health_state}</Badge><Badge tone={provider.routing_ready ? "success" : "warning"}>{provider.routing_ready ? "Routing ready" : "Routing held"}</Badge>{provider.quota_state !== "unknown" ? <Badge tone={statusTone(provider.quota_state)}>{`Quota ${provider.quota_state}`}</Badge> : null}</div>
            <label className="flex items-center gap-2 text-sm"><input className={checkboxClass} type="checkbox" checked={provider.owner_enabled} onChange={(e) => setProviders((rows) => rows.map((row) => row.provider_key === provider.provider_key ? { ...row, owner_enabled: e.target.checked } : row))} /> {provider.owner_enabled ? "Enabled" : "Disabled / archived"}</label>
            <div className="grid gap-3 md:grid-cols-2">
              <label className="space-y-2"><span className="text-xs font-semibold">Model</span><input className={inputClass} list={`provider-models-${provider.provider_key}`} value={provider.model_key ?? ""} onChange={(e) => setProviders((rows) => rows.map((row) => row.provider_key === provider.provider_key ? { ...row, model_key: e.target.value } : row))} /><datalist id={`provider-models-${provider.provider_key}`}>{provider.discovered_models.map((model) => <option key={model} value={model} />)}</datalist>{provider.discovered_models.length ? <span className="block text-[11px] text-[var(--text-tertiary)]">{provider.discovered_models.length} discovered model(s) · {dateLabel(provider.discovered_models_at)}</span> : null}</label>
              <label className="space-y-2"><span className="text-xs font-semibold">API base URL</span><input className={inputClass} value={provider.api_base_url ?? ""} onChange={(e) => setProviders((rows) => rows.map((row) => row.provider_key === provider.provider_key ? { ...row, api_base_url: e.target.value } : row))} /></label>
              {[
                ["Context window", "context_window"],
                ["Max output tokens", "max_output_tokens"],
                ["Input cost μUSD/1K", "input_cost_microusd_per_1k"],
                ["Output cost μUSD/1K", "output_cost_microusd_per_1k"]
              ].map(([label, key]) => <label key={key} className="space-y-2"><span className="text-xs font-semibold">{label}</span><input className={inputClass} type="number" min={0} value={String(provider[key as keyof CommercialProviderControlRead] ?? 0)} onChange={(e) => setProviders((rows) => rows.map((row) => row.provider_key === provider.provider_key ? { ...row, [key]: Number(e.target.value) } : row))} /></label>)}
            </div>
            {provider.last_error ? <Notice tone="danger" title={`Last provider error${provider.failure_kind ? ` · ${provider.failure_kind}` : ""}`}>{provider.last_error}</Notice> : <p className="text-xs text-[var(--text-tertiary)]">Last tested: {dateLabel(provider.last_tested_at)}</p>}
            {provider.model_discovery_error ? <Notice tone="warning" title="Model discovery">{provider.model_discovery_error}</Notice> : null}
          </div>
        </Card>)}
      </div>
    </> : null}

    {tab === "security" ? <>
      <Card>
        <CardHeader title="Encrypted credential vault" description="Existing values are never displayed. Enter a replacement value, save it, then test the whole scope." />
        <div className="divide-y divide-[var(--border-subtle)]">
          {secrets.map((item) => {
            const draftKey = `${item.scope}/${item.key}`;
            return <div key={draftKey} className="grid gap-3 p-4 lg:grid-cols-[220px_1fr_auto_auto] lg:items-center">
              <div><p className="text-sm font-semibold">{item.scope} / {item.key}</p><p className="text-xs text-[var(--text-tertiary)]">Fingerprint {item.fingerprint ?? "not configured"} · rotations {item.rotation_count}</p></div>
              <input className={inputClass} type="password" autoComplete="new-password" placeholder={item.configured ? "Enter replacement value" : "Enter new value"} value={secretDrafts[draftKey] ?? ""} onChange={(e) => setSecretDrafts((current) => ({ ...current, [draftKey]: e.target.value }))} />
              <Badge tone={item.configured ? "success" : "warning"}>{item.configured ? "Configured" : "Missing"}</Badge>
              <Button size="sm" onClick={() => void saveSecret(item)} disabled={acting === `secret:${draftKey}`}>Rotate</Button>
            </div>;
          })}
        </div>
        <div className="flex flex-wrap gap-2 border-t border-[var(--border-subtle)] p-4">
          {[...new Set(secrets.map((item) => item.scope))].map((scope) => <Button key={scope} size="sm" variant="secondary" onClick={() => void testSecretScope(scope)} disabled={acting === `secret-test:${scope}`}>Test {scope}</Button>)}
        </div>
      </Card>

      <Card>
        <CardHeader title="Fraud & Risk Center" description="Carding, temp-mail, velocity, duplicate-account, refund, reversal and chargeback evidence appears here." />
        <div className="max-h-[650px] divide-y divide-[var(--border-subtle)] overflow-auto">
          {risks.length ? risks.map((item) => <div key={item.id} className="p-5">
            <div className="flex flex-wrap items-center justify-between gap-3"><div className="flex gap-2"><Badge tone={statusTone(item.risk_level)}>{item.risk_level}</Badge><Badge tone={statusTone(item.status)}>{item.status}</Badge><span className="text-xs font-semibold">Score {item.risk_score}</span></div><span className="text-xs text-[var(--text-tertiary)]">{dateLabel(item.created_at)}</span></div>
            <p className="mt-3 text-sm font-semibold">{item.event_type}</p>
            <p className="mt-1 text-xs text-[var(--text-secondary)]">{item.reasons.join(", ") || "No reason codes"}</p>
            {item.email_domain ? <p className="mt-1 text-xs text-[var(--text-tertiary)]">Email domain: {item.email_domain}</p> : null}
            <div className="mt-4 flex flex-wrap gap-2"><Button size="sm" variant="secondary" onClick={() => void reviewRisk(item, "dismissed")}>Dismiss</Button><Button size="sm" variant="danger" onClick={() => void reviewRisk(item, "confirmed")}>Confirm fraud</Button>{item.payment_transaction_id ? <Button size="sm" onClick={() => void reviewRisk(item, "approved", true)}>Approve verified payment</Button> : null}</div>
          </div>) : <p className="p-5 text-sm text-[var(--text-secondary)]">No fraud-risk events recorded yet.</p>}
        </div>
      </Card>
    </> : null}

    {tab === "health" ? <>
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <MetricCard label="Overall" value={health?.status ?? "unknown"} note="Owner-facing operational summary" />
        <MetricCard label="PayPal" value={health?.paypal ?? "unknown"} note={runtime ? `${runtime.paypal_environment} environment` : undefined} />
        <MetricCard label="AI providers ready" value={`${health?.providers_ready ?? 0}/${health?.providers_total ?? 0}`} note={`${health?.providers_failed ?? 0} failed tests`} />
        <MetricCard label="Failed PayPal webhooks" value={String(health?.failed_webhook_events ?? 0)} note="Review failed PayPal webhooks before customer activation" />
      </div>
      <Card>
        <CardHeader title="Operational issues" description="Actionable billing, identity, security and provider problems. Routine fixes stay inside this dashboard." action={<Button size="sm" variant="secondary" onClick={() => void load()}>Refresh health</Button>} />
        <div className="divide-y divide-[var(--border-subtle)]">
          {health?.issues.length ? health.issues.map((item, index) => <div key={`${item.category}-${index}`} className="p-5">
            <div className="flex flex-wrap items-center gap-2"><Badge tone={statusTone(item.severity)}>{item.severity}</Badge><Badge>{item.category}</Badge><strong className="text-sm">{item.title}</strong></div>
            <p className="mt-2 text-sm text-[var(--text-secondary)]">{item.detail}</p>
          </div>) : <Notice tone="success" title="All monitored commercial systems are healthy">No dashboard-managed issue currently needs owner action.</Notice>}
        </div>
      </Card>
      <Card>
        <CardHeader title="What can be fixed here" description="Safe operational controls without terminal access." />
        <div className="grid gap-3 p-5 md:grid-cols-2 xl:grid-cols-3">
          {[
            "Replace and test supported provider credentials",
            "Enable, disable or archive providers and edit routing",
            "Configure Sandbox and Live PayPal separately",
            "Create/repair PayPal webhooks, products and plans",
            "Review transactions, settlements, refunds and disputes",
            "Manage customers, subscriptions and fraud reviews"
          ].map((item) => <div key={item} className="rounded-md border border-[var(--border-subtle)] p-3 text-sm">{item}</div>)}
        </div>
      </Card>
    </> : null}

    {tab === "customers" ? <>
      <div className="grid gap-4 md:grid-cols-4">
        <MetricCard label="Client tenants" value={String(clientCount)} />
        <MetricCard label="Total workspaces" value={String(tenants.length)} />
        <MetricCard label="Active subscriptions" value={String(tenants.filter((item) => item.subscription_status === "active").length)} />
        <MetricCard label="Lifecycle events" value={String(events.length)} />
      </div>
      <Card>
        <CardHeader title="Client workspace management" description="Manual owner actions remain audited; PayPal subscriptions cannot be activated without verified payment evidence." />
        <div className="divide-y divide-[var(--border-subtle)]">{tenants.map((item) => <div key={item.id} className="p-5"><div className="flex flex-col gap-4 xl:flex-row xl:items-start xl:justify-between"><div><div className="flex flex-wrap items-center gap-2"><p className="font-bold">{item.name}</p>{item.slug === "ak-world" ? <Badge tone="brand">Internal</Badge> : <Badge>Client</Badge>}<Badge tone={statusTone(item.subscription_status)}>{item.subscription_status}</Badge></div><p className="mt-1 text-xs text-[var(--text-secondary)]">{item.tenant_number} · {item.owner_email ?? "No owner email"} · {item.allowed_module_count} module surfaces</p><p className="mt-2 text-xs text-[var(--text-tertiary)]">Users {item.quotas.usage.users}/{item.quotas.limits.users ?? "∞"} · Agents {item.quotas.usage.agents}/{item.quotas.limits.agents ?? "∞"} · Integrations {item.quotas.usage.integrations}/{item.quotas.limits.integrations ?? "∞"} · AI credits {item.quotas.usage.ai_credits_monthly}/{item.quotas.limits.ai_credits_monthly ?? "∞"}</p></div><div className="flex flex-wrap gap-2"><select className="h-9 rounded-md border border-[var(--border-strong)] bg-[var(--surface)] px-2 text-xs" value={item.plan_code ?? "starter"} onChange={(event) => void updateTenant(item, event.target.value, item.subscription_status)} disabled={acting === `tenant:${item.id}`}>{catalogPlans.map((plan) => <option key={plan.code} value={plan.code}>{plan.name}</option>)}</select><select className="h-9 rounded-md border border-[var(--border-strong)] bg-[var(--surface)] px-2 text-xs" value={item.subscription_status} onChange={(event) => void updateTenant(item, item.plan_code ?? "starter", event.target.value)} disabled={acting === `tenant:${item.id}`}>{tenantStatuses.map((value) => <option key={value} value={value}>{value}</option>)}</select><Button size="sm" variant="secondary" onClick={() => router.push(`/app/${encodeURIComponent(item.slug)}/home`)}>Open workspace</Button></div></div></div>)}</div>
      </Card>
      <Card>
        <CardHeader title="Subscription lifecycle event ledger" description="Verified PayPal events are idempotent and raw webhook payloads are not stored." />
        <div className="divide-y divide-[var(--border-subtle)]">{events.length ? events.map((event) => <div key={event.id} className="flex flex-col gap-1 p-4 text-xs md:flex-row md:items-center md:justify-between"><div><span className="font-semibold">{event.event_type}</span><span className="ml-2 text-[var(--text-tertiary)]">{event.provider}</span></div><div className="flex gap-2"><Badge tone={statusTone(event.processing_status)}>{event.processing_status}</Badge><span className="text-[var(--text-tertiary)]">{dateLabel(event.created_at)}</span></div></div>) : <p className="p-5 text-sm text-[var(--text-secondary)]">No lifecycle events recorded yet.</p>}</div>
      </Card>
    </> : null}

    <Notice tone="info" title="Launch boundary">
      Sandbox and Live credentials, webhooks and plan IDs are isolated. Switch to Live only after the complete Sandbox acceptance test and one controlled Live transaction.
      Paid access is granted only from verified completed-payment events; browser approval and return pages never grant entitlements.
    </Notice>
  </div>;
}
