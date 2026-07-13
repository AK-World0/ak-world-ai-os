"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { useParams } from "next/navigation";
import { ArrowRight } from "@phosphor-icons/react/ArrowRight";
import { ChartLineUp } from "@phosphor-icons/react/ChartLineUp";
import { CheckCircle } from "@phosphor-icons/react/CheckCircle";
import { GlobeHemisphereWest } from "@phosphor-icons/react/GlobeHemisphereWest";
import { Lightbulb } from "@phosphor-icons/react/Lightbulb";
import { Plus } from "@phosphor-icons/react/Plus";
import { Target } from "@phosphor-icons/react/Target";
import { WarningCircle } from "@phosphor-icons/react/WarningCircle";
import { Badge, Button, Card, CardHeader, EmptyState, Input, KpiCard, Notice, PageHeader, Progress, Skeleton } from "@ak-world/ui";
import { useAuth } from "../../../../../../components/auth/auth-provider";
import { apiFetch, formatRelativeTime } from "../../../../../../lib/api-client";
import type { RevenueLeadRead, RevenueOverview, RevenueSignalRead } from "../../../../../../lib/api-types";

const selectClass = "h-10 w-full rounded-[var(--radius-md)] border border-[var(--border-subtle)] bg-[var(--surface-card)] px-3 text-sm outline-none focus:border-[var(--ak-brand-500)]";

function money(cents: number): string {
  return new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 0 }).format(cents / 100);
}

function tone(status: string) {
  if (status === "converted") return "success" as const;
  if (status === "dismissed") return "neutral" as const;
  if (status === "reviewed") return "info" as const;
  return "warning" as const;
}

