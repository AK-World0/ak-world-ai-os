"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { useParams } from "next/navigation";
import { Archive } from "@phosphor-icons/react/Archive";
import { ArrowsClockwise } from "@phosphor-icons/react/ArrowsClockwise";
import { Brain } from "@phosphor-icons/react/Brain";
import { CheckCircle } from "@phosphor-icons/react/CheckCircle";
import { CloudArrowUp } from "@phosphor-icons/react/CloudArrowUp";
import { Database } from "@phosphor-icons/react/Database";
import { FileArrowUp } from "@phosphor-icons/react/FileArrowUp";
import { FileText } from "@phosphor-icons/react/FileText";
import { FolderOpen } from "@phosphor-icons/react/FolderOpen";
import { LockKey } from "@phosphor-icons/react/LockKey";
import { MagnifyingGlass } from "@phosphor-icons/react/MagnifyingGlass";
import { Plus } from "@phosphor-icons/react/Plus";
import { ShieldCheck } from "@phosphor-icons/react/ShieldCheck";
import { Stack } from "@phosphor-icons/react/Stack";
import { WarningCircle } from "@phosphor-icons/react/WarningCircle";
import { Badge, Button, EmptyState, Input, Notice, Skeleton } from "@ak-world/ui";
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

type Tab = "sources" | "documents" | "retrieval" | "quality";

const domainsList = [
  "Business Profile",
  "SOPs & Policies",
  "Brand Memory",
  "Customer & Sales Memory",
  "Decision History",
  "Project Knowledge"
];

const sensitivities: KnowledgeSourceRead["sensitivity"][] = [
  "public",
  "internal",
  "restricted",
  "confidential"
];

function statusTone(status: string) {
  if (["healthy", "ready", "completed"].includes(status)) return "success" as const;
  if (["review_due", "queued", "processing", "indexing", "uploaded"].includes(status)) return "warning" as const;
  if (["failed", "quarantined"].includes(status)) return "danger" as const;
  if (status === "archived") return "neutral" as const;
  return "info" as const;
}

function bytes(value: number) {
  if (value < 1024) return `${value} B`;
  if (value < 1_048_576) return `${(value / 1024).toFixed(1)} KB`;
  return `${(value / 1_048_576).toFixed(2)} MB`;
}

function fileTone(filename: string) {
  const extension = filename.split(".").pop()?.toLowerCase();
  if (extension === "pdf") return "is-pdf";
  if (extension === "csv") return "is-csv";
  if (extension === "docx") return "is-doc";
  if (extension === "json") return "is-json";
  return "is-text";
}

