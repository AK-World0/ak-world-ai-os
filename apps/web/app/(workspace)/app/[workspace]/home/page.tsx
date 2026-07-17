"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { ArrowRight } from "@phosphor-icons/react/ArrowRight";
import { CheckCircle } from "@phosphor-icons/react/CheckCircle";
import { ClockCounterClockwise } from "@phosphor-icons/react/ClockCounterClockwise";
import { Database } from "@phosphor-icons/react/Database";
import { Gavel } from "@phosphor-icons/react/Gavel";
import { Pulse } from "@phosphor-icons/react/Pulse";
import { Robot } from "@phosphor-icons/react/Robot";
import { Sparkle } from "@phosphor-icons/react/Sparkle";
import { WarningCircle } from "@phosphor-icons/react/WarningCircle";
import { Badge, Button, Notice, Skeleton } from "@ak-world/ui";
import { useAuth } from "../../../../../components/auth/auth-provider";
import { apiFetch, formatRelativeTime, humanizeAction } from "../../../../../lib/api-client";
import type {
  AgentStatus,
  AIEmployeeRead,
  AIUsageSummary,
  CommandCenterSnapshot
} from "../../../../../lib/api-types";

function formatCurrency(valueInCents: number) {
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    maximumFractionDigits: 0
  }).format(valueInCents / 100);
}

type UsagePeriod = 1 | 7 | 30 | 366;

const avatarAssets = [
  "/ui-original/dreams/assets/avatar-01-C0dz1640.jpg",
  "/ui-original/dreams/assets/avatar-02-CrDLg8sF.jpg",
  "/ui-original/dreams/assets/avatar-03-CMAwRMpe.jpg",
  "/ui-original/dreams/assets/avatar-04-a9Y1EXhu.jpg",
  "/ui-original/dreams/assets/avatar-05-C9uvGOoI.jpg",
  "/ui-original/dreams/assets/avatar-06-Cr67UvUS.jpg"
];

function avatarFor(index: number) {
  return avatarAssets[index % avatarAssets.length];
}

function humanStatus(status: AgentStatus) {
  return status.charAt(0).toUpperCase() + status.slice(1);
}

function formatAiCost(valueInMicrousd: number) {
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    minimumFractionDigits: valueInMicrousd > 0 && valueInMicrousd < 1_000_000 ? 4 : 2,
    maximumFractionDigits: 6
  }).format(valueInMicrousd / 1_000_000);
}

