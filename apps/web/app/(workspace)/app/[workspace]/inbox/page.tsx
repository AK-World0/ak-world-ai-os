"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { useParams } from "next/navigation";
import { ArrowBendUpLeft } from "@phosphor-icons/react/ArrowBendUpLeft";
import { CheckCircle } from "@phosphor-icons/react/CheckCircle";
import { Clock } from "@phosphor-icons/react/Clock";
import { EnvelopeSimple } from "@phosphor-icons/react/EnvelopeSimple";
import { Globe } from "@phosphor-icons/react/Globe";
import { InstagramLogo } from "@phosphor-icons/react/InstagramLogo";
import { MagnifyingGlass } from "@phosphor-icons/react/MagnifyingGlass";
import { Robot } from "@phosphor-icons/react/Robot";
import { ShieldCheck } from "@phosphor-icons/react/ShieldCheck";
import { Sparkle } from "@phosphor-icons/react/Sparkle";
import { UserSwitch } from "@phosphor-icons/react/UserSwitch";
import { WarningCircle } from "@phosphor-icons/react/WarningCircle";
import { WhatsappLogo } from "@phosphor-icons/react/WhatsappLogo";
import { Avatar, Badge, Button, Card, CardHeader, EmptyState, Notice, PageHeader, Skeleton } from "@ak-world/ui";
import { useAuth } from "../../../../../components/auth/auth-provider";
import { apiFetch, formatRelativeTime } from "../../../../../lib/api-client";
import type {
  CommunicationChannelRead,
  CustomerConversationRead,
  CustomerExperienceOverview,
  CustomerIdentityRead,
  CustomerMessageRead,
  CustomerReplyDraftRead
} from "../../../../../lib/api-types";

type Tone = "neutral" | "brand" | "success" | "warning" | "danger" | "info";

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
  if (["resolved", "closed", "approved", "used"].includes(value)) return "success";
  if (["rejected", "failed", "cancelled"].includes(value)) return "danger";
  if (["held", "pending_approval", "pending_human", "degraded"].includes(value)) return "warning";
  if (["open", "handling", "drafting"].includes(value)) return "brand";
  return "neutral";
}

function channelIcon(channel: string) {
  if (channel === "whatsapp") return <WhatsappLogo size={15} />;
  if (channel === "email") return <EnvelopeSimple size={15} />;
  if (channel === "instagram") return <InstagramLogo size={15} />;
  return <Globe size={15} />;
}

function responseTime(seconds: number | null): string {
  if (seconds === null) return "—";
  if (seconds < 60) return `${seconds}s`;
  return `${Math.floor(seconds / 60)}m ${seconds % 60}s`;
}

