"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { ArrowRight } from "@phosphor-icons/react/ArrowRight";
import { Briefcase } from "@phosphor-icons/react/Briefcase";
import { CalendarDots } from "@phosphor-icons/react/CalendarDots";
import { CheckCircle } from "@phosphor-icons/react/CheckCircle";
import { Clock } from "@phosphor-icons/react/Clock";
import { InstagramLogo } from "@phosphor-icons/react/InstagramLogo";
import { LinkedinLogo } from "@phosphor-icons/react/LinkedinLogo";
import { Lightbulb } from "@phosphor-icons/react/Lightbulb";
import { LockKey } from "@phosphor-icons/react/LockKey";
import { Plus } from "@phosphor-icons/react/Plus";
import { Robot } from "@phosphor-icons/react/Robot";
import { Sparkle } from "@phosphor-icons/react/Sparkle";
import { TiktokLogo } from "@phosphor-icons/react/TiktokLogo";
import { WarningCircle } from "@phosphor-icons/react/WarningCircle";
import { YoutubeLogo } from "@phosphor-icons/react/YoutubeLogo";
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
  dueAt: string | null;
  updatedAt: string;
};

const socialTerms = [
  "social media",
  "social campaign",
  "content calendar",
  "content production",
  "community management",
  "linkedin",
  "instagram",
  "facebook",
  "tiktok",
  "youtube",
  "reel",
  "carousel",
  "caption",
  "hashtag",
  "short-form",
  "short form",
  "publishing",
  "publish",
  "channel content"
];

function containsSocialEvidence(value: unknown) {
  const normalized = JSON.stringify(value ?? "").toLowerCase();
  return socialTerms.some((term) => normalized.includes(term));
}

function statusTone(status: string): Tone {
  const normalized = status.toLowerCase();
  if (["completed", "done", "approved", "healthy", "success"].includes(normalized)) return "success";
  if (["failed", "blocked", "rejected", "cancelled", "critical"].includes(normalized)) return "danger";
  if (["pending", "review", "waiting_approval", "paused", "on_hold"].includes(normalized)) return "warning";
  if (["active", "running", "queued", "scheduled", "new", "reviewed"].includes(normalized)) return "info";
  return "neutral";
}

function priorityTone(priority: string): Tone {
  if (priority === "P1") return "danger";
  if (priority === "P2") return "warning";
  if (priority === "P3") return "info";
  return "neutral";
}

function plural(value: number, singular: string, pluralValue = `${singular}s`) {
  return `${value} ${value === 1 ? singular : pluralValue}`;
}

