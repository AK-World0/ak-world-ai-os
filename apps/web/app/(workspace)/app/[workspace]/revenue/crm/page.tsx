"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { useParams } from "next/navigation";
import { ArrowRight } from "@phosphor-icons/react/ArrowRight";
import { Buildings } from "@phosphor-icons/react/Buildings";
import { CalendarDots } from "@phosphor-icons/react/CalendarDots";
import { CheckCircle } from "@phosphor-icons/react/CheckCircle";
import { CurrencyDollar } from "@phosphor-icons/react/CurrencyDollar";
import { FileText } from "@phosphor-icons/react/FileText";
import { Handshake } from "@phosphor-icons/react/Handshake";
import { Plus } from "@phosphor-icons/react/Plus";
import { Robot } from "@phosphor-icons/react/Robot";
import { WarningCircle } from "@phosphor-icons/react/WarningCircle";
import { Avatar, Badge, Button, Card, CardHeader, EmptyState, Input, KpiCard, Notice, PageHeader, Progress, Skeleton } from "@ak-world/ui";
import { useAuth } from "../../../../../../components/auth/auth-provider";
import { apiFetch, formatRelativeTime, humanizeAction } from "../../../../../../lib/api-client";
import type {
  ApprovalRead,
  RevenueAccountRead,
  RevenueActivityRead,
  RevenueContactRead,
  RevenueFollowUpRead,
  RevenueHandoffRead,
  RevenueMeetingRead,
  RevenueOpportunityRead,
  RevenueOpportunityStage,
  RevenueOverview,
  RevenueProposalRead
} from "../../../../../../lib/api-types";

const stages: RevenueOpportunityStage[] = ["qualified", "contacted", "meeting", "proposal", "negotiation", "won", "lost"];
const selectClass = "h-10 w-full rounded-[var(--radius-md)] border border-[var(--border-subtle)] bg-[var(--surface-card)] px-3 text-sm outline-none focus:border-[var(--ak-brand-500)]";
type Tab = "pipeline" | "accounts" | "sales-work";

function money(cents: number, currency = "USD"): string {
  return new Intl.NumberFormat("en-US", { style: "currency", currency, maximumFractionDigits: 0 }).format(cents / 100);
}
function label(value: string): string { return value.replaceAll("_", " ").replace(/\b\w/g, (letter) => letter.toUpperCase()); }
function stageTone(value: string) {
  if (value === "won" || value === "accepted" || value === "completed") return "success" as const;
  if (value === "lost" || value === "rejected" || value === "cancelled") return "danger" as const;
  if (["proposal", "negotiation", "review", "preparing", "due"].includes(value)) return "warning" as const;
  if (["meeting", "sent", "approved"].includes(value)) return "info" as const;
  if (value === "contacted") return "brand" as const;
  return "neutral" as const;
}
function nextStage(stage: RevenueOpportunityStage): RevenueOpportunityStage | null {
  const index = stages.indexOf(stage);
  return index >= 0 && index < 4 ? stages[index + 1] : null;
}

