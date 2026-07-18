"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { useParams } from "next/navigation";
import { ArrowRight } from "@phosphor-icons/react/ArrowRight";
import { BellRinging } from "@phosphor-icons/react/BellRinging";
import { ChatCircleDots } from "@phosphor-icons/react/ChatCircleDots";
import { CheckCircle } from "@phosphor-icons/react/CheckCircle";
import { Clock } from "@phosphor-icons/react/Clock";
import { Headset } from "@phosphor-icons/react/Headset";
import { Heartbeat } from "@phosphor-icons/react/Heartbeat";
import { Plus } from "@phosphor-icons/react/Plus";
import { Robot } from "@phosphor-icons/react/Robot";
import { ShieldCheck } from "@phosphor-icons/react/ShieldCheck";
import { UserSwitch } from "@phosphor-icons/react/UserSwitch";
import { WarningCircle } from "@phosphor-icons/react/WarningCircle";
import { Avatar, Badge, Button, Card, CardHeader, EmptyState, Input, KpiCard, Notice, PageHeader, Skeleton } from "@ak-world/ui";
import { useAuth } from "../../../../../../components/auth/auth-provider";
import { apiFetch, formatRelativeTime, humanizeAction } from "../../../../../../lib/api-client";
import type {
  CustomerActivityRead,
  CustomerCaseRead,
  CustomerEscalationRead,
  CustomerExperienceOverview,
  CustomerIdentityRead
} from "../../../../../../lib/api-types";

type Tab = "cases" | "customers" | "escalations";
type Tone = "neutral" | "brand" | "success" | "warning" | "danger" | "info";

const selectClass = "h-10 w-full rounded-[var(--radius-md)] border border-[var(--border-subtle)] bg-[var(--surface-card)] px-3 text-sm outline-none focus:border-[var(--ak-brand-500)]";

function label(value: string): string {
  return value.replaceAll("_", " ").replace(/\b\w/g, (letter) => letter.toUpperCase());
}

function toneForPriority(value: string): Tone {
  if (value === "P1") return "danger";
  if (value === "P2") return "warning";
  if (value === "P3") return "info";
  return "neutral";
}

function toneForStatus(value: string): Tone {
  if (["resolved", "closed", "met"].includes(value)) return "success";
  if (["breached", "rejected", "cancelled"].includes(value)) return "danger";
  if (["warning", "waiting_approval", "pending_human", "acknowledged"].includes(value)) return "warning";
  if (["open", "in_progress"].includes(value)) return "info";
  return "neutral";
}

function duration(seconds: number | null): string {
  if (seconds === null) return "—";
  if (seconds < 60) return `${seconds}s`;
  const minutes = Math.floor(seconds / 60);
  const remaining = seconds % 60;
  return `${minutes}m ${remaining}s`;
}

function isIntegrationImportedCustomer(item: CustomerIdentityRead): boolean {
  return Boolean(item.metadata?.integration_connection_id);
}

