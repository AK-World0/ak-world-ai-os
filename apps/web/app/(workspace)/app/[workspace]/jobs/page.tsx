"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { useParams } from "next/navigation";
import { ArrowsClockwise } from "@phosphor-icons/react/ArrowsClockwise";
import { CheckCircle } from "@phosphor-icons/react/CheckCircle";
import { Clock } from "@phosphor-icons/react/Clock";
import { Pause } from "@phosphor-icons/react/Pause";
import { Play } from "@phosphor-icons/react/Play";
import { Plus } from "@phosphor-icons/react/Plus";
import { Pulse } from "@phosphor-icons/react/Pulse";
import { Queue } from "@phosphor-icons/react/Queue";
import { ShieldCheck } from "@phosphor-icons/react/ShieldCheck";
import { WarningCircle } from "@phosphor-icons/react/WarningCircle";
import { XCircle } from "@phosphor-icons/react/XCircle";
import { Badge, Button, Card, CardHeader, EmptyState, KpiCard, Notice, PageHeader, Progress, Skeleton } from "@ak-world/ui";
import { useAuth } from "../../../../../components/auth/auth-provider";
import { apiFetch, formatRelativeTime, humanizeAction } from "../../../../../lib/api-client";
import type { JobAction, JobEventRead, JobRead, JobRuntimeRead, JobScheduleRead, JobStatus } from "../../../../../lib/api-types";

function toneForStatus(status: JobStatus) {
  if (status === "running" || status === "completed") return "success" as const;
  if (status === "failed") return "danger" as const;
  if (status === "waiting_approval" || status === "scheduled" || status === "paused" || status === "queued") return "warning" as const;
  return "neutral" as const;
}

function availableActions(job: JobRead): JobAction[] {
  if (job.status === "queued" || job.status === "scheduled" || job.status === "waiting_approval") return ["cancel"];
  if (job.status === "running") return ["pause", "cancel"];
  if (job.status === "paused") return ["start", "cancel"];
  if ((job.status === "failed" || job.status === "cancelled") && job.attempt < job.max_attempts) return ["retry"];
  return [];
}

function actionLabel(action: JobAction) {
  return action === "start" ? "Resume" : action === "pause" ? "Pause" : action === "retry" ? "Retry" : action === "complete" ? "Complete" : action === "fail" ? "Mark failed" : "Cancel";
}

