"use client";

import { useCallback, useEffect, useState } from "react";
import { ArrowsClockwise } from "@phosphor-icons/react/ArrowsClockwise";
import { CheckCircle } from "@phosphor-icons/react/CheckCircle";
import { Database } from "@phosphor-icons/react/Database";
import { Flask } from "@phosphor-icons/react/Flask";
import { HardDrives } from "@phosphor-icons/react/HardDrives";
import { ShieldCheck } from "@phosphor-icons/react/ShieldCheck";
import { Sparkle } from "@phosphor-icons/react/Sparkle";
import { WarningCircle } from "@phosphor-icons/react/WarningCircle";
import { Badge, Button, Card, CardHeader, EmptyState, Input, Notice, Skeleton } from "@ak-world/ui";
import { apiFetch, formatRelativeTime } from "../../lib/api-client";
import type {
  CompanyBrainStatusRead,
  KnowledgeEvaluationCaseRead,
  KnowledgeEvaluationRunRead,
  KnowledgeSourceRead
} from "../../lib/api-types";

interface BrainQualityPanelProps {
  base: string;
  canManage: boolean;
  sources: KnowledgeSourceRead[];
}

const selectClass = "h-10 w-full rounded-[var(--radius-md)] border border-[var(--border-subtle)] bg-[var(--surface-card)] px-3 text-sm outline-none focus:border-[var(--ak-brand-500)]";

function percent(value: number): string {
  return `${Math.round(value * 100)}%`;
}

