"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { useParams } from "next/navigation";
import { ArrowRight } from "@phosphor-icons/react/ArrowRight";
import { MagnifyingGlass } from "@phosphor-icons/react/MagnifyingGlass";
import { Plus } from "@phosphor-icons/react/Plus";
import { Target } from "@phosphor-icons/react/Target";
import { WarningCircle } from "@phosphor-icons/react/WarningCircle";
import { Badge, Button, Card, CardHeader, EmptyState, Input, Notice, PageHeader, Progress, Skeleton } from "@ak-world/ui";
import { useAuth } from "../../../../../../components/auth/auth-provider";
import { apiFetch } from "../../../../../../lib/api-client";
import type { RevenueLeadRead, RevenueLeadStatus, RevenueOpportunityRead, RevenueOverview } from "../../../../../../lib/api-types";

const selectClass = "h-10 w-full rounded-[var(--radius-md)] border border-[var(--border-subtle)] bg-[var(--surface-card)] px-3 text-sm outline-none focus:border-[var(--ak-brand-500)]";
const stages: RevenueLeadStatus[] = ["discovered", "researching", "enriched", "qualified", "human_review", "converted"];
const dashboardStatuses: RevenueLeadStatus[] = [...stages, "rejected"];

function stageLabel(value: string): string {
  return value.replaceAll("_", " ").replace(/\b\w/g, (letter) => letter.toUpperCase());
}

function statusTone(value: string) {
  if (value === "qualified" || value === "converted") return "success" as const;
  if (value === "human_review") return "warning" as const;
  if (value === "rejected") return "danger" as const;
  if (value === "enriched") return "brand" as const;
  if (value === "researching") return "info" as const;
  return "neutral" as const;
}

function nextStage(value: RevenueLeadStatus): RevenueLeadStatus | null {
  const index = stages.indexOf(value);
  return index >= 0 && index < stages.length - 2 ? stages[index + 1] : null;
}

