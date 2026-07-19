"use client";

import { FormEvent, useCallback, useEffect, useMemo, useState } from "react";
import { useParams } from "next/navigation";
import { ArrowsClockwise } from "@phosphor-icons/react/ArrowsClockwise";
import { CheckCircle } from "@phosphor-icons/react/CheckCircle";
import { Clock } from "@phosphor-icons/react/Clock";
import { FlowArrow } from "@phosphor-icons/react/FlowArrow";
import { Pause } from "@phosphor-icons/react/Pause";
import { Play } from "@phosphor-icons/react/Play";
import { Plus } from "@phosphor-icons/react/Plus";
import { ShieldCheck } from "@phosphor-icons/react/ShieldCheck";
import { WarningCircle } from "@phosphor-icons/react/WarningCircle";
import { Badge, Button, Card, CardHeader, EmptyState, Input, Notice, PageHeader, Skeleton } from "@ak-world/ui";
import { useAuth } from "../../../../../components/auth/auth-provider";
import { apiFetch, formatRelativeTime, humanizeAction } from "../../../../../lib/api-client";
import type { JobRead, JobRuntimeRead, JobScheduleRead, SafeHandlerRead } from "../../../../../lib/api-types";

const selectClass = "h-10 w-full rounded-[var(--radius-md)] border border-[var(--border-strong)] bg-[var(--surface)] px-3 text-sm";
const focusOptions = [
  ["operations", "Operations"],
  ["revenue", "Revenue"],
  ["customer", "Customer"],
  ["executive", "Executive"]
] as const;

function scheduleTone(enabled: boolean): "success" | "warning" {
  return enabled ? "success" : "warning";
}

function jobTone(status: JobRead["status"]): "success" | "warning" | "danger" | "info" | "neutral" {
  if (status === "completed") return "success";
  if (status === "failed" || status === "cancelled") return "danger";
  if (status === "waiting_approval" || status === "paused") return "warning";
  if (status === "running" || status === "queued" || status === "scheduled") return "info";
  return "neutral";
}

function makeScheduleKey(name: string) {
  const slug = name.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 80) || "workflow";
  return `workflow-${slug}-${Date.now()}`;
}

