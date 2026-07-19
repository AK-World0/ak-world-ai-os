"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import { useParams } from "next/navigation";
import { ArrowRight } from "@phosphor-icons/react/ArrowRight";
import { Browser } from "@phosphor-icons/react/Browser";
import { CheckCircle } from "@phosphor-icons/react/CheckCircle";
import { Code } from "@phosphor-icons/react/Code";
import { Desktop } from "@phosphor-icons/react/Desktop";
import { DeviceMobile } from "@phosphor-icons/react/DeviceMobile";
import { DeviceTablet } from "@phosphor-icons/react/DeviceTablet";
import { GitBranch } from "@phosphor-icons/react/GitBranch";
import { GlobeHemisphereWest } from "@phosphor-icons/react/GlobeHemisphereWest";
import { Gavel } from "@phosphor-icons/react/Gavel";
import { LockKey } from "@phosphor-icons/react/LockKey";
import { Pulse } from "@phosphor-icons/react/Pulse";
import { RocketLaunch } from "@phosphor-icons/react/RocketLaunch";
import { ShieldCheck } from "@phosphor-icons/react/ShieldCheck";
import { Sparkle } from "@phosphor-icons/react/Sparkle";
import { Stack } from "@phosphor-icons/react/Stack";
import { WarningCircle } from "@phosphor-icons/react/WarningCircle";
import { Badge, Card, CardHeader, KpiCard, Notice, Progress, Skeleton } from "@ak-world/ui";
import { useAuth } from "../../../../../../components/auth/auth-provider";
import { CreatorWorkItemPanel } from "../../../../../../components/creator-work-item-panel";
import { apiFetch, formatRelativeTime, humanizeAction } from "../../../../../../lib/api-client";
import type {
  AIExecutionRead,
  ApprovalRead,
  JobRead,
  JobRuntimeRead,
  ProjectRead,
  TaskRead
} from "../../../../../../lib/api-types";

function searchableRecord(record: unknown) {
  try {
    return JSON.stringify(record).toLowerCase();
  } catch {
    return "";
  }
}

function isWebsiteEvidence(record: unknown) {
  return /(website|web site|web-development|web development|landing page|frontend|seo|domain|hosting|deployment|deploy|responsive|accessibility)/i.test(
    searchableRecord(record)
  );
}

function taskTone(status: TaskRead["status"]) {
  if (status === "done") return "success" as const;
  if (status === "blocked") return "danger" as const;
  if (status === "review") return "warning" as const;
  if (status === "in_progress") return "brand" as const;
  return "neutral" as const;
}

function jobTone(status: JobRead["status"]) {
  if (status === "completed") return "success" as const;
  if (status === "failed") return "danger" as const;
  if (status === "running") return "brand" as const;
  if (["queued", "scheduled", "waiting_approval", "paused"].includes(status)) return "warning" as const;
  return "neutral" as const;
}

function approvalTone(risk: ApprovalRead["risk_level"]) {
  if (risk === "P1") return "danger" as const;
  if (risk === "P2") return "warning" as const;
  if (risk === "P3") return "info" as const;
  return "neutral" as const;
}

function executionTone(status: string) {
  return status === "completed" || status === "success"
    ? "success" as const
    : status === "failed"
      ? "danger" as const
      : "warning" as const;
}

