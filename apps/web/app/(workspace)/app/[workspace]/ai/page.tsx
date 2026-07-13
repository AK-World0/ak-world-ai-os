"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { useParams } from "next/navigation";
import { ArrowUp } from "@phosphor-icons/react/ArrowUp";
import { Brain } from "@phosphor-icons/react/Brain";
import { CheckCircle } from "@phosphor-icons/react/CheckCircle";
import { Coins } from "@phosphor-icons/react/Coins";
import { Cpu } from "@phosphor-icons/react/Cpu";
import { FileText } from "@phosphor-icons/react/FileText";
import { Gauge } from "@phosphor-icons/react/Gauge";
import { MagnifyingGlass } from "@phosphor-icons/react/MagnifyingGlass";
import { Paperclip } from "@phosphor-icons/react/Paperclip";
import { Plus } from "@phosphor-icons/react/Plus";
import { ShieldCheck } from "@phosphor-icons/react/ShieldCheck";
import { Sparkle } from "@phosphor-icons/react/Sparkle";
import { WarningCircle } from "@phosphor-icons/react/WarningCircle";
import { Avatar, Badge, Button, Card, Notice, Skeleton, cn } from "@ak-world/ui";
import { useAuth } from "../../../../../components/auth/auth-provider";
import { apiFetch, formatRelativeTime } from "../../../../../lib/api-client";
import type { AIExecutionRead, AIGatewayStatus, AIProviderRead, AIRoutePolicyRead, AIUsageSummary, KnowledgeCitationRead } from "../../../../../lib/api-types";

interface ConversationMessage {
  id: string;
  role: "user" | "assistant";
  text: string;
  execution?: AIExecutionRead;
}

function formatCost(microusd: number): string {
  return `$${(microusd / 1_000_000).toFixed(6)}`;
}

function getBrainCitations(execution?: AIExecutionRead): KnowledgeCitationRead[] {
  const value = execution?.output_data?.brain_citations;
  return Array.isArray(value) ? value as KnowledgeCitationRead[] : [];
}

const initialMessages: ConversationMessage[] = [{
  id: "welcome",
  role: "assistant",
  text: "The governed AI gateway is ready for safe text analysis and permission-aware Company Brain evidence. This internal provider validates routing, citations, metering, audit and safety controls. No external model or business action is enabled."
}];