export default function CommandCenterPage() {
  const params = useParams<{ workspace: string }>();
  const workspaceSlug = params.workspace ?? "ak-world";
  const { user, workspace, hasPermission } = useAuth();
  const canViewAgents = hasPermission("agents.view");
  const canViewUsage = hasPermission("ai.usage.view");
  const [snapshot, setSnapshot] = useState<CommandCenterSnapshot | null>(null);
  const [agents, setAgents] = useState<AIEmployeeRead[]>([]);
  const [usage, setUsage] = useState<AIUsageSummary | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [agentsError, setAgentsError] = useState<string | null>(null);
  const [usageError, setUsageError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [usageLoading, setUsageLoading] = useState(canViewUsage);
  const [periodDays, setPeriodDays] = useState<UsagePeriod>(30);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setSnapshot(
        await apiFetch<CommandCenterSnapshot>(
          `/api/backend/api/v1/workspaces/${encodeURIComponent(workspaceSlug)}/command-center`
        )
      );
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to load command-center data.");
    } finally {
      setLoading(false);
    }
  }, [workspaceSlug]);

  const loadAgents = useCallback(async () => {
    if (!canViewAgents) {
      setAgents([]);
      setAgentsError(null);
      return;
    }

    setAgentsError(null);
    try {
      setAgents(
        await apiFetch<AIEmployeeRead[]>(
          `/api/backend/api/v1/workspaces/${encodeURIComponent(workspaceSlug)}/agents`
        )
      );
    } catch (caught) {
      setAgents([]);
      setAgentsError(caught instanceof Error ? caught.message : "Unable to load AI workforce data.");
    }
  }, [canViewAgents, workspaceSlug]);

  const loadUsage = useCallback(async () => {
    if (!canViewUsage) {
      setUsage(null);
      setUsageError(null);
      setUsageLoading(false);
      return;
    }

    setUsageLoading(true);
    setUsageError(null);
    try {
      setUsage(
        await apiFetch<AIUsageSummary>(
          `/api/backend/api/v1/workspaces/${encodeURIComponent(workspaceSlug)}/ai/usage?period_days=${periodDays}`
        )
      );
    } catch (caught) {
      setUsage(null);
      setUsageError(caught instanceof Error ? caught.message : "Unable to load AI usage data.");
    } finally {
      setUsageLoading(false);
    }
  }, [canViewUsage, periodDays, workspaceSlug]);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    void loadAgents();
  }, [loadAgents]);

  useEffect(() => {
    void loadUsage();
  }, [loadUsage]);

  function exportSnapshot() {
    if (!snapshot) return;
    const blob = new Blob([JSON.stringify(snapshot, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = `ak-world-command-center-${new Date().toISOString().slice(0, 10)}.json`;
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
    URL.revokeObjectURL(url);
  }

  if (loading) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-16 w-full rounded-lg" />
        <Skeleton className="h-[245px] w-full rounded-lg" />
        <div className="grid gap-6 xl:grid-cols-12">
          <Skeleton className="h-[520px] rounded-lg xl:col-span-4" />
          <Skeleton className="h-[520px] rounded-lg xl:col-span-8" />
        </div>
      </div>
    );
  }

  if (!snapshot || error) {
    return (
      <Notice tone="danger" icon={<WarningCircle size={20} />} title="Command Center unavailable">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <span>{error ?? "No command-center snapshot was returned."}</span>
          <Button size="sm" onClick={() => void load()}>Retry</Button>
        </div>
      </Notice>
    );
  }

  const base = `/app/${workspaceSlug}`;
  const metric = (key: string) => snapshot.metrics.find((item) => item.key === key)?.value ?? 0;
  const activeAgents = metric("active_agents");
  const openTasks = metric("open_tasks");
  const brainSources = metric("knowledge_sources");
  const qualifiedLeads = metric("qualified_leads");
  const openOpportunities = metric("open_opportunities");
  const pipelineValue = metric("pipeline_value");
  const activeWork = snapshot.running_jobs + snapshot.queued_jobs;
  const firstName = user.full_name.split(" ")[0] || "Owner";
  const aiSuccessRate = usage && usage.execution_count > 0
    ? Math.round((usage.successful_count / usage.execution_count) * 100)
    : null;
  const visibleAgents = agents.slice(0, 4);
  const modelUsage = usage?.by_model ?? [];
  const maxModelTokens = Math.max(1, ...modelUsage.map((item) => item.total_tokens));
  const maxModelCost = Math.max(1, ...modelUsage.map((item) => item.cost_microusd));
  const activityMix = [
    { label: "Jobs", value: activeWork, color: "text-primary-600" },
    { label: "Approvals", value: snapshot.pending_approvals, color: "text-primary-400" },
    { label: "Tasks", value: openTasks, color: "text-primary-300" },
    { label: "Leads", value: qualifiedLeads, color: "text-primary-200" },
    { label: "Sources", value: brainSources, color: "text-primary-100" }
  ];
  const maxActivity = Math.max(1, ...activityMix.map((item) => item.value));
  const controlBreakdown = [
    { label: "Approvals", value: snapshot.pending_approvals, color: "bg-success" },
    { label: "Active jobs", value: activeWork, color: "bg-warning" },
    { label: "AI executions", value: usage?.execution_count ?? 0, color: "bg-info" }
  ];
  const maxControlValue = Math.max(1, ...controlBreakdown.map((item) => item.value));

  return (
    <div className="dreams-original-dashboard">
      <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
        <nav aria-label="Breadcrumb">
          <ol className="flex items-center gap-2 text-[13px]">
            <li><Link href={`${base}/home`} className="text-[#6a7282] hover:text-[#7a13f0]">Home</Link></li>
            <li className="text-[#a7a0ae]">/</li>
            <li aria-current="page" className="font-medium text-[#17131e] dark:text-white">AI Dashboard</li>
          </ol>
        </nav>

        <div className="flex flex-wrap items-center gap-2">
          <div className="dreams-date-control">
            <i className="ph-duotone ph-calendar-blank" aria-hidden="true" />
            <span>{new Date().toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "2-digit" })}</span>
          </div>
          <button type="button" onClick={exportSnapshot} className="dreams-export-button">
            <i className="ph-duotone ph-download-simple" aria-hidden="true" /> Export
          </button>
        </div>
      </div>

      <section className="bg-primary-gradient relative z-[1] mb-6 overflow-hidden rounded-lg p-5 md:p-10">
        <div className="relative z-10 max-w-[620px]">
          <h1 className="mb-2 text-2xl font-bold text-white md:text-[30px]">
            Welcome {firstName}
          </h1>
          <p className="mb-5 text-sm text-white md:text-base">
            Experience the future of productivity across {workspace.name}
          </p>

          <div className="flex flex-wrap gap-2">
            <Link href={`${base}/creative`} className="dreams-hero-action">
              <span><i className="ph-duotone ph-drone" aria-hidden="true" /></span>
              AI Studio <ArrowRight size={14} />
            </Link>
            <Link href={`${base}/workforce/agents`} className="dreams-hero-action">
              <span><i className="ph-duotone ph-cube" aria-hidden="true" /></span>
              Manage Agents <ArrowRight size={14} />
            </Link>
          </div>
        </div>

        <div className="dreams-dashboard-visuals" aria-hidden="true">
          <img
            alt=""
            className="dreams-dashboard-visuals__main"
            src="/ui-original/dreams/assets/dashboard-01-8VpTqu9W.jpg"
          />
          <div className="dreams-dashboard-visuals__stack">
            <img alt="" src="/ui-original/dreams/assets/dashboard-02-sIlU8Amn.jpg" />
            <img alt="" src="/ui-original/dreams/assets/dashboard-03-BctMzqDW.jpg" />
          </div>
        </div>
        <img
          alt=""
          className="dreams-dashboard-bg"
          src="/ui-original/dreams/assets/dashboard-bg-CterT6EB.png"
        />
      </section>

      <section className="grid grid-cols-1 gap-x-6 xl:grid-cols-12">
        <div className="flex w-full xl:col-span-5 2xl:col-span-4">
          <div className="grid w-full grid-cols-1 gap-x-6 sm:grid-cols-12">
            {[
              {
                label: "Active Agents",
                value: String(activeAgents),
                icon: "ph-windmill",
                card: "bg-primary-gradient-100",
                accent: "primary",
                change: activeAgents ? "Live" : "Ready"
              },
              {
                label: "AI Success Rate",
                value: !canViewUsage
                  ? "Restricted"
                  : usageLoading
                    ? "…"
                    : aiSuccessRate === null
                      ? "—"
                      : `${aiSuccessRate}%`,
                icon: "ph-hand-peace",
                card: "bg-success-gradient-100",
                accent: "success",
                change: !canViewUsage
                  ? "No access"
                  : usage?.execution_count
                    ? `${usage.execution_count} runs`
                    : "No runs"
              },
              {
                label: "Open Tasks",
                value: String(openTasks),
                icon: "ph-user-switch",
                card: "bg-warning-gradient-100",
                accent: "warning",
                change: `${activeWork} active`
              },
              {
                label: "Knowledge Sources",
                value: String(brainSources),
                icon: "ph-clock-countdown",
                card: "bg-info-gradient-100",
                accent: "info",
                change: "Connected"
              }
            ].map((item) => (
              <div key={item.label} className="flex sm:col-span-6">
                <div className={`${item.card} relative z-[1] mb-6 w-full rounded-lg border border-border-color p-5`}>
                  <div className="relative mb-5 h-10 w-10">
                    <div className={`absolute -bottom-1 left-1/2 h-9 w-9 -translate-x-1/2 rounded-full bg-${item.accent}`} />
                    <div className={`relative z-10 flex h-full w-full items-center justify-center rounded-full border border-white bg-white/70 text-2xl text-${item.accent} backdrop-blur-[14px]`}>
                      <i className={`ph-duotone ${item.icon}`} aria-hidden="true" />
                    </div>
                  </div>
                  <p className="mb-2 text-dark">{item.label}</p>
                  <div className="flex items-center gap-2">
                    <h2 className="text-xl lg:text-lg">{item.value}</h2>
                    <span className="inline-flex items-center rounded-md border border-success bg-success-50 px-2 py-1 text-[10px] font-medium text-success">
                      <i className="ph-duotone ph-trend-up mr-1" aria-hidden="true" /> {item.change}
                    </span>
                  </div>
                </div>
              </div>
            ))}

            <div className="flex sm:col-span-12">
              <div className="relative mb-6 flex w-full flex-col justify-between overflow-hidden rounded-lg border border-border-color bg-white dark:bg-[#17111f]">
                <div className="flex items-center justify-between gap-2 p-5">
                  <div>
                    <p className="mb-1">Business Pipeline</p>
                    <h2 className="text-xl lg:text-lg">
                      {formatCurrency(pipelineValue)}
                      <span className="ml-1 text-sm font-semibold">· {openOpportunities} opportunities</span>
                    </h2>
                  </div>
                  <div className="relative flex h-10 w-10 items-center justify-center rounded-full bg-primary-50 text-2xl text-primary">
                    <i className="ph-duotone ph-chart-line-up" aria-hidden="true" />
                  </div>
                </div>
                <div className="dreams-storage-wave" aria-hidden="true">
                  <span /><span /><span /><span /><span /><span /><span /><span /><span /><span />
                </div>
              </div>
            </div>
          </div>
        </div>

        <div className="flex xl:col-span-7 2xl:col-span-8">
          <div className="mb-6 w-full rounded-lg border border-border-color bg-white p-5 dark:bg-[#17111f]">
            <div className="mb-5 flex flex-wrap items-center justify-between gap-2">
              <h2 className="inline-flex items-center text-lg lg:text-[17px]">
                <i className="ph-duotone ph-chart-area mr-2" aria-hidden="true" />
                AI Usage &amp; Estimated Cost
              </h2>
              <select
                value={periodDays}
                onChange={(event) => setPeriodDays(Number(event.target.value) as UsagePeriod)}
                className="rounded-lg border border-border-color bg-white px-3 py-2 text-sm text-gray-900 outline-none dark:bg-[#211a2a] dark:text-white"
                aria-label="AI usage period"
                disabled={!canViewUsage}
              >
                <option value={1}>Today</option>
                <option value={7}>Last 7 days</option>
                <option value={30}>Last 30 days</option>
                <option value={366}>Last year</option>
              </select>
            </div>

            <div className="mb-5 flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-2 rounded-lg border border-border-color p-3">
                <p>Estimated AI cost:</p>
                <h3 className="text-xl lg:text-lg">
                  {usageLoading ? "Loading…" : formatAiCost(usage?.cost_microusd ?? 0)}
                </h3>
                <span className="inline-flex items-center rounded-md border border-success bg-success-50 px-2 py-1 text-[10px] font-medium text-success">
                  <i className="ph-duotone ph-pulse mr-1" aria-hidden="true" />
                  {usage?.execution_count ?? 0} executions · {usage?.total_tokens ?? 0} tokens
                </span>
              </div>
              <div className="flex items-center gap-2">
                <span className="inline-flex items-center rounded-md border border-border-color bg-light px-2 py-1 text-[10px] font-medium text-gray-900">
                  <i className="ph-fill ph-circle mr-1 text-[8px] text-primary" /> Tokens
                </span>
                <span className="inline-flex items-center rounded-md border border-border-color bg-light px-2 py-1 text-[10px] font-medium text-gray-900">
                  <i className="ph-fill ph-circle mr-1 text-[8px] text-warning" /> Estimated cost
                </span>
              </div>
            </div>

            <div className="mb-4 border-b border-border-color pb-4">
              {!canViewUsage ? (
                <div className="flex min-h-[220px] items-center justify-center rounded-lg border border-dashed border-border-color p-6 text-center text-sm">
                  AI usage permission is required to view tenant token and cost evidence.
                </div>
              ) : usageError ? (
                <div className="flex min-h-[220px] items-center justify-center rounded-lg border border-danger-100 bg-danger-50 p-6 text-center text-sm text-danger">
                  {usageError}
                </div>
              ) : usageLoading ? (
                <Skeleton className="h-[220px] w-full rounded-lg" />
              ) : modelUsage.length ? (
                <>
                  <div className="dreams-cost-chart" role="img" aria-label={`${periodDays}-day live AI usage by model`}>
                    <div className="dreams-cost-chart__grid" />
                    {modelUsage.map((item) => {
                      const tokenHeight = item.total_tokens
                        ? Math.max(8, Math.round((item.total_tokens / maxModelTokens) * 100))
                        : 0;
                      const costHeight = item.cost_microusd
                        ? Math.max(8, Math.round((item.cost_microusd / maxModelCost) * 100))
                        : 0;
                      return (
                        <div
                          key={item.model_key}
                          className="dreams-cost-chart__column"
                          title={`${item.model_name}: ${item.total_tokens} tokens, ${formatAiCost(item.cost_microusd)}`}
                        >
                          <span className="dreams-cost-chart__bar dreams-cost-chart__bar--primary" style={{ height: `${tokenHeight}%` }} />
                          <span className="dreams-cost-chart__bar dreams-cost-chart__bar--warning" style={{ height: `${costHeight}%` }} />
                        </div>
                      );
                    })}
                  </div>
                  <div className="mt-3 flex flex-wrap justify-center gap-2">
                    {modelUsage.map((item) => (
                      <span key={item.model_key} className="rounded-md border border-border-color bg-light px-2 py-1 text-[10px] font-medium text-gray-900">
                        {item.model_name} · {item.execution_count} runs
                      </span>
                    ))}
                  </div>
                </>
              ) : (
                <div className="flex min-h-[220px] items-center justify-center rounded-lg border border-dashed border-border-color p-6 text-center text-sm">
                  No AI executions are recorded for this period. No usage chart has been fabricated.
                </div>
              )}
            </div>

            <div>
              <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                <p className="font-semibold text-gray-900 dark:text-white">Live Control Breakdown</p>
                <span className="text-[10px]">Relative current volume</span>
              </div>
              <div className="grid grid-cols-1 gap-6 sm:grid-cols-3">
                {controlBreakdown.map((item) => {
                  const width = item.value
                    ? Math.max(6, Math.round((item.value / maxControlValue) * 100))
                    : 0;
                  return (
                    <div key={item.label} className="rounded-lg border border-border-color bg-linear-gradient-200 p-3 shadow-inset">
                      <div className="mb-3 flex items-center justify-between gap-2">
                        <p>{item.label}</p>
                        <p className="font-semibold text-gray-900 dark:text-white">{item.value}</p>
                      </div>
                      <div className="h-2 w-full rounded-lg bg-border-color">
                        <div
                          className={`h-2 rounded-lg ${item.color} bg-[linear-gradient(45deg,rgba(255,255,255,.15)_25%,transparent_25%,transparent_50%,rgba(255,255,255,.15)_50%,rgba(255,255,255,.15)_75%,transparent_75%,transparent)] bg-[length:1rem_1rem]`}
                          style={{ width: `${width}%` }}
                        />
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          </div>
        </div>
      </section>

      {snapshot.system_status === "attention" ? (
        <Notice tone="warning" icon={<WarningCircle size={20} />} title="Owner attention is required">
          {snapshot.critical_approvals ? `${snapshot.critical_approvals} critical approval request(s) are waiting. ` : ""}
          {snapshot.failed_jobs ? `${snapshot.failed_jobs} job(s) need review.` : ""}
        </Notice>
      ) : (
        <Notice tone="success" icon={<CheckCircle size={20} />} title="Business controls are healthy">
          No critical approval or failed job is currently recorded.
        </Notice>
      )}

      <section className="mt-6 grid grid-cols-1 gap-x-6 xl:grid-cols-12">
        <div className="flex xl:col-span-7 2xl:col-span-8">
          <div className="mb-6 w-full rounded-lg border border-border-color bg-white p-5 dark:bg-[#17111f]">
            <div className="mb-5 flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="inline-flex items-center text-lg lg:text-[17px]">
                  <i className="ph-duotone ph-chart-bar mr-2" aria-hidden="true" />
                  Current Business Activity
                </h2>
                <p className="mt-1 text-xs">Live command-center counts, normalized only for visual comparison</p>
              </div>
              <Link href={`${base}/jobs`} className="dreams-small-icon-button" aria-label="Open jobs">
                <ArrowRight size={14} />
              </Link>
            </div>

            <div className="dreams-content-chart" role="img" aria-label="Current live business activity mix">
              {activityMix.map((item) => {
                const height = item.value
                  ? Math.max(8, Math.round((item.value / maxActivity) * 100))
                  : 0;
                return (
                  <div key={item.label} className="dreams-content-chart__group" title={`${item.label}: ${item.value}`}>
                    <span style={{ height: `${height}%` }} />
                  </div>
                );
              })}
            </div>

            <div className="mt-4 flex flex-wrap items-center justify-center gap-2">
              {activityMix.map((item) => (
                <span key={item.label} className="inline-flex items-center rounded-md border border-border-color bg-light px-2 py-1 text-[10px] font-medium text-gray-900">
                  <i className={`ph-fill ph-circle mr-1 text-[8px] ${item.color}`} /> {item.label}: {item.value}
                </span>
              ))}
            </div>
          </div>
        </div>

        <div className="flex xl:col-span-5 2xl:col-span-4">
          <div className="mb-6 w-full rounded-lg border border-border-color bg-white p-5 dark:bg-[#17111f]">
            <div className="mb-5 flex flex-wrap items-center justify-between gap-2">
              <h2 className="inline-flex items-center text-lg lg:text-[17px]">
                <i className="ph-duotone ph-brain mr-2" aria-hidden="true" />
                Live Agents Status
              </h2>
              <Link href={`${base}/workforce/agents`} className="text-xs font-semibold text-primary hover:underline">
                View all
              </Link>
            </div>

            {!canViewAgents ? (
              <div className="rounded-lg border border-dashed border-border-color p-6 text-center text-sm">
                Agent registry permission is required to view the AI workforce.
              </div>
            ) : agentsError ? (
              <div className="rounded-lg border border-danger-100 bg-danger-50 p-4 text-center text-sm text-danger">
                {agentsError}
              </div>
            ) : visibleAgents.length ? (
              <div className="space-y-4">
                {visibleAgents.map((agent, index) => {
                  const attention = agent.status === "review" || agent.status === "paused";
                  const presence = agent.status === "working"
                    ? "bg-success"
                    : attention
                      ? "bg-warning"
                      : "bg-info";
                  const statusClass = attention
                    ? "border-warning bg-warning-50 text-warning"
                    : agent.status === "working"
                      ? "border-success bg-success-50 text-success"
                      : "border-info bg-info-50 text-info";
                  return (
                    <div key={agent.id} className="flex items-center gap-3 border-b border-border-color pb-4 last:border-0 last:pb-0">
                      <div className="relative">
                        <img
                          src={avatarFor(index)}
                          alt={`${agent.display_name}, ${agent.role_title}`}
                          className="h-11 w-11 rounded-full object-cover"
                        />
                        <span className={`absolute bottom-0 right-0 h-3 w-3 rounded-full border-2 border-white ${presence}`} />
                      </div>
                      <div className="min-w-0 flex-1">
                        <p className="truncate text-sm font-semibold text-dark">{agent.display_name}</p>
                        <p className="mt-0.5 truncate text-[11px]">{agent.role_title}</p>
                      </div>
                      <span className={`rounded-md border px-2 py-1 text-[10px] font-medium ${statusClass}`}>
                        {humanStatus(agent.status)}
                      </span>
                    </div>
                  );
                })}
              </div>
            ) : (
              <div className="rounded-lg border border-dashed border-border-color p-6 text-center text-sm">
                No AI employee records are available for this workspace.
              </div>
            )}

            <Link href={`${base}/workforce/agents`} className="mt-5 flex h-10 items-center justify-center gap-2 rounded-lg bg-primary text-sm font-semibold text-white hover:opacity-90">
              Manage AI Workforce <ArrowRight size={15} />
            </Link>
          </div>
        </div>
      </section>

      <section className="grid grid-cols-1 gap-x-6 xl:grid-cols-12">
        <div className="flex xl:col-span-8">
          <div className="mb-6 w-full overflow-hidden rounded-lg border border-border-color bg-white dark:bg-[#17111f]">
            <div className="flex items-center justify-between gap-3 p-5">
              <div>
                <h2 className="text-lg">Recent Business Activity</h2>
                <p className="mt-1 text-xs">Live governed actions across the workspace</p>
              </div>
              <Badge tone="info">{snapshot.recent_activity.length} updates</Badge>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full min-w-[620px] text-left">
                <thead>
                  <tr className="border-y border-border-color bg-light text-[10px] font-semibold uppercase tracking-[0.08em] text-[#6a7282]">
                    <th className="px-5 py-3">Activity</th>
                    <th className="px-5 py-3">Resource</th>
                    <th className="px-5 py-3">Status</th>
                    <th className="px-5 py-3 text-right">Time</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border-color">
                  {snapshot.recent_activity.length ? snapshot.recent_activity.map((item) => (
                    <tr key={item.id} className="text-xs">
                      <td className="px-5 py-4">
                        <div className="flex items-center gap-3">
                          <span className="flex h-8 w-8 items-center justify-center rounded-full bg-primary-50 text-primary">
                            <ClockCounterClockwise size={15} weight="duotone" />
                          </span>
                          <span className="font-semibold text-dark">{humanizeAction(item.action)}</span>
                        </div>
                      </td>
                      <td className="px-5 py-4">
                        {humanizeAction(item.resource_type)}
                        {item.resource_id ? ` · ${item.resource_id.slice(0, 8)}` : ""}
                      </td>
                      <td className="px-5 py-4">
                        <Badge tone={item.outcome === "success" ? "success" : "warning"}>{item.outcome}</Badge>
                      </td>
                      <td className="px-5 py-4 text-right">{formatRelativeTime(item.created_at)}</td>
                    </tr>
                  )) : (
                    <tr>
                      <td colSpan={4} className="px-5 py-12 text-center text-sm">
                        No recent activity is recorded.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </div>

        <div className="flex xl:col-span-4">
          <div className="mb-6 w-full rounded-lg border border-border-color bg-white p-5 dark:bg-[#17111f]">
            <h2 className="inline-flex items-center text-lg">
              <Database size={18} className="mr-2 text-primary" />
              Operating System Pulse
            </h2>
            <div className="mt-5 space-y-3">
              {[
                ["Pending approvals", snapshot.pending_approvals, <Gavel size={17} key="gavel" />],
                ["Active work", activeWork, <Pulse size={17} key="pulse" />],
                ["AI workforce", activeAgents, <Robot size={17} key="robot" />],
                ["Knowledge sources", brainSources, <Database size={17} key="database" />]
              ].map(([label, value, icon]) => (
                <div key={String(label)} className="flex items-center gap-3 rounded-lg border border-border-color bg-light p-3">
                  <span className="flex h-9 w-9 items-center justify-center rounded-full bg-white text-primary">
                    {icon}
                  </span>
                  <span className="flex-1 text-xs font-medium">{label}</span>
                  <strong className="text-lg text-dark">{value}</strong>
                </div>
              ))}
            </div>
            <div className="mt-4 rounded-lg border border-primary-100 bg-primary-50 p-4">
              <div className="flex gap-3">
                <Sparkle size={18} weight="fill" className="mt-0.5 shrink-0 text-primary" />
                <p className="text-[11px] leading-5 text-[#5e4a72]">
                  External AI execution remains disabled until provider routing, budgets and approval policies are approved.
                </p>
              </div>
            </div>
          </div>
        </div>
      </section>
    </div>
  );
}
