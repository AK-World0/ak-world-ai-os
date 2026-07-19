"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { Briefcase } from "@phosphor-icons/react/Briefcase";
import { CheckCircle } from "@phosphor-icons/react/CheckCircle";
import { Clock } from "@phosphor-icons/react/Clock";
import { FilmSlate } from "@phosphor-icons/react/FilmSlate";
import { LockKey } from "@phosphor-icons/react/LockKey";
import { MicrophoneStage } from "@phosphor-icons/react/MicrophoneStage";
import { Plus } from "@phosphor-icons/react/Plus";
import { Robot } from "@phosphor-icons/react/Robot";
import { Subtitles } from "@phosphor-icons/react/Subtitles";
import { VideoCamera } from "@phosphor-icons/react/VideoCamera";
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

const videoTerms = [
  "video", "reel", "short-form", "youtube", "tiktok", "storyboard", "scene",
  "motion", "animation", "render", "voiceover", "voice over", "narration",
  "subtitle", "caption", "audio", "film", "media", "explainer"
];

function containsVideoEvidence(value: unknown) {
  const normalized = JSON.stringify(value ?? "").toLowerCase();
  return videoTerms.some((term) => normalized.includes(term));
}

function statusTone(status: string): Tone {
  const normalized = status.toLowerCase();
  if (["completed", "done", "approved", "ready", "healthy", "success"].includes(normalized)) return "success";
  if (["failed", "blocked", "rejected", "cancelled", "quarantined", "critical"].includes(normalized)) return "danger";
  if (["pending", "review", "waiting_approval", "paused", "on_hold", "review_due"].includes(normalized)) return "warning";
  if (["active", "running", "queued", "scheduled", "processing", "uploaded"].includes(normalized)) return "info";
  return "neutral";
}

function priorityTone(priority: string): Tone {
  if (priority === "P1") return "danger";
  if (priority === "P2") return "warning";
  if (priority === "P3") return "info";
  return "neutral";
}

function plural(value: number, singular: string) {
  return `${value} ${value === 1 ? singular : `${singular}s`}`;
}

