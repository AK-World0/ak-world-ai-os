"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { useParams } from "next/navigation";
import { ArrowClockwise } from "@phosphor-icons/react/ArrowClockwise";
import { Briefcase } from "@phosphor-icons/react/Briefcase";
import { CheckCircle } from "@phosphor-icons/react/CheckCircle";
import { Clock } from "@phosphor-icons/react/Clock";
import { Plus } from "@phosphor-icons/react/Plus";
import { Robot } from "@phosphor-icons/react/Robot";
import { ShieldCheck } from "@phosphor-icons/react/ShieldCheck";
import { Users } from "@phosphor-icons/react/Users";
import { WarningCircle } from "@phosphor-icons/react/WarningCircle";
import { Avatar, Badge, Button, Card, CardHeader, EmptyState, Input, Notice, PageHeader, Progress, Skeleton } from "@ak-world/ui";
import { useAuth } from "../../../../../../components/auth/auth-provider";
import { apiFetch, formatRelativeTime } from "../../../../../../lib/api-client";
import type { AIEmployeeRead, DepartmentRead, HandoffAction, HumanEmployeeRead, HumanStatus, WorkHandoffRead } from "../../../../../../lib/api-types";

const selectClass = "h-10 w-full rounded-[var(--radius-md)] border border-[var(--border-subtle)] bg-[var(--surface-card)] px-3 text-sm outline-none focus:border-[var(--ak-brand-500)]";

function humanTone(status: HumanStatus) {
  if (["available", "on_shift", "focused"].includes(status)) return "success" as const;
  if (status === "busy") return "warning" as const;
  return "neutral" as const;
}

function handoffTone(status: WorkHandoffRead["status"]) {
  if (status === "completed") return "success" as const;
  if (["rejected", "cancelled"].includes(status)) return "danger" as const;
  if (status === "in_progress") return "brand" as const;
  return "warning" as const;
}

function label(value: string) {
  return value.replaceAll("_", " ").replace(/\b\w/g, (letter) => letter.toUpperCase());
}

