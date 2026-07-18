"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { ChartLineUp } from "@phosphor-icons/react/ChartLineUp";
import { CheckCircle } from "@phosphor-icons/react/CheckCircle";
import { CurrencyDollar } from "@phosphor-icons/react/CurrencyDollar";
import { LockKey } from "@phosphor-icons/react/LockKey";
import { Robot } from "@phosphor-icons/react/Robot";
import { WarningCircle } from "@phosphor-icons/react/WarningCircle";
import { Badge, Card, CardHeader, EmptyState, KpiCard, Notice, Skeleton } from "@ak-world/ui";
import { useAuth } from "../../../../../components/auth/auth-provider";
import { apiFetch } from "../../../../../lib/api-client";
import type { AIUsageSummary, RevenueOverview } from "../../../../../lib/api-types";

function moneyFromCents(value: number) {
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    maximumFractionDigits: 0
  }).format(value / 100);
}

function money(value: number) {
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    minimumFractionDigits: 2,
    maximumFractionDigits: 2
  }).format(value);
}

export default function FinanceBusinessHealthPage() {
  const params = useParams<{ workspace: string }>();
  const workspace = params.workspace ?? "ak-world";
  const base = `/app/${encodeURIComponent(workspace)}`;
  const { hasPermission } = useAuth();

  const canViewRevenue = hasPermission("revenue.view");
  const canViewAIUsage = hasPermission("ai.usage.view");

  const [overview, setOverview] = useState<RevenueOverview | null>(null);
  const [usage, setUsage] = useState<AIUsageSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;

    async function load() {
      setLoading(true);
      setError(null);

      const [overviewResult, usageResult] = await Promise.allSettled([
        canViewRevenue
          ? apiFetch<RevenueOverview>(
              `/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/revenue/overview`
            )
          : Promise.resolve(null),
        canViewAIUsage
          ? apiFetch<AIUsageSummary>(
              `/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/ai/usage?period_days=30`
            )
          : Promise.resolve(null)
      ]);

      if (!active) return;

      if (overviewResult.status === "fulfilled") setOverview(overviewResult.value);
      if (usageResult.status === "fulfilled") setUsage(usageResult.value);

      const failures = [overviewResult, usageResult]
        .filter((result) => result.status === "rejected")
        .map((result) =>
          result.status === "rejected" && result.reason instanceof Error
            ? result.reason.message
            : "Unable to load governed finance evidence."
        );

      setError(failures.length ? failures.join(" ") : null);
      setLoading(false);
    }

    void load();
    return () => {
      active = false;
    };
  }, [canViewAIUsage, canViewRevenue, workspace]);

  const weightedCoverage = useMemo(() => {
    if (!overview?.pipeline_value_cents) return 0;
    return Math.min(
      100,
      Math.round((overview.weighted_pipeline_cents / overview.pipeline_value_cents) * 100)
    );
  }, [overview]);

  const aiSuccessRate = useMemo(() => {
    if (!usage?.execution_count) return 0;
    return Math.round((usage.successful_count / usage.execution_count) * 100);
  }, [usage]);

  if (loading) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-28" />
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
          {Array.from({ length: 4 }).map((_, index) => (
            <Skeleton key={index} className="h-28" />
          ))}
        </div>
        <Skeleton className="h-72" />
      </div>
    );
  }

  return (
    <div className="ak-tail-finance space-y-6">
      <div className="flex flex-col gap-4 xl:flex-row xl:items-end xl:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone="brand">Module 22</Badge>
            <Badge tone="success">Live governed evidence</Badge>
            <Badge tone="warning">Accounting backend not connected</Badge>
          </div>
          <h1 className="mt-3 text-2xl font-bold tracking-tight md:text-3xl">
            Finance &amp; Business Health
          </h1>
          <p className="mt-2 max-w-3xl text-sm leading-6 text-[var(--text-secondary)]">
            Read-only finance-adjacent operating evidence from the governed Revenue and AI usage ledgers.
            Sales pipeline and won-value records are not bank balances, invoices, cash collections or audited accounting revenue.
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <Link
            href={`${base}/revenue/crm`}
            className="inline-flex min-h-10 items-center gap-2 rounded-[var(--radius-md)] border border-[var(--border-strong)] bg-[var(--surface)] px-4 text-sm font-semibold transition hover:border-[var(--ak-brand-300)] hover:text-[var(--ak-brand-700)]"
          >
            <ChartLineUp size={16} /> Open Revenue CRM
          </Link>
          <div
            aria-disabled="true"
            className="inline-flex min-h-10 cursor-not-allowed items-center gap-2 rounded-[var(--radius-md)] border border-dashed border-[var(--border-strong)] bg-[var(--surface-muted)] px-4 text-sm font-semibold text-[var(--text-tertiary)]"
          >
            <LockKey size={16} /> Finance report unavailable
          </div>
        </div>
      </div>

      {error ? (
        <Notice tone="warning" icon={<WarningCircle size={19} />} title="Some finance evidence could not be loaded">
          {error}
        </Notice>
      ) : null}

      <Notice tone="info" icon={<LockKey size={19} />} title="Governed finance boundary">
        This sprint does not connect bank accounts, payment processors, invoice systems, accounting ledgers,
        expense feeds, payroll, tax records or autonomous payment actions. No cashflow, balance, profit or
        transaction figure is invented on this screen.
      </Notice>

      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        <KpiCard
          label="Open sales pipeline"
          value={canViewRevenue ? moneyFromCents(overview?.pipeline_value_cents ?? 0) : "Restricted"}
          change={canViewRevenue ? `${overview?.opportunities_open ?? 0} open opportunities · sales evidence` : "Requires revenue.view"}
          icon={<CurrencyDollar size={20} weight="duotone" />}
        />
        <KpiCard
          label="Won value"
          value={canViewRevenue ? moneyFromCents(overview?.won_value_cents ?? 0) : "Restricted"}
          change={canViewRevenue ? "Revenue CRM record · not confirmed cash collection" : "Requires revenue.view"}
          icon={<CheckCircle size={20} weight="duotone" />}
        />
        <KpiCard
          label="Estimated AI cost · 30d"
          value={canViewAIUsage ? money(usage?.cost_usd ?? 0) : "Restricted"}
          change={canViewAIUsage ? `${usage?.execution_count ?? 0} executions · ledger estimate, not provider invoice` : "Requires ai.usage.view"}
          icon={<Robot size={20} weight="duotone" />}
        />
        <KpiCard
          label="Weighted pipeline coverage"
          value={canViewRevenue ? `${weightedCoverage}%` : "Restricted"}
          change={canViewRevenue ? `${moneyFromCents(overview?.weighted_pipeline_cents ?? 0)} weighted pipeline` : "Requires revenue.view"}
          icon={<ChartLineUp size={20} weight="duotone" />}
        />
      </div>

      <div className="grid gap-6 xl:grid-cols-[1.25fr_0.75fr]">
        <Card>
          <CardHeader
            title="Commercial evidence"
            description="Live revenue-system values useful for business visibility. These records do not replace accounting reconciliation."
            action={<Badge tone="info">Revenue CRM</Badge>}
          />
          {canViewRevenue ? (
            <div className="grid gap-3 p-5 sm:grid-cols-2">
              <div className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4">
                <p className="text-xs font-semibold uppercase tracking-wide text-[var(--text-tertiary)]">Open pipeline</p>
                <p className="mt-3 text-2xl font-bold">{moneyFromCents(overview?.pipeline_value_cents ?? 0)}</p>
                <p className="mt-1 text-xs leading-5 text-[var(--text-secondary)]">
                  Opportunity value recorded inside Revenue CRM.
                </p>
              </div>
              <div className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4">
                <p className="text-xs font-semibold uppercase tracking-wide text-[var(--text-tertiary)]">Weighted pipeline</p>
                <p className="mt-3 text-2xl font-bold">{moneyFromCents(overview?.weighted_pipeline_cents ?? 0)}</p>
                <p className="mt-1 text-xs leading-5 text-[var(--text-secondary)]">
                  Probability-weighted sales evidence, not forecasted bank cash.
                </p>
              </div>
              <div className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4">
                <p className="text-xs font-semibold uppercase tracking-wide text-[var(--text-tertiary)]">Won value</p>
                <p className="mt-3 text-2xl font-bold">{moneyFromCents(overview?.won_value_cents ?? 0)}</p>
                <p className="mt-1 text-xs leading-5 text-[var(--text-secondary)]">
                  Closed-won opportunity value; collection status is not available here.
                </p>
              </div>
              <div className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4">
                <p className="text-xs font-semibold uppercase tracking-wide text-[var(--text-tertiary)]">Pending proposal approvals</p>
                <p className="mt-3 text-2xl font-bold">{overview?.proposals_pending_approval ?? 0}</p>
                <p className="mt-1 text-xs leading-5 text-[var(--text-secondary)]">
                  Commercial approvals still awaiting governed review.
                </p>
              </div>
            </div>
          ) : (
            <div className="p-5">
              <EmptyState
                icon={<LockKey size={32} />}
                title="Revenue evidence is restricted"
                description="Your role does not include revenue.view."
              />
            </div>
          )}
        </Card>

        <Card>
          <CardHeader
            title="AI operating-cost evidence"
            description="Live 30-day estimated AI usage cost recorded by the internal usage ledger."
            action={<Badge tone="info">Estimated cost</Badge>}
          />
          {canViewAIUsage ? (
            <div className="space-y-4 p-5">
              <div className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4">
                <p className="text-xs font-semibold uppercase tracking-wide text-[var(--text-tertiary)]">Estimated AI cost</p>
                <p className="mt-3 text-2xl font-bold">{money(usage?.cost_usd ?? 0)}</p>
                <p className="mt-1 text-xs leading-5 text-[var(--text-secondary)]">
                  Internal ledger estimate for the last {usage?.period_days ?? 30} days. Not a provider invoice.
                </p>
              </div>
              <div className="grid gap-3 sm:grid-cols-2">
                <div className="rounded-[var(--radius-md)] bg-[var(--surface-muted)] p-4">
                  <p className="text-xs text-[var(--text-secondary)]">Executions</p>
                  <p className="mt-2 text-xl font-bold">{usage?.execution_count ?? 0}</p>
                </div>
                <div className="rounded-[var(--radius-md)] bg-[var(--surface-muted)] p-4">
                  <p className="text-xs text-[var(--text-secondary)]">Success rate</p>
                  <p className="mt-2 text-xl font-bold">{aiSuccessRate}%</p>
                </div>
                <div className="rounded-[var(--radius-md)] bg-[var(--surface-muted)] p-4">
                  <p className="text-xs text-[var(--text-secondary)]">Total tokens</p>
                  <p className="mt-2 text-xl font-bold">{(usage?.total_tokens ?? 0).toLocaleString()}</p>
                </div>
                <div className="rounded-[var(--radius-md)] bg-[var(--surface-muted)] p-4">
                  <p className="text-xs text-[var(--text-secondary)]">Models recorded</p>
                  <p className="mt-2 text-xl font-bold">{usage?.by_model.length ?? 0}</p>
                </div>
              </div>
            </div>
          ) : (
            <div className="p-5">
              <EmptyState
                icon={<LockKey size={32} />}
                title="AI usage evidence is restricted"
                description="Your role does not include ai.usage.view."
              />
            </div>
          )}
        </Card>
      </div>

      <Card>
        <CardHeader
          title="Accounting and payment capability status"
          description="Finance-specific systems are deliberately shown as unavailable until governed connectors and ledgers exist."
          action={<Badge tone="warning">No finance connector</Badge>}
        />
        <div className="grid gap-3 p-5 md:grid-cols-2 xl:grid-cols-4">
          {[
            ["Banking & balances", "No bank-account connector or reconciled balance ledger"],
            ["Invoices & collections", "No invoice, receivables or payment-settlement backend"],
            ["Expenses & profitability", "No governed expense feed, cost allocation or profit calculation"],
            ["Cashflow & forecasting", "No verified cashflow history or accounting forecast engine"]
          ].map(([title, detail]) => (
            <div
              key={title}
              className="rounded-[var(--radius-md)] border border-dashed border-[var(--border-strong)] bg-[var(--surface-muted)] p-4"
            >
              <div className="flex items-center gap-2">
                <LockKey size={17} className="text-[var(--text-tertiary)]" />
                <p className="text-sm font-semibold">{title}</p>
              </div>
              <p className="mt-2 text-xs leading-5 text-[var(--text-secondary)]">{detail}</p>
              <div className="mt-3"><Badge tone="warning">Unavailable</Badge></div>
            </div>
          ))}
        </div>
      </Card>

      <div className="grid gap-6 xl:grid-cols-2">
        <Card>
          <CardHeader
            title="Finance evidence principles"
            description="How this module interprets the live records it can currently access."
          />
          <div className="space-y-3 p-5">
            {[
              ["Sales evidence is not cash", "Pipeline and won opportunity values remain CRM records until payment and accounting systems reconcile them."],
              ["AI cost is an estimate", "Usage-ledger cost is operational telemetry and must not be presented as a provider invoice or paid expense."],
              ["No fabricated accounting", "Balance, transaction, expense, margin, profit and cashflow figures stay absent without governed source data."],
              ["Human approval remains mandatory", "Purchases, transfers, billing changes and other financial actions are outside this read-only module."]
            ].map(([title, detail]) => (
              <div key={title} className="flex gap-3 rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4">
                <CheckCircle size={19} className="mt-0.5 shrink-0 text-[var(--ak-brand-600)]" />
                <div>
                  <p className="text-sm font-semibold">{title}</p>
                  <p className="mt-1 text-xs leading-5 text-[var(--text-secondary)]">{detail}</p>
                </div>
              </div>
            ))}
          </div>
        </Card>

        <Card>
          <CardHeader
            title="Financial action boundary"
            description="No financial write or external money movement is available from Finance & Business Health."
            action={<Badge tone="warning">Read-only</Badge>}
          />
          <div className="space-y-3 p-5">
            {[
              "No bank transfer or purchase action",
              "No invoice creation, issue or collection action",
              "No payment-processor or billing-plan mutation",
              "No autonomous expense approval or payout",
              "No tax filing, payroll or accounting journal action",
              "No export represented as an audited finance report"
            ].map((item) => (
              <div key={item} className="flex items-center gap-3 rounded-[var(--radius-md)] bg-[var(--surface-muted)] p-3">
                <WarningCircle size={18} className="shrink-0 text-[var(--text-tertiary)]" />
                <p className="text-sm text-[var(--text-secondary)]">{item}</p>
              </div>
            ))}
          </div>
        </Card>
      </div>
    </div>
  );
}
