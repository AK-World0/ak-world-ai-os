"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import { useParams } from "next/navigation";
import { ArrowRight } from "@phosphor-icons/react/ArrowRight";
import { BracketsCurly } from "@phosphor-icons/react/BracketsCurly";
import { CheckCircle } from "@phosphor-icons/react/CheckCircle";
import { ClockCounterClockwise } from "@phosphor-icons/react/ClockCounterClockwise";
import { Code } from "@phosphor-icons/react/Code";
import { GitBranch } from "@phosphor-icons/react/GitBranch";
import { Gavel } from "@phosphor-icons/react/Gavel";
import { LockKey } from "@phosphor-icons/react/LockKey";
import { Pulse } from "@phosphor-icons/react/Pulse";
import { Robot } from "@phosphor-icons/react/Robot";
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

const architecture = [
  { layer: "Frontend", choice: "Next.js + TypeScript", note: "Reference stack used by the current AK World OS frontend." },
  { layer: "API", choice: "FastAPI", note: "Reference service boundary for governed business operations." },
  { layer: "Data", choice: "PostgreSQL", note: "Reference persistence layer for tenant-scoped records." },
  { layer: "Jobs", choice: "Redis + workers", note: "Reference runtime for durable, auditable background work." }
];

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

export default function SoftwareBuilderPage() {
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
            `/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/ai/executions?limit=8`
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
      setError(caught instanceof Error ? caught.message : "Unable to load governed delivery evidence.");
    } finally {
      setLoading(false);
    }
  }, [canViewAiUsage, canViewApprovals, canViewJobs, canViewProjects, workspace]);

  useEffect(() => {
    void load();
  }, [load]);

  const activeProjects = projects.filter((project) => project.status === "active").length;
  const openTasks = tasks.filter((task) => task.status !== "done").length;
  const blockedTasks = tasks.filter((task) => task.status === "blocked").length;
  const completedTasks = tasks.filter((task) => task.status === "done").length;
  const runningJobs = jobs.filter((job) => job.status === "running").length;
  const failedJobs = jobs.filter((job) => job.status === "failed").length;
  const pendingApprovals = approvals.filter((item) => item.status === "pending");
  const highRiskApprovals = pendingApprovals.filter(
    (item) => item.risk_level === "P1" || item.risk_level === "P2"
  ).length;
  const activeWorkers = runtime?.workers.filter((worker) => !worker.is_stale && worker.status !== "offline").length ?? 0;

  const deliveryProgress = useMemo(() => {
    if (!tasks.length) return 0;
    return Math.round(tasks.reduce((sum, task) => sum + task.progress, 0) / tasks.length);
  }, [tasks]);

  const releaseNeedsAttention = blockedTasks > 0 || failedJobs > 0 || highRiskApprovals > 0;
  const recentProjects = projects.slice(0, 4);
  const recentTasks = tasks.slice(0, 6);
  const recentJobs = jobs.slice(0, 6);
  const recentExecutions = executions.slice(0, 5);

  if (loading) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-28" />
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {Array.from({ length: 4 }).map((_, index) => <Skeleton key={index} className="h-36" />)}
        </div>
        <Skeleton className="h-[620px]" />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 xl:flex-row xl:items-end xl:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone="brand">Module 18</Badge>
            <Badge tone="success">Governed delivery evidence</Badge>
            <Badge>Builder engine not connected</Badge>
          </div>
          <h1 className="mt-3 text-2xl font-bold tracking-tight md:text-3xl">Software Builder</h1>
          <p className="mt-2 max-w-3xl text-sm leading-6 text-[var(--text-secondary)]">
            Inspect live projects, tasks, jobs, approvals and safe AI analysis while the dedicated
            source-generation, repository, CI/CD and deployment engine remains unavailable.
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
            <Sparkle size={16} /> Open Engineering AI
          </Link>
        </div>
      </div>
      <CreatorWorkItemPanel
        workspace={workspace}
        moduleKey="software-builder"
        moduleLabel="software delivery"
        projects={projects}
        canManage={canManageProjects}
        defaultTitle="Software delivery task"
        defaultDescription="Persistent software delivery planning record. This creates governed project/task evidence only; it does not generate source code, modify repositories or deploy software."
        labels={["software", "builder", "engineering"]}
        onProjectCreated={(project) => setProjects((current) => [project, ...current])}
        onTaskCreated={(task) => setTasks((current) => [task, ...current])}
      />


      {error ? (
        <Notice tone="danger" icon={<WarningCircle size={19} />} title="Delivery evidence unavailable">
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

      <Notice tone="warning" icon={<LockKey size={19} />} title="Governed builder boundary">
        Persistent delivery work items can now be created through the governed Projects & Tasks API.
        Builder output surfaces remain read-only: this module does not generate source code, modify repositories, run tests,
        create releases or deploy software. Reference architecture and preview surfaces are explicitly
        labelled and are not persisted build artifacts.
      </Notice>

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard
          label="Active projects"
          value={String(activeProjects)}
          change={`${projects.length} visible records`}
          icon={<Stack size={20} weight="duotone" />}
        />
        <KpiCard
          label="Delivery progress"
          value={`${deliveryProgress}%`}
          change={`${completedTasks} of ${tasks.length} tasks done`}
          icon={<CheckCircle size={20} weight="duotone" />}
        />
        <KpiCard
          label="Runtime evidence"
          value={String(runningJobs)}
          change={`${activeWorkers} active workers · ${failedJobs} failed`}
          icon={<Pulse size={20} weight="duotone" />}
        />
        <KpiCard
          label="Release gate"
          value={releaseNeedsAttention ? "Attention" : "Clear"}
          change={`${highRiskApprovals} high-risk approvals · ${blockedTasks} blocked tasks`}
          icon={<ShieldCheck size={20} weight="duotone" />}
        />
      </div>

      <div className="grid gap-6 2xl:grid-cols-[1.25fr_1fr]">
        <Card>
          <CardHeader
            title="Reference architecture blueprint"
            description="A transparent reference stack, not a generated or persisted application architecture."
            action={<Badge tone="info">Reference only</Badge>}
          />
          <div className="grid gap-4 p-5 lg:grid-cols-[1.15fr_1fr]">
            <div className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-5">
              <p className="text-xs font-semibold uppercase tracking-wide text-[var(--text-tertiary)]">
                Builder capability boundary
              </p>
              <h2 className="mt-3 text-lg font-bold">
                Delivery evidence is live; source generation and deployment orchestration are not connected.
              </h2>
              <p className="mt-3 text-sm leading-6 text-[var(--text-secondary)]">
                Use Projects for persistent scope and tasks, Job / Run Center for durable runtime evidence,
                Approvals for human gates and AI Workspace for safe internal analysis. No repository or cloud
                deployment credential is available from this screen.
              </p>
              <div className="mt-5 flex flex-wrap gap-2">
                <Badge tone="success">Tenant-scoped reads</Badge>
                <Badge tone="info">Approval evidence</Badge>
                <Badge tone="warning">No repository writes</Badge>
              </div>
            </div>
            <div className="grid gap-3 sm:grid-cols-2">
              {architecture.map((item) => (
                <div key={item.layer} className="rounded-[var(--radius-md)] bg-[var(--surface-muted)] p-4">
                  <p className="text-xs font-semibold uppercase tracking-wide text-[var(--text-tertiary)]">
                    {item.layer}
                  </p>
                  <p className="mt-2 text-sm font-bold">{item.choice}</p>
                  <p className="mt-1 text-xs leading-5 text-[var(--text-secondary)]">{item.note}</p>
                </div>
              ))}
            </div>
          </div>
        </Card>

        <Card>
          <CardHeader
            title="Live project register"
            description="Latest tenant projects from the persistent Projects API."
            action={<Link href={`${base}/projects`} className="text-xs font-semibold text-[var(--ak-brand-600)] hover:underline">View all</Link>}
          />
          {canViewProjects ? (
            recentProjects.length ? (
              <div className="divide-y divide-[var(--border-subtle)]">
                {recentProjects.map((project) => (
                  <div key={project.id} className="px-5 py-4">
                    <div className="flex items-start justify-between gap-3">
                      <div className="min-w-0">
                        <p className="truncate text-sm font-semibold">{project.name}</p>
                        <p className="mt-1 line-clamp-2 text-xs leading-5 text-[var(--text-secondary)]">
                          {project.description || "No project description recorded."}
                        </p>
                      </div>
                      <Badge tone={project.status === "active" ? "brand" : project.status === "completed" ? "success" : "neutral"}>
                        {humanizeAction(project.status)}
                      </Badge>
                    </div>
                    <div className="mt-3">
                      <Progress value={project.progress} label={`${project.progress}%`} />
                    </div>
                    <p className="mt-2 text-[10px] font-semibold text-[var(--text-tertiary)]">
                      {project.completed_task_count}/{project.task_count} tasks · updated {formatRelativeTime(project.updated_at)}
                    </p>
                  </div>
                ))}
              </div>
            ) : (
              <div className="p-8 text-center">
                <Stack size={28} className="mx-auto text-[var(--text-tertiary)]" />
                <p className="mt-3 text-sm font-semibold">No project records are available.</p>
                <p className="mt-1 text-xs text-[var(--text-secondary)]">Create and manage persistent delivery scope in Projects.</p>
              </div>
            )
          ) : (
            <div className="p-8 text-center text-sm text-[var(--text-secondary)]">
              Projects permission is required to view delivery scope.
            </div>
          )}
        </Card>
      </div>

      <div className="grid gap-6 2xl:grid-cols-[0.85fr_1.25fr_0.9fr]">
        <Card>
          <CardHeader
            title="Live engineering task evidence"
            description="Current tasks, owners, priority and progress from the Projects API."
          />
          {canViewProjects ? (
            recentTasks.length ? (
              <div className="space-y-3 p-5">
                {recentTasks.map((task) => (
                  <div key={task.id} className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4">
                    <div className="flex items-start justify-between gap-3">
                      <div className="min-w-0">
                        <p className="truncate text-sm font-semibold">{task.title}</p>
                        <p className="mt-1 text-[11px] text-[var(--text-tertiary)]">
                          {task.assignee_type === "unassigned" ? "Unassigned" : `${humanizeAction(task.assignee_type)} owned`}
                        </p>
                      </div>
                      <Badge tone={taskTone(task.status)}>{humanizeAction(task.status)}</Badge>
                    </div>
                    <div className="mt-3 flex items-center justify-between gap-3 text-xs text-[var(--text-secondary)]">
                      <span>{task.priority}</span>
                      <span>{task.progress}%</span>
                    </div>
                    <div className="mt-3"><Progress value={task.progress} label={`${task.progress}%`} /></div>
                  </div>
                ))}
              </div>
            ) : (
              <div className="p-8 text-center text-sm text-[var(--text-secondary)]">No task records are available.</div>
            )
          ) : (
            <div className="p-8 text-center text-sm text-[var(--text-secondary)]">Projects permission is required.</div>
          )}
        </Card>

        <Card>
          <CardHeader
            title="Reference code workspace"
            description="Illustrative editor surface only; no repository is mounted and no source file can be changed here."
            action={<Badge tone="warning">Preview only</Badge>}
          />
          <div className="grid min-h-[500px] lg:grid-cols-[190px_1fr]">
            <div className="border-b border-[var(--border-subtle)] bg-[var(--surface-muted)] p-4 lg:border-b-0 lg:border-r">
              <p className="text-[11px] font-bold uppercase tracking-wide text-[var(--text-tertiary)]">Reference explorer</p>
              <div className="mt-4 space-y-1.5 text-xs">
                {["apps/web", "apps/api", "packages/ui", "tests", "infra"].map((item, index) => (
                  <div
                    key={item}
                    className={`flex items-center gap-2 rounded-[var(--radius-sm)] px-2.5 py-2 ${
                      index === 0 ? "bg-[var(--surface-base)] font-semibold shadow-[var(--shadow-sm)]" : "text-[var(--text-secondary)]"
                    }`}
                  >
                    <BracketsCurly size={14} /> {item}
                  </div>
                ))}
              </div>
            </div>
            <div className="min-w-0 bg-slate-950 text-slate-200">
              <div className="flex items-center justify-between border-b border-white/10 px-4 py-3 text-xs">
                <span className="font-semibold">reference/governed_delivery.ts</span>
                <span className="text-slate-500">Reference</span>
              </div>
              <pre className="overflow-x-auto p-5 text-[12px] leading-6">
                <code>{`type DeliveryBoundary = {
  persistentProjects: true;
  durableJobs: true;
  approvalGates: true;
  safeAiAnalysis: true;
  repositoryWrites: false;
  deployments: false;
};

export const builderBoundary: DeliveryBoundary = {
  persistentProjects: true,
  durableJobs: true,
  approvalGates: true,
  safeAiAnalysis: true,
  repositoryWrites: false,
  deployments: false,
};`}</code>
              </pre>
              <div className="border-t border-white/10 bg-slate-900 px-4 py-3 text-xs text-amber-300">
                Reference code only · no editor, file write, test runner or repository connection
              </div>
            </div>
          </div>
        </Card>

        <Card>
          <CardHeader
            title="Application preview boundary"
            description="No generated application artifact is currently available."
            action={
              <button
                type="button"
                disabled
                aria-disabled="true"
                className="inline-flex h-8 cursor-not-allowed items-center gap-2 rounded-[var(--radius-sm)] border border-[var(--border-subtle)] bg-[var(--surface-muted)] px-3 text-xs font-semibold text-[var(--text-tertiary)] opacity-70"
              >
                Preview unavailable
              </button>
            }
          />
          <div className="p-5">
            <div className="flex min-h-[350px] items-center justify-center rounded-[var(--radius-lg)] border border-dashed border-[var(--border-subtle)] bg-[var(--surface-muted)] p-8 text-center">
              <div className="max-w-sm">
                <Code size={38} className="mx-auto text-[var(--text-tertiary)]" />
                <p className="mt-4 text-sm font-bold">No persisted build artifact</p>
                <p className="mt-2 text-xs leading-5 text-[var(--text-secondary)]">
                  A future builder engine must create versioned source, tests and a sandbox artifact before a live preview can be shown.
                </p>
              </div>
            </div>
            <div className="mt-4 rounded-[var(--radius-md)] bg-[var(--ak-brand-50)] p-4 text-[var(--ak-brand-700)]">
              <div className="flex items-start gap-3">
                <Sparkle size={19} weight="duotone" className="mt-0.5 shrink-0" />
                <div>
                  <p className="text-sm font-bold">Safe next step</p>
                  <p className="mt-1 text-xs leading-5">
                    Use Engineering AI for analysis and Projects for approved implementation scope. No output from this card is executable.
                  </p>
                </div>
              </div>
            </div>
          </div>
        </Card>
      </div>

      <div className="grid gap-6 2xl:grid-cols-[1.15fr_0.85fr]">
        <Card>
          <CardHeader
            title="Live Job / Run evidence"
            description="Recent tenant jobs and runtime state; these records are not claimed as software builds."
            action={<Link href={`${base}/jobs`} className="text-xs font-semibold text-[var(--ak-brand-600)] hover:underline">Open Job / Run Center</Link>}
          />
          {canViewJobs ? (
            recentJobs.length ? (
              <div className="divide-y divide-[var(--border-subtle)]">
                {recentJobs.map((job) => (
                  <div key={job.id} className="flex items-start gap-3 px-5 py-4">
                    <ClockCounterClockwise size={18} className="mt-0.5 shrink-0 text-[var(--ak-brand-600)]" />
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
              <div className="p-8 text-center text-sm text-[var(--text-secondary)]">No job records are available.</div>
            )
          ) : (
            <div className="p-8 text-center text-sm text-[var(--text-secondary)]">Jobs permission is required.</div>
          )}
        </Card>

        <Card>
          <CardHeader
            title="Pending release decisions"
            description="Live approval requests that may affect governed delivery."
            action={<Link href={`${base}/approvals`} className="text-xs font-semibold text-[var(--ak-brand-600)] hover:underline">Open Approvals</Link>}
          />
          {canViewApprovals ? (
            pendingApprovals.length ? (
              <div className="divide-y divide-[var(--border-subtle)]">
                {pendingApprovals.slice(0, 5).map((item) => (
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
                <p className="mt-3 text-sm font-semibold">No pending approval requests.</p>
              </div>
            )
          ) : (
            <div className="p-8 text-center text-sm text-[var(--text-secondary)]">Approvals permission is required.</div>
          )}
        </Card>
      </div>

      <Card>
        <CardHeader
          title="Recent governed AI analysis"
          description="Latest safe AI execution records; no tool use, repository write or deployment action is available here."
          action={<Link href={`${base}/ai`} className="text-xs font-semibold text-[var(--ak-brand-600)] hover:underline">Open AI Workspace</Link>}
        />
        {canViewAiUsage ? (
          recentExecutions.length ? (
            <div className="grid gap-4 p-5 md:grid-cols-2 xl:grid-cols-3">
              {recentExecutions.map((execution) => (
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
                  <div className="mt-3 flex items-center gap-2 text-[10px] font-semibold">
                    <Badge tone={execution.external_actions_allowed ? "danger" : "success"}>
                      External actions: {execution.external_actions_allowed ? "allowed" : "blocked"}
                    </Badge>
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <div className="p-8 text-center text-sm text-[var(--text-secondary)]">No AI execution evidence is available.</div>
          )
        ) : (
          <div className="p-8 text-center text-sm text-[var(--text-secondary)]">
            AI usage permission is required to inspect execution evidence.
          </div>
        )}
      </Card>

      <Card>
        <CardHeader
          title="Builder operating principle"
          description="The software builder coordinates governed evidence; it does not claim an application is complete after one prompt."
        />
        <div className="grid gap-4 p-5 md:grid-cols-4">
          {[
            { icon: <Stack size={20} />, title: "Scope", text: "Persistent projects, tasks, ownership and priorities." },
            { icon: <Robot size={20} />, title: "Analyze", text: "Safe internal AI analysis without tools or external actions." },
            { icon: <ShieldCheck size={20} />, title: "Verify", text: "Jobs, evidence and approval gates before any future release." },
            { icon: <GitBranch size={20} />, title: "Release", text: "Unavailable until repository, CI/CD, sandbox and rollback controls exist." }
          ].map((item) => (
            <div key={item.title} className="rounded-[var(--radius-md)] bg-[var(--surface-muted)] p-4">
              <div className="text-[var(--ak-brand-600)]">{item.icon}</div>
              <p className="mt-3 text-sm font-bold">{item.title}</p>
              <p className="mt-1 text-xs leading-5 text-[var(--text-secondary)]">{item.text}</p>
            </div>
          ))}
        </div>
      </Card>

      <div className="flex flex-wrap gap-2">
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
