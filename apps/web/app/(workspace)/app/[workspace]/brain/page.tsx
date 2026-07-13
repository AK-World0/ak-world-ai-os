"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { useParams } from "next/navigation";
import { Archive } from "@phosphor-icons/react/Archive";
import { ArrowsClockwise } from "@phosphor-icons/react/ArrowsClockwise";
import { Brain } from "@phosphor-icons/react/Brain";
import { CheckCircle } from "@phosphor-icons/react/CheckCircle";
import { Database } from "@phosphor-icons/react/Database";
import { FileArrowUp } from "@phosphor-icons/react/FileArrowUp";
import { FileText } from "@phosphor-icons/react/FileText";
import { LockKey } from "@phosphor-icons/react/LockKey";
import { MagnifyingGlass } from "@phosphor-icons/react/MagnifyingGlass";
import { Plus } from "@phosphor-icons/react/Plus";
import { ShieldCheck } from "@phosphor-icons/react/ShieldCheck";
import { WarningCircle } from "@phosphor-icons/react/WarningCircle";
import { Badge, Button, Card, CardHeader, EmptyState, Input, KpiCard, Notice, PageHeader, Skeleton } from "@ak-world/ui";
import { useAuth } from "../../../../../components/auth/auth-provider";
import { BrainQualityPanel } from "../../../../../components/brain/brain-quality-panel";
import { apiFetch, formatRelativeTime } from "../../../../../lib/api-client";
import type {
  KnowledgeCitationRead,
  KnowledgeDocumentRead,
  KnowledgeRetrievalHistoryRead,
  KnowledgeRetrievalRead,
  KnowledgeSourceAction,
  KnowledgeSourceRead
} from "../../../../../lib/api-types";

const selectClass = "h-10 w-full rounded-[var(--radius-md)] border border-[var(--border-subtle)] bg-[var(--surface-card)] px-3 text-sm outline-none focus:border-[var(--ak-brand-500)]";
type Tab = "sources" | "documents" | "retrieval" | "quality";

function statusTone(status: string) {
  if (["healthy", "ready", "completed"].includes(status)) return "success" as const;
  if (["review_due", "queued", "processing", "indexing", "uploaded"].includes(status)) return "warning" as const;
  if (["failed", "quarantined"].includes(status)) return "danger" as const;
  if (["archived"].includes(status)) return "neutral" as const;
  return "info" as const;
}

function bytes(value: number): string {
  if (value < 1024) return `${value} B`;
  if (value < 1_048_576) return `${(value / 1024).toFixed(1)} KB`;
  return `${(value / 1_048_576).toFixed(2)} MB`;
}

function CitationCard({ citation }: { citation: KnowledgeCitationRead }) {
  return (
    <div className="rounded-[var(--radius-lg)] border border-[var(--border-subtle)] bg-[var(--surface-card)] p-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-xs font-bold text-[var(--text-primary)]">[{citation.rank}] {citation.source_name}</p>
          <p className="mt-1 truncate text-[10px] text-[var(--text-tertiary)]">{citation.filename}{citation.page_number ? ` · page ${citation.page_number}` : ""} · {citation.source_domain}</p>
        </div>
        <div className="flex gap-2"><Badge tone={citation.source_sensitivity === "restricted" || citation.source_sensitivity === "confidential" ? "warning" : "neutral"}>{citation.source_sensitivity}</Badge><Badge tone="info">score {citation.score.toFixed(2)}</Badge></div>
      </div>
      <p className="mt-3 text-xs leading-6 text-[var(--text-secondary)]">{citation.excerpt}</p>
      <p className="mt-3 text-[10px] text-[var(--text-tertiary)]">Citation ID: {citation.citation_id.slice(0, 12)}… · Chunk {citation.chunk_id.slice(0, 8)}</p>
    </div>
  );
}

