"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { ArrowRight } from "@phosphor-icons/react/ArrowRight";
import { Article } from "@phosphor-icons/react/Article";
import { Briefcase } from "@phosphor-icons/react/Briefcase";
import { CheckCircle } from "@phosphor-icons/react/CheckCircle";
import { Clock } from "@phosphor-icons/react/Clock";
import { FilePpt } from "@phosphor-icons/react/FilePpt";
import { Image } from "@phosphor-icons/react/Image";
import { LockKey } from "@phosphor-icons/react/LockKey";
import { Microphone } from "@phosphor-icons/react/Microphone";
import { PaintBrush } from "@phosphor-icons/react/PaintBrush";
import { Plus } from "@phosphor-icons/react/Plus";
import { Robot } from "@phosphor-icons/react/Robot";
import { Sparkle } from "@phosphor-icons/react/Sparkle";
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
  KnowledgeDocumentRead,
  ProjectRead,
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

const creativeTerms = [
  "creative",
  "graphic design",
  "design brief",
  "poster",
  "carousel",
  "brand asset",
  "visual asset",
  "campaign asset",
  "social asset",
  "ad creative",
  "presentation",
  "pitch deck",
  "slide deck",
  "image",
  "illustration",
  "copywriting",
  "voiceover",
  "voice over",
  "audio",
  "brochure",
  "flyer",
  "banner",
  "logo"
];

function containsCreativeEvidence(value: unknown) {
  const normalized = JSON.stringify(value ?? "").toLowerCase();
  return creativeTerms.some((term) => normalized.includes(term));
}

