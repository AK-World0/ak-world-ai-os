"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { ArrowRight } from "@phosphor-icons/react/ArrowRight";
import { Briefcase } from "@phosphor-icons/react/Briefcase";
import { ChartLineUp } from "@phosphor-icons/react/ChartLineUp";
import { CheckCircle } from "@phosphor-icons/react/CheckCircle";
import { Clock } from "@phosphor-icons/react/Clock";
import { Lightbulb } from "@phosphor-icons/react/Lightbulb";
import { LockKey } from "@phosphor-icons/react/LockKey";
import { Megaphone } from "@phosphor-icons/react/Megaphone";
import { Robot } from "@phosphor-icons/react/Robot";
import { Sparkle } from "@phosphor-icons/react/Sparkle";
import { Target } from "@phosphor-icons/react/Target";
import { WarningCircle } from "@phosphor-icons/react/WarningCircle";
import { Badge, Card, CardHeader, EmptyState, KpiCard, Notice, Progress, Skeleton } from "@ak-world/ui";
import { useAuth } from "../../../../../components/auth/auth-provider";
import { CreatorWorkItemPanel } from "../../../../../components/creator-work-item-panel";
import { apiFetch, formatRelativeTime } from "../../../../../lib/api-client";
import type {
  AIExecutionRead,
  ApprovalRead,
  JobRead,
  JobRuntimeRead,
  ProjectRead,
  RevenueLeadRead,
  RevenueOpportunityRead,
  RevenueOverview,
  RevenueSignalRead,
  TaskRead
} from "../../../../../lib/api-types";

type Tone = "neutral" | "brand" | "info" | "success" | "warning" | "danger";

type DeliveryEvidence = {
  id: string;
  kind: "Project" | "Task";
  title: string;
  detail: string;
  status: string;
  priority: string;
  progress: number;
  updatedAt: string;
};

const marketingTerms = [
  "marketing",
  "campaign",
  "advertising",
  "advert",
  "google ads",
  "paid media",
  "social",
  "content",
  "creative",
  "video",
  "brand",
  "seo",
  "landing page",
  "newsletter",
  "email marketing",
  "lead generation",
  "demand generation",
  "growth"
];

function containsMarketingEvidence(value: unknown) {
  const normalized = JSON.stringify(value ?? "").toLowerCase();
  return marketingTerms.some((term) => normalized.includes(term));
}

function statusTone(status: string): Tone {
  const normalized = status.toLowerCase();
  if (["completed", "done", "approved", "won", "healthy", "success"].includes(normalized)) return "success";
  if (["failed", "blocked", "rejected", "cancelled", "lost", "critical"].includes(normalized)) return "danger";
  if (["pending", "review", "waiting_approval", "human_review", "paused", "on_hold"].includes(normalized)) return "warning";
  if (["active", "running", "queued", "scheduled", "qualified", "new", "reviewed"].includes(normalized)) return "info";
  return "neutral";
}

function priorityTone(priority: string): Tone {
  if (priority === "P1") return "danger";
  if (priority === "P2") return "warning";
  if (priority === "P3") return "info";
  return "neutral";
}

function money(cents: number) {
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    maximumFractionDigits: 0
  }).format(cents / 100);
}

function plural(value: number, singular: string, pluralValue = `${singular}s`) {
  return `${value} ${value === 1 ? singular : pluralValue}`;
}