export default function LeadGenerationPage() {
  const params = useParams<{ workspace: string }>();
  const workspace = params.workspace ?? "ak-world";
  const { hasPermission } = useAuth();
  const canManage = hasPermission("revenue.manage");
  const [overview, setOverview] = useState<RevenueOverview | null>(null);
  const [leads, setLeads] = useState<RevenueLeadRead[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState("all");
  const [showCreate, setShowCreate] = useState(false);
  const [promoteId, setPromoteId] = useState<string | null>(null);
  const [actingId, setActingId] = useState<string | null>(null);
  const [form, setForm] = useState({ company_name: "", domain: "", market: "United States", source: "manual", fit_score: "75", signal: "" });
  const [promoteForm, setPromoteForm] = useState({ opportunity_name: "", value: "10000", scope: "Website, SEO" });

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [nextOverview, nextLeads] = await Promise.all([
        apiFetch<RevenueOverview>(`/api/backend/api/v1/workspaces/${workspace}/revenue/overview`),
        apiFetch<RevenueLeadRead[]>(`/api/backend/api/v1/workspaces/${workspace}/revenue/leads`)
      ]);
      setOverview(nextOverview);
      setLeads(nextLeads);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to load Lead Generation.");
    } finally {
      setLoading(false);
    }
  }, [workspace]);

  useEffect(() => { void load(); }, [load]);

  const filtered = useMemo(() => {
    const normalized = query.trim().toLowerCase();
    return leads.filter((lead) => {
      const matchesFilter = filter === "all" || lead.status === filter;
      const matchesQuery = !normalized || [lead.company_name, lead.domain ?? "", lead.market, lead.source, ...lead.buying_signals].join(" ").toLowerCase().includes(normalized);
      return matchesFilter && matchesQuery;
    });
  }, [filter, leads, query]);

  const totalLeads = overview?.leads_total ?? leads.length;
  const qualifiedLeads = overview?.leads_qualified ?? leads.filter((lead) => ["qualified", "human_review", "converted"].includes(lead.status)).length;
  const reviewQueue = overview?.leads_human_review ?? leads.filter((lead) => lead.status === "human_review").length;
  const qualificationRate = totalLeads ? Math.round((qualifiedLeads / totalLeads) * 100) : 0;
  const statusCounts = dashboardStatuses.map((status) => ({ status, count: overview?.lead_status_counts[status] ?? leads.filter((lead) => lead.status === status).length }));
  const maxStatusCount = Math.max(1, ...statusCounts.map((item) => item.count));
  const marketCounts = Object.entries(overview?.market_counts ?? {}).sort((left, right) => right[1] - left[1]).slice(0, 5);
  const maxMarketCount = Math.max(1, ...marketCounts.map(([, count]) => count));
  const sourceCounts = Object.entries(leads.reduce<Record<string, number>>((result, lead) => {
    const source = stageLabel(lead.source || "unknown");
    result[source] = (result[source] ?? 0) + 1;
    return result;
  }, {})).sort((left, right) => right[1] - left[1]).slice(0, 5);
  const maxSourceCount = Math.max(1, ...sourceCounts.map(([, count]) => count));
  const recentLeads = [...leads].sort((left, right) => new Date(right.updated_at).getTime() - new Date(left.updated_at).getTime()).slice(0, 6);

  async function createLead(event: React.FormEvent) {
    event.preventDefault();
    setActingId("create");
    setError(null);
    try {
      const suffix = Date.now().toString().slice(-8);
      await apiFetch<RevenueLeadRead>(`/api/backend/api/v1/workspaces/${workspace}/revenue/leads`, {
        method: "POST",
        body: JSON.stringify({
          lead_key: `lead-${suffix}`,
          company_name: form.company_name,
          domain: form.domain || null,
          market: form.market,
          source: form.source,
          status: "discovered",
          fit_score: Number(form.fit_score),
          confidence: Math.max(50, Number(form.fit_score) - 8),
          buying_signals: form.signal ? [form.signal] : [],
          qualification_summary: "New lead awaiting evidence-backed qualification.",
          qualification_evidence: [],
          owner_type: "agent",
          owner_id: "lead-researcher-agent",
          next_action: "Research company and verify decision-maker"
        })
      });
      setForm({ company_name: "", domain: "", market: "United States", source: "manual", fit_score: "75", signal: "" });
      setShowCreate(false);
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to create lead.");
    } finally {
      setActingId(null);
    }
  }

  async function advance(lead: RevenueLeadRead) {
    const next = nextStage(lead.status);
    if (!next) return;
    setActingId(lead.id);
    try {
      await apiFetch<RevenueLeadRead>(`/api/backend/api/v1/workspaces/${workspace}/revenue/leads/${lead.id}`, {
        method: "PATCH",
        body: JSON.stringify({
          status: next,
          next_action: next === "qualified" ? "Human sales review" : next === "human_review" ? "Owner decision required" : "Continue evidence collection"
        })
      });
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to advance lead.");
    } finally {
      setActingId(null);
    }
  }

  async function promote(lead: RevenueLeadRead, event: React.FormEvent) {
    event.preventDefault();
    setActingId(lead.id);
    setError(null);
    try {
      const suffix = Date.now().toString().slice(-8);
      await apiFetch<RevenueOpportunityRead>(`/api/backend/api/v1/workspaces/${workspace}/revenue/leads/${lead.id}/promote`, {
        method: "POST",
        body: JSON.stringify({
          opportunity_key: `opp-${suffix}`,
          opportunity_name: promoteForm.opportunity_name,
          value_cents: Math.round(Number(promoteForm.value) * 100),
          currency: "USD",
          probability: 35,
          service_scope: promoteForm.scope.split(",").map((item) => item.trim()).filter(Boolean),
          owner_type: "human",
          next_action: "Discovery call and human commercial review"
        })
      });
      setPromoteId(null);
      setPromoteForm({ opportunity_name: "", value: "10000", scope: "Website, SEO" });
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to promote lead.");
    } finally {
      setActingId(null);
    }
  }

  if (loading) return <div className="space-y-6"><Skeleton className="h-28" /><div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">{Array.from({ length: 4 }).map((_, index) => <Skeleton key={index} className="h-36" />)}</div><Skeleton className="h-[620px]" /></div>;

  return (
    <div className="ak-tail-leads space-y-6">
      <PageHeader
        badges={<><Badge tone="brand">Module 09</Badge><Badge tone="success">Persistent lead flow</Badge><Badge>Duplicate controlled</Badge></>}
        title="Lead Generation"
        description="Discover, research, enrich and qualify accounts with evidence and duplicate controls before a governed CRM handoff."
        actions={<Button onClick={() => setShowCreate((value) => !value)} disabled={!canManage}><Plus size={16} /> Add lead</Button>}
      />

      {error ? <Notice tone="danger" icon={<WarningCircle size={19} />} title="Lead operation failed"><div className="flex items-center justify-between gap-3"><span>{error}</span><Button size="sm" variant="secondary" onClick={() => void load()}>Reload</Button></div></Notice> : null}
      {!canManage ? <Notice tone="warning" title="Read-only access">Your role can inspect leads but cannot create, qualify or promote them.</Notice> : null}

      {showCreate ? <Card><CardHeader title="Create governed lead" description="Exact account/domain duplicates are rejected before a record enters the pipeline." /><form onSubmit={createLead} className="grid gap-4 p-5 md:grid-cols-2 xl:grid-cols-3"><label className="text-xs font-semibold">Company name<Input className="mt-2" value={form.company_name} onChange={(event) => setForm((current) => ({ ...current, company_name: event.target.value }))} required /></label><label className="text-xs font-semibold">Domain<Input className="mt-2" value={form.domain} onChange={(event) => setForm((current) => ({ ...current, domain: event.target.value }))} placeholder="company.com" /></label><label className="text-xs font-semibold">Market<Input className="mt-2" value={form.market} onChange={(event) => setForm((current) => ({ ...current, market: event.target.value }))} required /></label><label className="text-xs font-semibold">Source<select className={`${selectClass} mt-2`} value={form.source} onChange={(event) => setForm((current) => ({ ...current, source: event.target.value }))}><option value="manual">Manual</option><option value="market_research">Market research</option><option value="opportunity_signal">Opportunity signal</option><option value="import">Import</option></select></label><label className="text-xs font-semibold">Initial fit score<Input className="mt-2" type="number" min="0" max="100" value={form.fit_score} onChange={(event) => setForm((current) => ({ ...current, fit_score: event.target.value }))} /></label><label className="text-xs font-semibold">Buying signal<Input className="mt-2" value={form.signal} onChange={(event) => setForm((current) => ({ ...current, signal: event.target.value }))} placeholder="Hiring, growth, conversion gap..." /></label><div className="flex gap-2 md:col-span-2 xl:col-span-3"><Button type="submit" disabled={actingId === "create"}>{actingId === "create" ? "Creating..." : "Create lead"}</Button><Button variant="secondary" onClick={() => setShowCreate(false)}>Cancel</Button></div></form></Card> : null}

      <section className="ak-tail-leads-metrics" aria-label="Lead generation overview">
        <article><strong>{totalLeads}</strong><div><span>Total Leads</span><Badge tone="brand">Persistent</Badge></div></article>
        <article><strong>{qualifiedLeads}</strong><div><span>Qualified Leads</span><Badge tone="success">{qualificationRate}% rate</Badge></div></article>
        <article><strong>{reviewQueue}</strong><div><span>Human Review</span><Badge tone={reviewQueue ? "warning" : "neutral"}>Owner queue</Badge></div></article>
        <article><strong>{overview?.opportunities_open ?? 0}</strong><div><span>CRM Opportunities</span><Badge tone="info">Promoted</Badge></div></article>
      </section>

      <section className="ak-tail-leads-dashboard-grid">
        <article className="ak-tail-leads-panel ak-tail-leads-statistics">
          <header><div><h2>Lead Statistics</h2><p>Live qualification distribution across the governed lead pipeline</p></div><Badge>{totalLeads} total</Badge></header>
          <div className="ak-tail-leads-stat-summary">
            <div><strong>{qualifiedLeads}</strong><span>Qualified</span></div>
            <div><strong>{reviewQueue}</strong><span>Human review</span></div>
            <div><strong>{overview?.duplicate_blocks ?? 0}</strong><span>Duplicates blocked</span></div>
          </div>
          <div className="ak-tail-leads-stage-chart">
            {statusCounts.map(({ status, count }) => <div key={status}><span>{stageLabel(status)}</span><div><i style={{ width: `${Math.max(count ? 8 : 0, Math.round((count / maxStatusCount) * 100))}%` }} /></div><strong>{count}</strong></div>)}
          </div>
        </article>

        <article className="ak-tail-leads-panel ak-tail-leads-conversion">
          <header><div><h2>Qualification Rate</h2><p>Evidence-backed leads ready for human review or CRM handoff</p></div></header>
          <div className="ak-tail-leads-ring" style={{ background: `conic-gradient(var(--ak-brand-500) ${qualificationRate * 3.6}deg, var(--surface-muted) 0deg)` }}>
            <div><strong>{qualificationRate}%</strong><span>qualified</span></div>
          </div>
          <div className="ak-tail-leads-conversion-list">
            <div><span>Total lead records</span><strong>{totalLeads}</strong></div>
            <div><span>Qualified or beyond</span><strong>{qualifiedLeads}</strong></div>
            <div><span>Open CRM opportunities</span><strong>{overview?.opportunities_open ?? 0}</strong></div>
          </div>
        </article>
      </section>

      <section className="ak-tail-leads-dashboard-grid ak-tail-leads-secondary-grid">
        <article className="ak-tail-leads-panel ak-tail-leads-breakdown">
          <header><div><h2>Leads by Market</h2><p>Current geographic mix from live tenant-scoped lead records</p></div></header>
          <div className="ak-tail-leads-breakdown-list">
            {marketCounts.length ? marketCounts.map(([market, count]) => <div key={market}><div><strong>{market}</strong><span>{count} lead{count === 1 ? "" : "s"}</span></div><div><i style={{ width: `${Math.max(8, Math.round((count / maxMarketCount) * 100))}%` }} /></div></div>) : <p>No market data yet.</p>}
          </div>
        </article>

        <article className="ak-tail-leads-panel ak-tail-leads-breakdown">
          <header><div><h2>Lead Sources</h2><p>Source mix without automatic scraping or external outreach</p></div></header>
          <div className="ak-tail-leads-breakdown-list">
            {sourceCounts.length ? sourceCounts.map(([source, count]) => <div key={source}><div><strong>{source}</strong><span>{count} lead{count === 1 ? "" : "s"}</span></div><div><i style={{ width: `${Math.max(8, Math.round((count / maxSourceCount) * 100))}%` }} /></div></div>) : <p>No source data yet.</p>}
          </div>
        </article>
      </section>

      <article className="ak-tail-leads-panel ak-tail-leads-recent">
        <header><div><h2>Recent Leads</h2><p>Real lead records with qualification status, fit score and governed next action</p></div><Badge tone="info">{recentLeads.length} shown</Badge></header>
        <div className="ak-tail-leads-table-wrap">
          {recentLeads.length ? <table><thead><tr><th>Company</th><th>Status</th><th>Market</th><th>Fit</th><th>Source</th><th>Next Action</th></tr></thead><tbody>{recentLeads.map((lead) => <tr key={lead.id}><td><strong>{lead.company_name}</strong><span>{lead.domain || "No domain"}</span></td><td><Badge tone={statusTone(lead.status)}>{stageLabel(lead.status)}</Badge></td><td>{lead.market || "Unknown"}</td><td><strong>{lead.fit_score}</strong><span>{lead.confidence}% evidence</span></td><td>{stageLabel(lead.source)}</td><td>{lead.next_action || "No next action assigned"}</td></tr>)}</tbody></table> : <p className="ak-tail-leads-empty-row">No lead records yet. Use Add lead to create the first governed record.</p>}
        </div>
      </article>

      <Card>
        <CardHeader title="Lead-generation operating pipeline" description="Every stage is persistent, auditable and separated from external outreach." action={<Badge tone="info">{leads.length} leads</Badge>} />
        <div className="grid gap-3 p-5 md:grid-cols-3 xl:grid-cols-6">{stages.map((stage, index) => <button type="button" key={stage} onClick={() => setFilter(stage)} className={`relative rounded-[var(--radius-md)] border p-4 text-left transition ${filter === stage ? "border-[var(--ak-brand-500)] bg-[var(--ak-brand-50)]" : "border-[var(--border-subtle)]"}`}><p className="text-[10px] font-semibold uppercase tracking-wide text-[var(--text-tertiary)]">Stage {index + 1}</p><p className="mt-2 text-sm font-semibold">{stageLabel(stage)}</p><Badge className="mt-3" tone={statusTone(stage)}>{overview?.lead_status_counts[stage] ?? 0}</Badge>{index < stages.length - 1 ? <ArrowRight size={15} className="absolute -right-5 top-1/2 z-10 hidden -translate-y-1/2 text-[var(--text-tertiary)] xl:block" /> : null}</button>)}</div>
      </Card>

      <Card>
        <div className="flex flex-col gap-3 border-b border-[var(--border-subtle)] p-4 lg:flex-row lg:items-center lg:justify-between"><div className="relative w-full lg:max-w-md"><MagnifyingGlass className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-[var(--text-tertiary)]" size={18} /><Input aria-label="Search leads" className="pl-10" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search company, market, domain or signal" /></div><div className="flex gap-2"><Button size="sm" variant={filter === "all" ? "primary" : "secondary"} onClick={() => setFilter("all")}>All</Button><Badge>{filtered.length} shown</Badge></div></div>
        {filtered.length ? <div className="divide-y divide-[var(--border-subtle)]">{filtered.map((lead) => <div key={lead.id} className="p-5"><div className="flex flex-col gap-4 xl:flex-row xl:items-start xl:justify-between"><div className="min-w-0 flex-1"><div className="flex flex-wrap items-center gap-2"><Badge tone={statusTone(lead.status)}>{stageLabel(lead.status)}</Badge><Badge tone="brand">Fit {lead.fit_score}</Badge><Badge>{lead.market || "Unknown market"}</Badge>{lead.duplicate_status !== "clear" ? <Badge tone="danger">Duplicate review</Badge> : <Badge tone="success">Duplicate clear</Badge>}</div><h3 className="mt-3 text-base font-bold">{lead.company_name}</h3><p className="mt-1 text-xs text-[var(--text-secondary)]">{lead.domain || "No domain"} · Source: {lead.source}</p><p className="mt-3 text-sm leading-6 text-[var(--text-secondary)]">{lead.qualification_summary || "Qualification summary pending."}</p><div className="mt-3 flex flex-wrap gap-2">{lead.buying_signals.length ? lead.buying_signals.map((signal) => <Badge key={signal} tone="info">{signal}</Badge>) : <Badge>No buying signals yet</Badge>}</div><div className="mt-4 grid gap-3 md:grid-cols-2"><Progress value={lead.fit_score} label="ICP / fit score" /><Progress value={lead.confidence} label="Evidence confidence" /></div><div className="mt-4 rounded-[var(--radius-sm)] bg-[var(--surface-muted)] p-3"><p className="text-[10px] font-semibold uppercase tracking-wide text-[var(--text-tertiary)]">Next action</p><p className="mt-1 text-sm font-medium">{lead.next_action || "No next action assigned"}</p></div></div><div className="flex shrink-0 flex-wrap gap-2">{nextStage(lead.status) ? <Button size="sm" variant="secondary" disabled={!canManage || actingId === lead.id} onClick={() => void advance(lead)}>Advance to {stageLabel(nextStage(lead.status) ?? "")}</Button> : null}{["qualified", "human_review"].includes(lead.status) ? <Button size="sm" disabled={!canManage || actingId === lead.id} onClick={() => { setPromoteId(lead.id); setPromoteForm((current) => ({ ...current, opportunity_name: `${lead.company_name} growth opportunity` })); }}>Promote to CRM</Button> : null}</div></div>{promoteId === lead.id ? <form onSubmit={(event) => void promote(lead, event)} className="mt-4 grid gap-3 rounded-[var(--radius-md)] bg-[var(--surface-muted)] p-4 md:grid-cols-3"><label className="text-xs font-semibold md:col-span-2">Opportunity name<Input className="mt-2" value={promoteForm.opportunity_name} onChange={(event) => setPromoteForm((current) => ({ ...current, opportunity_name: event.target.value }))} required /></label><label className="text-xs font-semibold">Value USD<Input className="mt-2" type="number" min="0" value={promoteForm.value} onChange={(event) => setPromoteForm((current) => ({ ...current, value: event.target.value }))} /></label><label className="text-xs font-semibold md:col-span-3">Service scope<Input className="mt-2" value={promoteForm.scope} onChange={(event) => setPromoteForm((current) => ({ ...current, scope: event.target.value }))} /></label><div className="flex gap-2 md:col-span-3"><Button type="submit" size="sm" disabled={actingId === lead.id}>Create CRM opportunity</Button><Button size="sm" variant="secondary" onClick={() => setPromoteId(null)}>Cancel</Button></div></form> : null}</div>)}</div> : <div className="p-5"><EmptyState icon={<Target size={32} />} title="No matching leads" description="Create a lead or adjust the current filters." /></div>}
      </Card>

      <Notice tone="info" title="No automatic outreach">Lead records, qualification and pipeline handoffs are live. Email, calls, WhatsApp, scraping and external CRM writes remain disabled.</Notice>
    </div>
  );
}