export default function SocialMediaStudioPage() {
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

  const [signals, setSignals] = useState<RevenueSignalRead[]>([]);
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
          signalsValue,
          projectsValue,
          tasksValue,
          jobsValue,
          runtimeValue,
          approvalsValue,
          executionsValue
        ] = await Promise.all([
          canViewRevenue
            ? apiFetch<RevenueSignalRead[]>(`/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/revenue/signals`)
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

        setSignals(signalsValue);
        setProjects(projectsValue);
        setTasks(tasksValue);
        setJobs(jobsValue);
        setRuntime(runtimeValue);
        setApprovals(approvalsValue);
        setExecutions(executionsValue);
      } catch (caught) {
        if (!active) return;
        setError(caught instanceof Error ? caught.message : "Unable to load governed social evidence.");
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

  const socialSignals = useMemo(
    () => signals.filter((signal) => containsSocialEvidence(signal)),
    [signals]
  );
  const socialProjects = useMemo(
    () => projects.filter((project) => containsSocialEvidence(project)),
    [projects]
  );
  const socialTasks = useMemo(
    () => tasks.filter((task) => containsSocialEvidence(task)),
    [tasks]
  );
  const socialJobs = useMemo(
    () => jobs.filter((job) => containsSocialEvidence(job)),
    [jobs]
  );
  const socialApprovals = useMemo(
    () => approvals.filter((approval) => containsSocialEvidence(approval)),
    [approvals]
  );
  const socialExecutions = useMemo(
    () => executions.filter((execution) => containsSocialEvidence(execution)),
    [executions]
  );

  const deliveryEvidence = useMemo<DeliveryEvidence[]>(
    () =>
      [
        ...socialProjects.map((project) => ({
          id: project.id,
          kind: "Project" as const,
          title: project.name,
          detail: project.description || "No project description recorded.",
          status: project.status,
          priority: project.priority,
          progress: project.progress,
          dueAt: project.due_at,
          updatedAt: project.updated_at
        })),
        ...socialTasks.map((task) => ({
          id: task.id,
          kind: "Task" as const,
          title: task.title,
          detail: task.description || "No task description recorded.",
          status: task.status,
          priority: task.priority,
          progress: task.progress,
          dueAt: task.due_at,
          updatedAt: task.updated_at
        }))
      ]
        .sort((a, b) => Date.parse(b.updatedAt) - Date.parse(a.updatedAt))
        .slice(0, 10),
    [socialProjects, socialTasks]
  );

  const dueDateEvidence = useMemo(
    () =>
      socialTasks
        .filter((task) => task.due_at)
        .sort((a, b) => Date.parse(a.due_at ?? "") - Date.parse(b.due_at ?? ""))
        .slice(0, 8),
    [socialTasks]
  );

  const pendingApprovals = socialApprovals.filter((approval) => approval.status === "pending");
  const blockedTasks = socialTasks.filter((task) => task.status === "blocked");
  const failedJobs = socialJobs.filter((job) => job.status === "failed");
  const activeJobs = socialJobs.filter((job) =>
    ["scheduled", "queued", "running", "waiting_approval"].includes(job.status)
  );
  const openDeliveryItems =
    socialProjects.filter((project) => ["planned", "active"].includes(project.status)).length +
    socialTasks.filter((task) => task.status !== "done").length;
  const completedAIExecutions = socialExecutions.filter(
    (execution) => execution.status === "completed"
  ).length;
  const liveWorkers = runtime?.workers.filter((worker) => !worker.is_stale).length ?? 0;
  const evidenceRecords =
    socialSignals.length +
    socialProjects.length +
    socialTasks.length +
    socialJobs.length +
    socialApprovals.length +
    socialExecutions.length;

  const attentionItems = [
    pendingApprovals.length
      ? {
          title: "Social publishing evidence needs approval",
          detail: `${plural(pendingApprovals.length, "approval")} waiting for a recorded human decision.`,
          tone: "warning" as Tone,
          href: `${base}/approvals`
        }
      : null,
    blockedTasks.length
      ? {
          title: "Blocked social delivery work",
          detail: `${plural(blockedTasks.length, "task")} blocked in Projects & Tasks.`,
          tone: "danger" as Tone,
          href: `${base}/projects`
        }
      : null,
    failedJobs.length
      ? {
          title: "Failed social-related job evidence",
          detail: `${plural(failedJobs.length, "job")} recorded as failed in the Job / Run Center.`,
          tone: "danger" as Tone,
          href: `${base}/jobs`
        }
      : null,
    socialSignals.filter((signal) => signal.status === "new").length
      ? {
          title: "New social market signals need review",
          detail: `${plural(socialSignals.filter((signal) => signal.status === "new").length, "signal")} recorded as new.`,
          tone: "info" as Tone,
          href: `${base}/intelligence/revenue`
        }
      : null
  ].filter((item): item is NonNullable<typeof item> => item !== null);

  const lifecycle = [
    {
      step: "01",
      label: "Research",
      value: socialSignals.length,
      detail: "Recorded audience and market signals"
    },
    {
      step: "02",
      label: "Plan",
      value: socialProjects.filter((project) => ["planned", "active"].includes(project.status)).length,
      detail: "Social-related projects"
    },
    {
      step: "03",
      label: "Produce",
      value: socialTasks.filter((task) => ["todo", "in_progress", "review"].includes(task.status)).length,
      detail: "Open content delivery tasks"
    },
    {
      step: "04",
      label: "Review",
      value: pendingApprovals.length,
      detail: "Pending approval records"
    },
    {
      step: "05",
      label: "Learn",
      value: completedAIExecutions,
      detail: "Completed AI evidence records"
    }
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
            <Badge tone="brand">Module 14</Badge>
            <Badge tone="success">Live governed evidence</Badge>
            <Badge tone="warning">Publishing engine not connected</Badge>
          </div>
          <h1 className="mt-3 text-2xl font-bold tracking-tight md:text-3xl">Social Media Studio</h1>
          <p className="mt-2 max-w-3xl text-sm leading-6 text-[var(--text-secondary)]">
            Inspect verified social delivery, review, runtime, market and AI evidence without implying live content creation, scheduling, channel connection or publishing control.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Link
            href={`${base}/projects`}
            className="inline-flex min-h-10 items-center gap-2 rounded-[var(--radius-md)] border border-[var(--border-strong)] bg-[var(--surface)] px-4 text-sm font-semibold transition hover:border-[var(--ak-brand-300)] hover:text-[var(--ak-brand-700)]"
          >
            <Briefcase size={16} />
            Open content delivery
          </Link>
          <div
            aria-disabled="true"
            className="inline-flex min-h-10 cursor-not-allowed items-center gap-2 rounded-[var(--radius-md)] border border-dashed border-[var(--border-strong)] bg-[var(--surface-muted)] px-4 text-sm font-semibold text-[var(--text-tertiary)]"
          >
            <Plus size={16} />
            Content generation unavailable
          </div>
        </div>
      </div>
      <CreatorWorkItemPanel
        workspace={workspace}
        moduleKey="social"
        moduleLabel="social content"
        projects={projects}
        canManage={canManageProjects}
        defaultTitle="Social content work item"
        defaultDescription="Persistent social content planning record. This creates governed project/task evidence only; content generation, platform scheduling, publishing and community replies remain unavailable."
        labels={["social", "content"]}
        onProjectCreated={(project) => setProjects((current) => [project, ...current])}
        onTaskCreated={(task) => setTasks((current) => [task, ...current])}
      />


      {error ? (
        <Notice tone="danger" icon={<WarningCircle size={19} />} title="Social evidence could not be loaded">
          {error}
        </Notice>
      ) : null}

      {!canViewRevenue || !canViewProjects || !canViewJobs || !canViewApprovals || !canViewAIUsage ? (
        <Notice tone="warning" icon={<LockKey size={19} />} title="Permission-limited evidence">
          This page only requests data allowed by your current role. Restricted sections stay empty instead of showing fabricated social metrics.
        </Notice>
      ) : null}

      <Notice tone="info" icon={<LockKey size={19} />} title="Governed social boundary">
        Persistent social delivery work items can now be created through the governed Projects & Tasks API. Dedicated content generation, platform scheduling, publishing, community replies, audience changes, paid promotion and external analytics are not connected.
      </Notice>

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard
          label="Open social work"
          value={canViewProjects ? String(openDeliveryItems) : "Restricted"}
          change={canViewProjects ? `${socialProjects.length} projects · ${socialTasks.length} tasks` : "Requires projects.view"}
          icon={<Briefcase size={20} weight="duotone" />}
        />
        <KpiCard
          label="Pending approvals"
          value={canViewApprovals ? String(pendingApprovals.length) : "Restricted"}
          change={canViewApprovals ? `${socialApprovals.length} social approval records` : "Requires approvals.view"}
          icon={<WarningCircle size={20} weight="duotone" />}
        />
        <KpiCard
          label="Social runtime jobs"
          value={canViewJobs ? String(activeJobs.length) : "Restricted"}
          change={canViewJobs ? `${plural(liveWorkers, "live worker")} · ${failedJobs.length} failed` : "Requires jobs.view"}
          icon={<Clock size={20} weight="duotone" />}
        />
        <KpiCard
          label="Evidence records"
          value={String(evidenceRecords)}
          change={`${socialSignals.length} signals · ${socialExecutions.length} AI records`}
          icon={<Sparkle size={20} weight="duotone" />}
        />
      </div>

      <div className="grid gap-6 2xl:grid-cols-[1.55fr_1fr]">
        <Card>
          <CardHeader
            title="Social delivery evidence"
            description="Social-related projects and tasks detected from live workspace records. These are work records, not social-platform posts."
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
                title={canViewProjects ? "No social delivery records found" : "Project evidence is restricted"}
                description={
                  canViewProjects
                    ? "Create and label real social work in Projects & Tasks; this page will surface matching evidence without inventing posts."
                    : "Your role does not include projects.view."
                }
              />
            </div>
          )}
        </Card>

        <Card>
          <CardHeader
            title="Evidence requiring attention"
            description="Live approval, delivery, runtime and market conditions without invented publishing recommendations."
          />
          {attentionItems.length ? (
            <div className="space-y-3 p-5">
              {attentionItems.slice(0, 6).map((item) => (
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
                title="No urgent social evidence recorded"
                description="No pending social approvals, blocked tasks, failed jobs or new social signals are currently visible."
              />
            </div>
          )}
        </Card>
      </div>

      <div className="grid gap-6 2xl:grid-cols-[1.3fr_1fr]">
        <Card>
          <CardHeader
            title="Due-date evidence"
            description="Task due dates from Projects & Tasks. This is a delivery planning view—not a connected publishing calendar."
            action={<Badge tone="warning">Not a publish schedule</Badge>}
          />
          {dueDateEvidence.length ? (
            <div className="grid gap-3 p-5 md:grid-cols-2">
              {dueDateEvidence.map((task) => (
                <div key={task.id} className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <Badge tone={statusTone(task.status)}>{task.status.replaceAll("_", " ")}</Badge>
                    <div className="flex items-center gap-1.5 text-xs text-[var(--text-secondary)]">
                      <CalendarDots size={15} />
                      {task.due_at ? formatRelativeTime(task.due_at) : "No due date"}
                    </div>
                  </div>
                  <p className="mt-3 text-sm font-semibold">{task.title}</p>
                  <p className="mt-1 line-clamp-2 text-xs leading-5 text-[var(--text-secondary)]">
                    {task.description || "No task description recorded."}
                  </p>
                  <div className="mt-3">
                    <Progress value={task.progress} label={`${task.progress}% complete`} />
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <div className="p-5">
              <EmptyState
                icon={<CalendarDots size={32} />}
                title={canViewProjects ? "No social task due dates found" : "Due-date evidence is restricted"}
                description={
                  canViewProjects
                    ? "Add due dates to real social delivery tasks to populate this planning view."
                    : "Your role does not include projects.view."
                }
              />
            </div>
          )}
        </Card>

        <Card>
          <CardHeader
            title="Channel connection boundary"
            description="No social network credentials or publishing APIs are active in this sprint."
          />
          <div className="space-y-3 p-5">
            {[
              [LinkedinLogo, "LinkedIn", "No connector"],
              [InstagramLogo, "Instagram / Facebook", "No connector"],
              [TiktokLogo, "TikTok", "No connector"],
              [YoutubeLogo, "YouTube", "No connector"]
            ].map(([Icon, name, detail]) => (
              <div
                key={String(name)}
                className="flex items-center gap-3 rounded-[var(--radius-md)] border border-dashed border-[var(--border-strong)] bg-[var(--surface-muted)] p-4"
              >
                <div className="flex h-10 w-10 items-center justify-center rounded-[var(--radius-md)] bg-[var(--surface)]">
                  <Icon size={20} />
                </div>
                <div className="min-w-0 flex-1">
                  <p className="text-sm font-semibold">{name as string}</p>
                  <p className="mt-1 text-xs text-[var(--text-secondary)]">{detail as string}</p>
                </div>
                <Badge tone="warning">Unavailable</Badge>
              </div>
            ))}
          </div>
        </Card>
      </div>

      <Card>
        <CardHeader
          title="Recorded social market signals"
          description="Persistent Revenue Intelligence records matching social channels or content themes. This is not live trend scraping or platform analytics."
          action={
            <Link href={`${base}/intelligence/revenue`} className="text-xs font-semibold text-[var(--ak-brand-600)] hover:underline">
              Open Revenue Intelligence
            </Link>
          }
        />
        {socialSignals.length ? (
          <div className="grid gap-4 p-5 lg:grid-cols-2 2xl:grid-cols-3">
            {socialSignals.slice(0, 6).map((signal) => (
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
              title={canViewRevenue ? "No social market signals recorded" : "Revenue intelligence is restricted"}
              description={
                canViewRevenue
                  ? "Social-related signals recorded in Revenue Intelligence will appear here."
                  : "Your role does not include revenue.view."
              }
            />
          </div>
        )}
      </Card>

      <div className="grid gap-6 2xl:grid-cols-[1.35fr_1fr]">
        <Card>
          <CardHeader
            title="Governed social operating loop"
            description="Live record counts supporting each stage. The stages do not claim automated creation, scheduling or publishing."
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
            title="Runtime and AI evidence"
            description="Social-related job records, live worker availability and recent AI execution evidence."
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
                <p className="text-xs font-semibold uppercase tracking-wide">Social jobs</p>
              </div>
              <p className="mt-3 text-2xl font-bold">{canViewJobs ? socialJobs.length : "—"}</p>
              <p className="mt-1 text-xs text-[var(--text-secondary)]">
                {canViewJobs ? `${activeJobs.length} active · ${failedJobs.length} failed` : "Requires jobs.view"}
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
            <p className="text-xs font-semibold uppercase tracking-wide text-[var(--text-tertiary)]">Recent social AI evidence</p>
            {socialExecutions.length ? (
              <div className="mt-3 space-y-3">
                {socialExecutions.slice(0, 4).map((execution) => (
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
                  ? "No social-related AI execution evidence is currently recorded."
                  : "AI execution evidence requires ai.usage.view."}
              </p>
            )}
          </div>
        </Card>
      </div>

      <div className="grid gap-6 xl:grid-cols-2">
        <Card>
          <CardHeader title="Publishing safety" description="Human authority and persistent evidence remain visible before any future external action." />
          <div className="space-y-3 p-5">
            {[
              ["Approved evidence only", "Claims and creative decisions must be tied to persistent workspace records.", "success" as Tone],
              ["Human review for public actions", "Pending publishing-related approvals remain visible and cannot be auto-resolved here.", "warning" as Tone],
              ["No invented performance", "This page does not claim reach, engagement, follower growth, clicks or conversions without connected analytics.", "success" as Tone]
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
          <CardHeader title="Unavailable social capabilities" description="These controls remain intentionally absent until dedicated connectors, schemas and approval flows exist." />
          <div className="grid gap-3 p-5 sm:grid-cols-2">
            {[
              ["Content objects", "No create, edit or version API"],
              ["Scheduling", "No platform publishing calendar"],
              ["Publishing and replies", "No social-network write actions"],
              ["Performance analytics", "No connected reach, engagement or conversion data"]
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