export default function VideoStudioPage() {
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
        const [projectsValue, tasksValue, jobsValue, runtimeValue, approvalsValue, executionsValue, documentsValue] = await Promise.all([
          canViewProjects ? apiFetch<ProjectRead[]>(`/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/projects`) : Promise.resolve([]),
          canViewProjects ? apiFetch<TaskRead[]>(`/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/tasks`) : Promise.resolve([]),
          canViewJobs ? apiFetch<JobRead[]>(`/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/jobs`) : Promise.resolve([]),
          canViewJobs ? apiFetch<JobRuntimeRead>(`/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/jobs/runtime`) : Promise.resolve(null),
          canViewApprovals ? apiFetch<ApprovalRead[]>(`/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/approvals`) : Promise.resolve([]),
          canViewAIUsage ? apiFetch<AIExecutionRead[]>(`/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/ai/executions?limit=20`) : Promise.resolve([]),
          canViewBrain ? apiFetch<KnowledgeDocumentRead[]>(`/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/brain/documents`) : Promise.resolve([])
        ]);
        if (!active) return;
        setProjects(projectsValue);
        setTasks(tasksValue);
        setJobs(jobsValue);
        setRuntime(runtimeValue);
        setApprovals(approvalsValue);
        setExecutions(executionsValue);
        setDocuments(documentsValue);
      } catch (caught) {
        if (!active) return;
        setError(caught instanceof Error ? caught.message : "Unable to load governed video evidence.");
      } finally {
        if (active) setLoading(false);
      }
    }

    void load();
    return () => { active = false; };
  }, [canViewAIUsage, canViewApprovals, canViewBrain, canViewJobs, canViewProjects, workspace]);

  const videoProjects = useMemo(() => projects.filter(containsVideoEvidence), [projects]);
  const videoTasks = useMemo(() => tasks.filter(containsVideoEvidence), [tasks]);
  const videoJobs = useMemo(() => jobs.filter(containsVideoEvidence), [jobs]);
  const videoApprovals = useMemo(() => approvals.filter(containsVideoEvidence), [approvals]);
  const videoExecutions = useMemo(() => executions.filter(containsVideoEvidence), [executions]);
  const videoDocuments = useMemo(() => documents.filter(containsVideoEvidence), [documents]);

  const deliveryEvidence = useMemo<DeliveryEvidence[]>(() => [
    ...videoProjects.map((project) => ({
      id: project.id,
      kind: "Project" as const,
      title: project.name,
      detail: project.description || "No project description recorded.",
      status: project.status,
      priority: project.priority,
      progress: project.progress,
      updatedAt: project.updated_at
    })),
    ...videoTasks.map((task) => ({
      id: task.id,
      kind: "Task" as const,
      title: task.title,
      detail: task.description || "No task description recorded.",
      status: task.status,
      priority: task.priority,
      progress: task.progress,
      updatedAt: task.updated_at
    }))
  ].sort((a, b) => Date.parse(b.updatedAt) - Date.parse(a.updatedAt)).slice(0, 10), [videoProjects, videoTasks]);

  const pendingApprovals = videoApprovals.filter((approval) => approval.status === "pending");
  const failedJobs = videoJobs.filter((job) => job.status === "failed");
  const activeJobs = videoJobs.filter((job) => ["scheduled", "queued", "running", "waiting_approval"].includes(job.status));
  const openWork = videoProjects.filter((project) => ["planned", "active"].includes(project.status)).length + videoTasks.filter((task) => task.status !== "done").length;
  const liveWorkers = runtime?.workers.filter((worker) => !worker.is_stale).length ?? 0;
  const evidenceRecords = videoProjects.length + videoTasks.length + videoJobs.length + videoApprovals.length + videoExecutions.length + videoDocuments.length;

  const capabilityCards = [
    ["Script & Storyboard", "No dedicated script editor, storyboard, scene timeline or versioning API is connected.", FilmSlate],
    ["Video Rendering", "No video generation, rendering, transcoding or downloadable output pipeline is connected.", VideoCamera],
    ["Voice & Audio", "No narration, voiceover, audio-mixing or media export API is connected.", MicrophoneStage],
    ["Subtitles & Publishing", "No subtitle generation, platform publishing or external social write action is connected.", Subtitles]
  ] as const;

  if (loading) {
    return <div className="space-y-6"><Skeleton className="h-36" /><div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">{Array.from({ length: 4 }).map((_, index) => <Skeleton key={index} className="h-32" />)}</div><Skeleton className="h-[420px]" /></div>;
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-5 xl:flex-row xl:items-end xl:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2"><Badge tone="brand">Module 16</Badge><Badge tone="success">Live governed evidence</Badge><Badge tone="warning">Video rendering not connected</Badge></div>
          <h1 className="mt-3 text-2xl font-bold tracking-tight md:text-3xl">Video Studio</h1>
          <p className="mt-2 max-w-3xl text-sm leading-6 text-[var(--text-secondary)]">Inspect verified video-related delivery, approval, runtime, AI and reference evidence without implying live storyboarding, rendering, voice, subtitle or publishing capability.</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Link href={`${base}/projects`} className="inline-flex min-h-10 items-center gap-2 rounded-[var(--radius-md)] border border-[var(--border-strong)] bg-[var(--surface)] px-4 text-sm font-semibold transition hover:border-[var(--ak-brand-300)] hover:text-[var(--ak-brand-700)]"><Briefcase size={16} /> Open video delivery</Link>
          <div aria-disabled="true" className="inline-flex min-h-10 cursor-not-allowed items-center gap-2 rounded-[var(--radius-md)] border border-dashed border-[var(--border-strong)] bg-[var(--surface-muted)] px-4 text-sm font-semibold text-[var(--text-tertiary)]"><Plus size={16} /> Video rendering unavailable</div>
        </div>
      </div>
      <CreatorWorkItemPanel
        workspace={workspace}
        moduleKey="video"
        moduleLabel="video production"
        projects={projects}
        canManage={canManageProjects}
        defaultTitle="Video production brief"
        defaultDescription="Persistent video production planning brief. This creates governed project/task evidence only; storyboarding, rendering, voiceover, subtitles, export and publishing remain unavailable."
        labels={["video", "production", "media"]}
        onProjectCreated={(project) => setProjects((current) => [project, ...current])}
        onTaskCreated={(task) => setTasks((current) => [task, ...current])}
      />


      {error ? <Notice tone="danger" icon={<WarningCircle size={19} />} title="Video evidence could not be loaded">{error}</Notice> : null}
      {!canViewProjects || !canViewJobs || !canViewApprovals || !canViewAIUsage || !canViewBrain ? <Notice tone="warning" icon={<LockKey size={19} />} title="Permission-limited evidence">This page only requests data allowed by your current role. Restricted sections stay empty instead of showing fabricated project, render, cost or media states.</Notice> : null}
      <Notice tone="info" icon={<LockKey size={19} />} title="Governed video boundary">Persistent video delivery work items can now be created through the governed Projects & Tasks API. Dedicated video schemas, storyboards, rendering, voiceover, subtitles, media-library management, downloads, exports and publishing are not connected.</Notice>

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard label="Open video work" value={canViewProjects ? String(openWork) : "Restricted"} change={canViewProjects ? `${videoProjects.length} projects · ${videoTasks.length} tasks` : "Requires projects.view"} icon={<Briefcase size={20} weight="duotone" />} />
        <KpiCard label="Pending approvals" value={canViewApprovals ? String(pendingApprovals.length) : "Restricted"} change={canViewApprovals ? `${videoApprovals.length} video approval records` : "Requires approvals.view"} icon={<WarningCircle size={20} weight="duotone" />} />
        <KpiCard label="Video runtime jobs" value={canViewJobs ? String(activeJobs.length) : "Restricted"} change={canViewJobs ? `${plural(liveWorkers, "live worker")} · ${failedJobs.length} failed` : "Requires jobs.view"} icon={<Clock size={20} weight="duotone" />} />
        <KpiCard label="Evidence records" value={String(evidenceRecords)} change={`${videoDocuments.length} references · ${videoExecutions.length} AI records`} icon={<VideoCamera size={20} weight="duotone" />} />
      </div>

      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        {capabilityCards.map(([title, detail, Icon]) => <Card key={title} className="p-5"><div className="flex items-start justify-between gap-4"><div className="flex h-11 w-11 items-center justify-center rounded-[var(--radius-md)] bg-[var(--ak-brand-50)] text-[var(--ak-brand-600)]"><Icon size={22} weight="duotone" /></div><Badge tone="warning">Unavailable</Badge></div><h2 className="mt-4 text-base font-bold">{title}</h2><p className="mt-2 text-sm leading-6 text-[var(--text-secondary)]">{detail}</p><div aria-disabled="true" className="mt-5 flex min-h-9 cursor-not-allowed items-center justify-center rounded-[var(--radius-md)] border border-dashed border-[var(--border-strong)] bg-[var(--surface-muted)] px-3 text-xs font-semibold text-[var(--text-tertiary)]">Studio control unavailable</div></Card>)}
      </div>

      <div className="grid gap-6 2xl:grid-cols-[1.55fr_1fr]">
        <Card>
          <CardHeader title="Video delivery evidence" description="Video-related projects and tasks detected from live workspace records. These are delivery records, not rendered media files." action={<Link href={`${base}/projects`} className="text-xs font-semibold text-[var(--ak-brand-600)] hover:underline">Open Projects</Link>} />
          {deliveryEvidence.length ? <div className="overflow-x-auto"><table className="min-w-full text-left text-sm"><thead className="bg-[var(--surface-muted)] text-[11px] uppercase tracking-wide text-[var(--text-tertiary)]"><tr><th className="px-5 py-3 font-semibold">Record</th><th className="px-4 py-3 font-semibold">Status</th><th className="px-4 py-3 font-semibold">Priority</th><th className="px-4 py-3 font-semibold">Progress</th><th className="px-5 py-3 font-semibold">Updated</th></tr></thead><tbody className="divide-y divide-[var(--border-subtle)]">{deliveryEvidence.map((item) => <tr key={`${item.kind}-${item.id}`}><td className="max-w-[430px] px-5 py-4"><div className="flex flex-wrap items-center gap-2"><Badge>{item.kind}</Badge><p className="font-semibold">{item.title}</p></div><p className="mt-2 line-clamp-2 text-xs leading-5 text-[var(--text-secondary)]">{item.detail}</p></td><td className="px-4 py-4"><Badge tone={statusTone(item.status)}>{item.status.replaceAll("_", " ")}</Badge></td><td className="px-4 py-4"><Badge tone={priorityTone(item.priority)}>{item.priority}</Badge></td><td className="min-w-[180px] px-4 py-4"><Progress value={item.progress} label={`${item.progress}% complete`} /></td><td className="whitespace-nowrap px-5 py-4 text-xs text-[var(--text-secondary)]">{formatRelativeTime(item.updatedAt)}</td></tr>)}</tbody></table></div> : <div className="p-5"><EmptyState icon={<FilmSlate size={32} />} title={canViewProjects ? "No video delivery records found" : "Project evidence is restricted"} description={canViewProjects ? "Create and label real video work in Projects & Tasks; matching evidence will appear without inventing storyboards or renders." : "Your role does not include projects.view."} /></div>}
        </Card>

        <Card>
          <CardHeader title="Runtime and AI evidence" description="Video-related job records, live worker availability and recent AI execution evidence." action={<Link href={`${base}/jobs`} className="text-xs font-semibold text-[var(--ak-brand-600)] hover:underline">Open Job / Run Center</Link>} />
          <div className="grid gap-3 p-5 sm:grid-cols-2"><div className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4"><p className="text-xs font-semibold uppercase tracking-wide text-[var(--text-tertiary)]">Video jobs</p><p className="mt-3 text-2xl font-bold">{canViewJobs ? videoJobs.length : "—"}</p><p className="mt-1 text-xs text-[var(--text-secondary)]">{canViewJobs ? `${activeJobs.length} active · ${failedJobs.length} failed` : "Requires jobs.view"}</p></div><div className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4"><div className="flex items-center gap-2 text-[var(--text-secondary)]"><Robot size={18} /><p className="text-xs font-semibold uppercase tracking-wide">Live workers</p></div><p className="mt-3 text-2xl font-bold">{canViewJobs ? liveWorkers : "—"}</p><p className="mt-1 text-xs text-[var(--text-secondary)]">{canViewJobs ? runtime?.broker_available ? `Queue: ${runtime.queue_name}` : "Broker unavailable" : "Requires jobs.view"}</p></div></div>
          <div className="border-t border-[var(--border-subtle)] p-5"><p className="text-xs font-semibold uppercase tracking-wide text-[var(--text-tertiary)]">Recent video AI evidence</p>{videoExecutions.length ? <div className="mt-3 space-y-3">{videoExecutions.slice(0, 4).map((execution) => <div key={execution.id} className="rounded-[var(--radius-md)] bg-[var(--surface-muted)] p-3"><div className="flex flex-wrap items-center justify-between gap-2"><p className="text-sm font-semibold">{execution.task_type.replaceAll("_", " ")}</p><Badge tone={statusTone(execution.status)}>{execution.status}</Badge></div><p className="mt-1 line-clamp-2 text-xs leading-5 text-[var(--text-secondary)]">{execution.input_preview || "No input preview recorded."}</p><p className="mt-2 text-[11px] text-[var(--text-tertiary)]">{execution.provider_name || "Provider not recorded"} · {formatRelativeTime(execution.created_at)} · External actions: {execution.external_actions_allowed ? "allowed" : "blocked"}</p></div>)}</div> : <p className="mt-3 text-xs leading-5 text-[var(--text-secondary)]">{canViewAIUsage ? "No video-related AI execution evidence is currently recorded." : "AI execution evidence requires ai.usage.view."}</p>}</div>
        </Card>
      </div>

      <div className="grid gap-6 2xl:grid-cols-[1.3fr_1fr]">
        <Card>
          <CardHeader title="Company Brain video reference evidence" description="Matching persistent documents that may support scripts, storyboards or media work. These are source documents—not a media library or rendered output." action={<Link href={`${base}/brain`} className="text-xs font-semibold text-[var(--ak-brand-600)] hover:underline">Open Company Brain</Link>} />
          {videoDocuments.length ? <div className="grid gap-3 p-5 md:grid-cols-2">{videoDocuments.slice(0, 8).map((document) => <div key={document.id} className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4"><div className="flex flex-wrap items-center justify-between gap-2"><Badge tone={statusTone(document.status)}>{document.status.replaceAll("_", " ")}</Badge><Badge>{document.extension || "file"}</Badge></div><p className="mt-3 break-words text-sm font-semibold">{document.original_filename}</p><p className="mt-2 text-xs leading-5 text-[var(--text-secondary)]">Source: {document.source_name} · {document.chunk_count} chunks</p><p className="mt-2 text-[11px] text-[var(--text-tertiary)]">Updated {formatRelativeTime(document.updated_at)}</p></div>)}</div> : <div className="p-5"><EmptyState icon={<VideoCamera size={32} />} title={canViewBrain ? "No video reference documents found" : "Company Brain evidence is restricted"} description={canViewBrain ? "Scripts, storyboard notes, subtitle references or video documents matching video terms will appear here." : "Your role does not include brain.view."} /></div>}
        </Card>

        <Card>
          <CardHeader title="Media reference boundary" description="A document match does not prove that a video, voice track, subtitle file or export exists." action={<Badge tone="warning">Not a media library</Badge>} />
          <div className="space-y-3 p-5">{[["Source document only", "The record identifies an ingested Company Brain document, not a playable or downloadable media file."], ["No render evidence", "This page does not claim a scene, voice track, subtitle file or final video has been rendered."], ["Publishing remains separate", "No social platform publishing or campaign handoff is performed from this module."]].map(([title, detail]) => <div key={title} className="flex items-start gap-3 rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4"><LockKey size={18} className="mt-0.5 shrink-0 text-[var(--text-tertiary)]" /><div><p className="text-sm font-semibold">{title}</p><p className="mt-1 text-xs leading-5 text-[var(--text-secondary)]">{detail}</p></div></div>)}</div>
        </Card>
      </div>

      <div className="grid gap-6 xl:grid-cols-2">
        <Card>
          <CardHeader title="Video release principles" description="Policy reminders only—this page does not calculate a QA score or declare a video publish-ready." />
          <div className="space-y-3 p-5">{[["Script and claim evidence", "Public claims should trace back to approved business context and persistent evidence."], ["Visual and audio verification", "Scene continuity, readability, audio levels and export quality require an actual media file and dedicated QA flow."], ["Human release authority", "High-impact public video requires the appropriate human approval before external use."], ["Publishing isolation", "No connected social platform write action is available from this module."]].map(([title, detail]) => <div key={title} className="flex items-start gap-3 rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4"><CheckCircle size={19} className="mt-0.5 shrink-0 text-[var(--success-text)]" /><div><p className="text-sm font-semibold">{title}</p><p className="mt-1 text-xs leading-5 text-[var(--text-secondary)]">{detail}</p></div></div>)}</div>
        </Card>
        <Card>
          <CardHeader title="Unavailable video capabilities" description="These controls remain intentionally absent until dedicated media schemas, provider services and approval flows exist." />
          <div className="grid gap-3 p-5 sm:grid-cols-2">{[["Dedicated video objects", "No dedicated video schema, scene or timeline API; planning uses Projects & Tasks"], ["Rendering pipeline", "No video generation, transcode or media-provider call"], ["Voice and subtitles", "No narration, subtitle generation or audio-mixing action"], ["Output delivery", "No preview, download, export or publishing action"]].map(([title, detail]) => <div key={title} className="rounded-[var(--radius-md)] border border-dashed border-[var(--border-strong)] bg-[var(--surface-muted)] p-4"><div className="flex items-center gap-2"><LockKey size={17} className="text-[var(--text-tertiary)]" /><p className="text-sm font-semibold">{title}</p></div><p className="mt-2 text-xs leading-5 text-[var(--text-secondary)]">{detail}</p></div>)}</div>
        </Card>
      </div>

      <Card>
        <CardHeader title="External publishing boundary" description="Video Studio does not send content to social platforms, campaign queues or external provider networks." action={<Badge tone="warning">No publish action</Badge>} />
      </Card>
    </div>
  );
}