export function BrainQualityPanel({ base, canManage, sources }: BrainQualityPanelProps) {
  const [status, setStatus] = useState<CompanyBrainStatusRead | null>(null);
  const [cases, setCases] = useState<KnowledgeEvaluationCaseRead[]>([]);
  const [runs, setRuns] = useState<KnowledgeEvaluationRunRead[]>([]);
  const [loading, setLoading] = useState(true);
  const [acting, setActing] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [showCreate, setShowCreate] = useState(false);
  const [form, setForm] = useState({
    name: "",
    query: "",
    expected_source_id: "",
    expected_terms: "",
    role_code: "owner",
    top_k: 5
  });

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [statusData, caseData, runData] = await Promise.all([
        apiFetch<CompanyBrainStatusRead>(`${base}/status`),
        apiFetch<KnowledgeEvaluationCaseRead[]>(`${base}/evaluations/cases`),
        apiFetch<KnowledgeEvaluationRunRead[]>(`${base}/evaluations/runs`)
      ]);
      setStatus(statusData);
      setCases(caseData);
      setRuns(runData);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to load Company Brain quality controls.");
    } finally {
      setLoading(false);
    }
  }, [base]);

  useEffect(() => { void load(); }, [load]);

  async function createCase(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!canManage || !form.name.trim() || !form.query.trim() || !form.expected_terms.trim()) return;
    setActing("create-case");
    setError(null);
    try {
      const created = await apiFetch<KnowledgeEvaluationCaseRead>(`${base}/evaluations/cases`, {
        method: "POST",
        body: JSON.stringify({
          name: form.name,
          query: form.query,
          expected_source_id: form.expected_source_id || null,
          expected_document_id: null,
          expected_terms: form.expected_terms.split(",").map((item) => item.trim()).filter(Boolean),
          role_code: form.role_code,
          permission_codes: ["brain.retrieve"],
          top_k: form.top_k,
          enabled: true,
          metadata: { created_from: "company_brain_quality_ui" }
        })
      });
      setCases((current) => [created, ...current]);
      setForm({ name: "", query: "", expected_source_id: "", expected_terms: "", role_code: "owner", top_k: 5 });
      setShowCreate(false);
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to create the evaluation case.");
    } finally {
      setActing(null);
    }
  }

  async function runEvaluation() {
    if (!canManage) return;
    setActing("run-evaluation");
    setError(null);
    try {
      const run = await apiFetch<KnowledgeEvaluationRunRead>(`${base}/evaluations/run`, { method: "POST" });
      setRuns((current) => [run, ...current]);
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Retrieval evaluation failed safely.");
    } finally {
      setActing(null);
    }
  }

  if (loading) return <div className="grid gap-4 lg:grid-cols-3"><Skeleton className="h-48" /><Skeleton className="h-48" /><Skeleton className="h-48" /></div>;

  const latest = runs[0] ?? null;
  return (
    <div className="space-y-6">
      {error ? <Notice tone="danger" icon={<WarningCircle size={18} />} title="Quality control operation failed"><div className="flex items-center justify-between gap-3"><span>{error}</span><Button size="sm" variant="secondary" onClick={() => void load()}>Reload</Button></div></Notice> : null}

      <div className="grid gap-4 lg:grid-cols-3">
        <Card>
          <CardHeader title="Storage boundary" description="Provider-neutral private object storage" action={<HardDrives size={20} className="text-[var(--ak-brand-600)]" />} />
          <div className="space-y-3 p-5 text-xs">
            <div className="flex items-center justify-between"><span>Backend</span><Badge tone="info">{String(status?.storage.backend ?? "unknown")}</Badge></div>
            <div className="flex items-center justify-between"><span>Public access</span><Badge tone="success">Disabled</Badge></div>
            <div className="flex items-center justify-between"><span>Server-side encryption</span><Badge tone={status?.storage.server_side_encryption ? "success" : "neutral"}>{status?.storage.server_side_encryption ? "Enabled" : "Local filesystem"}</Badge></div>
            <p className="pt-2 text-[11px] leading-5 text-[var(--text-secondary)]">Local storage is active for development. The S3-compatible adapter is ready for staging without changing document records.</p>
          </div>
        </Card>
        <Card>
          <CardHeader title="Malware policy" description="Upload scan plus worker re-scan" action={<ShieldCheck size={20} className="text-[var(--success-text)]" />} />
          <div className="space-y-3 p-5 text-xs">
            <div className="flex items-center justify-between"><span>Scanner</span><Badge tone="success">{String(status?.malware.scanner ?? "unknown")}</Badge></div>
            <div className="flex items-center justify-between"><span>Upload scan</span><Badge tone="success">Required</Badge></div>
            <div className="flex items-center justify-between"><span>Worker re-scan</span><Badge tone="success">Required</Badge></div>
            <div className="flex items-center justify-between"><span>Fail closed</span><Badge tone={status?.malware.fail_closed ? "success" : "warning"}>{status?.malware.fail_closed ? "Yes" : "Development mode"}</Badge></div>
          </div>
        </Card>
        <Card>
          <CardHeader title="Retrieval & embeddings" description="Transparent retrieval with future vector adapter" action={<Sparkle size={20} className="text-[var(--ak-brand-600)]" />} />
          <div className="space-y-3 p-5 text-xs">
            <div className="flex items-center justify-between"><span>Method</span><Badge tone="brand">{status?.retrieval_method ?? "unknown"}</Badge></div>
            <div className="flex items-center justify-between"><span>Candidate limit</span><Badge>{status?.candidate_limit ?? 0}</Badge></div>
            <div className="flex items-center justify-between"><span>Embeddings</span><Badge tone={status?.embeddings.enabled ? "success" : "neutral"}>{status?.embeddings.enabled ? "Configured" : "Disabled"}</Badge></div>
            <p className="pt-2 text-[11px] leading-5 text-[var(--text-secondary)]">No billable external embedding call is active. Chunk schema and provider contract are ready for an approved later adapter.</p>
          </div>
        </Card>
      </div>

      <div className="grid gap-6 2xl:grid-cols-[1.25fr_.75fr]">
        <Card>
          <CardHeader
            title="Retrieval quality dataset"
            description="Repeatable test questions prevent silent retrieval regressions"
            action={<div className="flex gap-2"><Button size="sm" variant="secondary" onClick={() => setShowCreate((value) => !value)} disabled={!canManage}>Add case</Button><Button size="sm" onClick={() => void runEvaluation()} disabled={!canManage || !cases.length || acting === "run-evaluation"}><Flask size={15} /> {acting === "run-evaluation" ? "Running..." : "Run evaluation"}</Button></div>}
          />
          {showCreate ? <form onSubmit={createCase} className="grid gap-4 border-b border-[var(--border-subtle)] p-5 md:grid-cols-2">
            <label className="text-xs font-semibold">Case name<Input className="mt-2" value={form.name} onChange={(event) => setForm((current) => ({ ...current, name: event.target.value }))} required /></label>
            <label className="text-xs font-semibold">Expected source<select className={`${selectClass} mt-2`} value={form.expected_source_id} onChange={(event) => setForm((current) => ({ ...current, expected_source_id: event.target.value }))}><option value="">Any permitted source</option>{sources.filter((source) => source.status !== "archived").map((source) => <option key={source.id} value={source.id}>{source.name}</option>)}</select></label>
            <label className="text-xs font-semibold md:col-span-2">Question<textarea className="mt-2 min-h-24 w-full rounded-[var(--radius-md)] border border-[var(--border-subtle)] bg-[var(--surface-card)] p-3 text-sm outline-none focus:border-[var(--ak-brand-500)]" value={form.query} onChange={(event) => setForm((current) => ({ ...current, query: event.target.value }))} required /></label>
            <label className="text-xs font-semibold md:col-span-2">Expected terms, comma separated<Input className="mt-2" value={form.expected_terms} onChange={(event) => setForm((current) => ({ ...current, expected_terms: event.target.value }))} placeholder="owner approval, rollback" required /></label>
            <label className="text-xs font-semibold">Simulated role<select className={`${selectClass} mt-2`} value={form.role_code} onChange={(event) => setForm((current) => ({ ...current, role_code: event.target.value }))}>{["owner", "admin", "manager", "member", "viewer"].map((role) => <option key={role}>{role}</option>)}</select></label>
            <label className="text-xs font-semibold">Top K<select className={`${selectClass} mt-2`} value={form.top_k} onChange={(event) => setForm((current) => ({ ...current, top_k: Number(event.target.value) }))}>{[3, 5, 8, 10].map((item) => <option key={item}>{item}</option>)}</select></label>
            <div className="flex gap-2 md:col-span-2"><Button type="submit" disabled={acting === "create-case"}>{acting === "create-case" ? "Saving..." : "Save test case"}</Button><Button type="button" variant="secondary" onClick={() => setShowCreate(false)}>Cancel</Button></div>
          </form> : null}
          {cases.length ? <div className="divide-y divide-[var(--border-subtle)]">{cases.map((item) => <div key={item.id} className="p-5"><div className="flex flex-wrap items-start justify-between gap-3"><div><p className="text-xs font-bold">{item.name}</p><p className="mt-1 text-[11px] leading-5 text-[var(--text-secondary)]">{item.query}</p></div><div className="flex gap-2"><Badge>{item.role_code}</Badge><Badge tone="info">top {item.top_k}</Badge></div></div><div className="mt-3 flex flex-wrap gap-2">{item.expected_terms.map((term) => <Badge key={term} tone="neutral">{term}</Badge>)}</div></div>)}</div> : <div className="p-6"><EmptyState icon={<Flask size={32} />} title="No evaluation cases" description="Add known questions and expected evidence before changing the retrieval engine." /></div>}
        </Card>

        <div className="space-y-6">
          <Card>
            <CardHeader title="Latest quality score" description={latest ? formatRelativeTime(latest.created_at) : "No run yet"} action={<ArrowsClockwise size={18} className="text-[var(--text-tertiary)]" />} />
            {latest ? <div className="grid grid-cols-2 gap-3 p-5"><div className="rounded-[var(--radius-md)] bg-[var(--surface-muted)] p-4"><p className="text-[10px] font-bold uppercase text-[var(--text-tertiary)]">Pass rate</p><p className="mt-2 text-2xl font-bold">{percent(latest.pass_rate)}</p></div><div className="rounded-[var(--radius-md)] bg-[var(--surface-muted)] p-4"><p className="text-[10px] font-bold uppercase text-[var(--text-tertiary)]">Recall@K</p><p className="mt-2 text-2xl font-bold">{percent(latest.recall_at_k)}</p></div><div className="rounded-[var(--radius-md)] bg-[var(--surface-muted)] p-4"><p className="text-[10px] font-bold uppercase text-[var(--text-tertiary)]">MRR</p><p className="mt-2 text-2xl font-bold">{latest.mrr.toFixed(2)}</p></div><div className="rounded-[var(--radius-md)] bg-[var(--surface-muted)] p-4"><p className="text-[10px] font-bold uppercase text-[var(--text-tertiary)]">Cases</p><p className="mt-2 text-2xl font-bold">{latest.passed_count}/{latest.case_count}</p></div></div> : <div className="p-6"><EmptyState icon={<Database size={30} />} title="Quality baseline not created" description="Run the dataset after at least one test case exists." /></div>}
          </Card>
          <Notice tone="info" icon={<CheckCircle size={18} />} title="Hardening boundary">Current evaluation uses internal lexical retrieval only. No document text, query or embedding is sent to an external provider.</Notice>
        </div>
      </div>
    </div>
  );
}