export default function AiWorkspacePage() {
  const params = useParams<{ workspace: string }>();
  const workspace = params.workspace ?? "ak-world";
  const { hasPermission } = useAuth();
  const canExecute = hasPermission("ai.execute");
  const canViewUsage = hasPermission("ai.usage.view");
  const canRetrieve = hasPermission("brain.retrieve");
  const [composer, setComposer] = useState("");
  const [useBrain, setUseBrain] = useState(false);
  const [messages, setMessages] = useState<ConversationMessage[]>(initialMessages);
  const [executions, setExecutions] = useState<AIExecutionRead[]>([]);
  const [gateway, setGateway] = useState<AIGatewayStatus | null>(null);
  const [providers, setProviders] = useState<AIProviderRead[]>([]);
  const [routes, setRoutes] = useState<AIRoutePolicyRead[]>([]);
  const [usage, setUsage] = useState<AIUsageSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true); setError(null);
    try {
      const base = `/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/ai`;
      const [gatewayData, providerData, routeData] = await Promise.all([
        apiFetch<AIGatewayStatus>(`${base}/status`),
        apiFetch<AIProviderRead[]>(`${base}/providers`),
        apiFetch<AIRoutePolicyRead[]>(`${base}/routes`)
      ]);
      setGateway(gatewayData); setProviders(providerData); setRoutes(routeData);
      if (canViewUsage) {
        const [usageData, executionData] = await Promise.all([
          apiFetch<AIUsageSummary>(`${base}/usage?period_days=30`),
          apiFetch<AIExecutionRead[]>(`${base}/executions?limit=20`)
        ]);
        setUsage(usageData); setExecutions(executionData);
      }
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to load the governed AI gateway.");
    } finally { setLoading(false); }
  }, [canViewUsage, workspace]);

  useEffect(() => { void load(); }, [load]);

  const activeProvider = useMemo(() => providers.find((item) => item.status === "active") ?? null, [providers]);
  const activeRoute = routes.find((item) => item.enabled && item.task_type === (useBrain ? "text.company_brain_analysis" : "text.safe_analysis")) ?? routes.find((item) => item.enabled) ?? null;

  async function executeAnalysis() {
    const input = composer.trim();
    if (!input || !canExecute || sending) return;
    setMessages((current) => [...current, { id: `user-${Date.now()}`, role: "user", text: input }]);
    setComposer(""); setSending(true); setError(null);
    try {
      const execution = await apiFetch<AIExecutionRead>(`/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/ai/execute`, {
        method: "POST",
        body: JSON.stringify({
          task_type: useBrain ? "text.company_brain_analysis" : "text.safe_analysis",
          input_text: input,
          instruction: useBrain ? "Answer using only the approved Company Brain evidence, identify key points, and preserve citation traceability." : "Summarize the business context, identify key points and flag governance or attention risks.",
          brain_query: useBrain ? input : undefined,
          brain_limit: 5,
          idempotency_key: `workspace-${Date.now()}-${Math.random().toString(16).slice(2)}`,
          metadata: { surface: "ai-workspace", external_actions_requested: false, company_brain_requested: useBrain }
        })
      });
      setMessages((current) => [...current, { id: execution.id, role: "assistant", text: execution.output_text ?? "Analysis completed.", execution }]);
      setExecutions((current) => [execution, ...current.filter((item) => item.id !== execution.id)].slice(0, 20));
      if (canViewUsage) {
        setUsage(await apiFetch<AIUsageSummary>(`/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/ai/usage?period_days=30`));
      }
    } catch (caught) {
      const message = caught instanceof Error ? caught.message : "The governed AI execution failed.";
      setError(message);
      setMessages((current) => [...current, { id: `error-${Date.now()}`, role: "assistant", text: `Execution failed safely: ${message}` }]);
    } finally { setSending(false); }
  }

  if (loading) return <div className="grid min-h-[calc(100vh-var(--header-height))] gap-4 xl:grid-cols-[260px_1fr_310px]"><Skeleton className="h-full min-h-[700px]" /><Skeleton className="h-full min-h-[700px]" /><Skeleton className="h-full min-h-[700px]" /></div>;

  return (
    <div className="-m-4 min-h-[calc(100vh-var(--header-height))] md:-m-6 xl:-m-8">
      <div className="grid min-h-[calc(100vh-var(--header-height))] xl:grid-cols-[260px_minmax(0,1fr)_310px]">
        <aside className="hidden border-r border-[var(--border-subtle)] bg-[var(--surface-card)] p-4 xl:block">
          <Button className="w-full justify-center" onClick={() => setMessages(initialMessages)}><Plus size={16} /> New analysis</Button>
          <div className="relative mt-4"><MagnifyingGlass className="absolute left-3 top-1/2 -translate-y-1/2 text-[var(--text-tertiary)]" size={16} /><input className="h-10 w-full rounded-[var(--radius-md)] border border-[var(--border-subtle)] bg-[var(--surface-card)] pl-9 pr-3 text-xs outline-none focus:border-[var(--ak-brand-500)]" aria-label="Search execution history" placeholder="Search history" /></div>
          <p className="mb-2 mt-5 px-2 text-[10px] font-bold uppercase tracking-[0.14em] text-[var(--text-tertiary)]">Recent executions</p>
          <div className="space-y-1">{executions.length ? executions.slice(0, 8).map((item, index) => <button type="button" key={item.id} className={cn("w-full rounded-[var(--radius-md)] px-3 py-3 text-left transition hover:bg-[var(--surface-muted)]", index === 0 && "bg-[var(--ak-brand-50)]")}><p className="truncate text-xs font-semibold">{item.input_preview}</p><p className="mt-1 text-[10px] text-[var(--text-tertiary)]">{formatRelativeTime(item.created_at)} · {item.total_tokens} tokens</p></button>) : <p className="px-3 py-4 text-xs leading-5 text-[var(--text-secondary)]">No governed executions yet.</p>}</div>
        </aside>

        <section className="flex min-w-0 flex-col bg-[var(--surface-canvas)]">
          <div className="flex min-h-16 items-center justify-between border-b border-[var(--border-subtle)] bg-[var(--surface-card)] px-4 md:px-6"><div className="flex items-center gap-3"><div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[var(--ak-brand-50)] text-[var(--ak-brand-700)]"><Sparkle size={19} weight="fill" /></div><div><h1 className="text-sm font-bold">AK World Intelligence</h1><p className="text-[10px] text-[var(--text-tertiary)]">Provider-neutral gateway · safe analysis + governed evidence</p></div></div><div className="flex items-center gap-2"><Badge tone="success">Internal safe route</Badge>{useBrain ? <Badge tone="brand">Company Brain</Badge> : null}<Badge tone="info">{activeRoute?.primary_model_key ?? "No route"}</Badge></div></div>
          <div className="ak-scrollbar flex-1 overflow-y-auto px-4 py-8 md:px-8"><div className="mx-auto max-w-3xl space-y-7">
            {error ? <Notice tone="danger" icon={<WarningCircle size={18} />} title="Gateway notice">{error}</Notice> : null}
            {!canExecute ? <Notice tone="warning" icon={<ShieldCheck size={18} />} title="Read-only access">Your role can inspect usage but cannot execute governed AI tasks.</Notice> : null}
            {messages.map((message) => message.role === "user" ? <div key={message.id} className="flex justify-end"><div className="max-w-[85%] whitespace-pre-wrap rounded-2xl rounded-tr-md bg-[var(--ak-brand-600)] px-4 py-3 text-sm leading-6 text-white">{message.text}</div></div> : <div key={message.id} className="flex gap-3"><Avatar name="Ayla" size="sm" /><div className="min-w-0 flex-1"><div className="mb-2 flex flex-wrap items-center gap-2"><p className="text-xs font-bold">Ayla · Governed AI Gateway</p><Badge tone="brand">Analysis only</Badge>{message.execution ? <Badge tone="success">Metered</Badge> : null}</div><Card className="p-4"><p className="whitespace-pre-wrap text-sm leading-6 text-[var(--text-secondary)]">{message.text}</p></Card>{getBrainCitations(message.execution).length ? <div className="mt-3 space-y-2">{getBrainCitations(message.execution).map((citation) => <div key={citation.citation_id} className="rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-card)] p-3"><div className="flex flex-wrap items-center justify-between gap-2"><p className="text-[11px] font-bold">[{citation.rank}] {citation.source_name}</p><Badge tone="info">{citation.filename}{citation.page_number ? ` · p.${citation.page_number}` : ""}</Badge></div><p className="mt-2 text-[11px] leading-5 text-[var(--text-secondary)]">{citation.excerpt}</p></div>)}</div> : null}{message.execution ? <div className="mt-3 flex flex-wrap gap-2 text-[10px] font-semibold text-[var(--text-tertiary)]"><span>{message.execution.model_name}</span><span>•</span><span>{message.execution.total_tokens} tokens</span><span>•</span><span>{formatCost(message.execution.cost_microusd)}</span><span>•</span><span>{message.execution.latency_ms} ms</span><span>•</span><span>{getBrainCitations(message.execution).length} citations</span><span>•</span><span>No external actions</span></div> : null}</div></div>)}
            {sending ? <div className="flex gap-3"><Avatar name="Ayla" size="sm" /><Card className="flex-1 p-4"><div className="flex items-center gap-2 text-sm text-[var(--text-secondary)]"><Sparkle className="animate-pulse" size={17} /> Routing and metering the safe analysis...</div></Card></div> : null}
          </div></div>
          <div className="border-t border-[var(--border-subtle)] bg-[var(--surface-card)] p-4 md:p-5"><div className="mx-auto max-w-3xl rounded-2xl border border-[var(--border-strong)] bg-[var(--surface-card)] p-3 shadow-[var(--shadow-card)] focus-within:border-[var(--ak-brand-500)]"><textarea value={composer} onChange={(event) => setComposer(event.target.value)} onKeyDown={(event) => { if ((event.ctrlKey || event.metaKey) && event.key === "Enter") void executeAnalysis(); }} rows={3} maxLength={activeRoute?.max_input_chars ?? 12000} className="w-full resize-none bg-transparent px-1 text-sm leading-6 outline-none placeholder:text-[var(--text-tertiary)]" aria-label="Safe AI analysis input" placeholder={useBrain ? "Ask a question grounded in approved Company Brain documents..." : "Paste or write business text to summarize and flag attention points..."} /><div className="mt-2 flex flex-wrap items-center justify-between gap-3"><div className="flex items-center gap-1"><button type="button" disabled className="rounded-lg p-2 text-[var(--text-tertiary)] opacity-50" aria-label="File attachment is not enabled"><Paperclip size={18} /></button><button type="button" disabled={!canRetrieve} onClick={() => setUseBrain((value) => !value)} className={`rounded-lg p-2 transition ${useBrain ? "bg-[var(--ak-brand-50)] text-[var(--ak-brand-700)]" : "text-[var(--text-tertiary)] hover:bg-[var(--surface-muted)]"} disabled:cursor-not-allowed disabled:opacity-40`} aria-label={useBrain ? "Disable Company Brain retrieval" : "Enable Company Brain retrieval"} aria-pressed={useBrain}><Brain size={18} weight={useBrain ? "fill" : "regular"} /></button><span className="ml-1 hidden rounded-full bg-[var(--surface-muted)] px-2.5 py-1 text-[10px] font-semibold text-[var(--text-secondary)] sm:inline">{useBrain ? "text.company_brain_analysis" : "text.safe_analysis"}</span></div><button type="button" disabled={!composer.trim() || !canExecute || sending} onClick={() => void executeAnalysis()} className="flex h-9 w-9 items-center justify-center rounded-xl bg-[var(--ak-brand-600)] text-white transition hover:bg-[var(--ak-brand-700)] disabled:cursor-not-allowed disabled:opacity-40" aria-label="Run safe analysis"><ArrowUp size={18} weight="bold" /></button></div></div><p className="mx-auto mt-2 max-w-3xl text-center text-[10px] text-[var(--text-tertiary)]">Ctrl/Cmd + Enter to run · Full prompt persistence disabled · Company Brain citations when enabled · No web, tools or external business actions</p></div>
        </section>

        <aside className="hidden border-l border-[var(--border-subtle)] bg-[var(--surface-card)] p-5 2xl:block"><p className="text-xs font-bold">Gateway control</p><div className="mt-4 space-y-3">
          <Card className="p-4"><div className="flex items-center gap-2 text-xs font-semibold"><Cpu size={17} className="text-[var(--ak-brand-600)]" /> Active route</div><p className="mt-2 text-sm font-bold">{activeRoute?.primary_model_key ?? "Unavailable"}</p><p className="mt-1 text-[11px] leading-5 text-[var(--text-secondary)]">{activeProvider?.display_name ?? "No active provider"}</p><div className="mt-3 flex flex-wrap gap-2"><Badge tone="success">{activeProvider?.status ?? "unknown"}</Badge><Badge>{activeRoute?.capability_class ?? "no capability"}</Badge></div></Card>
          <Card className="p-4"><div className="flex items-center gap-2 text-xs font-semibold"><Gauge size={17} className="text-[var(--ak-brand-600)]" /> 30-day usage</div><div className="mt-3 grid grid-cols-2 gap-2"><div className="rounded-lg bg-[var(--surface-muted)] p-3"><p className="text-lg font-bold">{usage?.execution_count ?? 0}</p><p className="text-[10px] text-[var(--text-tertiary)]">Executions</p></div><div className="rounded-lg bg-[var(--surface-muted)] p-3"><p className="text-lg font-bold">{usage?.total_tokens ?? 0}</p><p className="text-[10px] text-[var(--text-tertiary)]">Tokens</p></div></div></Card>
          <Card className="p-4"><div className="flex items-center gap-2 text-xs font-semibold"><Coins size={17} className="text-[var(--ak-brand-600)]" /> Estimated cost</div><p className="mt-3 text-xl font-bold">{formatCost(usage?.cost_microusd ?? 0)}</p><p className="mt-1 text-[10px] leading-5 text-[var(--text-tertiary)]">Internal validation pricing, not an external provider invoice.</p></Card>
          <Card className="p-4"><div className="flex items-center gap-2 text-xs font-semibold"><ShieldCheck size={17} className="text-[var(--ak-brand-600)]" /> Safety boundary</div><div className="mt-3 space-y-2">{(gateway?.safety_rules ?? []).slice(0, 4).map((rule) => <div key={rule} className="flex gap-2 text-[11px] leading-5 text-[var(--text-secondary)]"><CheckCircle size={15} className="mt-0.5 shrink-0 text-[var(--success-text)]" />{rule}</div>)}</div></Card>
          <Card className="p-4"><div className="flex items-center gap-2 text-xs font-semibold"><FileText size={17} className="text-[var(--ak-brand-600)]" /> Disabled in this sprint</div><p className="mt-2 text-[11px] leading-5 text-[var(--text-secondary)]">External providers, OCR, vector embeddings, web research, tool calls, messaging, publishing, payments and computer control. Company Brain retrieval is internal and permission-gated.</p></Card>
        </div></aside>
      </div>
    </div>
  );
}