export default function JobCenterPage() {
  const params = useParams<{ workspace: string }>();
  const workspace = params.workspace ?? "ak-world";
  const { hasPermission } = useAuth();
  const canManage = hasPermission("jobs.manage");
  const [jobs, setJobs] = useState<JobRead[]>([]);
  const [runtime, setRuntime] = useState<JobRuntimeRead | null>(null);
  const [schedules, setSchedules] = useState<JobScheduleRead[]>([]);
  const [eventsByJob, setEventsByJob] = useState<Record<string, JobEventRead[]>>({});
  const [expandedJob, setExpandedJob] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actingId, setActingId] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true); setError(null);
    try {
      const [jobData, runtimeData, scheduleData] = await Promise.all([
        apiFetch<JobRead[]>(`/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/jobs`),
        apiFetch<JobRuntimeRead>(`/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/jobs/runtime`),
        apiFetch<JobScheduleRead[]>(`/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/jobs/schedules`)
      ]);
      setJobs(jobData); setRuntime(runtimeData); setSchedules(scheduleData);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to load worker runtime.");
    } finally { setLoading(false); }
  }, [workspace]);

  useEffect(() => { void load(); }, [load]);

  const counts = useMemo(() => ({
    running: jobs.filter((job) => job.status === "running").length,
    queued: jobs.filter((job) => ["queued", "scheduled"].includes(job.status)).length,
    failed: jobs.filter((job) => job.status === "failed").length,
    waiting: jobs.filter((job) => job.status === "waiting_approval").length
  }), [jobs]);

  async function createSafeJob(requiresApproval = false) {
    if (!canManage) return;
    setActingId(requiresApproval ? "create-approval" : "create"); setError(null);
    try {
      const stamp = Date.now();
      const created = await apiFetch<JobRead>(`/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/jobs`, {
        method: "POST",
        body: JSON.stringify({
          job_key: `internal.system-snapshot-${stamp}`,
          handler_key: "internal.system_snapshot",
          name: requiresApproval ? "Approval-gated system snapshot" : "Safe internal system snapshot",
          owner_type: "system",
          queue_name: "default",
          idempotency_key: `ui-snapshot-${stamp}`,
          requires_approval: requiresApproval,
          max_attempts: 3,
          metadata: { external_execution: false, purpose: "controlled-worker-validation" }
        })
      });
      setJobs((current) => [created, ...current]);
    } catch (caught) { setError(caught instanceof Error ? caught.message : "Unable to create a controlled job."); }
    finally { setActingId(null); }
  }

  async function createSafeSchedule() {
    if (!canManage) return;
    setActingId("schedule"); setError(null);
    try {
      const stamp = Date.now();
      const created = await apiFetch<JobScheduleRead>(`/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/jobs/schedules`, {
        method: "POST",
        body: JSON.stringify({
          schedule_key: `system-snapshot-${stamp}`,
          name: "15-minute internal system snapshot",
          handler_key: "internal.system_snapshot",
          queue_name: "default",
          interval_seconds: 900,
          enabled: false,
          next_run_at: new Date(Date.now() + 15 * 60 * 1000).toISOString(),
          max_attempts: 3,
          requires_approval: false,
          metadata: { external_execution: false }
        })
      });
      setSchedules((current) => [created, ...current]);
    } catch (caught) { setError(caught instanceof Error ? caught.message : "Unable to create schedule."); }
    finally { setActingId(null); }
  }

  async function act(job: JobRead, action: JobAction) {
    if (!canManage) return;
    if (action === "cancel" && !window.confirm(`Cancel “${job.name}”?`)) return;
    setActingId(job.id); setError(null);
    try {
      const updated = await apiFetch<JobRead>(`/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/jobs/${job.id}/action`, {
        method: "POST", body: JSON.stringify({ action })
      });
      setJobs((current) => current.map((entry) => entry.id === updated.id ? updated : entry));
    } catch (caught) { setError(caught instanceof Error ? caught.message : "Unable to update the job."); }
    finally { setActingId(null); }
  }

  async function toggleEvents(jobId: string) {
    if (expandedJob === jobId) { setExpandedJob(null); return; }
    setExpandedJob(jobId);
    if (eventsByJob[jobId]) return;
    try {
      const events = await apiFetch<JobEventRead[]>(`/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/jobs/${jobId}/events`);
      setEventsByJob((current) => ({ ...current, [jobId]: events }));
    } catch (caught) { setError(caught instanceof Error ? caught.message : "Unable to load job evidence."); }
  }

  if (loading) return <div className="space-y-6"><Skeleton className="h-28" /><div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">{Array.from({ length: 4 }).map((_, index) => <Skeleton key={index} className="h-36" />)}</div><Skeleton className="h-[520px]" /></div>;

  return (
    <div className="space-y-6">
      <PageHeader
        badges={<><Badge tone="brand">Controlled worker runtime</Badge><Badge tone={runtime?.broker_available ? "success" : "warning"}>{runtime?.broker_available ? "Redis connected" : "Redis unavailable"}</Badge><Badge>{runtime?.workers.length ?? 0} workers</Badge></>}
        title="Autonomous Job / Run Center"
        description="A Redis-backed, tenant-scoped worker runtime with idempotency, schedules, bounded retries, approval gates, heartbeats and evidence logs. Only safe internal handlers are enabled in this sprint."
        actions={<div className="flex flex-wrap gap-2"><Button variant="secondary" onClick={() => void createSafeJob(true)} disabled={!canManage || actingId !== null}><ShieldCheck size={16} /> Approval-gated test</Button><Button onClick={() => void createSafeJob(false)} disabled={!canManage || actingId !== null}><Plus size={16} /> Safe snapshot job</Button></div>}
      />

      {error ? <Notice tone="danger" icon={<WarningCircle size={19} />} title="Runtime operation failed"><div className="flex items-center justify-between gap-3"><span>{error}</span><Button size="sm" variant="secondary" onClick={() => void load()}>Reload</Button></div></Notice> : null}
      <Notice tone={runtime?.broker_available ? "success" : "warning"} icon={runtime?.broker_available ? <CheckCircle size={19} /> : <WarningCircle size={19} />} title={runtime?.broker_available ? "Queue broker ready" : "Queue broker not running"}>{runtime?.broker_detail ?? "Runtime status unavailable."}</Notice>
      {!canManage ? <Notice tone="warning" icon={<WarningCircle size={19} />} title="Read-only permission">Your role can inspect jobs, workers, schedules and evidence but cannot mutate runtime state.</Notice> : null}

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard label="Running now" value={String(counts.running)} change="Worker-owned" icon={<Pulse size={20} weight="duotone" />} />
        <KpiCard label="Queued / scheduled" value={String(counts.queued)} change="Redis dispatch" icon={<Queue size={20} weight="duotone" />} />
        <KpiCard label="Awaiting approval" value={String(counts.waiting)} change="Human gate" icon={<ShieldCheck size={20} weight="duotone" />} />
        <KpiCard label="Failed" value={String(counts.failed)} change="Retry policy exhausted" icon={<WarningCircle size={20} weight="duotone" />} />
      </div>

      <div className="grid gap-6 xl:grid-cols-2">
        <Card><CardHeader title="Worker heartbeat" description="Database-backed liveness and current execution state" />
          <div className="space-y-3 p-5">{runtime?.workers.length ? runtime.workers.map((worker) => <div key={worker.worker_key} className="rounded-[var(--radius-lg)] border border-[var(--border-subtle)] p-4"><div className="flex items-center justify-between gap-3"><div><p className="text-sm font-bold">{worker.worker_key}</p><p className="text-xs text-[var(--text-secondary)]">Queue: {worker.queue_name} · Seen {formatRelativeTime(worker.last_seen_at)}</p></div><Badge tone={worker.is_stale ? "danger" : worker.status === "running" ? "success" : "info"}>{worker.is_stale ? "stale" : worker.status}</Badge></div>{worker.current_job_id ? <p className="mt-2 text-xs text-[var(--text-secondary)]">Current job: {worker.current_job_id}</p> : null}</div>) : <EmptyState icon={<Pulse size={28} />} title="No worker heartbeat" description="Start Redis and run npm run worker:dev. The API and database remain safe while no worker is online." />}</div>
        </Card>
        <Card><CardHeader title="Recurring schedules" description="Interval-based scheduler with idempotent occurrences" action={<Button size="sm" variant="secondary" onClick={() => void createSafeSchedule()} disabled={!canManage || actingId !== null}><Clock size={15} /> Create disabled test schedule</Button>} />
          <div className="space-y-3 p-5">{schedules.length ? schedules.map((schedule) => <div key={schedule.id} className="rounded-[var(--radius-lg)] border border-[var(--border-subtle)] p-4"><div className="flex items-center justify-between gap-3"><div><p className="text-sm font-bold">{schedule.name}</p><p className="text-xs text-[var(--text-secondary)]">Every {Math.round(schedule.interval_seconds / 60)} min · Next {formatRelativeTime(schedule.next_run_at)}</p></div><Badge tone={schedule.enabled ? "success" : "neutral"}>{schedule.enabled ? "enabled" : "disabled"}</Badge></div><p className="mt-2 text-[11px] text-[var(--text-tertiary)]">{schedule.handler_key} · {schedule.queue_name}</p></div>) : <EmptyState icon={<Clock size={28} />} title="No schedules" description="Create a disabled safe schedule first; enable it only after the worker runtime is verified." />}</div>
        </Card>
      </div>

      <Card>
        <CardHeader title="Live controlled job registry" description="Worker state, approval gates, idempotency, retries, results and evidence" action={<Badge tone="info">{jobs.length} records</Badge>} />
        {jobs.length ? <div className="divide-y divide-[var(--border-subtle)]">{jobs.map((job) => {
          const actions = availableActions(job); const events = eventsByJob[job.id] ?? [];
          return <article key={job.id} className="p-5"><div className="flex flex-col gap-4 xl:flex-row xl:items-start xl:justify-between"><div className="min-w-0 flex-1"><div className="flex flex-wrap items-center gap-2"><Badge tone={toneForStatus(job.status)}>{job.status}</Badge><Badge>{job.handler_key}</Badge><Badge>{job.queue_name}</Badge>{job.requires_approval ? <Badge tone="warning">approval-gated</Badge> : null}<span className="text-[10px] font-semibold text-[var(--text-tertiary)]">Created {formatRelativeTime(job.created_at)}</span></div><h2 className="mt-3 text-sm font-bold">{job.name}</h2><p className="mt-1 text-xs text-[var(--text-secondary)]">{humanizeAction(job.job_key)} · Attempt {job.attempt}/{job.max_attempts}</p><Progress value={job.progress} label={`${job.progress}% complete`} className="mt-4 max-w-2xl" /><div className="mt-3 flex flex-wrap gap-3 text-[10px] font-semibold text-[var(--text-tertiary)]">{job.locked_by ? <span>Worker: {job.locked_by}</span> : null}{job.next_run_at ? <span>Next run {formatRelativeTime(job.next_run_at)}</span> : null}{job.idempotency_key ? <span>Idempotency: {job.idempotency_key}</span> : null}</div>{job.error_message ? <Notice tone="danger" className="mt-4" title="Failure detail">{job.error_message}</Notice> : null}{Object.keys(job.result).length ? <details className="mt-4"><summary className="cursor-pointer text-xs font-semibold text-[var(--ak-brand-600)]">View controlled result</summary><pre className="mt-2 overflow-x-auto rounded-[var(--radius-md)] bg-[var(--surface-muted)] p-3 text-[11px] leading-5 text-[var(--text-secondary)]">{JSON.stringify(job.result, null, 2)}</pre></details> : null}<button type="button" className="mt-4 text-xs font-semibold text-[var(--ak-brand-600)]" onClick={() => void toggleEvents(job.id)}>{expandedJob === job.id ? "Hide" : "View"} evidence timeline</button>{expandedJob === job.id ? <div className="mt-3 space-y-2">{events.length ? events.map((event) => <div key={event.id} className="rounded-[var(--radius-md)] bg-[var(--surface-muted)] p-3"><div className="flex items-center justify-between"><span className="text-xs font-bold">{humanizeAction(event.event_type)}</span><span className="text-[10px] text-[var(--text-tertiary)]">{formatRelativeTime(event.created_at)}</span></div><p className="mt-1 text-xs text-[var(--text-secondary)]">{event.message}</p>{Object.keys(event.evidence).length ? <pre className="mt-2 overflow-x-auto text-[10px] text-[var(--text-tertiary)]">{JSON.stringify(event.evidence, null, 2)}</pre> : null}</div>) : <p className="text-xs text-[var(--text-secondary)]">No events recorded yet.</p>}</div> : null}</div><div className="flex shrink-0 flex-wrap gap-2 xl:w-44 xl:flex-col">{actions.length ? actions.map((action) => <Button key={action} size="sm" variant={action === "cancel" ? "danger" : action === "pause" ? "secondary" : "primary"} className="flex-1" disabled={!canManage || actingId === job.id} onClick={() => void act(job, action)}>{action === "start" ? <Play size={15} /> : action === "pause" ? <Pause size={15} /> : action === "retry" ? <ArrowsClockwise size={15} /> : <XCircle size={15} />}{actionLabel(action)}</Button>) : <Badge tone={job.status === "completed" ? "success" : "neutral"}>No manual action</Badge>}</div></div></article>;
        })}</div> : <div className="p-5"><EmptyState icon={<Queue size={32} weight="duotone" />} title="No job records" description="Create a safe internal snapshot job to validate the controlled runtime." /></div>}
      </Card>

      <Notice tone="info" icon={<ShieldCheck size={19} />} title="Safety boundary">This worker can only run registered internal handlers. Email, WhatsApp, social publishing, payments, production website changes, browser automation and external AI calls remain disabled.</Notice>
    </div>
  );
}
