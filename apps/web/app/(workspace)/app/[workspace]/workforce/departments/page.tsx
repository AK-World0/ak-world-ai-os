"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { useParams } from "next/navigation";
import { ArrowClockwise } from "@phosphor-icons/react/ArrowClockwise";
import { Briefcase } from "@phosphor-icons/react/Briefcase";
import { Buildings } from "@phosphor-icons/react/Buildings";
import { CurrencyDollar } from "@phosphor-icons/react/CurrencyDollar";
import { MagnifyingGlass } from "@phosphor-icons/react/MagnifyingGlass";
import { Pause } from "@phosphor-icons/react/Pause";
import { Play } from "@phosphor-icons/react/Play";
import { Plus } from "@phosphor-icons/react/Plus";
import { Robot } from "@phosphor-icons/react/Robot";
import { Users } from "@phosphor-icons/react/Users";
import { WarningCircle } from "@phosphor-icons/react/WarningCircle";
import { Avatar, Badge, Button, Card, CardHeader, EmptyState, Input, KpiCard, Notice, PageHeader, Progress, Skeleton, cn } from "@ak-world/ui";
import { useAuth } from "../../../../../../components/auth/auth-provider";
import { apiFetch } from "../../../../../../lib/api-client";
import type { DepartmentRead, OrganizationSnapshot } from "../../../../../../lib/api-types";

const selectClass = "h-10 w-full rounded-[var(--radius-md)] border border-[var(--border-subtle)] bg-[var(--surface-card)] px-3 text-sm outline-none focus:border-[var(--ak-brand-500)]";

function statusTone(status: DepartmentRead["status"]) {
  if (status === "healthy") return "success" as const;
  if (status === "needs_approval") return "warning" as const;
  if (status === "at_risk") return "danger" as const;
  return "neutral" as const;
}

function statusLabel(status: DepartmentRead["status"]) {
  return status.replaceAll("_", " ").replace(/\b\w/g, (letter) => letter.toUpperCase());
}