function statusTone(status: string): Tone {
  const value = status.toLowerCase();
  if (["completed", "done", "approved", "ready", "healthy", "success"].includes(value)) return "success";
  if (["failed", "blocked", "rejected", "cancelled", "quarantined", "critical"].includes(value)) return "danger";
  if (["pending", "review", "waiting_approval", "paused", "on_hold", "review_due"].includes(value)) return "warning";
  if (["active", "running", "queued", "scheduled", "processing", "uploaded"].includes(value)) return "info";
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

export default function CreativeStudioPage() {
  const params = useParams<{ workspace: string }>();
  const workspace = params.workspace ?? "ak-world";
  const base = `/app/${encodeURIComponent(workspace)}`;

  const { hasPermission } = useAuth();
  const canViewProjects = hasPermission("projects.view");
  const canManageProjects = hasPermission("projects.manage");
  const canViewJobs = hasPermission("jobs.view");
  const canViewApprovals = hasPermission("approvals.view");
  const canViewAIUsage = hasPermission("ai.usage.view");
  const canViewBrain = hasPermission("brain.view");

  const [projects, setProjects] = useState<ProjectRead[]>([]);
  const [tasks, setTasks] = useState<TaskRead[]>([]);
  const [jobs, setJobs] = useState<JobRead[]>([]);
  const [runtime, setRuntime] = useState<JobRuntimeRead | null>(null);
  const [approvals, setApprovals] = useState<ApprovalRead[]>([]);
  const [executions, setExecutions] = useState<AIExecutionRead[]>([]);
  const [documents, setDocuments] = useState<KnowledgeDocumentRead[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;

    async function load() {
      setLoading(true);
      setError(null);

      try {
        const [projectValue, taskValue, jobValue, runtimeValue, approvalValue, executionValue, documentValue] =
          await Promise.all([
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
              : Promise.resolve([]),
            canViewBrain
              ? apiFetch<KnowledgeDocumentRead[]>(`/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/brain/documents`)
              : Promise.resolve([])
          ]);

        if (!active) return;
        setProjects(projectValue);
        setTasks(taskValue);
        setJobs(jobValue);
        setRuntime(runtimeValue);
        setApprovals(approvalValue);
        setExecutions(executionValue);
        setDocuments(documentValue);
      } catch (caught) {
        if (!active) return;
        setError(caught instanceof Error ? caught.message : "Unable to load governed creative evidence.");
      } finally {
        if (active) setLoading(false);
      }
    }

    void load();
    return () => {
      active = false;
    };
  }, [canViewAIUsage, canViewApprovals, canViewBrain, canViewJobs, canViewProjects, workspace]);

  const creativeProjects = useMemo(() => projects.filter(containsCreativeEvidence), [projects]);
  const creativeTasks = useMemo(() => tasks.filter(containsCreativeEvidence), [tasks]);
  const creativeJobs = useMemo(() => jobs.filter(containsCreativeEvidence), [jobs]);
  const creativeApprovals = useMemo(() => approvals.filter(containsCreativeEvidence), [approvals]);
  const creativeExecutions = useMemo(() => executions.filter(containsCreativeEvidence), [executions]);
  const creativeDocuments = useMemo(() => documents.filter(containsCreativeEvidence), [documents]);

  const deliveryEvidence = useMemo<DeliveryEvidence[]>(
    () =>
      [
        ...creativeProjects.map((project) => ({
          id: project.id,
          kind: "Project" as const,
          title: project.name,
          detail: project.description || "No project description recorded.",
          status: project.status,
          priority: project.priority,
          progress: project.progress,
          updatedAt: project.updated_at
        })),
        ...creativeTasks.map((task) => ({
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
    [creativeProjects, creativeTasks]
  );

  const pendingApprovals = creativeApprovals.filter((approval) => approval.status === "pending");
  const blockedTasks = creativeTasks.filter((task) => task.status === "blocked");
  const failedJobs = creativeJobs.filter((job) => job.status === "failed");
  const activeJobs = creativeJobs.filter((job) => ["scheduled", "queued", "running", "waiting_approval"].includes(job.status));
  const openWork =
    creativeProjects.filter((project) => ["planned", "active"].includes(project.status)).length +
    creativeTasks.filter((task) => task.status !== "done").length;
  const liveWorkers = runtime?.workers.filter((worker) => !worker.is_stale).length ?? 0;
  const completedExecutions = creativeExecutions.filter((execution) => execution.status === "completed").length;
  const evidenceRecords =
    creativeProjects.length +
    creativeTasks.length +
    creativeJobs.length +
    creativeApprovals.length +
    creativeExecutions.length +
    creativeDocuments.length;

  const attentionItems = [
    pendingApprovals.length
      ? {
          title: "Creative evidence needs approval",
          detail: `${plural(pendingApprovals.length, "approval")} waiting for a recorded human decision.`,
          tone: "warning" as Tone,
          href: `${base}/approvals`
        }
      : null,
    blockedTasks.length
      ? {
          title: "Blocked creative delivery work",
          detail: `${plural(blockedTasks.length, "task")} blocked in Projects & Tasks.`,
          tone: "danger" as Tone,
          href: `${base}/projects`
        }
      : null,
    failedJobs.length
      ? {
          title: "Failed creative-related job evidence",
          detail: `${plural(failedJobs.length, "job")} recorded as failed in the Job / Run Center.`,
          tone: "danger" as Tone,
          href: `${base}/jobs`
        }
      : null
  ].filter((item): item is NonNullable<typeof item> => item !== null);

  const capabilities = [
    { title: "Image & Poster", detail: "No image generation, editing, resizing or export API is connected.", icon: Image },
    { title: "Content & Copy", detail: "No dedicated creative brief, copy draft or versioning API is connected.", icon: Article },
    { title: "Presentation", detail: "No slide generation, rendering or downloadable deck pipeline is connected.", icon: FilePpt },
    { title: "Voice & Audio", detail: "No recording, narration or audio export API is connected.", icon: Microphone }
  ];

  const lifecycle = [
    ["01", "Plan", creativeProjects.filter((project) => ["planned", "active"].includes(project.status)).length, "Creative project records"],
    ["02", "Produce", creativeTasks.filter((task) => ["todo", "in_progress", "review"].includes(task.status)).length, "Open delivery tasks"],
    ["03", "Review", pendingApprovals.length, "Pending approvals"],
    ["04", "Reference", creativeDocuments.length, "Brain documents"],
    ["05", "Verify", completedExecutions, "Completed AI records"]
  ] as const;

  if (loading) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-36" />
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {Array.from({ length: 4 }).map((_, index) => <Skeleton key={index} className="h-32" />)}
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
            <Badge tone="brand">Module 15</Badge>
            <Badge tone="success">Live governed evidence</Badge>
            <Badge tone="warning">Media generation not connected</Badge>
          </div>
          <h1 className="mt-3 text-2xl font-bold tracking-tight md:text-3xl">Creative Studio</h1>
          <p className="mt-2 max-w-3xl text-sm leading-6 text-[var(--text-secondary)]">
            Inspect verified creative delivery, approval, runtime, AI and reference evidence without implying live image, copy, presentation, voice or asset-generation capability.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Link href={`${base}/projects`} className="inline-flex min-h-10 items-center gap-2 rounded-[var(--radius-md)] border border-[var(--border-strong)] bg-[var(--surface)] px-4 text-sm font-semibold transition hover:border-[var(--ak-brand-300)] hover:text-[var(--ak-brand-700)]">
            <Briefcase size={16} /> Open creative delivery
          </Link>
          <div aria-disabled="true" className="inline-flex min-h-10 cursor-not-allowed items-center gap-2 rounded-[var(--radius-md)] border border-dashed border-[var(--border-strong)] bg-[var(--surface-muted)] px-4 text-sm font-semibold text-[var(--text-tertiary)]">
            <Plus size={16} /> Creative generation unavailable
          </div>
        </div>
      </div>
      <CreatorWorkItemPanel
        workspace={workspace}
        moduleKey="creative"
        moduleLabel="creative"
        projects={projects}
        canManage={canManageProjects}
        defaultTitle="Creative brief"
        defaultDescription="Persistent creative planning brief. This creates governed project/task evidence only; image, copy, presentation, voice and asset generation remain unavailable."
        labels={["creative", "design", "brief"]}
        onProjectCreated={(project) => setProjects((current) => [project, ...current])}
        onTaskCreated={(task) => setTasks((current) => [task, ...current])}
      />


      {error ? <Notice tone="danger" icon={<WarningCircle size={19} />} title="Creative evidence could not be loaded">{error}</Notice> : null}

      {!canViewProjects || !canViewJobs || !canViewApprovals || !canViewAIUsage || !canViewBrain ? (
        <Notice tone="warning" icon={<LockKey size={19} />} title="Permission-limited evidence">
          This page only requests data allowed by your current role. Restricted sections stay empty instead of showing fabricated creative metrics or assets.
        </Notice>
      ) : null}

      <Notice tone="info" icon={<LockKey size={19} />} title="Governed creative boundary">
        Persistent creative planning work items can now be created through the governed Projects & Tasks API. Dedicated image or copy generation, presentation rendering, voice production, asset-library management, downloads and exports are not connected.
      </Notice>

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard label="Open creative work" value={canViewProjects ? String(openWork) : "Restricted"} change={canViewProjects ? `${creativeProjects.length} projects · ${creativeTasks.length} tasks` : "Requires projects.view"} icon={<Briefcase size={20} weight="duotone" />} />
        <KpiCard label="Pending approvals" value={canViewApprovals ? String(pendingApprovals.length) : "Restricted"} change={canViewApprovals ? `${creativeApprovals.length} creative approval records` : "Requires approvals.view"} icon={<WarningCircle size={20} weight="duotone" />} />
        <KpiCard label="Creative runtime jobs" value={canViewJobs ? String(activeJobs.length) : "Restricted"} change={canViewJobs ? `${plural(liveWorkers, "live worker")} · ${failedJobs.length} failed` : "Requires jobs.view"} icon={<Clock size={20} weight="duotone" />} />
        <KpiCard label="Evidence records" value={String(evidenceRecords)} change={`${creativeDocuments.length} references · ${creativeExecutions.length} AI records`} icon={<Sparkle size={20} weight="duotone" />} />
      </div>

      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        {capabilities.map(({ title, detail, icon: Icon }) => (
          <Card key={title} className="p-5">
            <div className="flex items-start justify-between gap-4">
              <div className="flex h-11 w-11 items-center justify-center rounded-[var(--radius-md)] bg-[var(--ak-brand-50)] text-[var(--ak-brand-600)]"><Icon size={22} weight="duotone" /></div>
              <Badge tone="warning">Unavailable</Badge>
            </div>
            <h2 className="mt-4 text-base font-bold">{title}</h2>
            <p className="mt-2 text-sm leading-6 text-[var(--text-secondary)]">{detail}</p>
            <div aria-disabled="true" className="mt-5 flex min-h-9 cursor-not-allowed items-center justify-center rounded-[var(--radius-md)] border border-dashed border-[var(--border-strong)] bg-[var(--surface-muted)] px-3 text-xs font-semibold text-[var(--text-tertiary)]">Studio control unavailable</div>
          </Card>
        ))}
      </div>

      <div className="grid gap-6 2xl:grid-cols-[1.55fr_1fr]">
        <Card>
          <CardHeader title="Creative delivery evidence" description="Creative-related projects and tasks detected from live workspace records. These are delivery records, not generated media assets." action={<Link href={`${base}/projects`} className="text-xs font-semibold text-[var(--ak-brand-600)] hover:underline">Open Projects</Link>} />
          {deliveryEvidence.length ? (
            <div className="overflow-x-auto">
              <table className="min-w-full text-left text-sm">
                <thead className="bg-[var(--surface-muted)] text-[11px] uppercase tracking-wide text-[var(--text-tertiary)]">
                  <tr><th className="px-5 py-3 font-semibold">Record</th><th className="px-4 py-3 font-semibold">Status</th><th className="px-4 py-3 font-semibold">Priority</th><th className="px-4 py-3 font-semibold">Progress</th><th className="px-5 py-3 font-semibold">Updated</th></tr>
                </thead>
                <tbody className="divide-y divide-[var(--border-subtle)]">
                  {deliveryEvidence.map((item) => (
                    <tr key={`${item.kind}-${item.id}`}>
                      <td className="max-w-[430px] px-5 py-4"><div className="flex flex-wrap items-center gap-2"><Badge>{item.kind}</Badge><p className="font-semibold">{item.title}</p></div><p className="mt-2 line-clamp-2 text-xs leading-5 text-[var(--text-secondary)]">{item.detail}</p></td>
                      <td className="px-4 py-4"><Badge tone={statusTone(item.status)}>{item.status.replaceAll("_", " ")}</Badge></td>
                      <td className="px-4 py-4"><Badge tone={priorityTone(item.priority)}>{item.priority}</Badge></td>
                      <td className="min-w-[180px] px-4 py-4"><Progress value={item.progress} label={`${item.progress}% complete`} /></td>
                      <td className="whitespace-nowrap px-5 py-4 text-xs text-[var(--text-secondary)]">{formatRelativeTime(item.updatedAt)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : <div className="p-5"><EmptyState icon={<Briefcase size={32} />} title={canViewProjects ? "No creative delivery records found" : "Project evidence is restricted"} description={canViewProjects ? "Create and label real creative work in Projects & Tasks; matching evidence will appear without invented jobs or assets." : "Your role does not include projects.view."} /></div>}
        </Card>

        <Card>
          <CardHeader title="Evidence requiring attention" description="Live approval, delivery and runtime conditions without invented creative recommendations." />
          {attentionItems.length ? (
            <div className="space-y-3 p-5">
              {attentionItems.map((item) => (
                <Link key={item.title} href={item.href} className="block rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4 transition hover:border-[var(--ak-brand-300)]">
                  <div className="flex items-start gap-3"><Badge tone={item.tone}>{item.tone === "danger" ? "Action" : "Review"}</Badge><div className="min-w-0 flex-1"><p className="text-sm font-semibold">{item.title}</p><p className="mt-1 text-xs leading-5 text-[var(--text-secondary)]">{item.detail}</p></div><ArrowRight size={16} className="mt-1 shrink-0 text-[var(--text-tertiary)]" /></div>
                </Link>
              ))}
            </div>
          ) : <div className="p-5"><EmptyState icon={<CheckCircle size={32} />} title="No urgent creative evidence recorded" description="No pending creative approvals, blocked tasks or failed jobs are currently visible." /></div>}
        </Card>
      </div>

      <div className="grid gap-6 2xl:grid-cols-[1.3fr_1fr]">
        <Card>
          <CardHeader title="Company Brain reference evidence" description="Matching persistent documents that may support brand or creative work. These are source documents—not an approved media asset library." action={<Link href={`${base}/brain`} className="text-xs font-semibold text-[var(--ak-brand-600)] hover:underline">Open Company Brain</Link>} />
          {creativeDocuments.length ? (
            <div className="grid gap-3 p-5 md:grid-cols-2">
              {creativeDocuments.slice(0, 8).map((document) => (
                <div key={document.id} className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2"><Badge tone={statusTone(document.status)}>{document.status.replaceAll("_", " ")}</Badge><Badge>{document.extension || "file"}</Badge></div>
                  <p className="mt-3 break-words text-sm font-semibold">{document.original_filename}</p>
                  <p className="mt-2 text-xs leading-5 text-[var(--text-secondary)]">Source: {document.source_name} · {document.chunk_count} chunks</p>
                  <p className="mt-2 text-[11px] text-[var(--text-tertiary)]">Updated {formatRelativeTime(document.updated_at)}</p>
                </div>
              ))}
            </div>
          ) : <div className="p-5"><EmptyState icon={<PaintBrush size={32} />} title={canViewBrain ? "No creative reference documents found" : "Company Brain evidence is restricted"} description={canViewBrain ? "Brand guides and creative reference documents matching creative terms will appear here." : "Your role does not include brain.view."} /></div>}
        </Card>

        <Card>
          <CardHeader title="Reference boundary" description="A document match does not prove that an asset is approved, current or ready for public use." action={<Badge tone="warning">Not an asset library</Badge>} />
          <div className="space-y-3 p-5">
            {[
              ["Source document only", "This identifies an ingested document, not a generated or downloadable creative asset."],
              ["Approval remains separate", "Public creative release still requires the appropriate persistent approval record."],
              ["No visual preview", "This page does not render, edit, crop, inspect or export document media."]
            ].map(([title, detail]) => <div key={title} className="flex items-start gap-3 rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4"><LockKey size={18} className="mt-0.5 shrink-0 text-[var(--text-tertiary)]" /><div><p className="text-sm font-semibold">{title}</p><p className="mt-1 text-xs leading-5 text-[var(--text-secondary)]">{detail}</p></div></div>)}
          </div>
        </Card>
      </div>

      <div className="grid gap-6 2xl:grid-cols-[1.35fr_1fr]">
        <Card>
          <CardHeader title="Governed creative operating loop" description="Live record counts supporting each stage. The stages do not claim automated generation, editing, rendering or export." action={<Badge>Read-only model</Badge>} />
          <div className="grid gap-3 p-5 md:grid-cols-5">
            {lifecycle.map(([step, label, value, detail], index) => (
              <div key={step} className="relative rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4">
                <div className="flex items-center justify-between gap-3"><span className="text-xs font-bold text-[var(--text-tertiary)]">{step}</span><Badge tone={value ? "info" : "neutral"}>{value}</Badge></div>
                <p className="mt-4 text-sm font-bold">{label}</p><p className="mt-1 text-xs leading-5 text-[var(--text-secondary)]">{detail}</p>
                {index < lifecycle.length - 1 ? <ArrowRight size={16} className="absolute -right-5 top-1/2 z-10 hidden -translate-y-1/2 text-[var(--text-tertiary)] md:block" /> : null}
              </div>
            ))}
          </div>
        </Card>

        <Card>
          <CardHeader title="Runtime and AI evidence" description="Creative-related job records, live worker availability and recent AI execution evidence." action={<Link href={`${base}/jobs`} className="text-xs font-semibold text-[var(--ak-brand-600)] hover:underline">Open Job / Run Center</Link>} />
          <div className="grid gap-3 p-5 sm:grid-cols-2">
            <div className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4"><div className="flex items-center gap-2 text-[var(--text-secondary)]"><Clock size={18} /><p className="text-xs font-semibold uppercase tracking-wide">Creative jobs</p></div><p className="mt-3 text-2xl font-bold">{canViewJobs ? creativeJobs.length : "—"}</p><p className="mt-1 text-xs text-[var(--text-secondary)]">{canViewJobs ? `${activeJobs.length} active · ${failedJobs.length} failed` : "Requires jobs.view"}</p></div>
            <div className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4"><div className="flex items-center gap-2 text-[var(--text-secondary)]"><Robot size={18} /><p className="text-xs font-semibold uppercase tracking-wide">Live workers</p></div><p className="mt-3 text-2xl font-bold">{canViewJobs ? liveWorkers : "—"}</p><p className="mt-1 text-xs text-[var(--text-secondary)]">{canViewJobs ? runtime?.broker_available ? `Queue: ${runtime.queue_name}` : "Broker unavailable" : "Requires jobs.view"}</p></div>
          </div>
          <div className="border-t border-[var(--border-subtle)] p-5">
            <p className="text-xs font-semibold uppercase tracking-wide text-[var(--text-tertiary)]">Recent creative AI evidence</p>
            {creativeExecutions.length ? <div className="mt-3 space-y-3">{creativeExecutions.slice(0, 4).map((execution) => <div key={execution.id} className="rounded-[var(--radius-md)] bg-[var(--surface-muted)] p-3"><div className="flex flex-wrap items-center justify-between gap-2"><p className="text-sm font-semibold">{execution.task_type.replaceAll("_", " ")}</p><Badge tone={statusTone(execution.status)}>{execution.status}</Badge></div><p className="mt-1 line-clamp-2 text-xs leading-5 text-[var(--text-secondary)]">{execution.input_preview || "No input preview recorded."}</p><p className="mt-2 text-[11px] text-[var(--text-tertiary)]">{execution.provider_name || "Provider not recorded"} · {formatRelativeTime(execution.created_at)} · External actions: {execution.external_actions_allowed ? "allowed" : "blocked"}</p></div>)}</div> : <p className="mt-3 text-xs leading-5 text-[var(--text-secondary)]">{canViewAIUsage ? "No creative-related AI execution evidence is currently recorded." : "AI execution evidence requires ai.usage.view."}</p>}
          </div>
        </Card>
      </div>

      <div className="grid gap-6 xl:grid-cols-2">
        <Card>
          <CardHeader title="Creative QA principles" description="Policy reminders only—this page does not calculate a QA score or approve an asset." />
          <div className="space-y-3 p-5">
            {[
              ["Brand evidence", "Logo, typography, colors, tone and design rules should come from approved persistent references.", "success" as Tone],
              ["Claim safety", "No unsupported guarantee, fake evidence or unapproved public claim should enter a creative output.", "success" as Tone],
              ["Technical verification", "Dimensions, readability, accessibility and platform fit require a real file and dedicated verification flow.", "warning" as Tone],
              ["Human release authority", "High-impact public assets require the appropriate human decision before external use.", "warning" as Tone]
            ].map(([title, detail, tone]) => <div key={title} className="flex items-start gap-3 rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4">{tone === "warning" ? <WarningCircle size={19} className="mt-0.5 shrink-0 text-[var(--warning-text)]" /> : <CheckCircle size={19} className="mt-0.5 shrink-0 text-[var(--success-text)]" />}<div><p className="text-sm font-semibold">{title}</p><p className="mt-1 text-xs leading-5 text-[var(--text-secondary)]">{detail}</p></div></div>)}
          </div>
        </Card>

        <Card>
          <CardHeader title="Unavailable creative capabilities" description="Controls remain absent until dedicated schemas, media services and approval flows exist." />
          <div className="grid gap-3 p-5 sm:grid-cols-2">
            {[
              ["Dedicated creative objects", "No dedicated creative schema, version or asset API; planning uses Projects & Tasks"],
              ["Media generation", "No image, slide, copy, voice or audio generator"],
              ["Asset management", "No preview, crop, metadata, revision or library API"],
              ["Output delivery", "No render, download, export or publish action"]
            ].map(([title, detail]) => <div key={title} className="rounded-[var(--radius-md)] border border-dashed border-[var(--border-strong)] bg-[var(--surface-muted)] p-4"><div className="flex items-center gap-2"><LockKey size={17} className="text-[var(--text-tertiary)]" /><p className="text-sm font-semibold">{title}</p></div><p className="mt-2 text-xs leading-5 text-[var(--text-secondary)]">{detail}</p></div>)}
          </div>
        </Card>
      </div>
    </div>
  );
}