export default function WebsiteBuilderPage() {
  const params = useParams<{ workspace: string }>();
  const workspace = params.workspace ?? "ak-world";
  const base = `/app/${workspace}`;
  const { hasPermission } = useAuth();

  const canViewProjects = hasPermission("projects.view");
  const canManageProjects = hasPermission("projects.manage");
  const canViewJobs = hasPermission("jobs.view");
  const canViewApprovals = hasPermission("approvals.view");
  const canViewAiUsage = hasPermission("ai.usage.view");

  const [projects, setProjects] = useState<ProjectRead[]>([]);
  const [tasks, setTasks] = useState<TaskRead[]>([]);
  const [jobs, setJobs] = useState<JobRead[]>([]);
  const [runtime, setRuntime] = useState<JobRuntimeRead | null>(null);
  const [approvals, setApprovals] = useState<ApprovalRead[]>([]);
  const [executions, setExecutions] = useState<AIExecutionRead[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);

    try {
      const projectRead = canViewProjects
        ? Promise.all([
            apiFetch<ProjectRead[]>(`/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/projects`),
            apiFetch<TaskRead[]>(`/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/tasks`)
          ])
        : Promise.resolve<[ProjectRead[], TaskRead[]]>([[], []]);

      const jobRead = canViewJobs
        ? Promise.all([
            apiFetch<JobRead[]>(`/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/jobs`),
            apiFetch<JobRuntimeRead>(`/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/jobs/runtime`)
          ])
        : Promise.resolve<[JobRead[], JobRuntimeRead | null]>([[], null]);

      const approvalRead = canViewApprovals
        ? apiFetch<ApprovalRead[]>(`/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/approvals`)
        : Promise.resolve<ApprovalRead[]>([]);

      const executionRead = canViewAiUsage
        ? apiFetch<AIExecutionRead[]>(
            `/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/ai/executions?limit=10`
          )
        : Promise.resolve<AIExecutionRead[]>([]);

      const [[projectData, taskData], [jobData, runtimeData], approvalData, executionData] =
        await Promise.all([projectRead, jobRead, approvalRead, executionRead]);

      setProjects(projectData);
      setTasks(taskData);
      setJobs(jobData);
      setRuntime(runtimeData);
      setApprovals(approvalData);
      setExecutions(executionData);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to load governed website delivery evidence.");
    } finally {
      setLoading(false);
    }
  }, [canViewAiUsage, canViewApprovals, canViewJobs, canViewProjects, workspace]);

  useEffect(() => {
    void load();
  }, [load]);

  const websiteProjects = useMemo(() => projects.filter(isWebsiteEvidence), [projects]);
  const websiteProjectIds = useMemo(() => new Set(websiteProjects.map((project) => project.id)), [websiteProjects]);
  const websiteTasks = useMemo(
    () => tasks.filter((task) => websiteProjectIds.has(task.project_id ?? "") || isWebsiteEvidence(task)),
    [tasks, websiteProjectIds]
  );
  const websiteJobs = useMemo(() => jobs.filter(isWebsiteEvidence), [jobs]);
  const websiteApprovals = useMemo(
    () => approvals.filter((item) => item.status === "pending" && isWebsiteEvidence(item)),
    [approvals]
  );
  const websiteExecutions = useMemo(() => executions.filter(isWebsiteEvidence), [executions]);

  const openTasks = websiteTasks.filter((task) => task.status !== "done").length;
  const blockedTasks = websiteTasks.filter((task) => task.status === "blocked").length;
  const completedTasks = websiteTasks.filter((task) => task.status === "done").length;
  const runningJobs = websiteJobs.filter((job) => job.status === "running").length;
  const failedJobs = websiteJobs.filter((job) => job.status === "failed").length;
  const activeWorkers = runtime?.workers.filter((worker) => !worker.is_stale && worker.status !== "offline").length ?? 0;
  const highRiskApprovals = websiteApprovals.filter(
    (item) => item.risk_level === "P1" || item.risk_level === "P2"
  ).length;

  const deliveryProgress = useMemo(() => {
    if (!websiteTasks.length) return 0;
    return Math.round(websiteTasks.reduce((sum, task) => sum + task.progress, 0) / websiteTasks.length);
  }, [websiteTasks]);

  const lifecycle = [
    {
      label: "Requirements",
      status: websiteProjects.length ? "Recorded" : "Not recorded",
      tone: websiteProjects.length ? "success" as const : "neutral" as const
    },
    {
      label: "Planning",
      status: websiteTasks.length ? "Evidence found" : "No task evidence",
      tone: websiteTasks.length ? "info" as const : "neutral" as const
    },
    {
      label: "Build",
      status: runningJobs || websiteTasks.some((task) => task.status === "in_progress") ? "In progress" : "No active run",
      tone: runningJobs || websiteTasks.some((task) => task.status === "in_progress") ? "brand" as const : "neutral" as const
    },
    {
      label: "QA",
      status: websiteJobs.some((job) => /qa|test|accessibility|responsive/i.test(searchableRecord(job))) ? "Evidence found" : "Not recorded",
      tone: websiteJobs.some((job) => /qa|test|accessibility|responsive/i.test(searchableRecord(job))) ? "warning" as const : "neutral" as const
    },
    {
      label: "Approval",
      status: websiteApprovals.length ? `${websiteApprovals.length} pending` : "No pending gate",
      tone: websiteApprovals.length ? "warning" as const : "success" as const
    },
    {
      label: "Preview",
      status: "Unavailable",
      tone: "neutral" as const
    },
    {
      label: "Deploy",
      status: "Unavailable",
      tone: "neutral" as const
    }
  ];

  if (loading) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-28" />
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {Array.from({ length: 4 }).map((_, index) => <Skeleton key={index} className="h-36" />)}
        </div>
        <Skeleton className="h-[640px]" />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 xl:flex-row xl:items-end xl:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone="brand">Module 17</Badge>
            <Badge tone="success">Governed website delivery evidence</Badge>
            <Badge>Website engine not connected</Badge>
          </div>
          <h1 className="mt-3 text-2xl font-bold tracking-tight md:text-3xl">Website Builder</h1>
          <p className="mt-2 max-w-3xl text-sm leading-6 text-[var(--text-secondary)]">
            Inspect live website-related projects, tasks, jobs, approvals and safe AI analysis while
            repository generation, responsive build artifacts, hosting, domain changes and deployment remain unavailable.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link
            href={`${base}/projects`}
            className="inline-flex h-10 items-center justify-center gap-2 rounded-[var(--radius-md)] border border-[var(--border-subtle)] bg-[var(--surface-card)] px-4 text-sm font-semibold hover:bg-[var(--surface-muted)]"
          >
            <Stack size={16} /> Open Projects
          </Link>
          <Link
            href={`${base}/ai`}
            className="inline-flex h-10 items-center justify-center gap-2 rounded-[var(--radius-md)] bg-[var(--ak-brand-600)] px-4 text-sm font-semibold text-white hover:bg-[var(--ak-brand-700)]"
          >
            <Sparkle size={16} /> Open Builder AI
          </Link>
        </div>
      </div>
      <CreatorWorkItemPanel
        workspace={workspace}
        moduleKey="website-builder"
        moduleLabel="website delivery"
        projects={projects}
        canManage={canManageProjects}
        defaultTitle="Website delivery task"
        defaultDescription="Persistent website delivery planning record. This creates governed project/task evidence only; it does not generate website source, connect domains, change hosting or deploy a site."
        labels={["website", "builder", "web"]}
        onProjectCreated={(project) => setProjects((current) => [project, ...current])}
        onTaskCreated={(task) => setTasks((current) => [task, ...current])}
      />


      {error ? (
        <Notice tone="danger" icon={<WarningCircle size={19} />} title="Website delivery evidence unavailable">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <span>{error}</span>
            <button
              type="button"
              onClick={() => void load()}
              className="rounded-[var(--radius-sm)] border border-current px-3 py-1.5 text-xs font-semibold"
            >
              Retry
            </button>
          </div>
        </Notice>
      ) : null}

      <Notice tone="warning" icon={<LockKey size={19} />} title="Governed website-builder boundary">
        Persistent website delivery work items can now be created through the governed Projects & Tasks API.
        Website output surfaces remain read-only: this module does not create or edit source files, render a website build,
        connect a domain, change hosting, publish content or deploy to staging or production.
        The visual concept below is explicitly reference-only and is not a persisted website artifact.
      </Notice>

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard
          label="Website projects"
          value={String(websiteProjects.length)}
          change={`${projects.length} total project records inspected`}
          icon={<GlobeHemisphereWest size={20} weight="duotone" />}
        />
        <KpiCard
          label="Delivery progress"
          value={`${deliveryProgress}%`}
          change={`${completedTasks} of ${websiteTasks.length} website tasks done`}
          icon={<CheckCircle size={20} weight="duotone" />}
        />
        <KpiCard
          label="Website runtime"
          value={String(runningJobs)}
          change={`${activeWorkers} active workers · ${failedJobs} failed website jobs`}
          icon={<Pulse size={20} weight="duotone" />}
        />
        <KpiCard
          label="Deployment"
          value="Unavailable"
          change={`${highRiskApprovals} high-risk gates · ${blockedTasks} blocked tasks`}
          icon={<RocketLaunch size={20} weight="duotone" />}
        />
      </div>

      <Card>
        <CardHeader
          title="Evidence-derived website lifecycle"
          description="Conservative lifecycle states derived from current tenant records; unavailable capabilities remain explicit."
          action={<Badge tone="info">Read-only evidence</Badge>}
        />
        <div className="grid gap-3 p-5 md:grid-cols-4 2xl:grid-cols-7">
          {lifecycle.map((step, index) => (
            <div key={step.label} className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4">
              <div className="flex items-center justify-between gap-3">
                <span className="flex h-7 w-7 items-center justify-center rounded-full bg-[var(--surface-muted)] text-xs font-bold">
                  {index + 1}
                </span>
                <Badge tone={step.tone}>{step.status}</Badge>
              </div>
              <p className="mt-4 text-sm font-semibold">{step.label}</p>
            </div>
          ))}
        </div>
      </Card>

      <div className="grid gap-6 2xl:grid-cols-[0.9fr_1.4fr_0.9fr]">
        <Card>
          <CardHeader
            title="Live website project register"
            description="Website-related project records matched from the persistent Projects API."
            action={<Link href={`${base}/projects`} className="text-xs font-semibold text-[var(--ak-brand-600)] hover:underline">View all</Link>}
          />
          {canViewProjects ? (
            websiteProjects.length ? (
              <div className="divide-y divide-[var(--border-subtle)]">
                {websiteProjects.slice(0, 5).map((project) => (
                  <div key={project.id} className="px-5 py-4">
                    <div className="flex items-start justify-between gap-3">
                      <div className="min-w-0">
                        <p className="truncate text-sm font-semibold">{project.name}</p>
                        <p className="mt-1 line-clamp-2 text-xs leading-5 text-[var(--text-secondary)]">
                          {project.description || "No website project description recorded."}
                        </p>
                      </div>
                      <Badge tone={project.status === "active" ? "brand" : project.status === "completed" ? "success" : "neutral"}>
                        {humanizeAction(project.status)}
                      </Badge>
                    </div>
                    <div className="mt-3"><Progress value={project.progress} label={`${project.progress}%`} /></div>
                    <p className="mt-2 text-[10px] font-semibold text-[var(--text-tertiary)]">
                      {project.completed_task_count}/{project.task_count} tasks · updated {formatRelativeTime(project.updated_at)}
                    </p>
                  </div>
                ))}
              </div>
            ) : (
              <div className="p-8 text-center">
                <GlobeHemisphereWest size={30} className="mx-auto text-[var(--text-tertiary)]" />
                <p className="mt-3 text-sm font-semibold">No website-scoped project is recorded.</p>
                <p className="mt-1 text-xs leading-5 text-[var(--text-secondary)]">
                  Create a persistent website project and tasks in Projects before claiming delivery progress.
                </p>
              </div>
            )
          ) : (
            <div className="p-8 text-center text-sm text-[var(--text-secondary)]">
              Projects permission is required to inspect website scope.
            </div>
          )}
        </Card>

        <Card>
          <CardHeader
            title="Reference website concept"
            description="Static visual reference only; this is not generated from a repository or deployable build."
            action={
              <div className="flex items-center gap-1 rounded-[var(--radius-sm)] border border-[var(--border-subtle)] bg-[var(--surface-muted)] p-1">
                <button type="button" disabled aria-label="Desktop preview unavailable" className="cursor-not-allowed rounded px-2 py-1 text-[var(--text-tertiary)] opacity-60"><Desktop size={15} /></button>
                <button type="button" disabled aria-label="Tablet preview unavailable" className="cursor-not-allowed rounded px-2 py-1 text-[var(--text-tertiary)] opacity-60"><DeviceTablet size={15} /></button>
                <button type="button" disabled aria-label="Mobile preview unavailable" className="cursor-not-allowed rounded px-2 py-1 text-[var(--text-tertiary)] opacity-60"><DeviceMobile size={15} /></button>
              </div>
            }
          />
          <div className="p-5">
            <div className="overflow-hidden rounded-[var(--radius-lg)] border border-[var(--border-subtle)] bg-[var(--surface-muted)] shadow-[var(--shadow-md)]">
              <div className="flex items-center gap-2 border-b border-[var(--border-subtle)] bg-[var(--surface-base)] px-4 py-3">
                <span className="h-2.5 w-2.5 rounded-full bg-red-400" />
                <span className="h-2.5 w-2.5 rounded-full bg-amber-400" />
                <span className="h-2.5 w-2.5 rounded-full bg-emerald-400" />
                <div className="ml-3 flex min-w-0 flex-1 items-center gap-2 rounded-full bg-[var(--surface-muted)] px-3 py-1.5 text-xs text-[var(--text-secondary)]">
                  <Browser size={14} /> reference-concept.local
                </div>
                <Badge tone="warning">Not live</Badge>
              </div>
              <div className="min-h-[440px] bg-white text-slate-950">
                <div className="border-b border-slate-200 px-6 py-4">
                  <div className="flex items-center justify-between">
                    <div className="text-sm font-black tracking-tight">AK WORLD</div>
                    <div className="hidden gap-5 text-xs font-medium text-slate-500 md:flex">
                      <span>Services</span><span>Work</span><span>About</span><span>Contact</span>
                    </div>
                    <div className="rounded-full border border-dashed border-slate-300 bg-slate-100 px-4 py-2 text-xs font-semibold text-slate-500">Illustrative CTA label</div>
                  </div>
                </div>
                <div className="grid gap-8 px-6 py-10 lg:grid-cols-[1.2fr_0.8fr] lg:items-center lg:px-10 lg:py-14">
                  <div>
                    <p className="text-xs font-bold uppercase tracking-[0.18em] text-blue-600">Reference visual direction</p>
                    <h2 className="mt-4 max-w-xl text-3xl font-black leading-tight md:text-5xl">
                      Govern website delivery with persistent scope and evidence.
                    </h2>
                    <p className="mt-5 max-w-xl text-sm leading-6 text-slate-600">
                      This concept communicates a possible presentation direction only. It has no generated source, forms, analytics, SEO metadata or deployment artifact.
                    </p>
                    <div className="mt-7 flex flex-wrap gap-3">
                      <div className="rounded-full border border-dashed border-blue-200 bg-blue-50 px-5 py-2.5 text-xs font-bold text-blue-500">Illustrative primary label</div>
                      <div className="rounded-full border border-dashed border-slate-300 bg-slate-50 px-5 py-2.5 text-xs font-bold text-slate-500">Illustrative secondary label</div>
                    </div>
                  </div>
                  <div className="rounded-3xl bg-gradient-to-br from-slate-950 via-blue-950 to-blue-700 p-6 text-white shadow-2xl">
                    <p className="text-xs font-semibold text-blue-200">CAPABILITY BOUNDARY</p>
                    <p className="mt-3 text-xl font-bold">Evidence is live. Website generation and deployment are unavailable.</p>
                    <div className="mt-8 grid grid-cols-2 gap-3">
                      {["Projects", "Tasks", "Jobs", "Approvals"].map((item) => (
                        <div key={item} className="rounded-2xl border border-white/15 bg-white/10 p-4 text-xs font-semibold">{item}</div>
                      ))}
                    </div>
                  </div>
                </div>
                <div className="grid gap-4 border-t border-slate-200 bg-slate-50 px-6 py-7 sm:grid-cols-3 lg:px-10">
                  {[
                    ["0", "Generated pages"],
                    ["0", "Connected domains"],
                    ["0", "Deployable builds"]
                  ].map(([value, label]) => (
                    <div key={label}>
                      <p className="text-2xl font-black">{value}</p>
                      <p className="mt-1 text-xs text-slate-500">{label}</p>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </div>
        </Card>

        <Card>
          <CardHeader
            title="Live website task evidence"
            description="Website-related tasks matched from the Projects API."
            action={<Badge tone={blockedTasks ? "warning" : "info"}>{blockedTasks} blocked</Badge>}
          />
          {canViewProjects ? (
            websiteTasks.length ? (
              <div className="space-y-3 p-5">
                {websiteTasks.slice(0, 6).map((task) => (
                  <div key={task.id} className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4">
                    <div className="flex items-start justify-between gap-3">
                      <div className="min-w-0">
                        <p className="text-sm font-semibold">{task.title}</p>
                        <p className="mt-1 text-xs text-[var(--text-secondary)]">
                          {task.assignee_type === "unassigned" ? "Unassigned" : `${humanizeAction(task.assignee_type)} owned`}
                        </p>
                      </div>
                      <Badge tone={taskTone(task.status)}>{humanizeAction(task.status)}</Badge>
                    </div>
                    <div className="mt-4"><Progress value={task.progress} label={`${task.progress}%`} /></div>
                  </div>
                ))}
              </div>
            ) : (
              <div className="p-8 text-center text-sm text-[var(--text-secondary)]">
                No website-scoped task evidence is available.
              </div>
            )
          ) : (
            <div className="p-8 text-center text-sm text-[var(--text-secondary)]">Projects permission is required.</div>
          )}
        </Card>
      </div>

      <div className="grid gap-6 2xl:grid-cols-[1.15fr_0.85fr]">
        <Card>
          <CardHeader
            title="Live website Job / Run evidence"
            description="Website-related runtime records; they are not claimed as generated builds or deployments."
            action={<Link href={`${base}/jobs`} className="text-xs font-semibold text-[var(--ak-brand-600)] hover:underline">Open Job / Run Center</Link>}
          />
          {canViewJobs ? (
            websiteJobs.length ? (
              <div className="divide-y divide-[var(--border-subtle)]">
                {websiteJobs.slice(0, 6).map((job) => (
                  <div key={job.id} className="flex items-start gap-3 px-5 py-4">
                    <Pulse size={18} className="mt-0.5 shrink-0 text-[var(--ak-brand-600)]" />
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm font-semibold">{job.name}</p>
                      <p className="mt-1 text-xs text-[var(--text-secondary)]">
                        {humanizeAction(job.handler_key)} · {job.progress}% · attempt {job.attempt}/{job.max_attempts}
                      </p>
                      <p className="mt-1 text-[10px] font-semibold text-[var(--text-tertiary)]">
                        Created {formatRelativeTime(job.created_at)}
                      </p>
                    </div>
                    <Badge tone={jobTone(job.status)}>{humanizeAction(job.status)}</Badge>
                  </div>
                ))}
              </div>
            ) : (
              <div className="p-8 text-center text-sm text-[var(--text-secondary)]">
                No website-related runtime records are available.
              </div>
            )
          ) : (
            <div className="p-8 text-center text-sm text-[var(--text-secondary)]">Jobs permission is required.</div>
          )}
        </Card>

        <Card>
          <CardHeader
            title="Website approval gates"
            description="Pending website, domain, publishing or deployment decisions from the Approvals API."
            action={<Link href={`${base}/approvals`} className="text-xs font-semibold text-[var(--ak-brand-600)] hover:underline">Open Approvals</Link>}
          />
          {canViewApprovals ? (
            websiteApprovals.length ? (
              <div className="divide-y divide-[var(--border-subtle)]">
                {websiteApprovals.slice(0, 5).map((item) => (
                  <div key={item.id} className="flex items-start gap-3 px-5 py-4">
                    <Gavel size={18} className="mt-0.5 shrink-0 text-[var(--warning-text)]" />
                    <div className="min-w-0 flex-1">
                      <p className="text-sm font-semibold">{item.title}</p>
                      <p className="mt-1 line-clamp-2 text-xs leading-5 text-[var(--text-secondary)]">{item.summary}</p>
                      <p className="mt-1 text-[10px] font-semibold text-[var(--text-tertiary)]">
                        {formatRelativeTime(item.created_at)}
                      </p>
                    </div>
                    <Badge tone={approvalTone(item.risk_level)}>{item.risk_level}</Badge>
                  </div>
                ))}
              </div>
            ) : (
              <div className="p-8 text-center">
                <CheckCircle size={28} className="mx-auto text-[var(--success-text)]" />
                <p className="mt-3 text-sm font-semibold">No website-specific approval request is pending.</p>
              </div>
            )
          ) : (
            <div className="p-8 text-center text-sm text-[var(--text-secondary)]">Approvals permission is required.</div>
          )}
        </Card>
      </div>

      <Card>
        <CardHeader
          title="Recent website-related AI analysis"
          description="Latest matching safe AI execution records; no source generation, browser automation or publishing action is available."
          action={<Link href={`${base}/ai`} className="text-xs font-semibold text-[var(--ak-brand-600)] hover:underline">Open AI Workspace</Link>}
        />
        {canViewAiUsage ? (
          websiteExecutions.length ? (
            <div className="grid gap-4 p-5 md:grid-cols-2 xl:grid-cols-3">
              {websiteExecutions.slice(0, 6).map((execution) => (
                <div key={execution.id} className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4">
                  <div className="flex items-center justify-between gap-3">
                    <Badge tone={executionTone(execution.status)}>{humanizeAction(execution.status)}</Badge>
                    <span className="text-[10px] font-semibold text-[var(--text-tertiary)]">
                      {formatRelativeTime(execution.created_at)}
                    </span>
                  </div>
                  <p className="mt-3 text-sm font-semibold">{humanizeAction(execution.task_type)}</p>
                  <p className="mt-2 line-clamp-3 text-xs leading-5 text-[var(--text-secondary)]">
                    {execution.input_preview || "No input preview was retained."}
                  </p>
                  <div className="mt-4 flex items-center justify-between text-[10px] font-semibold text-[var(--text-tertiary)]">
                    <span>{execution.model_name ?? "Internal safe route"}</span>
                    <span>{execution.total_tokens} tokens</span>
                  </div>
                  <div className="mt-3">
                    <Badge tone={execution.external_actions_allowed ? "danger" : "success"}>
                      External actions: {execution.external_actions_allowed ? "allowed" : "blocked"}
                    </Badge>
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <div className="p-8 text-center text-sm text-[var(--text-secondary)]">
              No website-related AI execution evidence is available.
            </div>
          )
        ) : (
          <div className="p-8 text-center text-sm text-[var(--text-secondary)]">
            AI usage permission is required to inspect execution evidence.
          </div>
        )}
      </Card>

      <Card>
        <CardHeader
          title="Website-builder capability boundary"
          description="Available evidence and unavailable build capabilities are separated explicitly."
        />
        <div className="grid gap-4 p-5 md:grid-cols-4">
          {[
            { icon: <Stack size={20} />, title: "Scope", text: "Persistent projects and tasks are available through Projects." },
            { icon: <Sparkle size={20} />, title: "Analyze", text: "Safe internal AI analysis is available without external tools." },
            { icon: <ShieldCheck size={20} />, title: "Govern", text: "Runtime evidence and approval gates are available for review." },
            { icon: <GitBranch size={20} />, title: "Build & deploy", text: "Unavailable until repository, renderer, sandbox, domain and rollback controls exist." }
          ].map((item) => (
            <div key={item.title} className="rounded-[var(--radius-md)] bg-[var(--surface-muted)] p-4">
              <div className="text-[var(--ak-brand-600)]">{item.icon}</div>
              <p className="mt-3 text-sm font-bold">{item.title}</p>
              <p className="mt-1 text-xs leading-5 text-[var(--text-secondary)]">{item.text}</p>
            </div>
          ))}
        </div>
      </Card>

      <div className="flex flex-wrap gap-3">
        <Link href={`${base}/projects`} className="inline-flex items-center gap-2 text-sm font-semibold text-[var(--ak-brand-600)] hover:underline">
          Projects <ArrowRight size={14} />
        </Link>
        <Link href={`${base}/jobs`} className="inline-flex items-center gap-2 text-sm font-semibold text-[var(--ak-brand-600)] hover:underline">
          Job / Run Center <ArrowRight size={14} />
        </Link>
        <Link href={`${base}/approvals`} className="inline-flex items-center gap-2 text-sm font-semibold text-[var(--ak-brand-600)] hover:underline">
          Approvals <ArrowRight size={14} />
        </Link>
        <Link href={`${base}/ai`} className="inline-flex items-center gap-2 text-sm font-semibold text-[var(--ak-brand-600)] hover:underline">
          AI Workspace <ArrowRight size={14} />
        </Link>
      </div>
    </div>
  );
}