export default function CompanyBrainPage() {
  const params = useParams<{ workspace: string }>();
  const workspace = params.workspace ?? "ak-world";
  const { hasPermission } = useAuth();
  const canManage = hasPermission("brain.manage");
  const canRetrieve = hasPermission("brain.retrieve");
  const [tab, setTab] = useState<Tab>("sources");
  const [sources, setSources] = useState<KnowledgeSourceRead[]>([]);
  const [documents, setDocuments] = useState<KnowledgeDocumentRead[]>([]);
  const [history, setHistory] = useState<KnowledgeRetrievalHistoryRead[]>([]);
  const [retrieval, setRetrieval] = useState<KnowledgeRetrievalRead | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actingId, setActingId] = useState<string | null>(null);
  const [showCreate, setShowCreate] = useState(false);
  const [showUpload, setShowUpload] = useState(false);
  const [domainFilter, setDomainFilter] = useState("All");
  const [query, setQuery] = useState("");
  const [retrievalLimit, setRetrievalLimit] = useState(5);
  const [form, setForm] = useState({ name: "", source_type: "document", domain: "SOPs & Policies", access_scope: "workspace", sensitivity: "internal" as KnowledgeSourceRead["sensitivity"] });
  const [uploadForm, setUploadForm] = useState({ source_id: "", source_name: "", domain: "SOPs & Policies", access_scope: "workspace", sensitivity: "internal" as KnowledgeSourceRead["sensitivity"], file: null as File | null });

  const base = `/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/brain`;
  const load = useCallback(async () => {
    setLoading(true); setError(null);
    try {
      const [sourceData, documentData, historyData] = await Promise.all([
        apiFetch<KnowledgeSourceRead[]>(`${base}/sources`),
        apiFetch<KnowledgeDocumentRead[]>(`${base}/documents`),
        apiFetch<KnowledgeRetrievalHistoryRead[]>(`${base}/retrievals`)
      ]);
      setSources(sourceData); setDocuments(documentData); setHistory(historyData);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to load Company Brain.");
    } finally { setLoading(false); }
  }, [base]);

  useEffect(() => { void load(); }, [load]);
  useEffect(() => {
    if (!documents.some((item) => ["queued", "processing", "uploaded"].includes(item.status))) return;
    const timer = window.setInterval(() => { void load(); }, 8000);
    return () => window.clearInterval(timer);
  }, [documents, load]);

  const domains = useMemo(() => ["All", ...Array.from(new Set(sources.map((source) => source.domain))).sort()], [sources]);
  const visible = useMemo(() => domainFilter === "All" ? sources : sources.filter((source) => source.domain === domainFilter), [domainFilter, sources]);
  const stats = useMemo(() => ({
    healthy: sources.filter((source) => source.status === "healthy").length,
    readyDocuments: documents.filter((document) => document.status === "ready").length,
    chunks: documents.reduce((sum, document) => sum + document.chunk_count, 0),
    restricted: sources.filter((source) => ["restricted", "confidential"].includes(source.sensitivity)).length
  }), [documents, sources]);

  async function createSource(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!canManage || !form.name.trim()) return;
    setActingId("create"); setError(null);
    try {
      const created = await apiFetch<KnowledgeSourceRead>(`${base}/sources`, { method: "POST", body: JSON.stringify({ ...form, status: "healthy", ingestion_status: "ready", metadata: { registered_from: "company_brain_ui" } }) });
      setSources((current) => [created, ...current]);
      setForm({ name: "", source_type: "document", domain: "SOPs & Policies", access_scope: "workspace", sensitivity: "internal" });
      setShowCreate(false);
    } catch (caught) { setError(caught instanceof Error ? caught.message : "Unable to add this source."); }
    finally { setActingId(null); }
  }

  async function uploadDocument(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!canManage || !uploadForm.file) return;
    setActingId("upload"); setError(null);
    try {
      const data = new FormData();
      data.set("file", uploadForm.file);
      if (uploadForm.source_id) data.set("source_id", uploadForm.source_id);
      else {
        data.set("source_name", uploadForm.source_name || uploadForm.file.name.replace(/\.[^.]+$/, ""));
        data.set("domain", uploadForm.domain);
        data.set("access_scope", uploadForm.access_scope);
        data.set("sensitivity", uploadForm.sensitivity);
      }
      const created = await apiFetch<KnowledgeDocumentRead>(`${base}/documents/upload`, { method: "POST", body: data });
      setDocuments((current) => [created, ...current]);
      setUploadForm({ source_id: "", source_name: "", domain: "SOPs & Policies", access_scope: "workspace", sensitivity: "internal", file: null });
      setShowUpload(false); setTab("documents");
      await load();
    } catch (caught) { setError(caught instanceof Error ? caught.message : "Unable to upload this document."); }
    finally { setActingId(null); }
  }

  async function act(source: KnowledgeSourceRead, action: KnowledgeSourceAction) {
    if (!canManage) return;
    if (action === "archive" && !window.confirm(`Archive “${source.name}”?`)) return;
    setActingId(source.id); setError(null);
    try {
      const updated = await apiFetch<KnowledgeSourceRead>(`${base}/sources/${source.id}/action`, { method: "POST", body: JSON.stringify({ action, note: "Action requested from the secure Company Brain frontend." }) });
      setSources((current) => current.map((item) => item.id === updated.id ? updated : item));
    } catch (caught) { setError(caught instanceof Error ? caught.message : "Unable to update this source."); }
    finally { setActingId(null); }
  }

  async function reingest(document: KnowledgeDocumentRead) {
    if (!canManage) return;
    setActingId(document.id); setError(null);
    try {
      const updated = await apiFetch<KnowledgeDocumentRead>(`${base}/documents/${document.id}/reingest`, { method: "POST" });
      setDocuments((current) => current.map((item) => item.id === updated.id ? updated : item));
    } catch (caught) { setError(caught instanceof Error ? caught.message : "Unable to queue document ingestion."); }
    finally { setActingId(null); }
  }

  async function runRetrieval(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!canRetrieve || query.trim().length < 2) return;
    setActingId("retrieve"); setError(null);
    try {
      const result = await apiFetch<KnowledgeRetrievalRead>(`${base}/retrieve`, { method: "POST", body: JSON.stringify({ query, purpose: "company_brain_workspace", limit: retrievalLimit }) });
      setRetrieval(result); setHistory((current) => [{ id: result.retrieval_id, query_preview: result.query_preview, purpose: result.purpose, result_count: result.result_count, retrieval_method: result.method, metadata: {}, created_at: result.created_at }, ...current.filter((item) => item.id !== result.retrieval_id)]); setTab("retrieval");
    } catch (caught) { setError(caught instanceof Error ? caught.message : "Retrieval failed safely."); }
    finally { setActingId(null); }
  }

  if (loading) return <div className="space-y-6"><Skeleton className="h-28" /><div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">{Array.from({ length: 4 }).map((_, index) => <Skeleton key={index} className="h-36" />)}</div><Skeleton className="h-[620px]" /></div>;

  return (
    <div className="space-y-6">
      <PageHeader
        badges={<><Badge tone="brand">Module 07</Badge><Badge tone={stats.healthy ? "success" : "warning"}>{stats.readyDocuments} indexed documents</Badge><Badge>Live ingestion + retrieval</Badge></>}
        title="Company Brain"
        description="Secure tenant-scoped document upload, malware scanning, provider-neutral private storage, permission-aware retrieval, citations and repeatable quality evaluation. OCR and billable embeddings remain disabled."
        actions={<div className="flex flex-wrap gap-2"><Button variant="secondary" onClick={() => setShowUpload((value) => !value)} disabled={!canManage}><FileArrowUp size={16} /> Upload document</Button><Button onClick={() => setShowCreate((value) => !value)} disabled={!canManage}><Plus size={16} /> Add source</Button></div>}
      />

      {error ? <Notice tone="danger" icon={<WarningCircle size={19} />} title="Company Brain operation failed"><div className="flex items-center justify-between gap-3"><span>{error}</span><Button size="sm" variant="secondary" onClick={() => void load()}>Reload</Button></div></Notice> : null}
      {!canManage ? <Notice tone="warning" icon={<LockKey size={19} />} title="Read-only source access">Your role can inspect approved sources and citations but cannot upload, re-ingest or archive content.</Notice> : null}

      {showCreate ? <Card><CardHeader title="Register metadata source" description="Use this for databases, structured profiles or source references without uploading a file." /><form onSubmit={createSource} className="grid gap-4 p-5 md:grid-cols-2 xl:grid-cols-5"><label className="text-xs font-semibold xl:col-span-2">Source name<Input className="mt-2" value={form.name} onChange={(event) => setForm((current) => ({ ...current, name: event.target.value }))} required /></label><label className="text-xs font-semibold">Type<select className={`${selectClass} mt-2`} value={form.source_type} onChange={(event) => setForm((current) => ({ ...current, source_type: event.target.value }))}>{["document", "document_collection", "database_view", "structured_profile", "decision_log"].map((item) => <option key={item}>{item}</option>)}</select></label><label className="text-xs font-semibold">Domain<select className={`${selectClass} mt-2`} value={form.domain} onChange={(event) => setForm((current) => ({ ...current, domain: event.target.value }))}>{["Business Profile", "SOPs & Policies", "Brand Memory", "Customer & Sales Memory", "Decision History", "Project Knowledge"].map((item) => <option key={item}>{item}</option>)}</select></label><label className="text-xs font-semibold">Sensitivity<select className={`${selectClass} mt-2`} value={form.sensitivity} onChange={(event) => setForm((current) => ({ ...current, sensitivity: event.target.value as KnowledgeSourceRead["sensitivity"] }))}>{["public", "internal", "restricted", "confidential"].map((item) => <option key={item}>{item}</option>)}</select></label><label className="text-xs font-semibold xl:col-span-2">Access scope<Input className="mt-2" value={form.access_scope} onChange={(event) => setForm((current) => ({ ...current, access_scope: event.target.value }))} /></label><div className="flex gap-2 xl:col-span-3 xl:items-end"><Button type="submit" disabled={actingId === "create"}>{actingId === "create" ? "Registering..." : "Register source"}</Button><Button variant="secondary" onClick={() => setShowCreate(false)}>Cancel</Button></div></form></Card> : null}

      {showUpload ? <Card><CardHeader title="Secure document upload" description="Allowed: TXT, MD, CSV, JSON, PDF and DOCX · maximum 5 MB · malware scanned before persistence · private storage adapter · exact duplicate checksum blocked" /><form onSubmit={uploadDocument} className="grid gap-4 p-5 md:grid-cols-2 xl:grid-cols-6"><label className="text-xs font-semibold xl:col-span-2">Document<input type="file" accept=".txt,.md,.csv,.json,.pdf,.docx" onChange={(event) => setUploadForm((current) => ({ ...current, file: event.target.files?.[0] ?? null }))} className="mt-2 block w-full rounded-[var(--radius-md)] border border-dashed border-[var(--border-strong)] bg-[var(--surface-muted)] px-3 py-3 text-xs" required /></label><label className="text-xs font-semibold xl:col-span-2">Attach to existing source<select className={`${selectClass} mt-2`} value={uploadForm.source_id} onChange={(event) => setUploadForm((current) => ({ ...current, source_id: event.target.value }))}><option value="">Create a new source</option>{sources.filter((item) => item.status !== "archived").map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>{!uploadForm.source_id ? <><label className="text-xs font-semibold xl:col-span-2">New source name<Input className="mt-2" value={uploadForm.source_name} onChange={(event) => setUploadForm((current) => ({ ...current, source_name: event.target.value }))} placeholder="Defaults to filename" /></label><label className="text-xs font-semibold xl:col-span-2">Domain<select className={`${selectClass} mt-2`} value={uploadForm.domain} onChange={(event) => setUploadForm((current) => ({ ...current, domain: event.target.value }))}>{["Business Profile", "SOPs & Policies", "Brand Memory", "Customer & Sales Memory", "Decision History", "Project Knowledge"].map((item) => <option key={item}>{item}</option>)}</select></label><label className="text-xs font-semibold">Sensitivity<select className={`${selectClass} mt-2`} value={uploadForm.sensitivity} onChange={(event) => setUploadForm((current) => ({ ...current, sensitivity: event.target.value as KnowledgeSourceRead["sensitivity"] }))}>{["public", "internal", "restricted", "confidential"].map((item) => <option key={item}>{item}</option>)}</select></label><label className="text-xs font-semibold">Access scope<Input className="mt-2" value={uploadForm.access_scope} onChange={(event) => setUploadForm((current) => ({ ...current, access_scope: event.target.value }))} /></label></> : null}<div className="flex gap-2 xl:col-span-6"><Button type="submit" disabled={!uploadForm.file || actingId === "upload"}>{actingId === "upload" ? "Uploading..." : "Upload & queue ingestion"}</Button><Button variant="secondary" onClick={() => setShowUpload(false)}>Cancel</Button></div></form></Card> : null}

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard label="Registered sources" value={String(sources.length)} change={`${stats.healthy} healthy`} icon={<Database size={20} weight="duotone" />} />
        <KpiCard label="Indexed documents" value={String(stats.readyDocuments)} change={`${documents.length} total uploaded`} icon={<FileText size={20} weight="duotone" />} />
        <KpiCard label="Retrieval chunks" value={String(stats.chunks)} change="Traceable source fragments" icon={<Brain size={20} weight="duotone" />} />
        <KpiCard label="Restricted sources" value={String(stats.restricted)} change="Permission-gated" icon={<LockKey size={20} weight="duotone" />} />
      </div>

      <div className="flex flex-wrap gap-2 rounded-[var(--radius-lg)] border border-[var(--border-subtle)] bg-[var(--surface-card)] p-2">{(["sources", "documents", "retrieval", "quality"] as Tab[]).map((item) => <button key={item} type="button" onClick={() => setTab(item)} className={`rounded-[var(--radius-md)] px-4 py-2 text-xs font-bold capitalize ${tab === item ? "bg-[var(--ak-brand-600)] text-white" : "text-[var(--text-secondary)] hover:bg-[var(--surface-muted)]"}`}>{item}</button>)}</div>

      {tab === "sources" ? <div className="grid gap-6 2xl:grid-cols-[1.55fr_.65fr]"><Card><CardHeader title="Connected knowledge sources" description="Tenant scope, permission boundary, ingestion state and indexed content" action={<div className="flex flex-wrap gap-2">{domains.map((domain) => <button key={domain} type="button" onClick={() => setDomainFilter(domain)} className={`rounded-full px-3 py-1.5 text-[10px] font-bold ${domainFilter === domain ? "bg-[var(--ak-brand-600)] text-white" : "bg-[var(--surface-muted)] text-[var(--text-secondary)]"}`}>{domain}</button>)}</div>} />{visible.length ? <div className="overflow-x-auto"><table className="w-full min-w-[1080px] text-left text-xs"><thead className="bg-[var(--surface-muted)]/55 text-[10px] uppercase tracking-[0.08em] text-[var(--text-tertiary)]"><tr>{["Source", "Domain", "Documents", "Chunks", "Access", "Status", "Actions"].map((label) => <th key={label} className="px-5 py-3 font-bold">{label}</th>)}</tr></thead><tbody>{visible.map((source) => <tr key={source.id} className="border-t border-[var(--border-subtle)]"><td className="px-5 py-4"><p className="font-semibold text-[var(--text-primary)]">{source.name}</p><p className="mt-1 text-[10px] text-[var(--text-tertiary)]">{source.source_type} · {source.sensitivity}</p></td><td className="px-5 py-4 text-[var(--text-secondary)]">{source.domain}</td><td className="px-5 py-4">{source.ready_document_count}/{source.document_count}</td><td className="px-5 py-4">{source.chunk_count}</td><td className="px-5 py-4 text-[var(--text-secondary)]">{source.access_scope}</td><td className="px-5 py-4"><div className="flex gap-2"><Badge tone={statusTone(source.status)}>{source.status.replaceAll("_", " ")}</Badge><Badge tone={statusTone(source.ingestion_status)}>{source.ingestion_status}</Badge></div></td><td className="px-5 py-4"><div className="flex flex-wrap gap-2">{source.status === "archived" ? <Button size="sm" variant="secondary" disabled={!canManage || actingId === source.id} onClick={() => void act(source, "restore")}>Restore</Button> : <><Button size="sm" variant="secondary" disabled={!canManage || actingId === source.id} onClick={() => void act(source, "sync")}><ArrowsClockwise size={14} /> Metadata sync</Button><Button size="sm" variant="ghost" disabled={!canManage || actingId === source.id} onClick={() => void act(source, "mark_review_due")}>Review due</Button><Button size="sm" variant="danger" disabled={!canManage || actingId === source.id} onClick={() => void act(source, "archive")}><Archive size={14} /> Archive</Button></>}</div></td></tr>)}</tbody></table></div> : <div className="p-5"><EmptyState icon={<Database size={32} />} title="No sources in this domain" description="Choose another domain or register a governed source." /></div>}</Card><div className="space-y-6"><Card><CardHeader title="Permission-aware retrieval" description="Enforced on every query" action={<ShieldCheck size={19} className="text-[var(--success-text)]" />} /><div className="space-y-4 p-5">{[["1", "Identify requester", "Tenant, human role and permission codes"], ["2", "Apply source policy", "Sensitivity and access scope filter"], ["3", "Rank indexed chunks", "Deterministic BM25 lexical retrieval v2"], ["4", "Persist citations", "Source, document, page and chunk evidence"]].map(([step, title, detail]) => <div key={step} className="flex gap-3"><span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-[var(--ak-brand-600)] text-[11px] font-bold text-white">{step}</span><div><p className="text-xs font-bold">{title}</p><p className="mt-1 text-[11px] leading-5 text-[var(--text-secondary)]">{detail}</p></div></div>)}</div></Card><Card className="overflow-hidden"><div className="bg-gradient-to-br from-[var(--ak-brand-600)] to-[#15388f] p-6 text-white"><Brain size={34} weight="duotone" /><p className="mt-4 text-lg font-bold">Retrieval foundation is live.</p><p className="mt-2 text-sm leading-6 text-white/75">OCR, vector embeddings and external model providers remain disabled. Current results use approved machine-readable text, explicit access policies and traceable BM25 ranking.</p></div></Card></div></div> : null}

      {tab === "documents" ? <Card><CardHeader title="Document ingestion registry" description="Uploads are extracted and chunked by the controlled worker. Queued files remain safe until a worker is available." action={<Button size="sm" variant="secondary" onClick={() => void load()}><ArrowsClockwise size={14} /> Refresh</Button>} />{documents.length ? <div className="overflow-x-auto"><table className="w-full min-w-[1100px] text-left text-xs"><thead className="bg-[var(--surface-muted)]/55 text-[10px] uppercase tracking-[0.08em] text-[var(--text-tertiary)]"><tr>{["Document", "Source", "Size", "Status", "Extraction", "Chunks", "Processed", "Action"].map((label) => <th key={label} className="px-5 py-3 font-bold">{label}</th>)}</tr></thead><tbody>{documents.map((document) => <tr key={document.id} className="border-t border-[var(--border-subtle)]"><td className="px-5 py-4"><p className="font-semibold text-[var(--text-primary)]">{document.original_filename}</p><p className="mt-1 text-[10px] text-[var(--text-tertiary)]">SHA-256 {document.checksum.slice(0, 12)}…</p></td><td className="px-5 py-4 text-[var(--text-secondary)]">{document.source_name}</td><td className="px-5 py-4">{bytes(document.byte_size)}</td><td className="px-5 py-4"><Badge tone={statusTone(document.status)}>{document.status}</Badge>{document.error_message ? <p className="mt-2 max-w-[260px] text-[10px] text-[var(--danger-text)]">{document.error_message}</p> : null}</td><td className="px-5 py-4 text-[var(--text-secondary)]">{document.extraction_method ?? "Waiting"}<p className="mt-1 text-[10px] text-[var(--text-tertiary)]">{document.extracted_characters.toLocaleString()} chars</p></td><td className="px-5 py-4 font-bold">{document.chunk_count}</td><td className="px-5 py-4 text-[var(--text-secondary)]">{document.processed_at ? formatRelativeTime(document.processed_at) : formatRelativeTime(document.created_at)}</td><td className="px-5 py-4"><Button size="sm" variant="secondary" disabled={!canManage || actingId === document.id || document.status === "processing"} onClick={() => void reingest(document)}><ArrowsClockwise size={14} /> Re-ingest</Button>{document.ingestion_job_id ? <p className="mt-2 text-[9px] text-[var(--text-tertiary)]">Job {document.ingestion_job_id.slice(0, 8)}…</p> : null}</td></tr>)}</tbody></table></div> : <div className="p-6"><EmptyState icon={<FileArrowUp size={34} />} title="No documents uploaded" description="Upload an approved TXT, MD, CSV, JSON, PDF or DOCX file to create the first controlled ingestion job." /></div>}</Card> : null}

      {tab === "retrieval" ? <div className="grid gap-6 2xl:grid-cols-[1.4fr_.6fr]"><div className="space-y-6"><Card><CardHeader title="Permission-aware retrieval" description="Search only indexed chunks that your role is allowed to use" /><form onSubmit={runRetrieval} className="p-5"><div className="relative"><MagnifyingGlass size={18} className="absolute left-3 top-3 text-[var(--text-tertiary)]" /><textarea value={query} onChange={(event) => setQuery(event.target.value)} rows={4} maxLength={1200} className="w-full resize-none rounded-[var(--radius-lg)] border border-[var(--border-subtle)] bg-[var(--surface-card)] py-3 pl-10 pr-3 text-sm leading-6 outline-none focus:border-[var(--ak-brand-500)]" placeholder="Example: What is our approved client onboarding process and who must approve production deployment?" aria-label="Company Brain retrieval query" /></div><div className="mt-3 flex flex-wrap items-center justify-between gap-3"><label className="flex items-center gap-2 text-xs font-semibold">Results<select value={retrievalLimit} onChange={(event) => setRetrievalLimit(Number(event.target.value))} className="h-9 rounded-[var(--radius-md)] border border-[var(--border-subtle)] bg-[var(--surface-card)] px-3">{[3, 5, 8, 10].map((item) => <option key={item}>{item}</option>)}</select></label><Button type="submit" disabled={!canRetrieve || query.trim().length < 2 || actingId === "retrieve"}>{actingId === "retrieve" ? "Retrieving..." : "Retrieve evidence"}</Button></div></form></Card>{retrieval ? <Card><CardHeader title={`${retrieval.result_count} citation${retrieval.result_count === 1 ? "" : "s"} found`} description={`${retrieval.method} · full query not persisted`} action={<Badge tone="success">Traceable</Badge>} /><div className="space-y-3 p-5">{retrieval.citations.length ? retrieval.citations.map((citation) => <CitationCard key={citation.citation_id} citation={citation} />) : <EmptyState icon={<MagnifyingGlass size={32} />} title="No permitted evidence matched" description="Try a more specific query or confirm that a document has completed ingestion." />}</div></Card> : <Card className="p-6"><EmptyState icon={<Brain size={34} />} title="Run a governed retrieval" description="Results include source name, document, page when available, chunk identity, score and a persisted citation record." /></Card>}</div><div className="space-y-6"><Card><CardHeader title="Retrieval history" description="Query previews only; full query persistence is disabled" /><div className="space-y-2 p-4">{history.length ? history.slice(0, 12).map((item) => <div key={item.id} className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-3"><p className="line-clamp-2 text-xs font-semibold">{item.query_preview}</p><div className="mt-2 flex items-center justify-between text-[10px] text-[var(--text-tertiary)]"><span>{item.result_count} results · {item.retrieval_method}</span><span>{formatRelativeTime(item.created_at)}</span></div></div>) : <p className="p-3 text-xs text-[var(--text-secondary)]">No retrieval history yet.</p>}</div></Card><Notice tone="info" icon={<CheckCircle size={18} />} title="Current retrieval boundary">Machine-readable text only. Scanned PDFs require a future approved OCR pipeline. Vector embeddings are not active; BM25 ranking is transparent and protected by repeatable quality tests.</Notice></div></div> : null}


      {tab === "quality" ? <BrainQualityPanel base={base} canManage={canManage} sources={sources} /> : null}
    </div>
  );
}