export default function CustomerExperiencePage() {
  const params = useParams<{ workspace: string }>();
  const workspace = params.workspace ?? "ak-world";
  const { hasPermission, user } = useAuth();
  const canManage = hasPermission("cx.manage");
  const [tab, setTab] = useState<Tab>("cases");
  const [overview, setOverview] = useState<CustomerExperienceOverview | null>(null);
  const [customers, setCustomers] = useState<CustomerIdentityRead[]>([]);
  const [cases, setCases] = useState<CustomerCaseRead[]>([]);
  const [escalations, setEscalations] = useState<CustomerEscalationRead[]>([]);
  const [history, setHistory] = useState<CustomerActivityRead[]>([]);
  const [selectedCustomerId, setSelectedCustomerId] = useState<string | null>(null);
  const [selectedCaseId, setSelectedCaseId] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actingId, setActingId] = useState<string | null>(null);
  const [showCaseForm, setShowCaseForm] = useState(false);
  const [showEscalationForm, setShowEscalationForm] = useState(false);
  const [caseForm, setCaseForm] = useState({ title: "", priority: "P3", description: "", sla: "480" });
  const [escalationForm, setEscalationForm] = useState({ reason: "", priority: "P2", required_action: "" });

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [o, c, cs, es] = await Promise.all([
        apiFetch<CustomerExperienceOverview>(`/api/backend/api/v1/workspaces/${workspace}/customer-experience/overview`),
        apiFetch<CustomerIdentityRead[]>(`/api/backend/api/v1/workspaces/${workspace}/customer-experience/customers`),
        apiFetch<CustomerCaseRead[]>(`/api/backend/api/v1/workspaces/${workspace}/customer-experience/cases`),
        apiFetch<CustomerEscalationRead[]>(`/api/backend/api/v1/workspaces/${workspace}/customer-experience/escalations`)
      ]);
      setOverview(o);
      setCustomers(c);
      setCases(cs);
      setEscalations(es);
      setSelectedCustomerId((current) => current && c.some((item) => item.id === current) ? current : c[0]?.id ?? null);
      setSelectedCaseId((current) => current && cs.some((item) => item.id === current) ? current : cs[0]?.id ?? null);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to load Customer Experience.");
    } finally {
      setLoading(false);
    }
  }, [workspace]);

  useEffect(() => { void load(); }, [load]);

  useEffect(() => {
    if (!selectedCustomerId) {
      setHistory([]);
      return;
    }
    void apiFetch<CustomerActivityRead[]>(`/api/backend/api/v1/workspaces/${workspace}/customer-experience/customers/${selectedCustomerId}/history`)
      .then(setHistory)
      .catch(() => setHistory([]));
  }, [selectedCustomerId, workspace]);

  const selectedCustomer = customers.find((item) => item.id === selectedCustomerId) ?? null;
  const selectedCase = cases.find((item) => item.id === selectedCaseId) ?? null;
  const customerCases = useMemo(() => cases.filter((item) => item.customer_id === selectedCustomerId), [cases, selectedCustomerId]);
  const customerEscalations = useMemo(() => escalations.filter((item) => item.customer_id === selectedCustomerId), [escalations, selectedCustomerId]);
  const importedContactCount = useMemo(() => customers.filter(isIntegrationImportedCustomer).length, [customers]);
  const verifiedCustomerCount = customers.length - importedContactCount;
  const selectedCustomerIsImported = selectedCustomer ? isIntegrationImportedCustomer(selectedCustomer) : false;

  async function createCase(event: React.FormEvent) {
    event.preventDefault();
    if (!selectedCustomer) return;
    setActingId("create-case");
    setError(null);
    try {
      await apiFetch<CustomerCaseRead>(`/api/backend/api/v1/workspaces/${workspace}/customer-experience/cases`, {
        method: "POST",
        body: JSON.stringify({
          case_key: `case-${Date.now().toString().slice(-10)}`,
          customer_id: selectedCustomer.id,
          title: caseForm.title,
          description: caseForm.description,
          priority: caseForm.priority,
          severity: caseForm.priority === "P1" ? "critical" : caseForm.priority === "P2" ? "high" : "medium",
          intent: "support",
          sentiment: "neutral",
          sla_target_minutes: Number(caseForm.sla),
          assigned_user_id: user.id,
          escalation_level: caseForm.priority,
          metadata: { external_action: false }
        })
      });
      setCaseForm({ title: "", priority: "P3", description: "", sla: "480" });
      setShowCaseForm(false);
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to create support case.");
    } finally {
      setActingId(null);
    }
  }

  async function updateCase(item: CustomerCaseRead, status: string) {
    setActingId(item.id);
    setError(null);
    try {
      await apiFetch<CustomerCaseRead>(`/api/backend/api/v1/workspaces/${workspace}/customer-experience/cases/${item.id}`, {
        method: "PATCH",
        body: JSON.stringify({
          status,
          assigned_user_id: item.assigned_user_id ?? user.id,
          first_response_at: item.first_response_at ?? new Date().toISOString(),
          resolution_summary: status === "resolved" ? "Resolved internally after governed human review." : undefined,
          metadata: { ...item.metadata, external_action: false }
        })
      });
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to update support case.");
    } finally {
      setActingId(null);
    }
  }

  async function createEscalation(event: React.FormEvent) {
    event.preventDefault();
    if (!selectedCustomer) return;
    setActingId("create-escalation");
    setError(null);
    try {
      await apiFetch<CustomerEscalationRead>(`/api/backend/api/v1/workspaces/${workspace}/customer-experience/escalations`, {
        method: "POST",
        body: JSON.stringify({
          customer_id: selectedCustomer.id,
          support_case_id: selectedCase?.customer_id === selectedCustomer.id ? selectedCase.id : null,
          conversation_id: selectedCase?.customer_id === selectedCustomer.id ? selectedCase.conversation_id : null,
          priority: escalationForm.priority,
          reason: escalationForm.reason,
          required_action: escalationForm.required_action,
          assigned_user_id: user.id,
          escalation_channel: "app",
          due_at: new Date(Date.now() + (escalationForm.priority === "P1" ? 30 : 240) * 60_000).toISOString(),
          metadata: { external_triggered: false }
        })
      });
      setEscalationForm({ reason: "", priority: "P2", required_action: "" });
      setShowEscalationForm(false);
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to create escalation.");
    } finally {
      setActingId(null);
    }
  }

  async function transitionEscalation(item: CustomerEscalationRead, action: "acknowledge" | "resolve" | "reopen") {
    setActingId(item.id);
    setError(null);
    try {
      await apiFetch<CustomerEscalationRead>(`/api/backend/api/v1/workspaces/${workspace}/customer-experience/escalations/${item.id}/transition`, {
        method: "POST",
        body: JSON.stringify({ action, note: `${action} recorded by ${user.full_name}` })
      });
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to update escalation.");
    } finally {
      setActingId(null);
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        badges={<><Badge tone="brand">Module 11</Badge><Badge tone="success">Live operational data</Badge><Badge>External actions disabled</Badge></>}
        title="Customer Experience"
        description="Persistent customer identities, integration-imported inbound contacts, support cases, intent, SLA health, human ownership and evidence-rich escalation in one governed workspace."
        actions={<div className="flex flex-wrap gap-2"><Button variant="secondary" onClick={() => setShowEscalationForm((current) => !current)} disabled={!canManage || !selectedCustomer}><BellRinging size={16} /> Escalate</Button><Button onClick={() => setShowCaseForm((current) => !current)} disabled={!canManage || !selectedCustomer}><Plus size={16} /> New case</Button></div>}
      />

      {error ? <Notice tone="danger" icon={<WarningCircle size={19} />} title="Customer Experience action failed">{error}</Notice> : null}

      {loading || !overview ? <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">{Array.from({ length: 4 }).map((_, index) => <Skeleton key={index} className="h-28" />)}</div> : <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard label="Open conversations" value={String(overview.open_conversations)} change={`${overview.unread_messages} unread`} icon={<ChatCircleDots size={20} weight="duotone" />} />
        <KpiCard label="Median first response" value={duration(overview.median_first_response_seconds)} change={`${overview.ai_handling} AI-assisted`} icon={<Clock size={20} weight="duotone" />} />
        <KpiCard label="Verified customers" value={String(verifiedCustomerCount)} change={`${importedContactCount} inbound integration contacts`} icon={<Heartbeat size={20} weight="duotone" />} />
        <KpiCard label="Human escalation" value={String(overview.open_escalations)} change={`${overview.critical_cases} critical cases`} icon={<UserSwitch size={20} weight="duotone" />} />
      </div>}

      <div className="flex flex-wrap gap-2">
        {(["cases", "customers", "escalations"] as Tab[]).map((item) => <Button key={item} size="sm" variant={tab === item ? "primary" : "secondary"} onClick={() => setTab(item)}>{label(item)}</Button>)}
      </div>

      {showCaseForm && selectedCustomer ? <Card><CardHeader title={`New case for ${selectedCustomer.display_name}`} description="Creates an internal support record. No external message, call or production change is triggered." /><form onSubmit={createCase} className="grid gap-4 p-5 md:grid-cols-2"><label className="text-xs font-semibold">Case title<Input className="mt-2" value={caseForm.title} onChange={(event) => setCaseForm((current) => ({ ...current, title: event.target.value }))} required /></label><label className="text-xs font-semibold">Priority<select className={`${selectClass} mt-2`} value={caseForm.priority} onChange={(event) => setCaseForm((current) => ({ ...current, priority: event.target.value }))}>{["P1", "P2", "P3", "P4"].map((item) => <option key={item}>{item}</option>)}</select></label><label className="text-xs font-semibold">SLA target<select className={`${selectClass} mt-2`} value={caseForm.sla} onChange={(event) => setCaseForm((current) => ({ ...current, sla: event.target.value }))}><option value="120">2 hours</option><option value="480">8 hours</option><option value="1440">24 hours</option></select></label><label className="text-xs font-semibold md:col-span-2">Description<textarea className={`${selectClass} mt-2 h-24 py-3`} value={caseForm.description} onChange={(event) => setCaseForm((current) => ({ ...current, description: event.target.value }))} /></label><div className="flex gap-2 md:col-span-2"><Button type="submit" disabled={actingId === "create-case"}>Create case</Button><Button variant="secondary" onClick={() => setShowCaseForm(false)}>Cancel</Button></div></form></Card> : null}

      {showEscalationForm && selectedCustomer ? <Card><CardHeader title={`Escalate ${selectedCustomer.display_name}`} description="Creates an internal escalation record only. WhatsApp and call escalation remain disabled." /><form onSubmit={createEscalation} className="grid gap-4 p-5 md:grid-cols-2"><label className="text-xs font-semibold">Priority<select className={`${selectClass} mt-2`} value={escalationForm.priority} onChange={(event) => setEscalationForm((current) => ({ ...current, priority: event.target.value }))}>{["P1", "P2", "P3", "P4"].map((item) => <option key={item}>{item}</option>)}</select></label><label className="text-xs font-semibold md:col-span-2">Reason<textarea className={`${selectClass} mt-2 h-20 py-3`} value={escalationForm.reason} onChange={(event) => setEscalationForm((current) => ({ ...current, reason: event.target.value }))} required /></label><label className="text-xs font-semibold md:col-span-2">Required human action<textarea className={`${selectClass} mt-2 h-20 py-3`} value={escalationForm.required_action} onChange={(event) => setEscalationForm((current) => ({ ...current, required_action: event.target.value }))} /></label><div className="flex gap-2 md:col-span-2"><Button type="submit" disabled={actingId === "create-escalation"}>Create internal escalation</Button><Button variant="secondary" onClick={() => setShowEscalationForm(false)}>Cancel</Button></div></form></Card> : null}

      {tab === "cases" ? <div className="grid gap-6 2xl:grid-cols-[1.35fr_.85fr]">
        <Card><CardHeader title="Active customer cases" description="Persistent cases prioritized by customer impact, SLA state and human/AI ownership." action={<Badge tone={overview?.critical_cases ? "danger" : "success"}>{overview?.open_cases ?? 0} open</Badge>} />{loading ? <div className="space-y-3 p-5">{Array.from({ length: 4 }).map((_, index) => <Skeleton key={index} className="h-24" />)}</div> : cases.length ? <div className="divide-y divide-[var(--border-subtle)]">{cases.map((item) => <button type="button" key={item.id} onClick={() => { setSelectedCaseId(item.id); setSelectedCustomerId(item.customer_id); }} className={`grid w-full gap-4 p-5 text-left lg:grid-cols-[minmax(0,1.4fr)_120px_135px_160px] lg:items-center ${selectedCaseId === item.id ? "bg-[var(--ak-brand-50)]" : "hover:bg-[var(--surface-muted)]"}`}><div className="flex min-w-0 items-start gap-3"><Avatar name={item.customer_name} /><div className="min-w-0"><div className="flex flex-wrap items-center gap-2"><p className="text-sm font-semibold">{item.customer_name}</p><Badge tone={toneForPriority(item.priority)}>{item.priority}</Badge><Badge tone={toneForStatus(item.sla_state)}>SLA {label(item.sla_state)}</Badge></div><p className="mt-1 text-sm leading-5 text-[var(--text-secondary)]">{item.title}</p><p className="mt-2 text-xs text-[var(--text-tertiary)]">Owner: {item.assigned_user_name ?? item.assigned_agent_name ?? "Unassigned"}</p></div></div><div><p className="text-[11px] font-semibold uppercase tracking-wide text-[var(--text-tertiary)]">Status</p><p className="mt-1 text-sm font-medium">{label(item.status)}</p></div><div><p className="text-[11px] font-semibold uppercase tracking-wide text-[var(--text-tertiary)]">Intent</p><p className="mt-1 text-sm font-medium">{label(item.intent)}</p></div><div className="flex flex-wrap justify-end gap-2">{item.status !== "resolved" && item.status !== "closed" ? <Button size="sm" variant="secondary" disabled={!canManage || actingId === item.id} onClick={(event) => { event.stopPropagation(); void updateCase(item, item.status === "open" ? "in_progress" : "resolved"); }}>{item.status === "open" ? "Start" : "Resolve"}</Button> : <CheckCircle size={20} className="text-[var(--success-text)]" />}</div></button>)}</div> : <div className="p-5"><EmptyState icon={<Headset size={32} />} title="No customer cases" description="Create the first governed support case for a customer." /></div>}</Card>
        <Card><CardHeader title="Selected case" description="SLA, customer context and next governed action." />{selectedCase ? <div className="space-y-5 p-5"><div className="flex items-start gap-3"><Avatar name={selectedCase.customer_name} size="lg" /><div><div className="flex flex-wrap gap-2"><Badge tone={toneForPriority(selectedCase.priority)}>{selectedCase.priority}</Badge><Badge tone={toneForStatus(selectedCase.status)}>{label(selectedCase.status)}</Badge></div><p className="mt-3 text-base font-semibold">{selectedCase.title}</p><p className="mt-1 text-sm leading-6 text-[var(--text-secondary)]">{selectedCase.description || "No description supplied."}</p></div></div><div className="grid gap-3 sm:grid-cols-2"><div className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4"><p className="text-xs text-[var(--text-tertiary)]">SLA state</p><p className="mt-2 font-semibold">{label(selectedCase.sla_state)}</p></div><div className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4"><p className="text-xs text-[var(--text-tertiary)]">Sentiment</p><p className="mt-2 font-semibold">{label(selectedCase.sentiment)}</p></div></div><div className="rounded-[var(--radius-md)] bg-[var(--surface-muted)] p-4"><p className="text-xs font-semibold uppercase tracking-wide text-[var(--text-tertiary)]">Resolution boundary</p><p className="mt-2 text-sm leading-6 text-[var(--text-secondary)]">AI may classify and prepare context. Production commitments, sensitive replies and external communication remain human-controlled.</p></div></div> : <div className="p-5"><EmptyState icon={<Headset size={32} />} title="Select a case" description="Choose a case to inspect its governed workflow." /></div>}</Card>
      </div> : null}

      {tab === "customers" ? <div className="grid gap-6 2xl:grid-cols-[.9fr_1.1fr]">
        <Card><CardHeader title="Customer identities & inbound contacts" description="Separates native or CRM-linked customers from integration-imported inbound contacts." />{customers.length ? <div className="divide-y divide-[var(--border-subtle)]">{customers.map((item) => <button type="button" key={item.id} onClick={() => setSelectedCustomerId(item.id)} className={`flex w-full items-center gap-3 p-5 text-left ${selectedCustomerId === item.id ? "bg-[var(--ak-brand-50)]" : "hover:bg-[var(--surface-muted)]"}`}><Avatar name={item.display_name} /><div className="min-w-0 flex-1"><p className="truncate text-sm font-semibold">{item.display_name}</p><p className="mt-1 text-xs text-[var(--text-secondary)]">{isIntegrationImportedCustomer(item) ? `${item.email || item.company_name || "Unknown sender"} · Inbound integration contact` : `${item.industry || "Industry not set"} · ${item.plan_name || "No plan"}`}</p></div><div className="text-right">{isIntegrationImportedCustomer(item) ? <Badge tone="info">Inbound email contact</Badge> : <Badge tone={item.health_score >= 85 ? "success" : item.health_score >= 70 ? "warning" : "danger"}>Health {item.health_score}</Badge>}<p className="mt-2 text-[11px] text-[var(--text-tertiary)]">{item.open_case_count} open cases</p></div></button>)}</div> : <div className="p-5"><EmptyState icon={<Heartbeat size={32} />} title="No customer identities or inbound contacts" description="Native customers appear after creation or CRM handoff; integration-imported inbound contacts appear after approved read-only ingestion." /></div>}</Card>
        <Card><CardHeader title={selectedCustomer ? `${selectedCustomerIsImported ? "Inbound contact" : "Customer"} 360 — ${selectedCustomer.display_name}` : "Customer 360"} description={selectedCustomerIsImported ? "Integration-imported inbound identity and message history. This record is not presented as a verified customer." : "Identity, linked work, account health and evidence-based history."} />{selectedCustomer ? <div className="space-y-6 p-5"><div className="flex items-start gap-4"><Avatar name={selectedCustomer.display_name} size="lg" /><div><p className="text-lg font-semibold">{selectedCustomer.display_name}</p><p className="mt-1 text-sm text-[var(--text-secondary)]">{selectedCustomerIsImported ? `${selectedCustomer.email || selectedCustomer.company_name || "Unknown sender"} · Inbound integration contact` : `${selectedCustomer.industry || "Industry not set"} · ${selectedCustomer.plan_name || "No plan"}`}</p><div className="mt-3 flex flex-wrap gap-2">{selectedCustomerIsImported ? <Badge tone="info">Inbound email contact</Badge> : <Badge tone="success">Health {selectedCustomer.health_score}</Badge>}<Badge tone="brand">{selectedCustomer.conversation_count} conversations</Badge><Badge>{selectedCustomerIsImported ? "Integration imported" : selectedCustomer.account_name ? "CRM linked" : "Native customer"}</Badge></div></div></div><div className="grid gap-3 sm:grid-cols-3"><div className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4"><p className="text-xs text-[var(--text-tertiary)]">Primary contact</p><p className="mt-2 text-sm font-semibold">{selectedCustomer.primary_contact_name || "Not set"}</p></div><div className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4"><p className="text-xs text-[var(--text-tertiary)]">Preferred channel</p><p className="mt-2 text-sm font-semibold">{label(selectedCustomer.preferred_channel)}</p></div><div className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4"><p className="text-xs text-[var(--text-tertiary)]">Open cases</p><p className="mt-2 text-sm font-semibold">{customerCases.filter((item) => !["resolved", "closed"].includes(item.status)).length}</p></div></div><div><p className="text-xs font-semibold uppercase tracking-wide text-[var(--text-tertiary)]">Customer history</p><div className="mt-3 space-y-3">{history.length ? history.slice(0, 10).map((item) => <div key={item.id} className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4"><div className="flex items-center justify-between gap-3"><p className="text-sm font-semibold">{item.title}</p><Badge>{formatRelativeTime(item.created_at)}</Badge></div><p className="mt-2 text-xs leading-5 text-[var(--text-secondary)]">{item.summary || humanizeAction(item.event_type)}</p><p className="mt-2 text-[10px] uppercase tracking-wide text-[var(--text-tertiary)]">{item.actor_type} · {humanizeAction(item.event_type)}</p></div>) : <p className="text-sm text-[var(--text-secondary)]">No history recorded yet.</p>}</div></div></div> : <div className="p-5"><EmptyState icon={<Heartbeat size={32} />} title="Select a customer" description="Choose a customer to open the 360-degree context." /></div>}</Card>
      </div> : null}

      {tab === "escalations" ? <Card><CardHeader title="Human escalation queue" description="Internal escalation records with explicit ownership, due time and evidence. No call or WhatsApp is triggered." action={<Badge tone={overview?.open_escalations ? "warning" : "success"}>{overview?.open_escalations ?? 0} open</Badge>} />{escalations.length ? <div className="divide-y divide-[var(--border-subtle)]">{escalations.map((item) => <div key={item.id} className="grid gap-4 p-5 lg:grid-cols-[minmax(0,1.4fr)_150px_180px] lg:items-center"><div><div className="flex flex-wrap items-center gap-2"><p className="text-sm font-semibold">{item.customer_name}</p><Badge tone={toneForPriority(item.priority)}>{item.priority}</Badge><Badge tone={toneForStatus(item.status)}>{label(item.status)}</Badge></div><p className="mt-2 text-sm leading-6 text-[var(--text-secondary)]">{item.reason}</p><p className="mt-2 text-xs font-semibold">Required: {item.required_action || "Human review"}</p></div><div><p className="text-xs text-[var(--text-tertiary)]">Owner</p><p className="mt-1 text-sm font-medium">{item.assigned_user_name ?? "Unassigned"}</p><p className="mt-2 text-xs text-[var(--text-tertiary)]">Due {item.due_at ? formatRelativeTime(item.due_at) : "not set"}</p></div><div className="flex flex-wrap justify-end gap-2">{item.status === "open" ? <Button size="sm" variant="secondary" disabled={!canManage || actingId === item.id} onClick={() => void transitionEscalation(item, "acknowledge")}>Acknowledge</Button> : null}{item.status === "acknowledged" ? <Button size="sm" disabled={!canManage || actingId === item.id} onClick={() => void transitionEscalation(item, "resolve")}>Resolve</Button> : null}{["resolved", "cancelled"].includes(item.status) ? <Button size="sm" variant="secondary" disabled={!canManage || actingId === item.id} onClick={() => void transitionEscalation(item, "reopen")}>Reopen</Button> : null}</div></div>)}</div> : <div className="p-5"><EmptyState icon={<ShieldCheck size={32} />} title="No customer escalations" description="Critical handoffs will appear here with evidence and required human action." /></div>}</Card> : null}

      <Notice tone="warning" icon={<ShieldCheck size={19} />} title="External customer communication remains disabled">This sprint persists customer identities, cases, conversations, drafts and internal escalation state. It does not send email, WhatsApp, social messages, calls, refunds, production fixes or contractual commitments.</Notice>
    </div>
  );
}
