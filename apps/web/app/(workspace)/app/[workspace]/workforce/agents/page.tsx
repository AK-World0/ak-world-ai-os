"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { useParams } from "next/navigation";
import { Brain } from "@phosphor-icons/react/Brain";
import { Briefcase } from "@phosphor-icons/react/Briefcase";
import { CheckCircle } from "@phosphor-icons/react/CheckCircle";
import { CurrencyDollar } from "@phosphor-icons/react/CurrencyDollar";
import { MagnifyingGlass } from "@phosphor-icons/react/MagnifyingGlass";
import { Pause } from "@phosphor-icons/react/Pause";
import { Play } from "@phosphor-icons/react/Play";
import { Plus } from "@phosphor-icons/react/Plus";
import { Pulse } from "@phosphor-icons/react/Pulse";
import { ShieldCheck } from "@phosphor-icons/react/ShieldCheck";
import { Sparkle } from "@phosphor-icons/react/Sparkle";
import { WarningCircle } from "@phosphor-icons/react/WarningCircle";
import { Avatar, Badge, Button, Card, CardHeader, EmptyState, Input, KpiCard, Notice, PageHeader, Progress, Skeleton, cn } from "@ak-world/ui";
import { useAuth } from "../../../../../../components/auth/auth-provider";
import { apiFetch } from "../../../../../../lib/api-client";
import type { AIEmployeeRead, AgentStatus } from "../../../../../../lib/api-types";

const selectClass = "h-10 w-full rounded-[var(--radius-md)] border border-[var(--border-subtle)] bg-[var(--surface-card)] px-3 text-sm outline-none focus:border-[var(--ak-brand-500)]";

function statusTone(status: AgentStatus) {
  return status === "working" ? "success" as const : status === "review" ? "warning" as const : status === "paused" ? "danger" as const : "neutral" as const;
}

function humanStatus(status: AgentStatus) {
  return status.charAt(0).toUpperCase() + status.slice(1);
}