export default function MarketingCommandCenterPage() {
  const params = useParams<{ workspace: string }>();
  const workspace = params.workspace ?? "ak-world";
  const base = `/app/${encodeURIComponent(workspace)}`;

  const { hasPermission } = useAuth();
  const canViewRevenue = hasPermission("revenue.view");
  const canViewProjects = hasPermission("projects.view");
  const canManageProjects = hasPermission("projects.manage");
  const canViewJobs = hasPermission("jobs.view");
  const canViewApprovals = hasPermission("approvals.view");
  const canViewAIUsage = hasPermission("ai.usage.view");

  const [overview, setOverview] = useState<RevenueOverview | null>(null);
  const [signals, setSignals] = useState<RevenueSignalRead[]>([]);
  const [leads, setLeads] = useState<RevenueLeadRead[]>([]);
  const [opportunities, setOpportunities] = useState<RevenueOpportunityRead[]>([]);
  const [projects, setProjects] = useState<ProjectRead[]>([]);
  const [tasks, setTasks] = useState<TaskRead[]>([]);
  const [jobs, setJobs] = useState<JobRead[]>([]);
  const [runtime, setRuntime] = useState<JobRuntimeRead | null>(null);
  const [approvals, setApprovals] = useState<ApprovalRead[]>([]);
  const [executions, setExecutions] = useState<AIExecutionRead[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;

    async function load() {
      setLoading(true);
      setError(null);

      try {
        const [
          overviewValue,
          signalsValue,
          leadsValue,
          opportunitiesValue,
          projectsValue,
          tasksValue,
          jobsValue,
          runtimeValue,
          approvalsValue,
          executionsValue
        ] = await Promise.all([
          canViewRevenue
            ? apiFetch<RevenueOverview>(`/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/revenue/overview`)
            : Promise.resolve(null),
          canViewRevenue
            ? apiFetch<RevenueSignalRead[]>(`/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/revenue/signals`)
            : Promise.resolve([]),
          canViewRevenue
            ? apiFetch<RevenueLeadRead[]>(`/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/revenue/leads`)
            : Promise.resolve([]),
          canViewRevenue
            ? apiFetch<RevenueOpportunityRead[]>(`/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/revenue/opportunities`)
            : Promise.resolve([]),
          canViewProjects
            ? apiFetch<ProjectRead[]>(`/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/projects`)
            : Promise.resolve([]),
          canViewProjects
            ? apiFetch<TaskRead[]>(`/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/tasks`)
            : Promise.resolve([]),
          canViewJobs
            ? apiFetch<JobRead[]>(`/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/jobs`)
            : Promise.resolve([]),
          canViewJobs
            ? apiFetch<JobRuntimeRead>(`/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/jobs/runtime`)
            : Promise.resolve(null),
          canViewApprovals
            ? apiFetch<ApprovalRead[]>(`/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/approvals`)
            : Promise.resolve([]),
          canViewAIUsage
            ? apiFetch<AIExecutionRead[]>(`/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/ai/executions?limit=20`)
            : Promise.resolve([])
        ]);

        if (!active) return;

        setOverview(overviewValue);
        setSignals(signalsValue);
        setLeads(leadsValue);
        setOpportunities(opportunitiesValue);
        setProjects(projectsValue);
        setTasks(tasksValue);
        setJobs(jobsValue);
        setRuntime(runtimeValue);
        setApprovals(approvalsValue);
        setExecutions(executionsValue);
      } catch (caught) {
        if (!active) return;
        setError(caught instanceof Error ? caught.message : "Unable to load governed marketing evidence.");
      } finally {
        if (active) setLoading(false);
      }
    }

    void load();
    return () => {
      active = false;
    };
  }, [
    canViewAIUsage,
    canViewApprovals,
    canViewJobs,
    canViewProjects,
    canViewRevenue,
    workspace
  ]);

  const marketingProjects = useMemo(
    () => projects.filter((project) => containsMarketingEvidence(project)),
    [projects]
  );
  const marketingTasks = useMemo(
    () => tasks.filter((task) => containsMarketingEvidence(task)),
    [tasks]
  );
  const marketingJobs = useMemo(
    () => jobs.filter((job) => containsMarketingEvidence(job)),
    [jobs]
  );
  const marketingApprovals = useMemo(
    () => approvals.filter((approval) => containsMarketingEvidence(approval)),
    [approvals]
  );
  const marketingExecutions = useMemo(
    () => executions.filter((execution) => containsMarketingEvidence(execution)),
    [executions]
  );

  const deliveryEvidence = useMemo<DeliveryEvidence[]>(
    () =>
      [
        ...marketingProjects.map((project) => ({
          id: project.id,
          kind: "Project" as const,
          title: project.name,
          detail: project.description || "No project description recorded.",
          status: project.status,
          priority: project.priority,
          progress: project.progress,
          updatedAt: project.updated_at
        })),
        ...marketingTasks.map((task) => ({
          id: task.id,
          kind: "Task" as const,
          title: task.title,
          detail: task.description || "No task description recorded.",
          status: task.status,
          priority: task.priority,
          progress: task.progress,
          updatedAt: task.updated_at
        }))
      ]
        .sort((a, b) => Date.parse(b.updatedAt) - Date.parse(a.updatedAt))
        .slice(0, 10),
    [marketingProjects, marketingTasks]
  );

  const qualifiedLeads = leads.filter((lead) => lead.status === "qualified").length;
  const humanReviewLeads = leads.filter((lead) => lead.status === "human_review").length;
  const openOpportunities = opportunities.filter(
    (opportunity) => !["won", "lost"].includes(opportunity.stage)
  ).length;
  const activeDeliveryItems =
    marketingProjects.filter((project) => ["planned", "active"].includes(project.status)).length +
    marketingTasks.filter((task) => task.status !== "done").length;
  const pendingMarketingApprovals = marketingApprovals.filter(
    (approval) => approval.status === "pending"
  );
  const blockedMarketingTasks = marketingTasks.filter((task) => task.status === "blocked");
  const failedMarketingJobs = marketingJobs.filter((job) => job.status === "failed");
  const activeMarketingJobs = marketingJobs.filter((job) =>
    ["scheduled", "queued", "running", "waiting_approval"].includes(job.status)
  );
  const liveWorkers = runtime?.workers.filter((worker) => !worker.is_stale).length ?? 0;
  const completedLearningExecutions = marketingExecutions.filter(
    (execution) => execution.status === "completed"
  ).length;
  const evidenceRecords =
    signals.length +
    marketingProjects.length +
    marketingTasks.length +
    marketingJobs.length +
    marketingApprovals.length +
    marketingExecutions.length;

  const priorityItems = [
    pendingMarketingApprovals.length
      ? {
          title: "Marketing approvals require review",
          detail: `${plural(pendingMarketingApprovals.length, "approval")} waiting for a recorded human decision.`,
          tone: "warning" as Tone,
          href: `${base}/approvals`
        }
      : null,
    blockedMarketingTasks.length
      ? {
          title: "Blocked marketing delivery work",
          detail: `${plural(blockedMarketingTasks.length, "task")} blocked in Projects & Tasks.`,
          tone: "danger" as Tone,
          href: `${base}/projects`
        }
      : null,
    failedMarketingJobs.length
      ? {
          title: "Failed marketing-related job evidence",
          detail: `${plural(failedMarketingJobs.length, "job")} recorded as failed in the Job / Run Center.`,
          tone: "danger" as Tone,
          href: `${base}/jobs`
        }
      : null,
    humanReviewLeads
      ? {
          title: "Qualified demand needs human review",
          detail: `${plural(humanReviewLeads, "lead")} recorded in the human-review stage.`,
          tone: "warning" as Tone,
          href: `${base}/revenue/leads`
        }
      : null,
    overview?.signals_new
      ? {
          title: "New market intelligence is awaiting review",
          detail: `${plural(overview.signals_new, "signal")} recorded as new in Revenue Intelligence.`,
          tone: "info" as Tone,
          href: `${base}/intelligence/revenue`
        }
      : null
  ].filter((item): item is NonNullable<typeof item> => item !== null);

  const lifecycle = [
    { step: "01", label: "Research", value: signals.length, detail: "Revenue intelligence signals" },
    {
      step: "02",
      label: "Plan",
      value: marketingProjects.filter((project) => ["planned", "active"].includes(project.status)).length,
      detail: "Marketing-related projects"
    },
    {
      step: "03",
      label: "Produce",
      value: marketingTasks.filter((task) => ["todo", "in_progress", "review"].includes(task.status)).length,
      detail: "Open delivery tasks"
    },
    { step: "04", label: "Review", value: pendingMarketingApprovals.length, detail: "Pending approvals" },
    { step: "05", label: "Learn", value: completedLearningExecutions, detail: "Completed AI evidence records" }
  ];

  if (loading) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-36" />
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {Array.from({ length: 4 }).map((_, index) => (
            <Skeleton key={index} className="h-32" />
          ))}
        </div>
        <Skeleton className="h-[420px]" />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-5 xl:flex-row xl:items-end xl:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone="brand">Module 13</Badge>
            <Badge tone="success">Live governed evidence</Badge>
            <Badge tone="warning">Campaign engine not connected</Badge>
          </div>
          <h1 className="mt-3 text-2xl font-bold tracking-tight md:text-3xl">Marketing Command Center</h1>
          <p className="mt-2 max-w-3xl text-sm leading-6 text-[var(--text-secondary)]">
            Inspect verified demand, delivery, approval, runtime and AI evidence that can support marketing decisions without implying live campaign creation, publishing or advertising control.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Link
            href={`${base}/intelligence/revenue`}
            className="inline-flex min-h-10 items-center gap-2 rounded-[var(--radius-md)] border border-[var(--border-strong)] bg-[var(--surface)] px-4 text-sm font-semibold transition hover:border-[var(--ak-brand-300)] hover:text-[var(--ak-brand-700)]"
          >
            <Lightbulb size={16} />
            Open intelligence brief
          </Link>
          <div
            aria-disabled="true"
            className="inline-flex min-h-10 cursor-not-allowed items-center gap-2 rounded-[var(--radius-md)] border border-dashed border-[var(--border-strong)] bg-[var(--surface-muted)] px-4 text-sm font-semibold text-[var(--text-tertiary)]"
          >
            <Megaphone size={16} />
            Campaign engine unavailable
          </div>
        </div>
      </div>
      <CreatorWorkItemPanel
        workspace={workspace}
        moduleKey="marketing"
        moduleLabel="marketing"
        projects={projects}
        canManage={canManageProjects}
        defaultTitle="Marketing campaign work item"
        defaultDescription="Persistent marketing planning record. This creates governed project/task evidence only; campaign publishing, ad-account writes, spend control and external analytics remain unavailable."
        labels={["marketing", "campaign"]}
        onProjectCreated={(project) => setProjects((current) => [project, ...current])}
        onTaskCreated={(task) => setTasks((current) => [task, ...current])}
      />


      {error ? (
        <Notice tone="danger" icon={<WarningCircle size={19} />} title="Marketing evidence could not be loaded">
          {error}
        </Notice>
      ) : null}

      {!canViewRevenue || !canViewProjects || !canViewJobs || !canViewApprovals || !canViewAIUsage ? (
        <Notice tone="warning" icon={<LockKey size={19} />} title="Permission-limited evidence">
          This page only requests data allowed by your current role. Missing permissions produce restricted sections rather than fabricated metrics.
        </Notice>
      ) : null}

      <Notice tone="info" icon={<LockKey size={19} />} title="Governed marketing boundary">
        Persistent marketing work items can now be created through the governed Projects & Tasks API. Dedicated campaign objects, channel publishing, ad-account writes, audience changes, spend control, attribution and external analytics are not connected.
      </Notice>

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard
          label="Qualified leads"
          value={canViewRevenue ? String(overview?.leads_qualified ?? qualifiedLeads) : "Restricted"}
          change={canViewRevenue ? `${humanReviewLeads} need human review` : "Requires revenue.view"}
          icon={<Target size={20} weight="duotone" />}
        />
        <KpiCard
          label="Open opportunities"
          value={canViewRevenue ? String(overview?.opportunities_open ?? openOpportunities) : "Restricted"}
          change={canViewRevenue ? money(overview?.pipeline_value_cents ?? 0) : "Requires revenue.view"}
          icon={<ChartLineUp size={20} weight="duotone" />}
        />
        <KpiCard
          label="Marketing work items"
          value={canViewProjects ? String(activeDeliveryItems) : "Restricted"}
          change={canViewProjects ? `${marketingProjects.length} projects · ${marketingTasks.length} tasks` : "Requires projects.view"}
          icon={<Briefcase size={20} weight="duotone" />}
        />
        <KpiCard
          label="Evidence records"
          value={String(evidenceRecords)}
          change={`${plural(activeMarketingJobs.length, "active job")} · ${plural(liveWorkers, "live worker")}`}
          icon={<Sparkle size={20} weight="duotone" />}
        />
      </div>

      <div className="grid gap-6 2xl:grid-cols-[1.55fr_1fr]">
        <Card>
          <CardHeader
            title="Marketing delivery evidence"
            description="Marketing-related projects and tasks detected from live workspace records. These are delivery records, not campaign-platform objects."
            action={
              <Link href={`${base}/projects`} className="text-xs font-semibold text-[var(--ak-brand-600)] hover:underline">
                Open Projects
              </Link>
            }
          />
          {deliveryEvidence.length ? (
            <div className="overflow-x-auto">
              <table className="min-w-full text-left text-sm">
                <thead className="bg-[var(--surface-muted)] text-[11px] uppercase tracking-wide text-[var(--text-tertiary)]">
                  <tr>
                    <th className="px-5 py-3 font-semibold">Record</th>
                    <th className="px-4 py-3 font-semibold">Status</th>
                    <th className="px-4 py-3 font-semibold">Priority</th>
                    <th className="px-4 py-3 font-semibold">Progress</th>
                    <th className="px-5 py-3 font-semibold">Updated</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--border-subtle)]">
                  {deliveryEvidence.map((item) => (
                    <tr key={`${item.kind}-${item.id}`}>
                      <td className="max-w-[430px] px-5 py-4">
                        <div className="flex flex-wrap items-center gap-2">
                          <Badge>{item.kind}</Badge>
                          <p className="font-semibold">{item.title}</p>
                        </div>
                        <p className="mt-2 line-clamp-2 text-xs leading-5 text-[var(--text-secondary)]">{item.detail}</p>
                      </td>
                      <td className="px-4 py-4">
                        <Badge tone={statusTone(item.status)}>{item.status.replaceAll("_", " ")}</Badge>
                      </td>
                      <td className="px-4 py-4">
                        <Badge tone={priorityTone(item.priority)}>{item.priority}</Badge>
                      </td>
                      <td className="min-w-[180px] px-4 py-4">
                        <Progress value={item.progress} label={`${item.progress}% complete`} />
                      </td>
                      <td className="whitespace-nowrap px-5 py-4 text-xs text-[var(--text-secondary)]">
                        {formatRelativeTime(item.updatedAt)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="p-5">
              <EmptyState
                icon={<Briefcase size={32} />}
                title={canViewProjects ? "No marketing delivery records found" : "Project evidence is restricted"}
                description={
                  canViewProjects
                    ? "Create and label real work in Projects & Tasks; this page will surface matching evidence without inventing campaigns."
                    : "Your role does not include projects.view."
                }
              />
            </div>
          )}
        </Card>

        <Card>
          <CardHeader
            title="Evidence requiring attention"
            description="Live approval, delivery, runtime and demand conditions ranked without invented recommendations."
          />
          {priorityItems.length ? (
            <div className="space-y-3 p-5">
              {priorityItems.slice(0, 6).map((item) => (
                <Link
                  key={item.title}
                  href={item.href}
                  className="block rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4 transition hover:border-[var(--ak-brand-300)]"
                >
                  <div className="flex items-start gap-3">
                    <Badge tone={item.tone}>{item.tone === "danger" ? "Action" : "Review"}</Badge>
                    <div className="min-w-0 flex-1">
                      <p className="text-sm font-semibold">{item.title}</p>
                      <p className="mt-1 text-xs leading-5 text-[var(--text-secondary)]">{item.detail}</p>
                    </div>
                    <ArrowRight size={16} className="mt-1 shrink-0 text-[var(--text-tertiary)]" />
                  </div>
                </Link>
              ))}
            </div>
          ) : (
            <div className="p-5">
              <EmptyState
                icon={<CheckCircle size={32} />}
                title="No urgent marketing evidence recorded"
                description="No pending marketing approvals, blocked tasks, failed jobs, human-review leads or new signals are currently visible."
              />
            </div>
          )}
        </Card>
      </div>

      <Card>
        <CardHeader
          title="Revenue intelligence signals"
          description="Persistent workspace signals with source, confidence and status. This is recorded evidence—not live web research or campaign performance."
          action={
            <Link href={`${base}/intelligence/revenue`} className="text-xs font-semibold text-[var(--ak-brand-600)] hover:underline">
              Open Revenue Intelligence
            </Link>
          }
        />
        {signals.length ? (
          <div className="grid gap-4 p-5 lg:grid-cols-2 2xl:grid-cols-3">
            {signals.slice(0, 6).map((signal) => (
              <div key={signal.id} className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <Badge tone={statusTone(signal.status)}>{signal.status.replaceAll("_", " ")}</Badge>
                  <Badge tone="info">{signal.confidence}% confidence</Badge>
                </div>
                <p className="mt-4 text-[11px] font-semibold uppercase tracking-wide text-[var(--text-tertiary)]">
                  {signal.source_label || "Source not recorded"}
                </p>
                <h2 className="mt-2 text-base font-bold leading-6">{signal.title}</h2>
                <p className="mt-2 text-sm leading-6 text-[var(--text-secondary)]">
                  {signal.summary || "No signal summary recorded."}
                </p>
                <div className="mt-4 grid gap-3 sm:grid-cols-2">
                  <Progress value={signal.score} label={`Score ${signal.score}`} />
                  <Progress value={signal.confidence} label={`Confidence ${signal.confidence}%`} />
                </div>
                <p className="mt-4 text-xs text-[var(--text-tertiary)]">
                  Market: {signal.market || "Not recorded"} · Detected {formatRelativeTime(signal.detected_at)}
                </p>
              </div>
            ))}
          </div>
        ) : (
          <div className="p-5">
            <EmptyState
              icon={<Lightbulb size={32} />}
              title={canViewRevenue ? "No revenue signals recorded" : "Revenue intelligence is restricted"}
              description={
                canViewRevenue
                  ? "Signals created in Revenue Intelligence will appear here as marketing decision evidence."
                  : "Your role does not include revenue.view."
              }
            />
          </div>
        )}
      </Card>

      <div className="grid gap-6 2xl:grid-cols-[1.35fr_1fr]">
        <Card>
          <CardHeader
            title="Governed marketing learning loop"
            description="A live count of records supporting each stage. The stages describe the operating model; they do not claim automated campaign execution."
            action={<Badge>Read-only model</Badge>}
          />
          <div className="grid gap-3 p-5 md:grid-cols-5">
            {lifecycle.map((item, index) => (
              <div key={item.step} className="relative rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4">
                <div className="flex items-center justify-between gap-3">
                  <span className="text-xs font-bold text-[var(--text-tertiary)]">{item.step}</span>
                  <Badge tone={item.value ? "info" : "neutral"}>{item.value}</Badge>
                </div>
                <p className="mt-4 text-sm font-bold">{item.label}</p>
                <p className="mt-1 text-xs leading-5 text-[var(--text-secondary)]">{item.detail}</p>
                {index < lifecycle.length - 1 ? (
                  <ArrowRight
                    size={16}
                    className="absolute -right-5 top-1/2 z-10 hidden -translate-y-1/2 text-[var(--text-tertiary)] md:block"
                  />
                ) : null}
              </div>
            ))}
          </div>
        </Card>

        <Card>
          <CardHeader
            title="Runtime evidence"
            description="Marketing-related job records and worker availability from the governed job runtime."
            action={
              <Link href={`${base}/jobs`} className="text-xs font-semibold text-[var(--ak-brand-600)] hover:underline">
                Open Job / Run Center
              </Link>
            }
          />
          <div className="grid gap-3 p-5 sm:grid-cols-2">
            <div className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4">
              <div className="flex items-center gap-2 text-[var(--text-secondary)]">
                <Clock size={18} />
                <p className="text-xs font-semibold uppercase tracking-wide">Marketing jobs</p>
              </div>
              <p className="mt-3 text-2xl font-bold">{canViewJobs ? marketingJobs.length : "—"}</p>
              <p className="mt-1 text-xs text-[var(--text-secondary)]">
                {canViewJobs ? `${activeMarketingJobs.length} active · ${failedMarketingJobs.length} failed` : "Requires jobs.view"}
              </p>
            </div>
            <div className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4">
              <div className="flex items-center gap-2 text-[var(--text-secondary)]">
                <Robot size={18} />
                <p className="text-xs font-semibold uppercase tracking-wide">Live workers</p>
              </div>
              <p className="mt-3 text-2xl font-bold">{canViewJobs ? liveWorkers : "—"}</p>
              <p className="mt-1 text-xs text-[var(--text-secondary)]">
                {canViewJobs
                  ? runtime?.broker_available
                    ? `Queue: ${runtime.queue_name}`
                    : "Broker unavailable"
                  : "Requires jobs.view"}
              </p>
            </div>
          </div>

          <div className="border-t border-[var(--border-subtle)] p-5">
            <p className="text-xs font-semibold uppercase tracking-wide text-[var(--text-tertiary)]">Recent marketing AI evidence</p>
            {marketingExecutions.length ? (
              <div className="mt-3 space-y-3">
                {marketingExecutions.slice(0, 4).map((execution) => (
                  <div key={execution.id} className="rounded-[var(--radius-md)] bg-[var(--surface-muted)] p-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <p className="text-sm font-semibold">{execution.task_type.replaceAll("_", " ")}</p>
                      <Badge tone={statusTone(execution.status)}>{execution.status}</Badge>
                    </div>
                    <p className="mt-1 line-clamp-2 text-xs leading-5 text-[var(--text-secondary)]">
                      {execution.input_preview || "No input preview recorded."}
                    </p>
                    <p className="mt-2 text-[11px] text-[var(--text-tertiary)]">
                      {execution.provider_name || "Provider not recorded"} · {formatRelativeTime(execution.created_at)} · External actions:{" "}
                      {execution.external_actions_allowed ? "allowed" : "blocked"}
                    </p>
                  </div>
                ))}
              </div>
            ) : (
              <p className="mt-3 text-xs leading-5 text-[var(--text-secondary)]">
                {canViewAIUsage
                  ? "No marketing-related AI execution evidence is currently recorded."
                  : "AI execution evidence requires ai.usage.view."}
              </p>
            )}
          </div>
        </Card>
      </div>

      <div className="grid gap-6 xl:grid-cols-2">
        <Card>
          <CardHeader title="Governance and evidence rules" description="Marketing decisions must remain tied to persistent, reviewable workspace evidence." />
          <div className="space-y-3 p-5">
            {[
              ["Verified business records only", "Metrics on this page come from Revenue, Projects, Jobs, Approvals and AI execution APIs.", "success" as Tone],
              ["Human authority remains visible", "Pending approvals and human-review demand are surfaced without auto-approving or auto-launching anything.", "warning" as Tone],
              ["No invented performance", "The page does not calculate ROI, attribution, reach, conversion rate or influenced revenue without connected sources.", "success" as Tone]
            ].map(([title, detail, tone]) => (
              <div key={title} className="flex items-start gap-3 rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4">
                {tone === "warning" ? (
                  <WarningCircle size={19} className="mt-0.5 shrink-0 text-[var(--warning-text)]" />
                ) : (
                  <CheckCircle size={19} className="mt-0.5 shrink-0 text-[var(--success-text)]" />
                )}
                <div>
                  <p className="text-sm font-semibold">{title}</p>
                  <p className="mt-1 text-xs leading-5 text-[var(--text-secondary)]">{detail}</p>
                </div>
              </div>
            ))}
          </div>
        </Card>

        <Card>
          <CardHeader title="Unavailable marketing capabilities" description="These controls remain intentionally absent until dedicated connectors, schemas and approval flows exist." />
          <div className="grid gap-3 p-5 sm:grid-cols-2">
            {[
              ["Campaign objects", "No create, edit, launch or pause API"],
              ["Publishing", "No social, email or ad-platform write"],
              ["Spend control", "No budget or bidding changes"],
              ["Performance attribution", "No connected reach, clicks, conversions or ROI"]
            ].map(([title, detail]) => (
              <div key={title} className="rounded-[var(--radius-md)] border border-dashed border-[var(--border-strong)] bg-[var(--surface-muted)] p-4">
                <div className="flex items-center gap-2">
                  <LockKey size={17} className="text-[var(--text-tertiary)]" />
                  <p className="text-sm font-semibold">{title}</p>
                </div>
                <p className="mt-2 text-xs leading-5 text-[var(--text-secondary)]">{detail}</p>
              </div>
            ))}
          </div>
        </Card>
      </div>
    </div>
  );
}