function CitationCard({ citation }: { citation: KnowledgeCitationRead }) {
  return (
    <article className="ak-brain-citation">
      <div className="ak-brain-citation-head">
        <div>
          <span>#{citation.rank}</span>
          <h3>{citation.source_name}</h3>
          <p>{citation.filename}{citation.page_number ? ` · page ${citation.page_number}` : ""} · {citation.source_domain}</p>
        </div>
        <div className="ak-brain-citation-badges">
          <Badge tone={citation.source_sensitivity === "restricted" || citation.source_sensitivity === "confidential" ? "warning" : "neutral"}>{citation.source_sensitivity}</Badge>
          <Badge tone="info">Score {citation.score.toFixed(2)}</Badge>
        </div>
      </div>
      <p className="ak-brain-citation-excerpt">{citation.excerpt}</p>
      <div className="ak-brain-citation-meta">
        <span>Citation {citation.citation_id.slice(0, 12)}…</span>
        <span>Chunk {citation.chunk_id.slice(0, 8)}</span>
      </div>
    </article>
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
  const [sourceSearch, setSourceSearch] = useState("");
  const [documentSearch, setDocumentSearch] = useState("");
  const [query, setQuery] = useState("");
  const [retrievalLimit, setRetrievalLimit] = useState(5);
  const [form, setForm] = useState({
    name: "",
    source_type: "document",
    domain: "SOPs & Policies",
    access_scope: "workspace",
    sensitivity: "internal" as KnowledgeSourceRead["sensitivity"]
  });
  const [uploadForm, setUploadForm] = useState({
    source_id: "",
    source_name: "",
    domain: "SOPs & Policies",
    access_scope: "workspace",
    sensitivity: "internal" as KnowledgeSourceRead["sensitivity"],
    file: null as File | null
  });

  const base = `/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/brain`;

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [sourceData, documentData, historyData] = await Promise.all([
        apiFetch<KnowledgeSourceRead[]>(`${base}/sources`),
        apiFetch<KnowledgeDocumentRead[]>(`${base}/documents`),
        apiFetch<KnowledgeRetrievalHistoryRead[]>(`${base}/retrievals`)
      ]);
      setSources(sourceData);
      setDocuments(documentData);
      setHistory(historyData);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to load Company Brain.");
    } finally {
      setLoading(false);
    }
  }, [base]);

  useEffect(() => { void load(); }, [load]);

  useEffect(() => {
    if (!documents.some((item) => ["queued", "processing", "uploaded"].includes(item.status))) return;
    const timer = window.setInterval(() => { void load(); }, 8000);
    return () => window.clearInterval(timer);
  }, [documents, load]);

  const domains = useMemo(
    () => ["All", ...Array.from(new Set(sources.map((source) => source.domain))).sort()],
    [sources]
  );

  const visibleSources = useMemo(() => {
    const q = sourceSearch.trim().toLowerCase();
    return sources.filter((source) => {
      const matchesDomain = domainFilter === "All" || source.domain === domainFilter;
      const matchesQuery = !q || [source.name, source.domain, source.source_type, source.access_scope, source.sensitivity].join(" ").toLowerCase().includes(q);
      return matchesDomain && matchesQuery;
    });
  }, [domainFilter, sourceSearch, sources]);

  const visibleDocuments = useMemo(() => {
    const q = documentSearch.trim().toLowerCase();
    if (!q) return documents;
    return documents.filter((document) => [document.original_filename, document.source_name, document.status, document.extraction_method ?? ""].join(" ").toLowerCase().includes(q));
  }, [documentSearch, documents]);

  const stats = useMemo(() => ({
    healthy: sources.filter((source) => source.status === "healthy").length,
    readyDocuments: documents.filter((document) => document.status === "ready").length,
    chunks: documents.reduce((sum, document) => sum + document.chunk_count, 0),
    restricted: sources.filter((source) => ["restricted", "confidential"].includes(source.sensitivity)).length,
    totalBytes: documents.reduce((sum, document) => sum + document.byte_size, 0)
  }), [documents, sources]);

  async function createSource(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!canManage || !form.name.trim()) return;
    setActingId("create");
    setError(null);
    try {
      const created = await apiFetch<KnowledgeSourceRead>(`${base}/sources`, {
        method: "POST",
        body: JSON.stringify({
          ...form,
          status: "healthy",
          ingestion_status: "ready",
          metadata: { registered_from: "company_brain_ui" }
        })
      });
      setSources((current) => [created, ...current]);
      setForm({ name: "", source_type: "document", domain: "SOPs & Policies", access_scope: "workspace", sensitivity: "internal" });
      setShowCreate(false);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to add this source.");
    } finally {
      setActingId(null);
    }
  }

  async function uploadDocument(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!canManage || !uploadForm.file) return;
    setActingId("upload");
    setError(null);
    try {
      const data = new FormData();
      data.set("file", uploadForm.file);
      if (uploadForm.source_id) {
        data.set("source_id", uploadForm.source_id);
      } else {
        data.set("source_name", uploadForm.source_name || uploadForm.file.name.replace(/\.[^.]+$/, ""));
        data.set("domain", uploadForm.domain);
        data.set("access_scope", uploadForm.access_scope);
        data.set("sensitivity", uploadForm.sensitivity);
      }
      const created = await apiFetch<KnowledgeDocumentRead>(`${base}/documents/upload`, { method: "POST", body: data });
      setDocuments((current) => [created, ...current]);
      setUploadForm({ source_id: "", source_name: "", domain: "SOPs & Policies", access_scope: "workspace", sensitivity: "internal", file: null });
      setShowUpload(false);
      setTab("documents");
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to upload this document.");
    } finally {
      setActingId(null);
    }
  }

  async function act(source: KnowledgeSourceRead, action: KnowledgeSourceAction) {
    if (!canManage) return;
    if (action === "archive" && !window.confirm(`Archive “${source.name}”?`)) return;
    setActingId(source.id);
    setError(null);
    try {
      const updated = await apiFetch<KnowledgeSourceRead>(`${base}/sources/${source.id}/action`, {
        method: "POST",
        body: JSON.stringify({ action, note: "Action requested from the secure Company Brain frontend." })
      });
      setSources((current) => current.map((item) => item.id === updated.id ? updated : item));
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to update this source.");
    } finally {
      setActingId(null);
    }
  }

  async function reingest(document: KnowledgeDocumentRead) {
    if (!canManage) return;
    setActingId(document.id);
    setError(null);
    try {
      const updated = await apiFetch<KnowledgeDocumentRead>(`${base}/documents/${document.id}/reingest`, { method: "POST" });
      setDocuments((current) => current.map((item) => item.id === updated.id ? updated : item));
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to queue document ingestion.");
    } finally {
      setActingId(null);
    }
  }

  async function runRetrieval(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!canRetrieve || query.trim().length < 2) return;
    setActingId("retrieve");
    setError(null);
    try {
      const result = await apiFetch<KnowledgeRetrievalRead>(`${base}/retrieve`, {
        method: "POST",
        body: JSON.stringify({ query, purpose: "company_brain_workspace", limit: retrievalLimit })
      });
      setRetrieval(result);
      setHistory((current) => [{
        id: result.retrieval_id,
        query_preview: result.query_preview,
        purpose: result.purpose,
        result_count: result.result_count,
        retrieval_method: result.method,
        metadata: {},
        created_at: result.created_at
      }, ...current.filter((item) => item.id !== result.retrieval_id)]);
      setTab("retrieval");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Retrieval failed safely.");
    } finally {
      setActingId(null);
    }
  }

  if (loading) {
    return (
      <div className="ak-brain-loading">
        <Skeleton className="h-24" />
        <div className="ak-brain-loading-kpis">
          {Array.from({ length: 4 }).map((_, index) => <Skeleton key={index} className="h-28" />)}
        </div>
        <Skeleton className="h-[620px]" />
      </div>
    );
  }

  return (
    <div className="ak-brain-page">
      <header className="ak-brain-heading">
        <div>
          <div className="ak-brain-breadcrumb"><span>Home</span><span>/</span><strong>Knowledge Base</strong></div>
          <h1>Company Brain</h1>
          <p>Secure knowledge sources, controlled ingestion and permission-aware retrieval with traceable citations.</p>
        </div>
        <div className="ak-brain-heading-actions">
          <button type="button" className="ak-brain-secondary-action" onClick={() => setShowUpload((value) => !value)} disabled={!canManage}>
            <FileArrowUp size={16} /> Upload Document
          </button>
          <button type="button" className="ak-brain-primary-action" onClick={() => setShowCreate((value) => !value)} disabled={!canManage}>
            <Plus size={16} weight="bold" /> Add Source
          </button>
        </div>
      </header>

      {error ? (
        <div className="ak-brain-notice">
          <Notice tone="danger" icon={<WarningCircle size={19} />} title="Company Brain operation failed">
            <div className="ak-brain-notice-row"><span>{error}</span><Button size="sm" variant="secondary" onClick={() => void load()}>Reload</Button></div>
          </Notice>
        </div>
      ) : null}

      {!canManage ? (
        <div className="ak-brain-notice">
          <Notice tone="warning" icon={<LockKey size={19} />} title="Read-only source access">
            Your role can inspect approved sources and citations but cannot upload, re-ingest or archive content.
          </Notice>
        </div>
      ) : null}

      {showCreate ? (
        <section className="ak-brain-form-card">
          <div className="ak-brain-form-intro">
            <span><Database size={20} weight="duotone" /></span>
            <div><h2>Register Knowledge Source</h2><p>Connect structured metadata or a governed source reference without uploading a file.</p></div>
          </div>
          <form onSubmit={createSource} className="ak-brain-source-form">
            <label>Source name<Input value={form.name} onChange={(event) => setForm((current) => ({ ...current, name: event.target.value }))} placeholder="Operations SOP Library" required /></label>
            <label>Type<select value={form.source_type} onChange={(event) => setForm((current) => ({ ...current, source_type: event.target.value }))}>{["document", "document_collection", "database_view", "structured_profile", "decision_log"].map((item) => <option key={item}>{item}</option>)}</select></label>
            <label>Domain<select value={form.domain} onChange={(event) => setForm((current) => ({ ...current, domain: event.target.value }))}>{domainsList.map((item) => <option key={item}>{item}</option>)}</select></label>
            <label>Sensitivity<select value={form.sensitivity} onChange={(event) => setForm((current) => ({ ...current, sensitivity: event.target.value as KnowledgeSourceRead["sensitivity"] }))}>{sensitivities.map((item) => <option key={item}>{item}</option>)}</select></label>
            <label>Access scope<Input value={form.access_scope} onChange={(event) => setForm((current) => ({ ...current, access_scope: event.target.value }))} /></label>
            <div className="ak-brain-form-actions">
              <button type="submit" className="ak-brain-form-submit" disabled={actingId === "create"}>{actingId === "create" ? "Registering..." : "Register Source"}</button>
              <button type="button" className="ak-brain-form-cancel" onClick={() => setShowCreate(false)}>Cancel</button>
            </div>
          </form>
        </section>
      ) : null}

      {showUpload ? (
        <section className="ak-brain-form-card is-upload">
          <div className="ak-brain-upload-visual">
            <CloudArrowUp size={34} weight="duotone" />
            <div><h2>Secure Document Upload</h2><p>TXT, MD, CSV, JSON, PDF and DOCX · maximum 5 MB · malware scanned · duplicate checksum blocked</p></div>
          </div>
          <form onSubmit={uploadDocument} className="ak-brain-upload-form">
            <label className="ak-brain-upload-zone">
              <CloudArrowUp size={27} weight="duotone" />
              <strong>{uploadForm.file ? uploadForm.file.name : "Drop files here or click to upload"}</strong>
              <span>PDF, DOCX, TXT, CSV, JSON or MD — Max 5 MB</span>
              <input type="file" accept=".txt,.md,.csv,.json,.pdf,.docx" onChange={(event) => setUploadForm((current) => ({ ...current, file: event.target.files?.[0] ?? null }))} required />
            </label>
            <div className="ak-brain-upload-fields">
              <label>Attach to existing source<select value={uploadForm.source_id} onChange={(event) => setUploadForm((current) => ({ ...current, source_id: event.target.value }))}><option value="">Create a new source</option>{sources.filter((item) => item.status !== "archived").map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
              {!uploadForm.source_id ? (
                <>
                  <label>New source name<Input value={uploadForm.source_name} onChange={(event) => setUploadForm((current) => ({ ...current, source_name: event.target.value }))} placeholder="Defaults to filename" /></label>
                  <label>Domain<select value={uploadForm.domain} onChange={(event) => setUploadForm((current) => ({ ...current, domain: event.target.value }))}>{domainsList.map((item) => <option key={item}>{item}</option>)}</select></label>
                  <label>Sensitivity<select value={uploadForm.sensitivity} onChange={(event) => setUploadForm((current) => ({ ...current, sensitivity: event.target.value as KnowledgeSourceRead["sensitivity"] }))}>{sensitivities.map((item) => <option key={item}>{item}</option>)}</select></label>
                  <label>Access scope<Input value={uploadForm.access_scope} onChange={(event) => setUploadForm((current) => ({ ...current, access_scope: event.target.value }))} /></label>
                </>
              ) : null}
              <div className="ak-brain-form-actions">
                <button type="submit" className="ak-brain-form-submit" disabled={!uploadForm.file || actingId === "upload"}>{actingId === "upload" ? "Uploading..." : "Upload & Queue Ingestion"}</button>
                <button type="button" className="ak-brain-form-cancel" onClick={() => setShowUpload(false)}>Cancel</button>
              </div>
            </div>
          </form>
        </section>
      ) : null}

      <div className="ak-brain-kpis">
        <article className="ak-brain-kpi is-purple"><span><Database size={21} weight="duotone" /></span><div><small>Registered Sources</small><strong>{sources.length}</strong><p>{stats.healthy} healthy</p></div></article>
        <article className="ak-brain-kpi is-blue"><span><FileText size={21} weight="duotone" /></span><div><small>Indexed Documents</small><strong>{stats.readyDocuments}</strong><p>{documents.length} total uploaded</p></div></article>
        <article className="ak-brain-kpi is-green"><span><Stack size={21} weight="duotone" /></span><div><small>Retrieval Chunks</small><strong>{stats.chunks}</strong><p>Traceable fragments</p></div></article>
        <article className="ak-brain-kpi is-orange"><span><LockKey size={21} weight="duotone" /></span><div><small>Restricted Sources</small><strong>{stats.restricted}</strong><p>{bytes(stats.totalBytes)} stored</p></div></article>
      </div>

      <section className="ak-brain-workspace">
        <nav className="ak-brain-tabs">
          {([["sources", "Knowledge Sources"], ["documents", "Documents"], ["retrieval", "Retrieval"], ["quality", "Quality"]] as Array<[Tab, string]>).map(([value, label]) => (
            <button type="button" key={value} className={tab === value ? "is-active" : ""} onClick={() => setTab(value)}>{label}</button>
          ))}
        </nav>

        {tab === "sources" ? (
          <div className="ak-brain-sources-view">
            <div className="ak-brain-main-panel">
              <div className="ak-brain-panel-head">
                <div><h2>Connected Knowledge Sources</h2><p>Tenant scope, permission boundary, ingestion state and indexed content</p></div>
                <label className="ak-brain-search"><MagnifyingGlass size={16} /><input value={sourceSearch} onChange={(event) => setSourceSearch(event.target.value)} placeholder="Search sources..." aria-label="Search knowledge sources" /></label>
              </div>
              <div className="ak-brain-domain-filter">
                {domains.map((domain) => <button type="button" key={domain} className={domainFilter === domain ? "is-active" : ""} onClick={() => setDomainFilter(domain)}>{domain}</button>)}
              </div>
              {visibleSources.length ? (
                <div className="ak-brain-table-wrap">
                  <table className="ak-brain-table">
                    <thead><tr>{["Source", "Domain", "Documents", "Chunks", "Status", "Actions"].map((label) => <th key={label}>{label}</th>)}</tr></thead>
                    <tbody>
                      {visibleSources.map((source) => (
                        <tr key={source.id}>
                          <td><div className="ak-brain-source-cell"><span><Database size={17} weight="duotone" /></span><div><strong>{source.name}</strong><p>{source.source_type} · {source.sensitivity}</p></div></div></td>
                          <td><strong className="ak-brain-domain-label">{source.domain}</strong><p className="ak-brain-table-sub">{source.access_scope}</p></td>
                          <td>{source.ready_document_count}/{source.document_count}</td>
                          <td>{source.chunk_count}</td>
                          <td><div className="ak-brain-table-badges"><Badge tone={statusTone(source.status)}>{source.status.replaceAll("_", " ")}</Badge><Badge tone={statusTone(source.ingestion_status)}>{source.ingestion_status}</Badge></div></td>
                          <td><div className="ak-brain-row-actions">
                            {source.status === "archived" ? (
                              <Button size="sm" variant="secondary" disabled={!canManage || actingId === source.id} onClick={() => void act(source, "restore")}>Restore</Button>
                            ) : (
                              <>
                                <Button size="sm" variant="secondary" disabled={!canManage || actingId === source.id} onClick={() => void act(source, "sync")}><ArrowsClockwise size={14} /> Sync</Button>
                                <Button size="sm" variant="ghost" disabled={!canManage || actingId === source.id} onClick={() => void act(source, "mark_review_due")}>Review</Button>
                                <Button size="sm" variant="danger" disabled={!canManage || actingId === source.id} onClick={() => void act(source, "archive")}><Archive size={14} /></Button>
                              </>
                            )}
                          </div></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : <div className="ak-brain-empty"><Database size={31} /><strong>No sources in this view</strong><p>Choose another domain or register a governed source.</p></div>}
            </div>

            <aside className="ak-brain-side-column">
              <section className="ak-brain-storage-card">
                <div className="ak-brain-storage-head"><div><span>Storage Used</span><strong>{bytes(stats.totalBytes)}</strong></div><Database size={22} weight="duotone" /></div>
                <div className="ak-brain-storage-track"><span style={{ width: `${Math.min(100, Math.max(2, (stats.totalBytes / 5_242_880) * 100))}%` }} /></div>
                <p>Controlled private object storage</p>
              </section>

              <section className="ak-brain-policy-card">
                <div className="ak-brain-side-title"><ShieldCheck size={18} weight="duotone" /><div><h3>Permission-aware Retrieval</h3><p>Enforced on every query</p></div></div>
                <div className="ak-brain-policy-steps">
                  {[["1", "Identify requester", "Tenant, role and permission codes"], ["2", "Apply source policy", "Sensitivity and access scope"], ["3", "Rank indexed chunks", "Deterministic BM25 retrieval"], ["4", "Persist citations", "Source, page and chunk evidence"]].map(([step, title, detail]) => (
                    <div key={step}><span>{step}</span><div><strong>{title}</strong><p>{detail}</p></div></div>
                  ))}
                </div>
              </section>

              <section className="ak-brain-cloud-card">
                <div className="ak-brain-cloud-logos">
                  <img src="/ui-original/dreams/assets/cloud-Dg0NfZ6y.svg" alt="" />
                  <img src="/ui-original/dreams/assets/g-drive-DkbI1ag_.svg" alt="" />
                </div>
                <Brain size={28} weight="duotone" />
                <h3>Retrieval foundation is live.</h3>
                <p>Machine-readable text, explicit access policies and traceable ranking are active. OCR and vector embeddings remain disabled.</p>
              </section>
            </aside>
          </div>
        ) : null}

        {tab === "documents" ? (
          <div className="ak-brain-documents-view">
            <div className="ak-brain-documents-head">
              <div><h2>Documents</h2><p>Controlled uploads, extraction state, chunks and processing history</p></div>
              <div className="ak-brain-documents-controls">
                <label className="ak-brain-search"><MagnifyingGlass size={16} /><input value={documentSearch} onChange={(event) => setDocumentSearch(event.target.value)} placeholder="Search documents..." aria-label="Search documents" /></label>
                <button type="button" className="ak-brain-refresh" onClick={() => void load()}><ArrowsClockwise size={15} /> Refresh</button>
              </div>
            </div>
            {visibleDocuments.length ? (
              <div className="ak-brain-table-wrap">
                <table className="ak-brain-table is-documents">
                  <thead><tr>{["Document", "Source", "Size", "Status", "Extraction", "Chunks", "Processed", "Action"].map((label) => <th key={label}>{label}</th>)}</tr></thead>
                  <tbody>
                    {visibleDocuments.map((document) => (
                      <tr key={document.id}>
                        <td><div className="ak-brain-document-cell"><span className={fileTone(document.original_filename)}><FileText size={18} weight="duotone" /></span><div><strong>{document.original_filename}</strong><p>SHA-256 {document.checksum.slice(0, 12)}…</p></div></div></td>
                        <td>{document.source_name}</td>
                        <td>{bytes(document.byte_size)}</td>
                        <td><Badge tone={statusTone(document.status)}>{document.status}</Badge>{document.error_message ? <p className="ak-brain-error-text">{document.error_message}</p> : null}</td>
                        <td>{document.extraction_method ?? "Waiting"}<p className="ak-brain-table-sub">{document.extracted_characters.toLocaleString()} chars</p></td>
                        <td><strong>{document.chunk_count}</strong></td>
                        <td>{document.processed_at ? formatRelativeTime(document.processed_at) : formatRelativeTime(document.created_at)}</td>
                        <td><Button size="sm" variant="secondary" disabled={!canManage || actingId === document.id || document.status === "processing"} onClick={() => void reingest(document)}><ArrowsClockwise size={14} /> Re-ingest</Button>{document.ingestion_job_id ? <p className="ak-brain-table-sub">Job {document.ingestion_job_id.slice(0, 8)}…</p> : null}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : <div className="ak-brain-empty is-documents"><FolderOpen size={34} /><strong>No documents uploaded</strong><p>Upload an approved TXT, MD, CSV, JSON, PDF or DOCX file to create the first controlled ingestion job.</p></div>}
          </div>
        ) : null}

        {tab === "retrieval" ? (
          <div className="ak-brain-retrieval-view">
            <div className="ak-brain-retrieval-main">
              <section className="ak-brain-retrieval-card">
                <div className="ak-brain-panel-head"><div><h2>Permission-aware Retrieval</h2><p>Search only indexed chunks that your role is allowed to use</p></div><ShieldCheck size={20} weight="duotone" /></div>
                <form onSubmit={runRetrieval}>
                  <label className="ak-brain-query-box"><MagnifyingGlass size={19} /><textarea value={query} onChange={(event) => setQuery(event.target.value)} rows={5} maxLength={1200} placeholder="Example: What is our approved client onboarding process?" aria-label="Company Brain retrieval query" /></label>
                  <div className="ak-brain-query-actions">
                    <label>Results<select value={retrievalLimit} onChange={(event) => setRetrievalLimit(Number(event.target.value))}>{[3, 5, 8, 10].map((item) => <option key={item}>{item}</option>)}</select></label>
                    <button type="submit" className="ak-brain-form-submit" disabled={!canRetrieve || query.trim().length < 2 || actingId === "retrieve"}>{actingId === "retrieve" ? "Retrieving..." : "Retrieve Evidence"}</button>
                  </div>
                </form>
              </section>

              {retrieval ? (
                <section className="ak-brain-results-card">
                  <div className="ak-brain-panel-head"><div><h2>{retrieval.result_count} citation{retrieval.result_count === 1 ? "" : "s"} found</h2><p>{retrieval.method} · full query not persisted</p></div><Badge tone="success">Traceable</Badge></div>
                  <div className="ak-brain-citation-list">{retrieval.citations.length ? retrieval.citations.map((citation) => <CitationCard key={citation.citation_id} citation={citation} />) : <EmptyState icon={<MagnifyingGlass size={32} />} title="No permitted evidence matched" description="Try a more specific query or confirm that a document has completed ingestion." />}</div>
                </section>
              ) : (
                <section className="ak-brain-retrieval-empty"><Brain size={35} weight="duotone" /><h3>Run a governed retrieval</h3><p>Results include source name, document, page, chunk identity, score and a persisted citation record.</p></section>
              )}
            </div>

            <aside className="ak-brain-history-card">
              <div className="ak-brain-panel-head"><div><h2>Retrieval History</h2><p>Query previews only</p></div></div>
              <div className="ak-brain-history-list">
                {history.length ? history.slice(0, 12).map((item) => (
                  <article key={item.id}><strong>{item.query_preview}</strong><div><span>{item.result_count} results · {item.retrieval_method}</span><span>{formatRelativeTime(item.created_at)}</span></div></article>
                )) : <div className="ak-brain-empty is-history"><MagnifyingGlass size={25} /><strong>No retrieval history yet</strong></div>}
              </div>
              <div className="ak-brain-boundary-note"><CheckCircle size={17} weight="duotone" /><div><strong>Current retrieval boundary</strong><p>Machine-readable text only. Scanned PDFs require a future approved OCR pipeline. Vector embeddings are not active.</p></div></div>
            </aside>
          </div>
        ) : null}

        {tab === "quality" ? <div className="ak-brain-quality-view"><BrainQualityPanel base={base} canManage={canManage} sources={sources} /></div> : null}
      </section>
    </div>
  );
}