export default function CrmSalesPage() {
  const params = useParams<{ workspace: string }>();
  const workspace = params.workspace ?? "ak-world";
  const { hasPermission } = useAuth();
  const canManage = hasPermission("revenue.manage");
  const [tab, setTab] = useState<Tab>("pipeline");
  const [overview, setOverview] = useState<RevenueOverview | null>(null);
  const [accounts, setAccounts] = useState<RevenueAccountRead[]>([]);
  const [contacts, setContacts] = useState<RevenueContactRead[]>([]);
  const [opportunities, setOpportunities] = useState<RevenueOpportunityRead[]>([]);
  const [followups, setFollowups] = useState<RevenueFollowUpRead[]>([]);
  const [meetings, setMeetings] = useState<RevenueMeetingRead[]>([]);
  const [proposals, setProposals] = useState<RevenueProposalRead[]>([]);
  const [activities, setActivities] = useState<RevenueActivityRead[]>([]);
  const [handoffs, setHandoffs] = useState<RevenueHandoffRead[]>([]);
  const [approvals, setApprovals] = useState<ApprovalRead[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actingId, setActingId] = useState<string | null>(null);
  const [showAccount, setShowAccount] = useState(false);
  const [showWork, setShowWork] = useState<"followup" | "meeting" | "proposal" | "handoff" | null>(null);
  const [accountForm, setAccountForm] = useState({ name: "", domain: "", industry: "", country: "United States", icp_score: "75" });
  const [workForm, setWorkForm] = useState({ title: "", value: "10000", when: "", detail: "" });

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [o, a, c, p, f, m, pr, ac, h, ap] = await Promise.all([
        apiFetch<RevenueOverview>(`/api/backend/api/v1/workspaces/${workspace}/revenue/overview`),
        apiFetch<RevenueAccountRead[]>(`/api/backend/api/v1/workspaces/${workspace}/revenue/accounts`),
        apiFetch<RevenueContactRead[]>(`/api/backend/api/v1/workspaces/${workspace}/revenue/contacts`),
        apiFetch<RevenueOpportunityRead[]>(`/api/backend/api/v1/workspaces/${workspace}/revenue/opportunities`),
        apiFetch<RevenueFollowUpRead[]>(`/api/backend/api/v1/workspaces/${workspace}/revenue/followups`),
        apiFetch<RevenueMeetingRead[]>(`/api/backend/api/v1/workspaces/${workspace}/revenue/meetings`),
        apiFetch<RevenueProposalRead[]>(`/api/backend/api/v1/workspaces/${workspace}/revenue/proposals`),
        apiFetch<RevenueActivityRead[]>(`/api/backend/api/v1/workspaces/${workspace}/revenue/activities?limit=40`),
        apiFetch<RevenueHandoffRead[]>(`/api/backend/api/v1/workspaces/${workspace}/revenue/handoffs`),
        apiFetch<ApprovalRead[]>(`/api/backend/api/v1/workspaces/${workspace}/approvals`)
      ]);
      setOverview(o); setAccounts(a); setContacts(c); setOpportunities(p); setFollowups(f); setMeetings(m); setProposals(pr); setActivities(ac); setHandoffs(h); setApprovals(ap);
      setSelectedId((current) => current && p.some((item) => item.id === current) ? current : p[0]?.id ?? null);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to load CRM & Sales.");
    } finally { setLoading(false); }
  }, [workspace]);

  useEffect(() => { void load(); }, [load]);
  const selected = opportunities.find((item) => item.id === selectedId) ?? null;
  const selectedAccount = accounts.find((item) => item.id === selected?.account_id) ?? null;
  const selectedContacts = contacts.filter((item) => item.account_id === selected?.account_id);
  const selectedFollowups = followups.filter((item) => item.opportunity_id === selected?.id);
  const selectedMeetings = meetings.filter((item) => item.opportunity_id === selected?.id);
  const selectedProposals = proposals.filter((item) => item.opportunity_id === selected?.id);
  const selectedHandoffs = handoffs.filter((item) => item.opportunity_id === selected?.id);
  const selectedActivities = activities.filter((item) => item.opportunity_id === selected?.id || item.account_id === selected?.account_id);
  const approvalById = useMemo(() => Object.fromEntries(approvals.map((item) => [item.id, item])), [approvals]);

  async function createAccount(event: React.FormEvent) {
    event.preventDefault(); setActingId("account"); setError(null);
    try {
      const suffix = Date.now().toString().slice(-8);
      await apiFetch<RevenueAccountRead>(`/api/backend/api/v1/workspaces/${workspace}/revenue/accounts`, { method: "POST", body: JSON.stringify({ account_key: `account-${suffix}`, name: accountForm.name, domain: accountForm.domain || null, website: accountForm.domain ? `https://${accountForm.domain}` : null, industry: accountForm.industry, country: accountForm.country, source: "manual_crm", lifecycle_status: "prospect", account_health: "new", icp_score: Number(accountForm.icp_score), owner_type: "human" }) });
      setAccountForm({ name: "", domain: "", industry: "", country: "United States", icp_score: "75" }); setShowAccount(false); await load();
    } catch (caught) { setError(caught instanceof Error ? caught.message : "Unable to create account."); } finally { setActingId(null); }
  }

  async function moveOpportunity(opportunity: RevenueOpportunityRead, stage: RevenueOpportunityStage) {
    setActingId(opportunity.id); setError(null);
    try {
      await apiFetch<RevenueOpportunityRead>(`/api/backend/api/v1/workspaces/${workspace}/revenue/opportunities/${opportunity.id}`, { method: "PATCH", body: JSON.stringify({ stage, probability: stage === "won" ? 100 : stage === "lost" ? 0 : Math.min(90, opportunity.probability + 15), next_action: stage === "won" ? "Client onboarding handoff" : stage === "lost" ? "Record loss reason and learning" : `Complete ${label(stage)} stage actions` }) });
      await load();
    } catch (caught) { setError(caught instanceof Error ? caught.message : "Unable to update opportunity."); } finally { setActingId(null); }
  }

  async function createSalesWork(event: React.FormEvent) {
    event.preventDefault(); if (!selected || !showWork) return; setActingId(showWork); setError(null);
    const when = workForm.when ? new Date(workForm.when).toISOString() : new Date(Date.now() + 86_400_000).toISOString();
    try {
      if (showWork === "followup") {
        await apiFetch<RevenueFollowUpRead>(`/api/backend/api/v1/workspaces/${workspace}/revenue/followups`, { method: "POST", body: JSON.stringify({ account_id: selected.account_id, opportunity_id: selected.id, channel: "email", purpose: workForm.title, owner_type: "human", scheduled_at: when, metadata: { external_action: false } }) });
      } else if (showWork === "meeting") {
        await apiFetch<RevenueMeetingRead>(`/api/backend/api/v1/workspaces/${workspace}/revenue/meetings`, { method: "POST", body: JSON.stringify({ meeting_key: `meeting-${Date.now().toString().slice(-8)}`, account_id: selected.account_id, opportunity_id: selected.id, title: workForm.title, status: "scheduled", starts_at: when, agenda: workForm.detail, attendees: [], metadata: { external_calendar_action: false } }) });
      } else if (showWork === "proposal") {
        await apiFetch<RevenueProposalRead>(`/api/backend/api/v1/workspaces/${workspace}/revenue/proposals`, { method: "POST", body: JSON.stringify({ proposal_number: `AK-${Date.now().toString().slice(-8)}`, account_id: selected.account_id, opportunity_id: selected.id, title: workForm.title, value_cents: Math.round(Number(workForm.value) * 100), currency: selected.currency, scope: selected.service_scope, executive_summary: workForm.detail, metadata: { external_action: false } }) });
      } else {
        await apiFetch<RevenueHandoffRead>(`/api/backend/api/v1/workspaces/${workspace}/revenue/handoffs`, { method: "POST", body: JSON.stringify({ opportunity_id: selected.id, from_type: "agent", from_id: "sales-copilot-agent", to_type: "human", to_id: "owner", priority: "P1", title: workForm.title, reason: "Commercial judgment or authority required", summary: workForm.detail, required_action: "Review account context and lead the next sales action" }) });
      }
      setShowWork(null); setWorkForm({ title: "", value: "10000", when: "", detail: "" }); await load();
    } catch (caught) { setError(caught instanceof Error ? caught.message : "Unable to create sales work item."); } finally { setActingId(null); }
  }

  async function updateFollowup(item: RevenueFollowUpRead) {
    setActingId(item.id);
    try { await apiFetch<RevenueFollowUpRead>(`/api/backend/api/v1/workspaces/${workspace}/revenue/followups/${item.id}`, { method: "PATCH", body: JSON.stringify({ status: "completed", outcome: "Completed inside AK World OS; no external send executed." }) }); await load(); }
    catch (caught) { setError(caught instanceof Error ? caught.message : "Unable to complete follow-up."); } finally { setActingId(null); }
  }

  async function updateProposal(item: RevenueProposalRead, status: string) {
    setActingId(item.id); setError(null);
    try { await apiFetch<RevenueProposalRead>(`/api/backend/api/v1/workspaces/${workspace}/revenue/proposals/${item.id}`, { method: "PATCH", body: JSON.stringify({ status }) }); await load(); }
    catch (caught) { setError(caught instanceof Error ? caught.message : "Unable to update proposal."); } finally { setActingId(null); }
  }

  if (loading) return <div className="space-y-6"><Skeleton className="h-28" /><div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">{Array.from({ length: 4 }).map((_, index) => <Skeleton key={index} className="h-36" />)}</div><Skeleton className="h-[680px]" /></div>;

  return (
    <div className="space-y-6">
      <PageHeader badges={<><Badge tone="brand">Module 10</Badge><Badge tone="success">Live CRM persistence</Badge><Badge>Approval governed</Badge></>} title="CRM & Sales" description="Tenant-scoped accounts, contacts, opportunities, activities, follow-ups, meetings, proposals and AI-to-human commercial handoffs." actions={<Button onClick={() => setShowAccount((value) => !value)} disabled={!canManage}><Plus size={16} /> Add account</Button>} />
      {error ? <Notice tone="danger" icon={<WarningCircle size={19} />} title="CRM operation failed"><div className="flex items-center justify-between gap-3"><span>{error}</span><Button size="sm" variant="secondary" onClick={() => void load()}>Reload</Button></div></Notice> : null}
      {!canManage ? <Notice tone="warning" title="Read-only access">Your role can inspect CRM data but cannot create or transition commercial records.</Notice> : null}
      {showAccount ? <Card><CardHeader title="Create company account" description="Domain and company identity are checked for exact duplicates." /><form onSubmit={createAccount} className="grid gap-4 p-5 md:grid-cols-2 xl:grid-cols-5"><label className="text-xs font-semibold xl:col-span-2">Company name<Input className="mt-2" value={accountForm.name} onChange={(event) => setAccountForm((current) => ({ ...current, name: event.target.value }))} required /></label><label className="text-xs font-semibold">Domain<Input className="mt-2" value={accountForm.domain} onChange={(event) => setAccountForm((current) => ({ ...current, domain: event.target.value }))} /></label><label className="text-xs font-semibold">Industry<Input className="mt-2" value={accountForm.industry} onChange={(event) => setAccountForm((current) => ({ ...current, industry: event.target.value }))} /></label><label className="text-xs font-semibold">ICP score<Input className="mt-2" type="number" min="0" max="100" value={accountForm.icp_score} onChange={(event) => setAccountForm((current) => ({ ...current, icp_score: event.target.value }))} /></label><label className="text-xs font-semibold md:col-span-2">Country<Input className="mt-2" value={accountForm.country} onChange={(event) => setAccountForm((current) => ({ ...current, country: event.target.value }))} /></label><div className="flex gap-2 md:col-span-2 xl:col-span-3 xl:items-end"><Button type="submit" disabled={actingId === "account"}>Create account</Button><Button variant="secondary" onClick={() => setShowAccount(false)}>Cancel</Button></div></form></Card> : null}

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4"><KpiCard label="Open pipeline" value={money(overview?.pipeline_value_cents ?? 0)} change={`${overview?.opportunities_open ?? 0} opportunities`} icon={<CurrencyDollar size={20} weight="duotone" />} /><KpiCard label="Weighted pipeline" value={money(overview?.weighted_pipeline_cents ?? 0)} change="Probability adjusted" icon={<Handshake size={20} weight="duotone" />} /><KpiCard label="Sales actions due" value={String(overview?.followups_due ?? 0)} change={`${overview?.meetings_upcoming ?? 0} meetings upcoming`} icon={<CalendarDots size={20} weight="duotone" />} /><KpiCard label="Proposal control" value={String(overview?.proposals_active ?? 0)} change={`${overview?.proposals_pending_approval ?? 0} awaiting approval`} icon={<FileText size={20} weight="duotone" />} /></div>

      <div className="flex flex-wrap gap-2">{(["pipeline", "accounts", "sales-work"] as Tab[]).map((item) => <Button key={item} size="sm" variant={tab === item ? "primary" : "secondary"} onClick={() => setTab(item)}>{label(item)}</Button>)}</div>

      {tab === "pipeline" ? <>
        <Card><CardHeader title="Sales pipeline" description="Opportunities move through governed stages; won/lost are explicit human actions." action={<Badge tone="info">{opportunities.length} opportunities</Badge>} /><div className="grid gap-4 p-5 lg:grid-cols-2 2xl:grid-cols-4">{opportunities.length ? opportunities.map((opportunity) => <button type="button" key={opportunity.id} onClick={() => setSelectedId(opportunity.id)} className={`rounded-[var(--radius-lg)] border p-4 text-left transition ${selectedId === opportunity.id ? "border-[var(--ak-brand-500)] bg-[var(--ak-brand-50)]/60" : "border-[var(--border-subtle)] hover:bg-[var(--surface-muted)]/60"}`}><div className="flex items-start justify-between gap-3"><div><Badge tone={stageTone(opportunity.stage)}>{label(opportunity.stage)}</Badge><h3 className="mt-3 text-sm font-bold">{opportunity.account_name}</h3><p className="mt-1 text-xs text-[var(--text-secondary)]">{opportunity.name}</p></div><p className="text-sm font-bold">{money(opportunity.value_cents, opportunity.currency)}</p></div><div className="mt-4"><Progress value={opportunity.probability} label="Win probability" /></div><p className="mt-4 rounded-[var(--radius-sm)] bg-[var(--surface-muted)] p-3 text-xs leading-5">{opportunity.next_action || "No next action"}</p><div className="mt-4 flex flex-wrap gap-2">{nextStage(opportunity.stage) ? <Button size="sm" variant="secondary" disabled={!canManage || actingId === opportunity.id} onClick={(event) => { event.stopPropagation(); void moveOpportunity(opportunity, nextStage(opportunity.stage) as RevenueOpportunityStage); }}>Move to {label(nextStage(opportunity.stage) ?? "")}</Button> : null}{!["won", "lost"].includes(opportunity.stage) ? <Button size="sm" disabled={!canManage || actingId === opportunity.id} onClick={(event) => { event.stopPropagation(); void moveOpportunity(opportunity, "won"); }}>Mark won</Button> : null}</div></button>) : <div className="lg:col-span-2 2xl:col-span-4"><EmptyState icon={<Handshake size={32} />} title="No CRM opportunities" description="Promote a qualified lead from Lead Generation to create the first opportunity." /></div>}</div></Card>

        {selected ? <div className="grid gap-6 2xl:grid-cols-[1.45fr_.8fr]">
          <Card><CardHeader title={`${selected.account_name} — opportunity workspace`} description="Canonical account, contact, activity and governed next-action view." action={<Badge tone={stageTone(selected.stage)}>{label(selected.stage)}</Badge>} /><div className="space-y-6 p-5"><div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between"><div><h2 className="text-xl font-bold">{selected.name}</h2><p className="mt-1 text-sm text-[var(--text-secondary)]">{selectedAccount?.industry || "Industry not set"} · {selectedAccount?.country || "Location not set"}</p></div><div className="flex flex-wrap gap-2"><Button size="sm" variant="secondary" onClick={() => { setShowWork("followup"); setWorkForm({ title: "Follow up on opportunity", value: "10000", when: "", detail: "" }); }} disabled={!canManage}>Follow-up</Button><Button size="sm" variant="secondary" onClick={() => { setShowWork("meeting"); setWorkForm({ title: `${selected.account_name} discovery meeting`, value: "10000", when: "", detail: "Review needs, scope and next steps." }); }} disabled={!canManage}>Meeting</Button><Button size="sm" onClick={() => { setShowWork("proposal"); setWorkForm({ title: `${selected.account_name} implementation proposal`, value: String(selected.value_cents / 100), when: "", detail: "Commercial scope prepared for human review." }); }} disabled={!canManage}>Proposal</Button><Button size="sm" variant="danger" onClick={() => { setShowWork("handoff"); setWorkForm({ title: `${selected.account_name} human sales handoff`, value: "0", when: "", detail: "Pricing, negotiation or client commitment requires human authority." }); }} disabled={!canManage}>Human handoff</Button></div></div><div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4"><div className="rounded-[var(--radius-md)] bg-[var(--surface-muted)] p-4"><p className="text-xs text-[var(--text-tertiary)]">Value</p><p className="mt-2 text-lg font-bold">{money(selected.value_cents, selected.currency)}</p></div><div className="rounded-[var(--radius-md)] bg-[var(--surface-muted)] p-4"><p className="text-xs text-[var(--text-tertiary)]">Probability</p><p className="mt-2 text-lg font-bold">{selected.probability}%</p></div><div className="rounded-[var(--radius-md)] bg-[var(--surface-muted)] p-4"><p className="text-xs text-[var(--text-tertiary)]">ICP score</p><p className="mt-2 text-lg font-bold">{selectedAccount?.icp_score ?? 0}</p></div><div className="rounded-[var(--radius-md)] bg-[var(--surface-muted)] p-4"><p className="text-xs text-[var(--text-tertiary)]">Contacts</p><p className="mt-2 text-lg font-bold">{selectedContacts.length}</p></div></div><div><p className="text-xs font-semibold uppercase tracking-wide text-[var(--text-tertiary)]">Contacts</p><div className="mt-3 grid gap-3 md:grid-cols-2">{selectedContacts.length ? selectedContacts.map((contact) => <div key={contact.id} className="flex items-center gap-3 rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4"><Avatar name={contact.full_name} /><div className="min-w-0 flex-1"><p className="text-sm font-semibold">{contact.full_name}</p><p className="mt-1 text-xs text-[var(--text-secondary)]">{contact.job_title || "Role not set"} · {contact.email || "No email"}</p></div><Badge tone={contact.verification_status === "verified" ? "success" : "warning"}>{contact.verification_status}</Badge></div>) : <p className="text-sm text-[var(--text-secondary)]">No contacts linked to this account.</p>}</div></div></div></Card>
          <Card><CardHeader title="Revenue activity" description="Internal actions and evidence; no external action is implied." /><div className="divide-y divide-[var(--border-subtle)] px-5">{selectedActivities.length ? selectedActivities.slice(0, 8).map((activity) => <div key={activity.id} className="py-4"><div className="flex items-center justify-between gap-3"><p className="text-sm font-semibold">{activity.subject || humanizeAction(activity.activity_type)}</p><Badge>{formatRelativeTime(activity.created_at)}</Badge></div><p className="mt-1 text-xs leading-5 text-[var(--text-secondary)]">{activity.summary || "No summary"}</p><p className="mt-2 text-[10px] uppercase tracking-wide text-[var(--text-tertiary)]">{activity.channel} · {activity.actor_type}</p></div>) : <p className="py-5 text-sm text-[var(--text-secondary)]">No activity recorded yet.</p>}</div></Card>
        </div> : null}

        {showWork && selected ? <Card><CardHeader title={`Create ${label(showWork)}`} description="This creates an internal governed record only. It does not send, publish, call or book externally." /><form onSubmit={createSalesWork} className="grid gap-4 p-5 md:grid-cols-2 xl:grid-cols-4"><label className="text-xs font-semibold md:col-span-2">Title / purpose<Input className="mt-2" value={workForm.title} onChange={(event) => setWorkForm((current) => ({ ...current, title: event.target.value }))} required /></label>{showWork === "proposal" ? <label className="text-xs font-semibold">Value<Input className="mt-2" type="number" min="0" value={workForm.value} onChange={(event) => setWorkForm((current) => ({ ...current, value: event.target.value }))} /></label> : null}{["followup", "meeting"].includes(showWork) ? <label className="text-xs font-semibold">Date / time<Input className="mt-2" type="datetime-local" value={workForm.when} onChange={(event) => setWorkForm((current) => ({ ...current, when: event.target.value }))} /></label> : null}<label className="text-xs font-semibold md:col-span-2 xl:col-span-4">Detail<textarea className={`${selectClass} mt-2 h-24 py-3`} value={workForm.detail} onChange={(event) => setWorkForm((current) => ({ ...current, detail: event.target.value }))} /></label><div className="flex gap-2 md:col-span-2 xl:col-span-4"><Button type="submit" disabled={actingId === showWork}>Create record</Button><Button variant="secondary" onClick={() => setShowWork(null)}>Cancel</Button></div></form></Card> : null}
      </> : null}

      {tab === "accounts" ? <Card><CardHeader title="Company accounts" description="Canonical account records with contacts, opportunities and open pipeline value." action={<Badge>{accounts.length} accounts</Badge>} />{accounts.length ? <div className="overflow-x-auto"><table className="min-w-[920px] w-full text-left text-sm"><thead className="bg-[var(--surface-muted)] text-xs uppercase tracking-wide text-[var(--text-tertiary)]"><tr><th className="px-5 py-3">Account</th><th className="px-5 py-3">Industry / market</th><th className="px-5 py-3">ICP</th><th className="px-5 py-3">Contacts</th><th className="px-5 py-3">Opportunities</th><th className="px-5 py-3">Open pipeline</th><th className="px-5 py-3">Status</th></tr></thead><tbody className="divide-y divide-[var(--border-subtle)]">{accounts.map((account) => <tr key={account.id}><td className="px-5 py-4"><p className="font-semibold">{account.name}</p><p className="mt-1 text-xs text-[var(--text-secondary)]">{account.domain || "No domain"}</p></td><td className="px-5 py-4"><p>{account.industry || "Not set"}</p><p className="mt-1 text-xs text-[var(--text-secondary)]">{account.country || "Not set"}</p></td><td className="px-5 py-4"><Badge tone="brand">{account.icp_score}</Badge></td><td className="px-5 py-4">{account.contact_count}</td><td className="px-5 py-4">{account.opportunity_count}</td><td className="px-5 py-4 font-semibold">{money(account.open_pipeline_cents)}</td><td className="px-5 py-4"><Badge tone={stageTone(account.lifecycle_status)}>{label(account.lifecycle_status)}</Badge></td></tr>)}</tbody></table></div> : <div className="p-5"><EmptyState icon={<Buildings size={32} />} title="No accounts" description="Create an account or promote a qualified lead." /></div>}</Card> : null}

      {tab === "sales-work" ? <div className="grid gap-6 xl:grid-cols-2">
        <Card><CardHeader title="Follow-ups" description="Scheduled internal work; no message is sent automatically." /><div className="divide-y divide-[var(--border-subtle)] px-5">{followups.length ? followups.map((item) => <div key={item.id} className="flex items-start justify-between gap-4 py-4"><div><div className="flex flex-wrap items-center gap-2"><p className="text-sm font-semibold">{item.purpose}</p><Badge tone={stageTone(item.status)}>{label(item.status)}</Badge></div><p className="mt-1 text-xs text-[var(--text-secondary)]">{item.account_name || "No account"} · {new Date(item.scheduled_at).toLocaleString()}</p></div>{item.status !== "completed" && item.status !== "cancelled" ? <Button size="sm" variant="secondary" disabled={!canManage || actingId === item.id} onClick={() => void updateFollowup(item)}>Complete</Button> : null}</div>) : <p className="py-5 text-sm text-[var(--text-secondary)]">No follow-ups recorded.</p>}</div></Card>
        <Card><CardHeader title="Meetings" description="Meeting records and preparation briefs; no external calendar booking." /><div className="divide-y divide-[var(--border-subtle)] px-5">{meetings.length ? meetings.map((item) => <div key={item.id} className="py-4"><div className="flex items-center justify-between gap-3"><p className="text-sm font-semibold">{item.title}</p><Badge tone={stageTone(item.status)}>{label(item.status)}</Badge></div><p className="mt-1 text-xs text-[var(--text-secondary)]">{item.account_name || "No account"} · {new Date(item.starts_at).toLocaleString()}</p><p className="mt-2 text-xs leading-5 text-[var(--text-secondary)]">{item.prep_brief || item.agenda || "Preparation pending."}</p></div>) : <p className="py-5 text-sm text-[var(--text-secondary)]">No meetings recorded.</p>}</div></Card>
        <Card><CardHeader title="Proposals" description="Draft-to-approval lifecycle with owner approval before commercial commitment." /><div className="divide-y divide-[var(--border-subtle)] px-5">{proposals.length ? proposals.map((item) => { const approval = item.approval_request_id ? approvalById[item.approval_request_id] : null; return <div key={item.id} className="py-4"><div className="flex flex-wrap items-start justify-between gap-3"><div><p className="text-sm font-semibold">{item.proposal_number} · {item.title}</p><p className="mt-1 text-xs text-[var(--text-secondary)]">{item.account_name} · {money(item.value_cents, item.currency)}</p></div><Badge tone={stageTone(item.status)}>{label(item.status)}</Badge></div>{approval ? <p className="mt-2 text-xs">Approval: <Badge tone={stageTone(approval.status)}>{approval.status}</Badge></p> : null}<div className="mt-3 flex flex-wrap gap-2">{item.status === "draft" ? <Button size="sm" variant="secondary" disabled={!canManage || actingId === item.id} onClick={() => void updateProposal(item, "review")}>Request approval</Button> : null}{item.status === "review" && approval?.status === "approved" ? <Button size="sm" disabled={!canManage || actingId === item.id} onClick={() => void updateProposal(item, "approved")}>Mark approved</Button> : null}{item.status === "approved" ? <Button size="sm" variant="secondary" disabled={!canManage || actingId === item.id} onClick={() => void updateProposal(item, "sent")}>Mark sent</Button> : null}{item.status === "sent" ? <Button size="sm" disabled={!canManage || actingId === item.id} onClick={() => void updateProposal(item, "accepted")}>Mark accepted</Button> : null}</div></div>; }) : <p className="py-5 text-sm text-[var(--text-secondary)]">No proposals recorded.</p>}</div></Card>
        <Card><CardHeader title="AI → human sales handoffs" description="High-value negotiation and commitment boundaries." /><div className="divide-y divide-[var(--border-subtle)] px-5">{handoffs.length ? handoffs.map((item) => <div key={item.id} className="py-4"><div className="flex items-center justify-between gap-3"><p className="text-sm font-semibold">{item.title}</p><Badge tone={item.priority === "P1" ? "danger" : "warning"}>{item.priority}</Badge></div><p className="mt-2 text-xs leading-5 text-[var(--text-secondary)]">{item.summary || item.reason}</p><p className="mt-2 text-xs font-semibold">Required: {item.required_action || "Human review"}</p><Badge className="mt-2">{label(item.status)}</Badge></div>) : <p className="py-5 text-sm text-[var(--text-secondary)]">No revenue handoffs recorded.</p>}</div></Card>
      </div> : null}

      <Notice tone="warning" icon={<WarningCircle size={19} />} title="External sales actions remain disabled">“Mark sent” and follow-up completion update internal governed state only. This sprint does not send email, WhatsApp, calls, calendar invites, signatures or external CRM writes.</Notice>
    </div>
  );
}