export default function RevenueIntelligencePage() {
  const params = useParams<{ workspace: string }>();
  const workspace = params.workspace ?? "ak-world";
  const { hasPermission } = useAuth();
  const canManage = hasPermission("revenue.manage");
  const [overview, setOverview] = useState<RevenueOverview | null>(null);
  const [signals, setSignals] = useState<RevenueSignalRead[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actingId, setActingId] = useState<string | null>(null);
  const [showCreate, setShowCreate] = useState(false);
  const [convertId, setConvertId] = useState<string | null>(null);
  const [form, setForm] = useState({ title: "", market: "United States", signal_type: "growth_signal", summary: "", score: "80", confidence: "75" });
  const [convertForm, setConvertForm] = useState({ company_name: "", domain: "", country: "United States", industry: "" });

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [nextOverview, nextSignals] = await Promise.all([
        apiFetch<RevenueOverview>(`/api/backend/api/v1/workspaces/${workspace}/revenue/overview`),
        apiFetch<RevenueSignalRead[]>(`/api/backend/api/v1/workspaces/${workspace}/revenue/signals`)
      ]);
      setOverview(nextOverview);
      setSignals(nextSignals);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to load Revenue Intelligence.");
    } finally {
      setLoading(false);
    }
  }, [workspace]);

  useEffect(() => { void load(); }, [load]);

  const markets = useMemo(() => Object.entries(overview?.market_counts ?? {}).sort((a, b) => b[1] - a[1]), [overview]);

  async function createSignal(event: React.FormEvent) {
    event.preventDefault();
    setActingId("create");
    setError(null);
    try {
      const created = await apiFetch<RevenueSignalRead>(`/api/backend/api/v1/workspaces/${workspace}/revenue/signals`, {
        method: "POST",
        body: JSON.stringify({
          signal_key: `signal-${Date.now()}`,
          title: form.title,
          market: form.market,
          signal_type: form.signal_type,
          summary: form.summary,
          score: Number(form.score),
          confidence: Number(form.confidence),
          source_label: "AK World analyst input",
          evidence: [{ type: "manual", verified: false }],
          status: "new"
        })
      });
      setSignals((current) => [created, ...current]);
      setForm({ title: "", market: "United States", signal_type: "growth_signal", summary: "", score: "80", confidence: "75" });
      setShowCreate(false);
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to create signal.");
    } finally {
      setActingId(null);
    }
  }

  async function updateSignal(signal: RevenueSignalRead, status: "reviewed" | "dismissed") {
    setActingId(signal.id);
    try {
      const updated = await apiFetch<RevenueSignalRead>(`/api/backend/api/v1/workspaces/${workspace}/revenue/signals/${signal.id}`, {
        method: "PATCH",
        body: JSON.stringify({ status })
      });
      setSignals((current) => current.map((item) => item.id === updated.id ? updated : item));
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to update signal.");
    } finally {
      setActingId(null);
    }
  }

  async function convertSignal(signal: RevenueSignalRead, event: React.FormEvent) {
    event.preventDefault();
    setActingId(signal.id);
    setError(null);
    try {
      const suffix = Date.now().toString().slice(-8);
      await apiFetch<RevenueLeadRead>(`/api/backend/api/v1/workspaces/${workspace}/revenue/signals/${signal.id}/convert`, {
        method: "POST",
        body: JSON.stringify({
          company_name: convertForm.company_name,
          domain: convertForm.domain || null,
          country: convertForm.country,
          industry: convertForm.industry,
          account_key: `acct-${suffix}`,
          lead_key: `lead-${suffix}`,
          owner_id: "lead-researcher-agent"
        })
      });
      setConvertId(null);
      setConvertForm({ company_name: "", domain: "", country: "United States", industry: "" });
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to convert signal to lead.");
    } finally {
      setActingId(null);
    }
  }

  if (loading) return <div className="space-y-6"><Skeleton className="h-28" /><div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">{Array.from({ length: 4 }).map((_, index) => <Skeleton key={index} className="h-36" />)}</div><Skeleton className="h-[560px]" /></div>;

  return (
    <div className="space-y-6">
      <PageHeader
        badges={<><Badge tone="brand">Module 08</Badge><Badge tone="success">Live Revenue OS</Badge><Badge>Tenant-scoped</Badge></>}
        title="Revenue Intelligence"
        description="Capture market signals, score evidence, review opportunities and convert approved intelligence into duplicate-controlled lead records."
        actions={<Button onClick={() => setShowCreate((value) => !value)} disabled={!canManage}><Plus size={16} /> Add signal</Button>}
      />

      {error ? <Notice tone="danger" icon={<WarningCircle size={19} />} title="Revenue Intelligence operation failed"><div className="flex items-center justify-between gap-3"><span>{error}</span><Button size="sm" variant="secondary" onClick={() => void load()}>Reload</Button></div></Notice> : null}
      {!canManage ? <Notice tone="warning" title="Read-only access">Your role can inspect revenue signals but cannot create, convert or dismiss them.</Notice> : null}

      {showCreate ? <Card><CardHeader title="Add evidence-backed signal" description="This creates a governed intelligence record. It does not scrape the web or contact any company." /><form onSubmit={createSignal} className="grid gap-4 p-5 md:grid-cols-2 xl:grid-cols-3"><label className="text-xs font-semibold xl:col-span-2">Signal title<Input className="mt-2" value={form.title} onChange={(event) => setForm((current) => ({ ...current, title: event.target.value }))} required /></label><label className="text-xs font-semibold">Market<Input className="mt-2" value={form.market} onChange={(event) => setForm((current) => ({ ...current, market: event.target.value }))} required /></label><label className="text-xs font-semibold">Signal type<select className={`${selectClass} mt-2`} value={form.signal_type} onChange={(event) => setForm((current) => ({ ...current, signal_type: event.target.value }))}><option value="growth_signal">Growth signal</option><option value="technology_adoption">Technology adoption</option><option value="performance_gap">Performance gap</option><option value="hiring_signal">Hiring signal</option></select></label><label className="text-xs font-semibold">Score<Input className="mt-2" type="number" min="0" max="100" value={form.score} onChange={(event) => setForm((current) => ({ ...current, score: event.target.value }))} /></label><label className="text-xs font-semibold">Confidence<Input className="mt-2" type="number" min="0" max="100" value={form.confidence} onChange={(event) => setForm((current) => ({ ...current, confidence: event.target.value }))} /></label><label className="text-xs font-semibold md:col-span-2 xl:col-span-3">Summary<textarea className={`${selectClass} mt-2 h-24 py-3`} value={form.summary} onChange={(event) => setForm((current) => ({ ...current, summary: event.target.value }))} required /></label><div className="flex gap-2 md:col-span-2 xl:col-span-3"><Button type="submit" disabled={actingId === "create"}>{actingId === "create" ? "Saving..." : "Save signal"}</Button><Button variant="secondary" onClick={() => setShowCreate(false)}>Cancel</Button></div></form></Card> : null}

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard label="New signals" value={String(overview?.signals_new ?? 0)} change="Awaiting review" icon={<Lightbulb size={20} weight="duotone" />} />
        <KpiCard label="Qualified leads" value={String(overview?.leads_qualified ?? 0)} change={`${overview?.leads_human_review ?? 0} need human review`} icon={<Target size={20} weight="duotone" />} />
        <KpiCard label="Open pipeline" value={money(overview?.pipeline_value_cents ?? 0)} change={`${overview?.opportunities_open ?? 0} opportunities`} icon={<ChartLineUp size={20} weight="duotone" />} />
        <KpiCard label="Weighted pipeline" value={money(overview?.weighted_pipeline_cents ?? 0)} change="Probability adjusted" icon={<GlobeHemisphereWest size={20} weight="duotone" />} />
      </div>

      <div className="grid gap-6 2xl:grid-cols-[1.5fr_.75fr]">
        <Card>
          <CardHeader title="Opportunity signal board" description="Persistent market signals with evidence, confidence, status and controlled lead conversion." action={<Badge tone="info">{signals.length} signals</Badge>} />
          {signals.length ? <div className="divide-y divide-[var(--border-subtle)]">{signals.map((signal) => <div key={signal.id} className="p-5"><div className="flex flex-col gap-4 xl:flex-row xl:items-start xl:justify-between"><div className="min-w-0"><div className="flex flex-wrap items-center gap-2"><Badge tone={tone(signal.status)}>{signal.status.replaceAll("_", " ")}</Badge><Badge>{signal.market || "Unspecified market"}</Badge><Badge tone="brand">Score {signal.score}</Badge></div><h3 className="mt-3 text-base font-bold">{signal.title}</h3><p className="mt-2 text-sm leading-6 text-[var(--text-secondary)]">{signal.summary || "No summary recorded."}</p><div className="mt-3 grid gap-3 sm:grid-cols-2"><Progress value={signal.score} label="Opportunity score" /><Progress value={signal.confidence} label="Confidence" /></div><p className="mt-3 text-xs text-[var(--text-tertiary)]">Source: {signal.source_label || "Not recorded"} · Detected {formatRelativeTime(signal.detected_at)}</p></div><div className="flex shrink-0 flex-wrap gap-2">{signal.status === "new" ? <Button size="sm" variant="secondary" disabled={!canManage || actingId === signal.id} onClick={() => void updateSignal(signal, "reviewed")}><CheckCircle size={15} /> Mark reviewed</Button> : null}{signal.status !== "converted" && signal.status !== "dismissed" ? <Button size="sm" disabled={!canManage || actingId === signal.id} onClick={() => { setConvertId(signal.id); setConvertForm((current) => ({ ...current, company_name: current.company_name || signal.title.split(" ").slice(0, 3).join(" "), country: signal.market || current.country })); }}><ArrowRight size={15} /> Convert to lead</Button> : null}{signal.status !== "converted" && signal.status !== "dismissed" ? <Button size="sm" variant="ghost" disabled={!canManage || actingId === signal.id} onClick={() => void updateSignal(signal, "dismissed")}>Dismiss</Button> : null}</div></div>{convertId === signal.id ? <form onSubmit={(event) => void convertSignal(signal, event)} className="mt-4 grid gap-3 rounded-[var(--radius-md)] bg-[var(--surface-muted)] p-4 md:grid-cols-2"><label className="text-xs font-semibold">Company name<Input className="mt-2" value={convertForm.company_name} onChange={(event) => setConvertForm((current) => ({ ...current, company_name: event.target.value }))} required /></label><label className="text-xs font-semibold">Domain<Input className="mt-2" value={convertForm.domain} onChange={(event) => setConvertForm((current) => ({ ...current, domain: event.target.value }))} placeholder="company.com" /></label><label className="text-xs font-semibold">Country<Input className="mt-2" value={convertForm.country} onChange={(event) => setConvertForm((current) => ({ ...current, country: event.target.value }))} /></label><label className="text-xs font-semibold">Industry<Input className="mt-2" value={convertForm.industry} onChange={(event) => setConvertForm((current) => ({ ...current, industry: event.target.value }))} /></label><div className="flex gap-2 md:col-span-2"><Button type="submit" size="sm" disabled={actingId === signal.id}>Create account + lead</Button><Button size="sm" variant="secondary" onClick={() => setConvertId(null)}>Cancel</Button></div></form> : null}</div>)}</div> : <div className="p-5"><EmptyState icon={<Lightbulb size={32} />} title="No revenue signals yet" description="Add the first governed signal or connect a research workflow later." /></div>}
        </Card>

        <div className="space-y-6">
          <Card><CardHeader title="Markets in lead flow" description="Live lead distribution from tenant data." /><div className="space-y-4 p-5">{markets.length ? markets.map(([market, count]) => <div key={market}><div className="flex items-center justify-between text-xs"><span className="font-semibold">{market}</span><span>{count}</span></div><Progress className="mt-2" value={Math.min(100, count * 20)} /></div>) : <p className="text-sm text-[var(--text-secondary)]">No lead markets recorded yet.</p>}</div></Card>
          <Notice tone="info" title="Controlled intelligence boundary">This workspace stores analyst signals and evidence. It does not perform live web research, scraping, outreach or external writes in this sprint.</Notice>
        </div>
      </div>
    </div>
  );
}