export default function HumanWorkforcePage() {
  const params = useParams<{ workspace: string }>();
  const workspace = params.workspace ?? "ak-world";
  const { hasPermission } = useAuth();
  const canManageHumans = hasPermission("humans.manage");
  const canManageHandoffs = hasPermission("handoffs.manage");
  const [humans, setHumans] = useState<HumanEmployeeRead[]>([]);
  const [departments, setDepartments] = useState<DepartmentRead[]>([]);
  const [agents, setAgents] = useState<AIEmployeeRead[]>([]);
  const [handoffs, setHandoffs] = useState<WorkHandoffRead[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [acting, setActing] = useState<string | null>(null);
  const [showHumanForm, setShowHumanForm] = useState(false);
  const [showHandoffForm, setShowHandoffForm] = useState(false);
  const [humanForm, setHumanForm] = useState({ display_name: "", employee_key: "", role_title: "", department_id: "" });
  const [handoffForm, setHandoffForm] = useState({ title: "", department_id: "", from_agent_id: "", to_human_id: "", priority: "P2" });

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [humanData, departmentData, agentData, handoffData] = await Promise.all([
        apiFetch<HumanEmployeeRead[]>(`/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/workforce/humans`),
        apiFetch<DepartmentRead[]>(`/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/workforce/departments`),
        apiFetch<AIEmployeeRead[]>(`/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/agents`),
        apiFetch<WorkHandoffRead[]>(`/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/workforce/handoffs`)
      ]);
      setHumans(humanData);
      setDepartments(departmentData);
      setAgents(agentData);
      setHandoffs(handoffData);
      setHumanForm((current) => ({ ...current, department_id: current.department_id || departmentData[0]?.id || "" }));
      setHandoffForm((current) => ({ ...current, department_id: current.department_id || departmentData[0]?.id || "", from_agent_id: current.from_agent_id || agentData[0]?.id || "", to_human_id: current.to_human_id || humanData[0]?.id || "" }));
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to load human workforce.");
    } finally {
      setLoading(false);
    }
  }, [workspace]);

  useEffect(() => { void load(); }, [load]);

  const metrics = useMemo(() => {
    const active = humans.filter((item) => item.is_active && !["offline", "leave"].includes(item.status)).length;
    const averageLoad = humans.length ? Math.round(humans.reduce((sum, item) => sum + item.workload_percent, 0) / humans.length) : 0;
    const open = handoffs.filter((item) => ["pending", "accepted", "in_progress"].includes(item.status)).length;
    const urgent = handoffs.filter((item) => item.priority === "P1" && ["pending", "accepted", "in_progress"].includes(item.status)).length;
    return { active, averageLoad, open, urgent };
  }, [handoffs, humans]);

  async function createHuman(event: React.FormEvent) {
    event.preventDefault();
    if (!canManageHumans || !humanForm.display_name.trim() || !humanForm.role_title.trim()) return;
    setActing("create-human");
    setError(null);
    try {
      await apiFetch<HumanEmployeeRead>(`/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/workforce/humans`, {
        method: "POST",
        body: JSON.stringify({
          employee_key: (humanForm.employee_key || humanForm.display_name).trim().toLowerCase().replace(/[^a-z0-9._-]+/g, "-"),
          display_name: humanForm.display_name.trim(),
          role_title: humanForm.role_title.trim(),
          department_id: humanForm.department_id || null,
          status: "available",
          workload_percent: 0
        })
      });
      setHumanForm({ display_name: "", employee_key: "", role_title: "", department_id: departments[0]?.id || "" });
      setShowHumanForm(false);
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to add human employee.");
    } finally {
      setActing(null);
    }
  }

  async function updateHumanStatus(item: HumanEmployeeRead, next: HumanStatus) {
    if (!canManageHumans) return;
    setActing(item.id);
    setError(null);
    try {
      const updated = await apiFetch<HumanEmployeeRead>(`/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/workforce/humans/${item.id}`, {
        method: "PATCH",
        body: JSON.stringify({ status: next, is_active: next !== "offline" })
      });
      setHumans((current) => current.map((row) => row.id === item.id ? updated : row));
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to update employee.");
    } finally {
      setActing(null);
    }
  }

  async function createHandoff(event: React.FormEvent) {
    event.preventDefault();
    if (!canManageHandoffs || !handoffForm.title.trim() || !handoffForm.from_agent_id || !handoffForm.to_human_id) return;
    setActing("create-handoff");
    setError(null);
    try {
      await apiFetch<WorkHandoffRead>(`/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/workforce/handoffs`, {
        method: "POST",
        body: JSON.stringify({
          department_id: handoffForm.department_id || null,
          from_type: "agent",
          from_id: handoffForm.from_agent_id,
          to_type: "human",
          to_id: handoffForm.to_human_id,
          priority: handoffForm.priority,
          title: handoffForm.title.trim(),
          reason: "Human judgment, authority or controlled access is required.",
          summary: "AI-prepared work is ready for a governed human handoff.",
          required_action: "Review the prepared context, complete the human step and record the result."
        })
      });
      setHandoffForm((current) => ({ ...current, title: "" }));
      setShowHandoffForm(false);
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to create handoff.");
    } finally {
      setActing(null);
    }
  }

  async function transitionHandoff(item: WorkHandoffRead, action: HandoffAction) {
    if (!canManageHandoffs) return;
    setActing(item.id);
    setError(null);
    try {
      const updated = await apiFetch<WorkHandoffRead>(`/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/workforce/handoffs/${item.id}/action`, {
        method: "POST",
        body: JSON.stringify({ action })
      });
      setHandoffs((current) => current.map((row) => row.id === item.id ? updated : row));
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to update handoff.");
    } finally {
      setActing(null);
    }
  }

  function nextActions(status: WorkHandoffRead["status"]): HandoffAction[] {
    if (status === "pending") return ["accept", "reject"];
    if (status === "accepted") return ["start", "complete"];
    if (status === "in_progress") return ["complete"];
    return ["reopen"];
  }

  return (
    <div className="ak-tail-workforce space-y-6">
      <PageHeader
        title="Human Workforce"
        description="Persistent human employees, availability, workload and governed AI-to-human handoffs inside the same tenant-scoped operating system."
        badges={<><Badge tone="brand">{humans.length} humans</Badge><Badge tone={metrics.urgent ? "danger" : metrics.open ? "warning" : "success"}>{metrics.open} open handoffs</Badge></>}
        actions={<><Button variant="secondary" onClick={() => void load()} disabled={loading}><ArrowClockwise size={16} /> Refresh</Button>{canManageHandoffs ? <Button variant="secondary" onClick={() => setShowHandoffForm((value) => !value)}><Briefcase size={16} /> New handoff</Button> : null}{canManageHumans ? <Button onClick={() => setShowHumanForm((value) => !value)}><Plus size={16} /> Add employee</Button> : null}</>}
      />

      {error ? <Notice tone="danger" title="Workforce operation failed">{error}</Notice> : null}
      {!canManageHumans && !canManageHandoffs ? <Notice tone="info" title="Read-only access">Your role can inspect the workforce and handoffs but cannot change them.</Notice> : null}

      {showHumanForm ? <Card className="ak-tail-workforce-form p-5"><form onSubmit={createHuman} className="grid gap-4 md:grid-cols-2"><label className="text-xs font-semibold">Employee name<Input className="mt-2" value={humanForm.display_name} onChange={(event) => setHumanForm((current) => ({ ...current, display_name: event.target.value }))} placeholder="Sales Executive" /></label><label className="text-xs font-semibold">Role title<Input className="mt-2" value={humanForm.role_title} onChange={(event) => setHumanForm((current) => ({ ...current, role_title: event.target.value }))} placeholder="Human Sales & Appointment Setter" /></label><label className="text-xs font-semibold">Employee key<Input className="mt-2" value={humanForm.employee_key} onChange={(event) => setHumanForm((current) => ({ ...current, employee_key: event.target.value }))} placeholder="sales-executive" /></label><label className="text-xs font-semibold">Department<select className={`${selectClass} mt-2`} value={humanForm.department_id} onChange={(event) => setHumanForm((current) => ({ ...current, department_id: event.target.value }))}><option value="">Unassigned</option>{departments.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label><div className="flex gap-2 md:col-span-2"><Button type="submit" disabled={acting === "create-human"}>{acting === "create-human" ? "Adding..." : "Add employee"}</Button><Button type="button" variant="secondary" onClick={() => setShowHumanForm(false)}>Cancel</Button></div></form></Card> : null}

      {showHandoffForm ? <Card className="ak-tail-workforce-form p-5"><form onSubmit={createHandoff} className="grid gap-4 md:grid-cols-2 xl:grid-cols-5"><label className="text-xs font-semibold xl:col-span-2">Handoff title<Input className="mt-2" value={handoffForm.title} onChange={(event) => setHandoffForm((current) => ({ ...current, title: event.target.value }))} placeholder="Join high-value discovery call" /></label><label className="text-xs font-semibold">From AI employee<select className={`${selectClass} mt-2`} value={handoffForm.from_agent_id} onChange={(event) => setHandoffForm((current) => ({ ...current, from_agent_id: event.target.value }))}>{agents.map((item) => <option key={item.id} value={item.id}>{item.display_name}</option>)}</select></label><label className="text-xs font-semibold">To human<select className={`${selectClass} mt-2`} value={handoffForm.to_human_id} onChange={(event) => setHandoffForm((current) => ({ ...current, to_human_id: event.target.value }))}>{humans.map((item) => <option key={item.id} value={item.id}>{item.display_name}</option>)}</select></label><label className="text-xs font-semibold">Priority<select className={`${selectClass} mt-2`} value={handoffForm.priority} onChange={(event) => setHandoffForm((current) => ({ ...current, priority: event.target.value }))}>{["P1", "P2", "P3", "P4"].map((item) => <option key={item}>{item}</option>)}</select></label><label className="text-xs font-semibold xl:col-span-2">Department<select className={`${selectClass} mt-2`} value={handoffForm.department_id} onChange={(event) => setHandoffForm((current) => ({ ...current, department_id: event.target.value }))}><option value="">No department</option>{departments.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label><div className="flex items-end gap-2 xl:col-span-3"><Button type="submit" disabled={acting === "create-handoff" || !agents.length || !humans.length}>{acting === "create-handoff" ? "Creating..." : "Create governed handoff"}</Button><Button type="button" variant="secondary" onClick={() => setShowHandoffForm(false)}>Cancel</Button></div></form></Card> : null}

      <section className="ak-tail-workforce-metrics" aria-label="Human workforce overview">
        <article><span><Users size={20} weight="duotone" /></span><div><small>Human Employees</small><strong>{humans.length}</strong><p>{metrics.active} currently available</p></div></article>
        <article><span><Briefcase size={20} weight="duotone" /></span><div><small>Open Handoffs</small><strong>{metrics.open}</strong><p>{metrics.urgent} P1 urgent</p></div></article>
        <article><span><Clock size={20} weight="duotone" /></span><div><small>Average Workload</small><strong>{metrics.averageLoad}%</strong><p>Persistent allocation signal</p></div></article>
        <article><span><Robot size={20} weight="duotone" /></span><div><small>AI Workforce Sources</small><strong>{agents.length}</strong><p>Available for handoff routing</p></div></article>
      </section>

      <div className="ak-tail-workforce-main">
        <Card className="ak-tail-workforce-directory"><CardHeader title="Human workforce directory" description="Live availability, workload and department membership" action={<Badge tone="success">{metrics.active} active</Badge>} />{loading ? <div className="grid gap-3 p-5"><Skeleton className="h-24" /><Skeleton className="h-24" /></div> : humans.length ? <div className="overflow-x-auto"><table className="min-w-full text-left text-sm"><thead className="bg-[var(--surface-muted)] text-[11px] uppercase tracking-wide text-[var(--text-tertiary)]"><tr><th className="px-5 py-3 font-semibold">Employee</th><th className="px-4 py-3 font-semibold">Department</th><th className="px-4 py-3 font-semibold">Status</th><th className="px-4 py-3 font-semibold">Workload</th><th className="px-5 py-3 font-semibold">Current work / handoffs</th></tr></thead><tbody className="divide-y divide-[var(--border-subtle)]">{humans.map((person) => <tr key={person.id}><td className="px-5 py-4"><div className="flex items-center gap-3"><Avatar name={person.display_name} size="sm" /><div><p className="font-semibold">{person.display_name}</p><p className="mt-1 text-xs text-[var(--text-secondary)]">{person.role_title}</p></div></div></td><td className="px-4 py-4">{person.department_name ?? "Unassigned"}</td><td className="px-4 py-4"><Badge tone={humanTone(person.status)}>{label(person.status)}</Badge>{canManageHumans ? <div className="mt-2"><select aria-label={`Update ${person.display_name} status`} className={selectClass} value={person.status} disabled={acting === person.id} onChange={(event) => void updateHumanStatus(person, event.target.value as HumanStatus)}>{["available", "on_shift", "focused", "busy", "offline", "leave"].map((item) => <option key={item} value={item}>{label(item)}</option>)}</select></div> : null}</td><td className="min-w-[170px] px-4 py-4"><Progress value={person.workload_percent} label={`${person.workload_percent}% allocated`} /></td><td className="px-5 py-4"><p className="font-medium">{person.current_work || "No current work"}</p><p className="mt-1 text-xs text-[var(--text-tertiary)]">{person.open_handoff_count} open handoffs</p></td></tr>)}</tbody></table></div> : <div className="p-5"><EmptyState icon={<Users size={34} />} title="No human employees registered" description="Add the first human workforce record for Tenant 001." /></div>}</Card>

        <Card className="ak-tail-workforce-handoffs"><CardHeader title="AI → human handoff queue" description="Persistent work requiring human judgment, authority or access" action={<Badge tone={metrics.urgent ? "danger" : "warning"}>{metrics.open} open</Badge>} /><div className="space-y-3 p-5">{loading ? <><Skeleton className="h-32" /><Skeleton className="h-32" /></> : handoffs.length ? handoffs.map((item) => <div key={item.id} className="ak-tail-workforce-handoff-card rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4"><div className="flex items-start gap-3"><Badge tone={item.priority === "P1" ? "danger" : item.priority === "P2" ? "warning" : "neutral"}>{item.priority}</Badge><div className="min-w-0 flex-1"><div className="flex flex-wrap items-center justify-between gap-2"><p className="text-sm font-semibold">{item.title}</p><Badge tone={handoffTone(item.status)}>{label(item.status)}</Badge></div><p className="mt-2 text-xs leading-5 text-[var(--text-secondary)]">{item.reason || item.summary}</p><p className="mt-2 text-xs text-[var(--text-tertiary)]">{item.from_name} → {item.to_name}{item.department_name ? ` · ${item.department_name}` : ""}</p><p className="mt-1 text-[10px] text-[var(--text-tertiary)]">Created {formatRelativeTime(item.created_at)}</p>{canManageHandoffs ? <div className="mt-3 flex flex-wrap gap-2">{nextActions(item.status).map((action) => <Button key={action} size="sm" variant={action === "complete" || action === "accept" ? "primary" : "secondary"} disabled={acting === item.id} onClick={() => void transitionHandoff(item, action)}>{label(action)}</Button>)}</div> : null}</div></div></div>) : <EmptyState icon={<Briefcase size={32} />} title="No handoffs recorded" description="AI-to-human handoffs will appear here with a complete audit trail." />}</div></Card>
      </div>

      <div className="ak-tail-workforce-guide">
        {[
          [Robot, "AI can do", "Research, preparation, classification, summaries and approved rule-based work."],
          [Users, "Human required", "Physical work, sensitive judgment, negotiation or controlled credentials."],
          [Briefcase, "Hybrid task", "AI prepares the context; a human completes the judgment or protected step."],
          [ShieldCheck, "Owner required", "Financial, destructive, security, production and high-value commitments."]
        ].map(([Icon, title, text]) => <Card key={String(title)} className="ak-tail-workforce-guide-card p-5"><div className="flex h-10 w-10 items-center justify-center rounded-[var(--radius-md)] bg-[var(--ak-brand-50)] text-[var(--ak-brand-600)]"><Icon size={20} weight="duotone" /></div><h2 className="mt-4 text-sm font-bold">{title as string}</h2><p className="mt-2 text-xs leading-5 text-[var(--text-secondary)]">{text as string}</p></Card>)}
      </div>

      <div className="ak-tail-workforce-governance-grid">
        <Card className="ak-tail-workforce-matrix"><CardHeader title="Shared responsibility matrix" description="One accountable owner, controlled contributors and evidence for every important handoff." /><div className="overflow-x-auto"><table className="min-w-full text-left text-sm"><thead className="bg-[var(--surface-muted)] text-[11px] uppercase tracking-wide text-[var(--text-tertiary)]"><tr><th className="px-5 py-3 font-semibold">Work type</th><th className="px-4 py-3 font-semibold">AI role</th><th className="px-4 py-3 font-semibold">Human role</th><th className="px-5 py-3 font-semibold">Control</th></tr></thead><tbody className="divide-y divide-[var(--border-subtle)]"><tr><td className="px-5 py-4 font-semibold">Lead qualification</td><td className="px-4 py-4">Research, scoring and evidence</td><td className="px-4 py-4">Review strategic cases</td><td className="px-5 py-4"><Badge tone="success">AI-led</Badge></td></tr><tr><td className="px-5 py-4 font-semibold">Sales negotiation</td><td className="px-4 py-4">Brief and objection preparation</td><td className="px-4 py-4">Negotiate and commit</td><td className="px-5 py-4"><Badge tone="warning">Human-led</Badge></td></tr><tr><td className="px-5 py-4 font-semibold">Production deployment</td><td className="px-4 py-4">Build checks and QA evidence</td><td className="px-4 py-4">Approve protected change</td><td className="px-5 py-4"><Badge tone="info">Hybrid</Badge></td></tr></tbody></table></div></Card>
        <Card className="ak-tail-workforce-governance"><CardHeader title="Workforce governance" description="Humans and AI share workflows, not unlimited authority." /><div className="space-y-4 p-5"><div className="flex items-start gap-3 rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4"><CheckCircle size={19} className="mt-0.5 shrink-0 text-[var(--success-text)]" /><div><p className="text-sm font-semibold">Persistent accountable ownership</p><p className="mt-1 text-xs leading-5 text-[var(--text-secondary)]">Each handoff records sender, recipient, reason, state changes and timestamps.</p></div></div><div className="flex items-start gap-3 rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4"><WarningCircle size={19} className="mt-0.5 shrink-0 text-[var(--warning-text)]" /><div><p className="text-sm font-semibold">Workload-aware routing</p><p className="mt-1 text-xs leading-5 text-[var(--text-secondary)]">Workload and availability are stored so future routing can prevent unsafe overload.</p></div></div></div></Card>
      </div>
    </div>
  );
}