export default function AiEmployeesPage() {
  const params = useParams<{ workspace: string }>();
  const workspace = params.workspace ?? "ak-world";
  const { hasPermission } = useAuth();
  const canManage = hasPermission("agents.manage");
  const [agents, setAgents] = useState<AIEmployeeRead[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [department, setDepartment] = useState("All");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actingId, setActingId] = useState<string | null>(null);
  const [showCreate, setShowCreate] = useState(false);
  const [form, setForm] = useState({ display_name: "", role_title: "", department: "Revenue" });

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await apiFetch<AIEmployeeRead[]>(`/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/agents`);
      setAgents(data);
      setSelectedId((current) => current && data.some((item) => item.id === current) ? current : data[0]?.id ?? null);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to load AI employees.");
    } finally {
      setLoading(false);
    }
  }, [workspace]);

  useEffect(() => { void load(); }, [load]);

  const departments = useMemo(() => ["All", ...Array.from(new Set(agents.map((agent) => agent.department))).sort()], [agents]);
  const filtered = useMemo(() => agents.filter((agent) => {
    const q = query.trim().toLowerCase();
    const matchesQuery = !q || `${agent.display_name} ${agent.role_title} ${agent.department} ${agent.skills.join(" ")}`.toLowerCase().includes(q);
    return matchesQuery && (department === "All" || agent.department === department);
  }), [agents, department, query]);
  const selected = agents.find((agent) => agent.id === selectedId) ?? agents[0] ?? null;

  const metrics = useMemo(() => {
    const active = agents.filter((agent) => agent.is_active && ["working", "review"].includes(agent.status)).length;
    const tasks = agents.reduce((sum, agent) => sum + agent.tasks_completed, 0);
    const success = agents.length ? agents.reduce((sum, agent) => sum + agent.success_rate, 0) / agents.length : 0;
    const cost = agents.reduce((sum, agent) => sum + agent.monthly_cost_cents, 0) / 100;
    return { active, tasks, success, cost };
  }, [agents]);

  async function updateStatus(agent: AIEmployeeRead, status: AgentStatus) {
    if (!canManage) return;
    setActingId(agent.id);
    setError(null);
    try {
      const updated = await apiFetch<AIEmployeeRead>(`/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/agents/${agent.id}`, {
        method: "PATCH",
        body: JSON.stringify({ status, current_work: status === "paused" ? "Paused by an authorized human" : agent.current_work })
      });
      setAgents((current) => current.map((item) => item.id === updated.id ? updated : item));
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to update this AI employee.");
    } finally {
      setActingId(null);
    }
  }

  async function createAgent(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!canManage || !form.display_name.trim() || !form.role_title.trim()) return;
    setActingId("create");
    setError(null);
    try {
      const keyBase = `${form.department}-${form.display_name}`.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
      const created = await apiFetch<AIEmployeeRead>(`/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/agents`, {
        method: "POST",
        body: JSON.stringify({
          agent_key: `${keyBase}-${Date.now().toString().slice(-6)}`,
          display_name: form.display_name.trim(),
          role_title: form.role_title.trim(),
          department: form.department,
          status: "idle",
          current_work: "Awaiting first governed assignment",
          skills: ["Planning", "Evidence"],
          autonomy_level: 1,
          permission_codes: ["workspace.view"],
          brain_access: [],
          kpis: { onboarding: "pending" }
        })
      });
      setAgents((current) => [...current, created]);
      setSelectedId(created.id);
      setForm({ display_name: "", role_title: "", department: "Revenue" });
      setShowCreate(false);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to register this AI employee.");
    } finally {
      setActingId(null);
    }
  }

  if (loading) return <div className="space-y-6"><Skeleton className="h-28" /><div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">{Array.from({ length: 4 }).map((_, index) => <Skeleton key={index} className="h-36" />)}</div><Skeleton className="h-[600px]" /></div>;

  return (
    <div className="space-y-6">
      <PageHeader
        badges={<><Badge tone="brand">Module 04</Badge><Badge tone="success">{agents.length} registered</Badge><Badge>Live API</Badge></>}
        title="AI Employees"
        description="A real tenant-scoped registry for AI employees, operating state, skills, autonomy, Company Brain access, permissions, cost and measurable performance."
        actions={<Button onClick={() => setShowCreate((value) => !value)} disabled={!canManage}><Plus size={16} /> Add AI employee</Button>}
      />

      {error ? <Notice tone="danger" icon={<WarningCircle size={19} />} title="AI employee operation failed"><div className="flex items-center justify-between gap-3"><span>{error}</span><Button size="sm" variant="secondary" onClick={() => void load()}>Reload</Button></div></Notice> : null}
      {!canManage ? <Notice tone="warning" icon={<ShieldCheck size={19} />} title="Read-only permission">Your role can view the registry but cannot create or change AI employees.</Notice> : null}

      {showCreate ? <Card><CardHeader title="Register AI employee" description="Creates a persistent Tenant 001 registry record; it does not start an AI model or external action." /><form onSubmit={createAgent} className="grid gap-4 p-5 md:grid-cols-3"><label className="text-xs font-semibold">Name<Input className="mt-2" value={form.display_name} onChange={(event) => setForm((current) => ({ ...current, display_name: event.target.value }))} placeholder="Example: Sara" required /></label><label className="text-xs font-semibold">Role title<Input className="mt-2" value={form.role_title} onChange={(event) => setForm((current) => ({ ...current, role_title: event.target.value }))} placeholder="Example: Research Agent" required /></label><label className="text-xs font-semibold">Department<select className={`${selectClass} mt-2`} value={form.department} onChange={(event) => setForm((current) => ({ ...current, department: event.target.value }))}>{["Executive", "Revenue", "Marketing", "Support", "Delivery", "Operations", "Control", "Finance"].map((item) => <option key={item}>{item}</option>)}</select></label><div className="flex gap-2 md:col-span-3"><Button type="submit" disabled={actingId === "create"}>{actingId === "create" ? "Registering..." : "Register employee"}</Button><Button variant="secondary" onClick={() => setShowCreate(false)}>Cancel</Button></div></form></Card> : null}

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard label="Active now" value={String(metrics.active)} change="Working or in review" icon={<Pulse size={20} weight="duotone" />} />
        <KpiCard label="Tasks completed" value={metrics.tasks.toLocaleString()} change="Registry lifetime" icon={<Briefcase size={20} weight="duotone" />} />
        <KpiCard label="Average success" value={`${metrics.success.toFixed(1)}%`} change="Across registered employees" icon={<ShieldCheck size={20} weight="duotone" />} />
        <KpiCard label="Tracked AI cost" value={`$${metrics.cost.toFixed(2)}`} change="Current monthly registry" icon={<CurrencyDollar size={20} weight="duotone" />} />
      </div>

      <Card>
        <div className="flex flex-col gap-3 border-b border-[var(--border-subtle)] p-4 lg:flex-row lg:items-center lg:justify-between">
          <div className="relative w-full lg:max-w-md"><MagnifyingGlass className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-[var(--text-tertiary)]" size={18} /><Input aria-label="Search AI employees" value={query} onChange={(event) => setQuery(event.target.value)} className="pl-10" placeholder="Search agents, roles, departments or skills" /></div>
          <div className="ak-scrollbar flex max-w-full gap-2 overflow-x-auto pb-1 lg:pb-0">{departments.map((item) => <button type="button" key={item} onClick={() => setDepartment(item)} className={cn("whitespace-nowrap rounded-full border px-3 py-2 text-xs font-semibold transition", department === item ? "border-[var(--ak-brand-600)] bg-[var(--ak-brand-50)] text-[var(--ak-brand-700)]" : "border-[var(--border-subtle)] text-[var(--text-secondary)] hover:bg-[var(--surface-muted)]")}>{item}</button>)}</div>
        </div>
        <div className="grid gap-0 xl:grid-cols-[1.45fr_.8fr]">
          <div className="border-b border-[var(--border-subtle)] xl:border-b-0 xl:border-r">
            {filtered.length ? <div className="grid gap-3 p-4 md:grid-cols-2">{filtered.map((agent) => <button type="button" key={agent.id} onClick={() => setSelectedId(agent.id)} className={cn("rounded-[var(--radius-lg)] border p-4 text-left transition", selected?.id === agent.id ? "border-[var(--ak-brand-500)] bg-[var(--ak-brand-50)]/60" : "border-[var(--border-subtle)] bg-[var(--surface-card)] hover:bg-[var(--surface-muted)]/60")}><div className="flex items-start gap-3"><Avatar name={agent.display_name} size="lg" /><div className="min-w-0 flex-1"><div className="flex flex-wrap items-center gap-2"><p className="truncate text-sm font-bold">{agent.display_name}</p><Badge tone={statusTone(agent.status)}>{humanStatus(agent.status)}</Badge></div><p className="mt-1 text-xs font-semibold text-[var(--ak-brand-600)]">{agent.role_title}</p><p className="mt-2 line-clamp-2 min-h-10 text-xs leading-5 text-[var(--text-secondary)]">{agent.current_work || "No current work assigned"}</p></div></div><div className="mt-4 flex flex-wrap gap-2">{agent.skills.slice(0, 3).map((skill) => <Badge key={skill}>{skill}</Badge>)}</div><div className="mt-4 grid grid-cols-3 gap-2 text-center"><div className="rounded-[var(--radius-md)] bg-[var(--surface-muted)] p-2"><p className="text-sm font-bold">{agent.tasks_completed}</p><p className="text-[9px] text-[var(--text-tertiary)]">Tasks</p></div><div className="rounded-[var(--radius-md)] bg-[var(--surface-muted)] p-2"><p className="text-sm font-bold">{agent.success_rate}%</p><p className="text-[9px] text-[var(--text-tertiary)]">Success</p></div><div className="rounded-[var(--radius-md)] bg-[var(--surface-muted)] p-2"><p className="text-sm font-bold">L{agent.autonomy_level}</p><p className="text-[9px] text-[var(--text-tertiary)]">Autonomy</p></div></div></button>)}</div> : <div className="p-5"><EmptyState icon={<MagnifyingGlass size={32} />} title="No matching AI employees" description="Adjust search or department filters." /></div>}
          </div>

          <div className="p-5">{selected ? <div><div className="flex items-start gap-3"><Avatar name={selected.display_name} size="lg" /><div><p className="text-lg font-bold">{selected.display_name}</p><p className="text-sm text-[var(--ak-brand-600)]">{selected.role_title}</p><div className="mt-2 flex gap-2"><Badge tone={statusTone(selected.status)}>{humanStatus(selected.status)}</Badge><Badge>{selected.department}</Badge></div></div></div><div className="mt-6 space-y-5"><div><p className="text-[10px] font-bold uppercase tracking-[0.08em] text-[var(--text-tertiary)]">Current work</p><p className="mt-2 text-xs leading-5 text-[var(--text-secondary)]">{selected.current_work || "No active assignment"}</p></div><div><div className="flex items-center gap-2"><Brain size={17} className="text-[var(--ak-brand-600)]" /><p className="text-xs font-bold">Company Brain access</p></div><div className="mt-2 flex flex-wrap gap-2">{selected.brain_access.length ? selected.brain_access.map((item) => <Badge key={item} tone="info">{item}</Badge>) : <span className="text-xs text-[var(--text-tertiary)]">No source access assigned</span>}</div></div><div><div className="flex items-center gap-2"><ShieldCheck size={17} className="text-[var(--success-text)]" /><p className="text-xs font-bold">Permissions</p></div><div className="mt-2 flex flex-wrap gap-2">{selected.permission_codes.length ? selected.permission_codes.map((item) => <Badge key={item}>{item}</Badge>) : <Badge>None</Badge>}</div></div><Progress value={selected.success_rate} label="Success rate" /><div className="rounded-[var(--radius-md)] bg-[var(--surface-muted)] p-3"><div className="flex items-center gap-2"><Sparkle size={16} className="text-[var(--ak-brand-600)]" /><p className="text-xs font-bold">Tracked KPI data</p></div><pre className="mt-2 overflow-x-auto whitespace-pre-wrap text-[11px] leading-5 text-[var(--text-secondary)]">{JSON.stringify(selected.kpis, null, 2)}</pre></div><div className="flex flex-wrap gap-2">{selected.status === "paused" ? <Button size="sm" disabled={!canManage || actingId === selected.id} onClick={() => void updateStatus(selected, "working")}><Play size={15} /> Resume</Button> : <Button size="sm" variant="danger" disabled={!canManage || actingId === selected.id} onClick={() => void updateStatus(selected, "paused")}><Pause size={15} /> Pause</Button>}<Button size="sm" variant="secondary" disabled={!canManage || actingId === selected.id} onClick={() => void updateStatus(selected, "review")}><CheckCircle size={15} /> Send to review</Button></div></div></div> : <EmptyState icon={<Brain size={32} />} title="No AI employees registered" description="Register the first governed AI employee for this workspace." />}</div>
        </div>
      </Card>
    </div>
  );
}