export default function DepartmentsPage() {
  const params = useParams<{ workspace: string }>();
  const workspace = params.workspace ?? "ak-world";
  const { hasPermission } = useAuth();
  const canManage = hasPermission("departments.manage");
  const [departments, setDepartments] = useState<DepartmentRead[]>([]);
  const [organization, setOrganization] = useState<OrganizationSnapshot>({ nodes: [], relations: [] });
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [view, setView] = useState<"Command center" | "Organization">("Command center");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [acting, setActing] = useState<string | null>(null);
  const [showCreate, setShowCreate] = useState(false);
  const [form, setForm] = useState({ name: "", department_key: "", goal: "", focus: "" });

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [departmentData, organizationData] = await Promise.all([
        apiFetch<DepartmentRead[]>(`/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/workforce/departments`),
        apiFetch<OrganizationSnapshot>(`/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/workforce/organization`)
      ]);
      setDepartments(departmentData);
      setOrganization(organizationData);
      setSelectedId((current) => current && departmentData.some((item) => item.id === current) ? current : departmentData[0]?.id ?? null);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to load departments.");
    } finally {
      setLoading(false);
    }
  }, [workspace]);

  useEffect(() => { void load(); }, [load]);

  const selected = departments.find((item) => item.id === selectedId) ?? departments[0] ?? null;
  const filtered = useMemo(() => {
    const term = query.trim().toLowerCase();
    return departments.filter((item) => !term || `${item.name} ${item.goal} ${item.focus} ${item.manager_name ?? ""}`.toLowerCase().includes(term));
  }, [departments, query]);
  const totals = useMemo(() => ({
    ai: departments.reduce((sum, item) => sum + item.ai_count, 0),
    humans: departments.reduce((sum, item) => sum + item.human_count, 0),
    work: departments.reduce((sum, item) => sum + item.active_task_count, 0),
    handoffs: departments.reduce((sum, item) => sum + item.open_handoff_count, 0)
  }), [departments]);

  async function createDepartment(event: React.FormEvent) {
    event.preventDefault();
    if (!canManage || !form.name.trim() || !form.department_key.trim()) return;
    setActing("create");
    setError(null);
    try {
      const created = await apiFetch<DepartmentRead>(`/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/workforce/departments`, {
        method: "POST",
        body: JSON.stringify({
          department_key: form.department_key.trim().toLowerCase().replace(/[^a-z0-9._-]+/g, "-"),
          name: form.name.trim(),
          goal: form.goal.trim(),
          focus: form.focus.trim(),
          performance: 0,
          max_autonomy_level: 1
        })
      });
      setDepartments((current) => [...current, created].sort((a, b) => a.name.localeCompare(b.name)));
      setSelectedId(created.id);
      setForm({ name: "", department_key: "", goal: "", focus: "" });
      setShowCreate(false);
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to create department.");
    } finally {
      setActing(null);
    }
  }

  async function setDepartmentStatus(item: DepartmentRead, nextStatus: DepartmentRead["status"]) {
    if (!canManage) return;
    setActing(item.id);
    setError(null);
    try {
      const updated = await apiFetch<DepartmentRead>(`/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/workforce/departments/${item.id}`, {
        method: "PATCH",
        body: JSON.stringify({ status: nextStatus, is_active: nextStatus !== "paused" })
      });
      setDepartments((current) => current.map((row) => row.id === item.id ? updated : row));
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to update department.");
    } finally {
      setActing(null);
    }
  }

  const membersForDepartment = selected ? organization.nodes.filter((node) => node.department_id === selected.id && node.node_type !== "department") : [];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Departments"
        description="Persistent human + AI department command centers with goals, management, workload, cost, autonomy and organization membership."
        badges={<><Badge tone="brand">{departments.length} departments</Badge><Badge tone={totals.handoffs ? "warning" : "success"}>{totals.handoffs} open handoffs</Badge></>}
        actions={<><Button variant="secondary" onClick={() => void load()} disabled={loading}><ArrowClockwise size={16} /> Refresh</Button>{canManage ? <Button onClick={() => setShowCreate((value) => !value)}><Plus size={16} /> Deploy department</Button> : null}</>}
      />

      {error ? <Notice tone="danger" title="Department operation failed">{error}</Notice> : null}
      {!canManage ? <Notice tone="info" title="Read-only access">Your current role can inspect departments and organization structure but cannot change them.</Notice> : null}

      {showCreate ? <Card className="p-5"><form onSubmit={createDepartment} className="grid gap-4 md:grid-cols-2"><label className="text-xs font-semibold">Department name<Input value={form.name} onChange={(event) => setForm((current) => ({ ...current, name: event.target.value, department_key: current.department_key || event.target.value.toLowerCase().replace(/[^a-z0-9]+/g, "-") }))} className="mt-2" placeholder="Sales & Revenue" /></label><label className="text-xs font-semibold">Department key<Input value={form.department_key} onChange={(event) => setForm((current) => ({ ...current, department_key: event.target.value }))} className="mt-2" placeholder="revenue" /></label><label className="text-xs font-semibold">Goal<Input value={form.goal} onChange={(event) => setForm((current) => ({ ...current, goal: event.target.value }))} className="mt-2" placeholder="Primary operating outcome" /></label><label className="text-xs font-semibold">Current focus<Input value={form.focus} onChange={(event) => setForm((current) => ({ ...current, focus: event.target.value }))} className="mt-2" placeholder="Current priority" /></label><div className="flex gap-2 md:col-span-2"><Button type="submit" disabled={acting === "create"}>{acting === "create" ? "Creating..." : "Create department"}</Button><Button type="button" variant="secondary" onClick={() => setShowCreate(false)}>Cancel</Button></div></form></Card> : null}

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard label="Departments" value={String(departments.length)} change="Tenant-scoped command centers" icon={<Buildings size={20} weight="duotone" />} />
        <KpiCard label="AI workforce" value={String(totals.ai)} change="Assigned through persistent registry" icon={<Robot size={20} weight="duotone" />} />
        <KpiCard label="Human workforce" value={String(totals.humans)} change="Shared organization structure" icon={<Users size={20} weight="duotone" />} />
        <KpiCard label="Active work" value={String(totals.work)} change={`${totals.handoffs} governed handoffs`} icon={<Briefcase size={20} weight="duotone" />} />
      </div>

      <Card className="overflow-hidden">
        <div className="flex flex-col gap-3 border-b border-[var(--border-subtle)] p-4 lg:flex-row lg:items-center lg:justify-between">
          <div className="relative w-full lg:max-w-md"><MagnifyingGlass className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-[var(--text-tertiary)]" size={18} /><Input aria-label="Search departments" value={query} onChange={(event) => setQuery(event.target.value)} className="pl-10" placeholder="Search departments, goals or managers" /></div>
          <div className="inline-flex rounded-[var(--radius-md)] border border-[var(--border-subtle)] bg-[var(--surface-muted)] p-1">{(["Command center", "Organization"] as const).map((item) => <button type="button" key={item} onClick={() => setView(item)} className={cn("rounded-lg px-3 py-2 text-xs font-semibold transition", view === item ? "bg-[var(--surface-card)] shadow-sm" : "text-[var(--text-secondary)]")}>{item}</button>)}</div>
        </div>

        {loading ? <div className="grid gap-4 p-5 md:grid-cols-2"><Skeleton className="h-48" /><Skeleton className="h-48" /></div> : !departments.length ? <div className="p-6"><EmptyState icon={<Buildings size={34} />} title="No departments registered" description="Create the first governed department command center." /></div> : view === "Command center" ? (
          <div className="grid xl:grid-cols-[360px_1fr]">
            <div className="border-b border-[var(--border-subtle)] p-3 xl:border-b-0 xl:border-r">{filtered.map((department) => <button type="button" key={department.id} onClick={() => setSelectedId(department.id)} className={cn("mb-2 w-full rounded-[var(--radius-lg)] border p-4 text-left transition", selected?.id === department.id ? "border-[var(--ak-brand-500)] bg-[var(--ak-brand-50)]/60" : "border-transparent hover:border-[var(--border-subtle)] hover:bg-[var(--surface-muted)]")}><div className="flex items-start justify-between gap-3"><div><p className="text-sm font-bold">{department.name}</p><p className="mt-1 text-[10px] text-[var(--text-secondary)]">Manager: {department.manager_name ?? "Unassigned"}</p></div><Badge tone={statusTone(department.status)}>{statusLabel(department.status)}</Badge></div><p className="mt-3 line-clamp-2 text-xs leading-5 text-[var(--text-tertiary)]">{department.focus || department.goal || "No focus recorded"}</p><div className="mt-3 flex gap-2 text-[10px] text-[var(--text-secondary)]"><span>{department.ai_count} AI</span><span>·</span><span>{department.human_count} human</span><span>·</span><span>{department.active_task_count} tasks</span></div></button>)}</div>
            {selected ? <div className="min-w-0 p-5 md:p-6"><div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between"><div><div className="flex flex-wrap items-center gap-2"><h2 className="text-xl font-bold">{selected.name}</h2><Badge tone={statusTone(selected.status)}>{statusLabel(selected.status)}</Badge></div><p className="mt-2 max-w-3xl text-sm leading-6 text-[var(--text-secondary)]">{selected.goal || selected.description || "No department goal recorded."}</p><p className="mt-3 text-xs text-[var(--text-tertiary)]">Manager: {selected.manager_name ?? "Unassigned"} · Focus: {selected.focus || "Not set"}</p></div>{canManage ? <div className="flex gap-2">{selected.status === "paused" ? <Button size="sm" onClick={() => void setDepartmentStatus(selected, "healthy")} disabled={acting === selected.id}><Play size={14} /> Resume</Button> : <Button size="sm" variant="secondary" onClick={() => void setDepartmentStatus(selected, "paused")} disabled={acting === selected.id}><Pause size={14} /> Pause</Button>}</div> : null}</div><div className="mt-6 grid gap-3 sm:grid-cols-2 xl:grid-cols-4"><div className="rounded-[var(--radius-lg)] border border-[var(--border-subtle)] p-4"><p className="text-[10px] uppercase text-[var(--text-tertiary)]">Performance</p><p className="mt-2 text-xl font-bold">{selected.performance}%</p><Progress value={selected.performance} /></div><div className="rounded-[var(--radius-lg)] border border-[var(--border-subtle)] p-4"><p className="text-[10px] uppercase text-[var(--text-tertiary)]">Monthly budget</p><p className="mt-2 text-xl font-bold">${(selected.monthly_budget_cents / 100).toFixed(2)}</p><CurrencyDollar size={18} className="mt-3 text-[var(--ak-brand-600)]" /></div><div className="rounded-[var(--radius-lg)] border border-[var(--border-subtle)] p-4"><p className="text-[10px] uppercase text-[var(--text-tertiary)]">Max autonomy</p><p className="mt-2 text-xl font-bold">Level {selected.max_autonomy_level}</p><Robot size={18} className="mt-3 text-[var(--ak-brand-600)]" /></div><div className="rounded-[var(--radius-lg)] border border-[var(--border-subtle)] p-4"><p className="text-[10px] uppercase text-[var(--text-tertiary)]">Open handoffs</p><p className="mt-2 text-xl font-bold">{selected.open_handoff_count}</p><WarningCircle size={18} className="mt-3 text-[var(--warning-text)]" /></div></div><Card className="mt-6"><CardHeader title="Department members" description="Live human and AI membership from the organization graph" action={<Badge>{membersForDepartment.length}</Badge>} /><div className="grid gap-3 p-5 sm:grid-cols-2">{membersForDepartment.length ? membersForDepartment.map((member) => <div key={`${member.node_type}-${member.id}`} className="flex items-center gap-3 rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-3"><Avatar name={member.name} size="sm" /><div className="min-w-0 flex-1"><p className="truncate text-xs font-bold">{member.name}</p><p className="truncate text-[10px] text-[var(--text-tertiary)]">{member.role}</p></div><Badge tone={member.node_type === "agent" ? "brand" : "info"}>{member.node_type === "agent" ? "AI" : "Human"}</Badge></div>) : <p className="text-sm text-[var(--text-secondary)]">No workforce members assigned yet.</p>}</div></Card></div> : null}
          </div>
        ) : (
          <div className="p-5 md:p-8"><div className="mx-auto max-w-6xl"><div className="rounded-[var(--radius-xl)] border border-[var(--border-subtle)] bg-[var(--surface-muted)]/40 p-5"><div className="mx-auto max-w-sm rounded-[var(--radius-lg)] border border-[var(--ak-brand-500)] bg-[var(--surface-card)] p-4 text-center"><Avatar name="AI CEO" size="lg" /><p className="mt-3 text-sm font-bold">AI CEO / Owner Control</p><p className="mt-1 text-[10px] text-[var(--text-tertiary)]">Goals · routing · approvals · escalation</p></div><div className="mx-auto h-8 w-px bg-[var(--border-strong)]" /><div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">{departments.map((department) => <button type="button" key={department.id} onClick={() => { setSelectedId(department.id); setView("Command center"); }} className="rounded-[var(--radius-lg)] border border-[var(--border-subtle)] bg-[var(--surface-card)] p-4 text-left transition hover:border-[var(--ak-brand-500)]"><div className="flex items-start justify-between gap-3"><div><p className="text-sm font-bold">{department.name}</p><p className="mt-1 text-[10px] text-[var(--text-tertiary)]">{department.manager_name ?? "Manager unassigned"}</p></div><Badge tone={statusTone(department.status)}>{statusLabel(department.status)}</Badge></div><p className="mt-4 text-xs text-[var(--text-secondary)]">{department.ai_count} AI · {department.human_count} human · {department.active_task_count} active tasks</p></button>)}</div></div></div></div>
        )}
      </Card>
    </div>
  );
}