function readableMessageBody(value: string) {
  if (!value || !/[<>]|&(?:nbsp|amp|lt|gt|quot|apos|#39|#\d+);/i.test(value)) {
    return value;
  }

  return value
    .replace(/<!--[\s\S]*?-->/g, "")
    .replace(/<style[\s\S]*?<\/style>/gi, "")
    .replace(/<script[\s\S]*?<\/script>/gi, "")
    .replace(/<(br|\/p|\/div|\/tr|\/li|\/h[1-6])\b[^>]*>/gi, "\n")
    .replace(/<li\b[^>]*>/gi, "• ")
    .replace(/<(td|th)\b[^>]*>/gi, " ")
    .replace(/<[^>]+>/g, " ")
    .replace(/&nbsp;/gi, " ")
    .replace(/&amp;/gi, "&")
    .replace(/&lt;/gi, "<")
    .replace(/&gt;/gi, ">")
    .replace(/&quot;/gi, '"')
    .replace(/&#39;|&apos;/gi, "'")
    .replace(/&#(\d+);/g, (_match: string, code: string) =>
      String.fromCharCode(Number(code)),
    )
    .replace(/[ \t]+\n/g, "\n")
    .replace(/\n{3,}/g, "\n\n")
    .replace(/[ \t]{2,}/g, " ")
    .trim();
}

export default function UnifiedInboxPage() {
  const params = useParams<{ workspace: string }>();
  const workspace = params.workspace ?? "ak-world";
  const { hasPermission, user } = useAuth();
  const canManage = hasPermission("inbox.manage");
  const [overview, setOverview] = useState<CustomerExperienceOverview | null>(null);
  const [channels, setChannels] = useState<CommunicationChannelRead[]>([]);
  const [customers, setCustomers] = useState<CustomerIdentityRead[]>([]);
  const [conversations, setConversations] = useState<CustomerConversationRead[]>([]);
  const [messages, setMessages] = useState<CustomerMessageRead[]>([]);
  const [drafts, setDrafts] = useState<CustomerReplyDraftRead[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [composer, setComposer] = useState("");
  const [loading, setLoading] = useState(true);
  const [messageLoading, setMessageLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [actingId, setActingId] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [o, ch, cu, co, dr] = await Promise.all([
        apiFetch<CustomerExperienceOverview>(`/api/backend/api/v1/workspaces/${workspace}/customer-experience/overview`),
        apiFetch<CommunicationChannelRead[]>(`/api/backend/api/v1/workspaces/${workspace}/customer-experience/channels`),
        apiFetch<CustomerIdentityRead[]>(`/api/backend/api/v1/workspaces/${workspace}/customer-experience/customers`),
        apiFetch<CustomerConversationRead[]>(`/api/backend/api/v1/workspaces/${workspace}/customer-experience/conversations`),
        apiFetch<CustomerReplyDraftRead[]>(`/api/backend/api/v1/workspaces/${workspace}/customer-experience/reply-drafts`)
      ]);
      setOverview(o);
      setChannels(ch);
      setCustomers(cu);
      setConversations(co);
      setDrafts(dr);
      setSelectedId((current) => current && co.some((item) => item.id === current) ? current : co[0]?.id ?? null);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to load Unified Inbox.");
    } finally {
      setLoading(false);
    }
  }, [workspace]);

  useEffect(() => { void load(); }, [load]);

  useEffect(() => {
    if (!selectedId) {
      setMessages([]);
      return;
    }
    setMessageLoading(true);
    void apiFetch<CustomerMessageRead[]>(`/api/backend/api/v1/workspaces/${workspace}/customer-experience/conversations/${selectedId}/messages`)
      .then(setMessages)
      .catch((caught) => setError(caught instanceof Error ? caught.message : "Unable to load messages."))
      .finally(() => setMessageLoading(false));
  }, [selectedId, workspace]);

  const filtered = useMemo(() => {
    const normalized = query.trim().toLowerCase();
    if (!normalized) return conversations;
    return conversations.filter((item) => [item.customer_name, item.subject, item.last_message_preview, item.intent, item.channel_name].some((value) => (value ?? "").toLowerCase().includes(normalized)));
  }, [conversations, query]);

  const selected = conversations.find((item) => item.id === selectedId) ?? null;
  const selectedCustomer = customers.find((item) => item.id === selected?.customer_id) ?? null;
  const selectedDrafts = drafts.filter((item) => item.conversation_id === selectedId);
  const latestDraft = selectedDrafts[0] ?? null;

  async function updateConversation(payload: Record<string, unknown>) {
    if (!selected) return;
    setActingId("conversation");
    setError(null);
    try {
      await apiFetch<CustomerConversationRead>(`/api/backend/api/v1/workspaces/${workspace}/customer-experience/conversations/${selected.id}`, {
        method: "PATCH",
        body: JSON.stringify(payload)
      });
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to update conversation.");
    } finally {
      setActingId(null);
    }
  }

  async function saveInternalDraft(event: React.FormEvent) {
    event.preventDefault();
    if (!selected || !composer.trim()) return;
    setActingId("save-draft");
    setError(null);
    try {
      await apiFetch<CustomerMessageRead>(`/api/backend/api/v1/workspaces/${workspace}/customer-experience/conversations/${selected.id}/messages`, {
        method: "POST",
        body: JSON.stringify({
          message_key: `msg-draft-${Date.now()}`,
          direction: "outbound",
          sender_type: "human",
          sender_id: user.id,
          sender_name: user.full_name,
          body_text: composer.trim(),
          status: "draft",
          intent: selected.intent,
          sentiment: "neutral",
          external_action: false,
          metadata: { external_action: false, source: "unified_inbox" }
        })
      });
      setComposer("");
      const updatedMessages = await apiFetch<CustomerMessageRead[]>(`/api/backend/api/v1/workspaces/${workspace}/customer-experience/conversations/${selected.id}/messages`);
      setMessages(updatedMessages);
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to save draft.");
    } finally {
      setActingId(null);
    }
  }

  async function prepareGovernedDraft() {
    if (!selected) return;
    setActingId("ai-draft");
    setError(null);
    const lastInbound = [...messages].reverse().find((item) => item.direction === "inbound");
    const draftText = selected.priority === "P1"
      ? `Thank you for the update. We have recorded the issue as urgent and assigned human ownership. We are reviewing the evidence now and will provide a verified update without making an unconfirmed production commitment.`
      : `Thank you for your message regarding ${selected.subject || selected.intent}. We have reviewed the available context and prepared the next steps for human confirmation.`;
    try {
      await apiFetch<CustomerReplyDraftRead>(`/api/backend/api/v1/workspaces/${workspace}/customer-experience/reply-drafts`, {
        method: "POST",
        body: JSON.stringify({
          conversation_id: selected.id,
          draft_text: draftText,
          risk_level: selected.priority,
          source_context: lastInbound ? [{ message_id: lastInbound.id, excerpt: lastInbound.body_text.slice(0, 240) }] : [],
          warnings: selected.priority === "P1" ? ["High-risk customer reply requires Approval Center review."] : [],
          metadata: { generated_by: "deterministic_frontend_template", external_action: false }
        })
      });
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to prepare governed draft.");
    } finally {
      setActingId(null);
    }
  }

  async function reviewDraft(item: CustomerReplyDraftRead, decision: "approve" | "reject" | "use") {
    setActingId(item.id);
    setError(null);
    try {
      await apiFetch<CustomerReplyDraftRead>(`/api/backend/api/v1/workspaces/${workspace}/customer-experience/reply-drafts/${item.id}/review`, {
        method: "POST",
        body: JSON.stringify({ decision, note: `${label(decision)} recorded in Unified Inbox; no external delivery.` })
      });
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to review draft. High-risk drafts require Approval Center approval first.");
    } finally {
      setActingId(null);
    }
  }

  return (
    <div className="ak-tail-inbox space-y-6">
      <PageHeader
        badges={<><Badge tone="brand">Module 12</Badge><Badge tone="success">Persistent inbox records</Badge><Badge>Outbound connectors disabled</Badge></>}
        title="Unified Inbox"
        description="Customer conversations and message history normalized across channels with persistent identity, governed drafts, human assignment and no uncontrolled external delivery."
        actions={<div className="flex flex-wrap gap-2"><Button variant="secondary" disabled={!selected || !canManage} onClick={() => void updateConversation({ assigned_user_id: user.id, status: "pending_human", unread_count: 0 })}><UserSwitch size={16} /> Assign to me</Button><Button disabled={!selected || !canManage || selected?.status === "resolved"} onClick={() => void updateConversation({ status: "resolved", unread_count: 0 })}><CheckCircle size={16} /> Resolve internally</Button></div>}
      />

      {error ? <Notice tone="danger" icon={<WarningCircle size={19} />} title="Unified Inbox action failed">{error}</Notice> : null}

      {loading || !overview ? <div className="ak-tail-inbox-metrics">{Array.from({ length: 4 }).map((_, index) => <Skeleton key={index} className="h-28" />)}</div> : <section className="ak-tail-inbox-metrics" aria-label="Unified inbox overview">
        <article><span><EnvelopeSimple size={20} weight="duotone" /></span><div><small>Unread Messages</small><strong>{overview.unread_messages}</strong><p>{overview.open_conversations} open conversations</p></div></article>
        <article><span><Robot size={20} weight="duotone" /></span><div><small>AI Handling</small><strong>{overview.ai_handling}</strong><p>{overview.reply_drafts_held} drafts held</p></div></article>
        <article><span><UserSwitch size={20} weight="duotone" /></span><div><small>Human Assigned</small><strong>{overview.human_assigned}</strong><p>{overview.open_escalations} escalations</p></div></article>
        <article><span><Clock size={20} weight="duotone" /></span><div><small>Median Response</small><strong>{responseTime(overview.median_first_response_seconds)}</strong><p>{overview.active_channels} connected channels</p></div></article>
      </section>}

      <Card className="ak-tail-inbox-shell overflow-hidden">
        <div className="ak-tail-inbox-layout grid min-h-[720px] xl:grid-cols-[330px_minmax(0,1fr)_330px]">
          <aside className="ak-tail-inbox-mailbox border-b border-[var(--border-subtle)] xl:border-b-0 xl:border-r">
            <div className="ak-tail-inbox-mailbox-tools border-b border-[var(--border-subtle)] p-4">
              <div className="ak-tail-inbox-mailbox-head"><div><small>MAILBOX</small><h2>Inbox</h2></div><Badge tone="brand">{conversations.length}</Badge></div>
              <div className="flex items-center gap-2 rounded-[var(--radius-md)] border border-[var(--border-subtle)] bg-[var(--surface-card)] px-3"><MagnifyingGlass size={17} className="text-[var(--text-tertiary)]" /><input className="h-10 min-w-0 flex-1 bg-transparent text-sm outline-none" aria-label="Search unified inbox" placeholder="Search inbox..." value={query} onChange={(event) => setQuery(event.target.value)} /></div>
              <div className="mt-3 flex flex-wrap gap-2"><Badge tone="brand">All {conversations.length}</Badge><Badge>Unread {overview?.unread_messages ?? 0}</Badge><Badge tone="warning">Human {overview?.human_assigned ?? 0}</Badge></div>
            </div>
            {loading ? <div className="space-y-3 p-4">{Array.from({ length: 5 }).map((_, index) => <Skeleton key={index} className="h-24" />)}</div> : filtered.length ? <div className="divide-y divide-[var(--border-subtle)]">{filtered.map((item) => <button type="button" key={item.id} onClick={() => setSelectedId(item.id)} className={`w-full p-4 text-left ${selectedId === item.id ? "bg-[var(--ak-brand-50)]" : "hover:bg-[var(--surface-muted)]"}`}><div className="flex items-start gap-3"><Avatar name={item.customer_name} size="sm" /><div className="min-w-0 flex-1"><div className="flex items-center justify-between gap-2"><p className="truncate text-sm font-semibold">{item.customer_name}</p><span className="text-[10px] text-[var(--text-tertiary)]">{item.last_message_at ? formatRelativeTime(item.last_message_at) : "No messages"}</span></div><p className="mt-1 truncate text-xs font-medium">{item.subject || "No subject"}</p><p className="mt-1 truncate text-xs text-[var(--text-secondary)]">{item.last_message_preview || "Conversation created"}</p><div className="mt-3 flex items-center justify-between gap-2"><div className="flex items-center gap-1.5 text-[11px] text-[var(--text-secondary)]">{channelIcon(item.channel_type)}{item.channel_name}</div><div className="flex items-center gap-2"><Badge tone={toneForPriority(item.priority)}>{item.priority}</Badge>{item.unread_count ? <span className="flex h-5 min-w-5 items-center justify-center rounded-full bg-[var(--ak-brand-600)] px-1 text-[10px] font-bold text-white">{item.unread_count}</span> : null}</div></div></div></div></button>)}</div> : <div className="p-5"><EmptyState icon={<EnvelopeSimple size={32} />} title="No conversations" description="Persistent conversation records will appear here." /></div>}
          </aside>

          <main className="ak-tail-inbox-thread flex min-w-0 flex-col border-b border-[var(--border-subtle)] xl:border-b-0 xl:border-r">
            {selected ? <>
              <div className="flex flex-col gap-3 border-b border-[var(--border-subtle)] px-5 py-4 sm:flex-row sm:items-center sm:justify-between"><div className="flex items-center gap-3"><Avatar name={selected.customer_name} /><div><div className="flex flex-wrap items-center gap-2"><p className="text-sm font-semibold">{selected.customer_name}</p><Badge tone={toneForPriority(selected.priority)}>{selected.priority}</Badge><Badge tone={toneForStatus(selected.status)}>{label(selected.status)}</Badge></div><p className="mt-1 text-xs text-[var(--text-secondary)]">{selected.channel_name} · {selected.intent ? label(selected.intent) : "Intent unknown"} · {selected.account_name ? "CRM linked" : "Standalone customer"}</p></div></div><div className="flex gap-2"><Button variant="secondary" size="sm" disabled={!canManage || actingId === "conversation"} onClick={() => void updateConversation({ assigned_user_id: user.id, unread_count: 0, status: "pending_human" })}><UserSwitch size={15} /> Assign</Button></div></div>

              <div className="flex-1 space-y-5 bg-[var(--surface-muted)]/50 p-5">
                <div className="mx-auto max-w-3xl rounded-[var(--radius-md)] border border-[var(--border-subtle)] bg-[var(--surface-card)] p-3 text-center text-xs text-[var(--text-secondary)]">Persistent internal conversation record · No connector delivery</div>
                {messageLoading ? <div className="space-y-4">{Array.from({ length: 4 }).map((_, index) => <Skeleton key={index} className={`h-24 ${index % 2 ? "ml-auto w-3/4" : "w-3/4"}`} />)}</div> : messages.length ? messages.map((message) => { const customerSide = message.direction === "inbound"; const aiSide = message.sender_type === "agent"; return <div key={message.id} className={`flex ${customerSide ? "justify-start" : "justify-end"}`}><div className={`max-w-[84%] rounded-[var(--radius-lg)] border p-4 ${customerSide ? "border-[var(--border-subtle)] bg-[var(--surface-card)]" : aiSide ? "border-[var(--ak-brand-100)] bg-[var(--ak-brand-50)] text-[var(--ak-brand-700)]" : "border-transparent bg-[var(--ak-brand-600)] text-white"}`}><div className="flex items-center justify-between gap-4"><p className="text-xs font-semibold">{message.sender_name || label(message.sender_type)}</p><span className={`text-[10px] ${!customerSide && !aiSide ? "text-white/70" : "text-[var(--text-tertiary)]"}`}>{formatRelativeTime(message.created_at)}</span></div><p className="mt-2 whitespace-pre-wrap break-words text-sm leading-6">{readableMessageBody(message.body_text)}</p><div className="mt-3 flex flex-wrap gap-2"><Badge tone={message.external_action ? "danger" : "neutral"}>{message.status}</Badge>{message.direction === "outbound" ? <Badge tone="warning">Not sent</Badge> : null}</div></div></div>; }) : <EmptyState icon={<EnvelopeSimple size={32} />} title="No messages" description="Record an inbound message or save an internal draft." />}
                <div className="mx-auto max-w-3xl rounded-[var(--radius-md)] border border-[var(--success-border)] bg-[var(--success-bg)] p-3 text-xs text-[var(--success-text)]"><div className="flex items-center justify-center gap-2"><CheckCircle size={15} /> All records remain inside the governed workspace. External action is false.</div></div>
              </div>

              <form onSubmit={saveInternalDraft} className="border-t border-[var(--border-subtle)] bg-[var(--surface-card)] p-4"><div className="rounded-[var(--radius-lg)] border border-[var(--border-subtle)] p-3"><textarea className="min-h-24 w-full resize-none bg-transparent text-sm leading-6 outline-none placeholder:text-[var(--text-tertiary)]" aria-label="Internal reply draft composer" placeholder="Write an internal draft. Nothing will be sent..." value={composer} onChange={(event) => setComposer(event.target.value)} /><div className="mt-3 flex flex-col gap-3 border-t border-[var(--border-subtle)] pt-3 sm:flex-row sm:items-center sm:justify-between"><Button type="button" variant="ghost" size="sm" disabled={!canManage || actingId === "ai-draft"} onClick={() => void prepareGovernedDraft()}><Sparkle size={17} /> Prepare governed draft</Button><Button type="submit" size="sm" disabled={!canManage || !composer.trim() || actingId === "save-draft"}><ArrowBendUpLeft size={15} /> Save internal draft</Button></div></div><p className="mt-2 text-[11px] text-[var(--text-tertiary)]">No Send button is enabled in this sprint. Drafts remain internal records.</p></form>
            </> : <div className="grid flex-1 place-items-center p-8"><EmptyState icon={<EnvelopeSimple size={36} />} title="Select a conversation" description="Choose a persistent conversation to inspect messages, assignments and governed drafts." /></div>}
          </main>

          <aside className="ak-tail-inbox-context p-5">
            {selected && selectedCustomer ? <div className="space-y-5">
              <div><div className="flex items-center gap-3"><Avatar name={selectedCustomer.display_name} size="lg" /><div><p className="text-sm font-semibold">{selectedCustomer.display_name}</p><p className="mt-1 text-xs text-[var(--text-secondary)]">{selectedCustomer.industry || "Industry not set"} · {selectedCustomer.plan_name || "No plan"}</p></div></div><div className="mt-4 flex flex-wrap gap-2"><Badge tone={selectedCustomer.health_score >= 85 ? "success" : "warning"}>Health {selectedCustomer.health_score}</Badge><Badge tone="brand">{selectedCustomer.conversation_count} conversations</Badge></div></div>
              <div className="border-t border-[var(--border-subtle)] pt-5"><p className="text-xs font-semibold uppercase tracking-wide text-[var(--text-tertiary)]">Unified identity</p><div className="mt-3 space-y-3 text-sm"><div className="flex items-center justify-between gap-3"><span className="text-[var(--text-secondary)]">Contact</span><span className="font-medium">{selectedCustomer.primary_contact_name || "Not set"}</span></div><div className="flex items-center justify-between gap-3"><span className="text-[var(--text-secondary)]">CRM account</span><span className="font-medium">{selectedCustomer.account_name ? "Linked" : "Not linked"}</span></div><div className="flex items-center justify-between gap-3"><span className="text-[var(--text-secondary)]">Assigned</span><span className="font-medium">{selected.assigned_user_name ?? selected.assigned_agent_name ?? "Unassigned"}</span></div></div></div>
              <div className="rounded-[var(--radius-lg)] border border-[var(--ak-brand-100)] bg-[var(--ak-brand-50)] p-4 text-[var(--ak-brand-700)]"><div className="flex items-center gap-2"><Robot size={18} weight="duotone" /><p className="text-sm font-semibold">Governed reply draft</p></div>{latestDraft ? <><p className="mt-3 text-xs leading-5">{latestDraft.draft_text}</p><div className="mt-3 flex flex-wrap gap-2"><Badge tone={toneForStatus(latestDraft.status)}>{label(latestDraft.status)}</Badge><Badge tone={toneForPriority(latestDraft.risk_level)}>{latestDraft.risk_level}</Badge></div>{latestDraft.approval_request_id && latestDraft.status === "held" ? <p className="mt-3 text-[11px] leading-5">Approval Center decision is required before this high-risk draft can be approved.</p> : null}<div className="mt-4 flex flex-wrap gap-2">{latestDraft.status === "draft" ? <Button size="sm" disabled={!canManage || actingId === latestDraft.id} onClick={() => void reviewDraft(latestDraft, "approve")}>Approve internally</Button> : null}{latestDraft.status === "approved" ? <Button size="sm" disabled={!canManage || actingId === latestDraft.id} onClick={() => void reviewDraft(latestDraft, "use")}>Mark used</Button> : null}{["draft", "held", "approved"].includes(latestDraft.status) ? <Button size="sm" variant="secondary" disabled={!canManage || actingId === latestDraft.id} onClick={() => void reviewDraft(latestDraft, "reject")}>Reject</Button> : null}</div></> : <><p className="mt-3 text-xs leading-5">Prepare a deterministic context-aware draft. High-risk replies are held for Approval Center review.</p><Button size="sm" className="mt-4 w-full" disabled={!canManage || actingId === "ai-draft"} onClick={() => void prepareGovernedDraft()}>Prepare governed draft</Button></>}</div>
              <div className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4"><p className="text-xs font-semibold uppercase tracking-wide text-[var(--text-tertiary)]">Conversation control</p><div className="mt-3 space-y-2"><Button variant="secondary" size="sm" className="w-full justify-between" disabled={!canManage} onClick={() => void updateConversation({ unread_count: 0 })}>Mark read <CheckCircle size={14} /></Button><Button variant="secondary" size="sm" className="w-full justify-between" disabled={!canManage} onClick={() => void updateConversation({ priority: selected.priority === "P1" ? "P1" : "P2", status: "pending_human", assigned_user_id: user.id })}>Escalate internally <UserSwitch size={14} /></Button></div></div>
            </div> : <EmptyState icon={<Robot size={32} />} title="No customer selected" description="Conversation context will appear here." />}
          </aside>
        </div>
      </Card>

      <div className="grid gap-6 xl:grid-cols-2">
        <Card><CardHeader title="Channel registry" description="Connection state is explicit. Outbound delivery remains disabled until approved connector sprints." /><div className="grid gap-3 p-5 sm:grid-cols-2">{channels.length ? channels.map((channel) => <div key={channel.id} className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4"><div className="flex items-center justify-between gap-3"><div className="flex items-center gap-2">{channelIcon(channel.channel_type)}<p className="text-sm font-semibold">{channel.display_name}</p></div><Badge tone={channel.status === "connected" ? "success" : channel.status === "degraded" ? "warning" : "neutral"}>{label(channel.status)}</Badge></div><p className="mt-3 text-xs text-[var(--text-secondary)]">{channel.open_conversation_count} open · Outbound {channel.outbound_enabled ? "enabled" : "disabled"}</p></div>) : <p className="text-sm text-[var(--text-secondary)]">No channel records configured.</p>}</div></Card>
        <Card><CardHeader title="Routing policy" description="How records move between AI preparation, human ownership and future connectors." /><div className="space-y-3 p-5">{[["Routine support", "AI may classify, retrieve approved context and prepare an internal draft.", "success"], ["Sensitive customer issue", "Draft is held and routed to an authorized human or Approval Center.", "warning"], ["External delivery", "Blocked until connector credentials, scopes, approval rules and staging tests are complete.", "danger"]].map(([title, detail, tone]) => <div key={title} className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4"><div className="flex items-start gap-3"><Badge tone={tone as Tone}>{tone === "success" ? "PREP" : tone === "warning" ? "GATE" : "BLOCK"}</Badge><div><p className="text-sm font-semibold">{title}</p><p className="mt-1 text-xs leading-5 text-[var(--text-secondary)]">{detail}</p></div></div></div>)}</div></Card>
      </div>

      <Notice tone="warning" icon={<ShieldCheck size={19} />} title="No live customer message is sent">Saving or approving a draft changes internal governed state only. Gmail, WhatsApp, social, web-chat delivery, calling and customer-facing automation remain disabled.</Notice>
    </div>
  );
}