export default function WorkflowsPage() {
  const params = useParams<{ workspace: string }>();
  const workspace = params.workspace ?? "ak-world";
  const { hasPermission } = useAuth();
  const canView = hasPermission("jobs.view");
  const canManage = hasPermission("jobs.manage");
  const base = `/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/jobs`;

  const [handlers, setHandlers] = useState<SafeHandlerRead[]>([]);
  const [schedules, setSchedules] = useState<JobScheduleRead[]>([]);
  const [jobs, setJobs] = useState<JobRead[]>([]);
  const [runtime, setRuntime] = useState<JobRuntimeRead | null>(null);
  const [loading, setLoading] = useState(true);
  const [acting, setActing] = useState<string | null>(null);
  const [showCreate, setShowCreate] = useState(false);
  const [editing, setEditing] = useState<JobScheduleRead | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [form, setForm] = useState({
    name: "",
    handler_key: "internal.workflow_evidence_review",
    focus: "operations",
    interval_hours: "4",
    requires_approval: false
  });

  const load = useCallback(async () => {
    if (!canView) {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const [handlerRows, scheduleRows, jobRows, runtimeRow] = await Promise.all([
        apiFetch<SafeHandlerRead[]>(`${base}/handlers`),
        apiFetch<JobScheduleRead[]>(`${base}/schedules`),
        apiFetch<JobRead[]>(base),
        apiFetch<JobRuntimeRead>(`${base}/runtime`)
      ]);
      setHandlers(handlerRows);
      setSchedules(scheduleRows);
      setJobs(jobRows);
      setRuntime(runtimeRow);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to load workflow runtime.");
    } finally {
      setLoading(false);
    }
  }, [base, canView]);

  useEffect(() => { void load(); }, [load]);

  const workflowSchedules = useMemo(
    () => schedules.filter((item) => item.metadata.workflow_builder === true),
    [schedules]
  );
  const workflowScheduleIds = useMemo(() => new Set(workflowSchedules.map((item) => item.id)), [workflowSchedules]);
  const workflowJobs = useMemo(
    () => jobs.filter((item) => typeof item.metadata.schedule_id === "string" && workflowScheduleIds.has(String(item.metadata.schedule_id))),
    [jobs, workflowScheduleIds]
  );
  const enabledCount = workflowSchedules.filter((item) => item.enabled).length;
  const completedCount = workflowJobs.filter((item) => item.status === "completed").length;
  const failedCount = workflowJobs.filter((item) => item.status === "failed").length;

  function resetForm() {
    setForm({ name: "", handler_key: "internal.workflow_evidence_review", focus: "operations", interval_hours: "4", requires_approval: false });
    setEditing(null);
  }

  function beginEdit(item: JobScheduleRead) {
    setEditing(item);
    setShowCreate(true);
    setForm({
      name: item.name,
      handler_key: item.handler_key,
      focus: typeof item.metadata.focus === "string" ? item.metadata.focus : "operations",
      interval_hours: String(Math.max(1, Math.round(item.interval_seconds / 3600))),
      requires_approval: item.requires_approval
    });
  }

  async function saveWorkflow(event: FormEvent) {
    event.preventDefault();
    const intervalSeconds = Math.max(3600, Math.round(Number(form.interval_hours || "4") * 3600));
    setActing(editing?.id ?? "create");
    setMessage(null);
    setError(null);
    try {
      if (editing) {
        await apiFetch<JobScheduleRead>(`${base}/schedules/${encodeURIComponent(editing.id)}`, {
          method: "PATCH",
          body: JSON.stringify({
            name: form.name,
            interval_seconds: intervalSeconds,
            requires_approval: form.requires_approval,
            metadata: {
              ...editing.metadata,
              workflow_builder: true,
              focus: form.focus,
              workflow_mode: "governed_internal"
            }
          })
        });
        setMessage(`${form.name} workflow updated.`);
      } else {
        await apiFetch<JobScheduleRead>(`${base}/schedules`, {
          method: "POST",
          body: JSON.stringify({
            schedule_key: makeScheduleKey(form.name),
            name: form.name,
            handler_key: form.handler_key,
            queue_name: "default",
            interval_seconds: intervalSeconds,
            enabled: true,
            next_run_at: new Date(Date.now() + intervalSeconds * 1000).toISOString(),
            max_attempts: 3,
            requires_approval: form.requires_approval,
            metadata: {
              workflow_builder: true,
              focus: form.focus,
              workflow_mode: "governed_internal",
              external_execution: false,
              outbound_enabled: false
            }
          })
        });
        setMessage(`${form.name} workflow created and scheduled.`);
      }
      resetForm();
      setShowCreate(false);
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to save workflow.");
    } finally {
      setActing(null);
    }
  }

  async function scheduleAction(item: JobScheduleRead, action: "enable" | "disable" | "run_now") {
    setActing(item.id);
    setMessage(null);
    setError(null);
    try {
      await apiFetch<JobScheduleRead>(`${base}/schedules/${encodeURIComponent(item.id)}/action`, {
        method: "POST",
        body: JSON.stringify({ action })
      });
      setMessage(action === "run_now" ? `${item.name} queued for the next scheduler cycle.` : `${item.name} ${action}d.`);
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to update workflow.");
    } finally {
      setActing(null);
    }
  }

  if (loading) return <div className="space-y-6"><Skeleton className="h-28" /><Skeleton className="h-[560px]" /></div>;

  if (!canView) {
    return <Notice tone="danger" icon={<ShieldCheck size={19} />} title="Workflow access restricted">This module requires jobs.view permission.</Notice>;
  }

  return (
    <div className="space-y-6">
      <PageHeader
        badges={<><Badge tone="brand">Module 06</Badge><Badge tone="success">Persistent workflow runtime</Badge><Badge>{runtime?.broker_available ? "Redis queue connected" : "Queue unavailable"}</Badge></>}
        title="Workflows"
        description="Create, schedule, pause and run governed internal workflows backed by the controlled Job & Run Center. External actions remain separately approval- and connector-gated."
        actions={<div className="flex flex-wrap gap-2"><Button variant="secondary" onClick={() => void load()}><ArrowsClockwise size={16} /> Refresh</Button>{canManage ? <Button onClick={() => { resetForm(); setShowCreate((value) => !value); }}><Plus size={16} /> Create workflow</Button> : null}</div>}
      />

      {message ? <Notice tone="success" icon={<CheckCircle size={19} />} title="Workflow updated">{message}</Notice> : null}
      {error ? <Notice tone="danger" icon={<WarningCircle size={19} />} title="Workflow action failed">{error}</Notice> : null}
      {!canManage ? <Notice tone="warning" icon={<ShieldCheck size={19} />} title="Read-only workflows">Your role can inspect workflow schedules and run evidence but cannot create or control them.</Notice> : null}
      <Notice tone="info" icon={<ShieldCheck size={19} />} title="Governed execution boundary">These workflows run only server-registered safe handlers. Messaging, publishing, payments, destructive edits and other external writes are not enabled by creating a workflow.</Notice>

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Card className="p-5"><p className="text-xs uppercase text-[var(--text-tertiary)]">Saved workflows</p><p className="mt-2 text-2xl font-bold">{workflowSchedules.length}</p></Card>
        <Card className="p-5"><p className="text-xs uppercase text-[var(--text-tertiary)]">Enabled</p><p className="mt-2 text-2xl font-bold">{enabledCount}</p></Card>
        <Card className="p-5"><p className="text-xs uppercase text-[var(--text-tertiary)]">Completed runs</p><p className="mt-2 text-2xl font-bold">{completedCount}</p></Card>
        <Card className="p-5"><p className="text-xs uppercase text-[var(--text-tertiary)]">Failed runs</p><p className="mt-2 text-2xl font-bold">{failedCount}</p></Card>
      </div>

      {showCreate && canManage ? (
        <Card>
          <CardHeader title={editing ? "Edit workflow" : "Create governed workflow"} description="Workflow definitions persist as tenant-scoped schedules and materialize controlled worker jobs at runtime." />
          <form onSubmit={saveWorkflow} className="grid gap-4 p-5 md:grid-cols-2 xl:grid-cols-5">
            <label className="text-xs font-semibold xl:col-span-2">Workflow name<Input className="mt-2" value={form.name} onChange={(event) => setForm((current) => ({ ...current, name: event.target.value }))} required /></label>
            <label className="text-xs font-semibold">Handler<select className={`${selectClass} mt-2`} value={form.handler_key} disabled={Boolean(editing)} onChange={(event) => setForm((current) => ({ ...current, handler_key: event.target.value }))}>{handlers.map((handler) => <option key={handler.handler_key} value={handler.handler_key}>{handler.display_name}</option>)}</select></label>
            <label className="text-xs font-semibold">Evidence focus<select className={`${selectClass} mt-2`} value={form.focus} onChange={(event) => setForm((current) => ({ ...current, focus: event.target.value }))}>{focusOptions.map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
            <label className="text-xs font-semibold">Repeat every (hours)<Input className="mt-2" type="number" min="1" max="8760" value={form.interval_hours} onChange={(event) => setForm((current) => ({ ...current, interval_hours: event.target.value }))} required /></label>
            <label className="flex items-center gap-2 text-xs font-semibold md:col-span-2 xl:col-span-5"><input type="checkbox" checked={form.requires_approval} onChange={(event) => setForm((current) => ({ ...current, requires_approval: event.target.checked }))} /> Require human approval before each scheduled run</label>
            <div className="flex gap-2 md:col-span-2 xl:col-span-5"><Button type="submit" disabled={acting === (editing?.id ?? "create")}>{acting ? "Saving..." : editing ? "Save workflow" : "Create workflow"}</Button><Button type="button" variant="secondary" onClick={() => { resetForm(); setShowCreate(false); }}>Cancel</Button></div>
          </form>
        </Card>
      ) : null}

      <Card>
        <CardHeader title="Persistent workflow definitions" description="Each workflow is a real JobSchedule record with an auditable safe-handler boundary." action={<Badge tone="success">{enabledCount} enabled</Badge>} />
        {workflowSchedules.length ? (
          <div className="divide-y divide-[var(--border-subtle)]">
            {workflowSchedules.map((item) => (
              <div key={item.id} className="flex flex-col gap-4 p-5 xl:flex-row xl:items-center xl:justify-between">
                <div>
                  <div className="flex flex-wrap items-center gap-2"><FlowArrow size={18} className="text-[var(--ak-brand-600)]" /><p className="font-semibold">{item.name}</p><Badge tone={scheduleTone(item.enabled)}>{item.enabled ? "enabled" : "paused"}</Badge>{item.requires_approval ? <Badge tone="warning">Approval gated</Badge> : <Badge>Auto-run safe handler</Badge>}</div>
                  <p className="mt-2 text-xs text-[var(--text-secondary)]">{humanizeAction(item.handler_key)} · Focus {String(item.metadata.focus ?? "operations")} · Every {Math.round(item.interval_seconds / 3600)}h</p>
                  <p className="mt-1 text-[11px] text-[var(--text-tertiary)]">Next {formatRelativeTime(item.next_run_at)}{item.last_run_at ? ` · Last ${formatRelativeTime(item.last_run_at)}` : " · No completed schedule cycle yet"}</p>
                </div>
                <div className="flex flex-wrap gap-2">
                  <Button size="sm" variant="secondary" disabled={!canManage || acting === item.id} onClick={() => beginEdit(item)}>Edit</Button>
                  <Button size="sm" disabled={!canManage || acting === item.id} onClick={() => void scheduleAction(item, "run_now")}><Play size={15} /> Run now</Button>
                  {item.enabled ? <Button size="sm" variant="secondary" disabled={!canManage || acting === item.id} onClick={() => void scheduleAction(item, "disable")}><Pause size={15} /> Pause</Button> : <Button size="sm" variant="secondary" disabled={!canManage || acting === item.id} onClick={() => void scheduleAction(item, "enable")}><Play size={15} /> Enable</Button>}
                </div>
              </div>
            ))}
          </div>
        ) : <div className="p-5"><EmptyState icon={<FlowArrow size={32} />} title="No saved workflows yet" description="Create the first governed workflow. It will persist as a controlled schedule and create auditable worker runs." /></div>}
      </Card>

      <div className="grid gap-6 xl:grid-cols-[1.2fr_.8fr]">
        <Card>
          <CardHeader title="Workflow run evidence" description="Recent worker jobs materialized from saved Workflow Builder schedules." />
          {workflowJobs.length ? <div className="divide-y divide-[var(--border-subtle)]">{workflowJobs.slice(0, 10).map((job) => <div key={job.id} className="p-4"><div className="flex flex-wrap items-center justify-between gap-2"><div><p className="text-sm font-semibold">{job.name}</p><p className="mt-1 text-xs text-[var(--text-secondary)]">{formatRelativeTime(job.created_at)} · Attempt {job.attempt}/{job.max_attempts}</p></div><Badge tone={jobTone(job.status)}>{humanizeAction(job.status)}</Badge></div>{job.error_message ? <p className="mt-2 text-xs text-[var(--danger-text)]">{job.error_message}</p> : null}</div>)}</div> : <div className="p-5"><EmptyState icon={<Clock size={30} />} title="No workflow runs yet" description="Use Run now or wait for the first scheduled cycle." /></div>}
        </Card>
        <Card>
          <CardHeader title="Safe handler catalog" description="Only these user-configurable handlers can be attached to workflows." />
          <div className="space-y-3 p-5">{handlers.map((handler) => <div key={handler.handler_key} className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4"><div className="flex items-center justify-between gap-2"><p className="text-sm font-semibold">{handler.display_name}</p><Badge tone="success">Internal safe</Badge></div><p className="mt-2 text-xs leading-5 text-[var(--text-secondary)]">{handler.description}</p><p className="mt-2 text-[11px] text-[var(--text-tertiary)]">External execution: blocked</p></div>)}</div>
        </Card>
      </div>
    </div>
  );
}
