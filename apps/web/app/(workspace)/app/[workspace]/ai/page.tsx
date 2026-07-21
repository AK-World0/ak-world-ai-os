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
import { Avatar, Badge, Notice, Skeleton } from "@ak-world/ui";
import { useAuth } from "../../../../../components/auth/auth-provider";
import { apiFetch, formatRelativeTime } from "../../../../../lib/api-client";
import type {
  AIExecutionRead,
  AIGatewayStatus,
  AIProviderRead,
  AIRoutePolicyRead,
  AIUsageSummary,
  KnowledgeCitationRead
} from "../../../../../lib/api-types";

interface ConversationMessage {
  id: string;
  role: "user" | "assistant";
  text: string;
  execution?: AIExecutionRead;
}

interface AIWorkspaceConversationReadLocal {
  id: string;
  title: string;
  mode: string;
  status: string;
}

interface AIWorkspaceMessageReadLocal {
  id: string;
  role: "user" | "assistant";
  content: string;
  execution_id: string | null;
}

interface AIWorkspaceTurnReadLocal {
  conversation: AIWorkspaceConversationReadLocal;
  user_message: AIWorkspaceMessageReadLocal;
  assistant_message: AIWorkspaceMessageReadLocal;
  execution_id: string;
  provider_key: string;
  model_key: string;
  cost_microusd: number;
  total_tokens: number;
}

const promptSuggestions = [
  "Summarize this business update and flag attention risks",
  "Turn these notes into an executive action plan",
  "Review this process for governance or operational gaps",
  "Answer using approved Company Brain evidence"
];

const initialMessages: ConversationMessage[] = [{
  id: "welcome",
  role: "assistant",
  text: "Welcome to AK World Intelligence. I can run governed business analysis, summarize operational context, identify attention risks, and use approved Company Brain evidence when enabled. External tools and business actions remain protected."
}];

function formatCost(microusd: number): string {
  return `$${(microusd / 1_000_000).toFixed(6)}`;
}

function getBrainCitations(execution?: AIExecutionRead): KnowledgeCitationRead[] {
  const value = execution?.output_data?.brain_citations;
  return Array.isArray(value) ? value as KnowledgeCitationRead[] : [];
}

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
  const [historyQuery, setHistoryQuery] = useState("");
  const [selectedExecutionId, setSelectedExecutionId] = useState<string | null>(null);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [sending, setSending] = useState(false);
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const base = `/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/ai`;
      const [gatewayData, providerData, routeData] = await Promise.all([
        apiFetch<AIGatewayStatus>(`${base}/status`),
        apiFetch<AIProviderRead[]>(`${base}/providers`),
        apiFetch<AIRoutePolicyRead[]>(`${base}/routes`)
      ]);
      setGateway(gatewayData);
      setProviders(providerData);
      setRoutes(routeData);

      if (canViewUsage) {
        const [usageData, executionData] = await Promise.all([
          apiFetch<AIUsageSummary>(`${base}/usage?period_days=30`),
          apiFetch<AIExecutionRead[]>(`${base}/executions?limit=20`)
        ]);
        setUsage(usageData);
        setExecutions(executionData);
      }
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to load the governed AI gateway.");
    } finally {
      setLoading(false);
    }
  }, [canViewUsage, workspace]);

  useEffect(() => {
    void load();
  }, [load]);

  const activeProvider = useMemo(
    () => providers.find((item) => item.status === "active") ?? null,
    [providers]
  );

  const activeRoute = routes.find(
    (item) => item.enabled && item.task_type === (
      useBrain ? "text.company_brain_analysis" : "text.safe_analysis"
    )
  ) ?? routes.find((item) => item.enabled) ?? null;

  const visibleExecutions = useMemo(() => {
    const query = historyQuery.trim().toLowerCase();
    if (!query) return executions;
    return executions.filter((item) =>
      `${item.input_preview} ${item.output_text ?? ""} ${item.model_name}`.toLowerCase().includes(query)
    );
  }, [executions, historyQuery]);

  function newAnalysis() {
    setMessages(initialMessages);
    setComposer("");
    setSelectedExecutionId(null);
    setConversationId(null);
    setError(null);
  }

  function openExecution(execution: AIExecutionRead) {
    setSelectedExecutionId(execution.id);
    setMessages([
      {
        id: `history-user-${execution.id}`,
        role: "user",
        text: execution.input_preview
      },
      {
        id: execution.id,
        role: "assistant",
        text: execution.output_text ?? "Analysis completed.",
        execution
      }
    ]);
  }

  async function copyMessage(message: ConversationMessage) {
    try {
      await navigator.clipboard.writeText(message.text);
      setCopiedId(message.id);
      window.setTimeout(() => setCopiedId(null), 1400);
    } catch {
      setError("Copy was blocked by the browser.");
    }
  }

  async function executeAnalysis() {
    const input = composer.trim();
    if (!input || !canExecute || sending) return;

    const optimisticUserId = `user-${Date.now()}`;

    setMessages((current) => [
      ...current,
      { id: optimisticUserId, role: "user", text: input }
    ]);
    setComposer("");
    setSending(true);
    setError(null);

    try {
      const intelligenceBase =
        `/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/intelligence`;

      let activeConversationId = conversationId;

      if (!activeConversationId) {
        const conversation = await apiFetch<AIWorkspaceConversationReadLocal>(
          `${intelligenceBase}/workspace/conversations`,
          {
            method: "POST",
            body: JSON.stringify({
              title: input.length > 72 ? `${input.slice(0, 69)}...` : input,
              mode: "chat",
              metadata: {
                surface: "ai-workspace",
                persistent_history: true,
                external_actions_requested: false
              }
            })
          }
        );

        activeConversationId = conversation.id;
        setConversationId(conversation.id);
      }

      const turn = await apiFetch<AIWorkspaceTurnReadLocal>(
        `${intelligenceBase}/workspace/conversations/${encodeURIComponent(activeConversationId)}/messages`,
        {
          method: "POST",
          body: JSON.stringify({
            content: input,
            use_company_brain: useBrain,
            brain_limit: 5,
            idempotency_key: `workspace-chat-${Date.now()}-${Math.random().toString(16).slice(2)}`,
            metadata: {
              surface: "ai-workspace",
              external_actions_requested: false,
              company_brain_requested: useBrain,
              conversational_mode: true
            }
          })
        }
      );

      const execution = await apiFetch<AIExecutionRead>(
        `/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/ai/executions/${encodeURIComponent(turn.execution_id)}`
      );

      setMessages((current) => [
        ...current,
        {
          id: turn.assistant_message.id,
          role: "assistant",
          text: turn.assistant_message.content,
          execution
        }
      ]);

      setSelectedExecutionId(execution.id);

      setExecutions((current) => [
        execution,
        ...current.filter((item) => item.id !== execution.id)
      ].slice(0, 20));

      if (canViewUsage) {
        setUsage(await apiFetch<AIUsageSummary>(
          `/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/ai/usage?period_days=30`
        ));
      }
    } catch (caught) {
      const message = caught instanceof Error
        ? caught.message
        : "The governed AI conversation failed.";

      setError(message);

      setMessages((current) => [
        ...current,
        {
          id: `error-${Date.now()}`,
          role: "assistant",
          text: `Chat failed safely: ${message}`
        }
      ]);
    } finally {
      setSending(false);
    }
  }

  if (loading) {
    return (
      <div className="ak-ai-chat-loading">
        <Skeleton className="h-[760px]" />
        <Skeleton className="h-[760px]" />
        <Skeleton className="h-[760px]" />
      </div>
    );
  }

  return (
    <div className="ak-ai-chat-page">
      <div className="ak-ai-chat-heading">
        <div>
          <div className="ak-ai-chat-breadcrumb">
            <span>Home</span>
            <span>/</span>
            <strong>AI Chat</strong>
          </div>
          <h1>AI Workspace</h1>
          <p>Governed intelligence with live routing, metering and Company Brain evidence.</p>
        </div>
        <div className="ak-ai-chat-heading-badges">
          <Badge tone="success">Gateway online</Badge>
          {useBrain ? <Badge tone="brand">Company Brain</Badge> : null}
          <Badge tone="info">{activeRoute?.primary_model_key ?? "No route"}</Badge>
        </div>
      </div>

      {error ? (
        <div className="ak-ai-chat-notice">
          <Notice tone="danger" icon={<WarningCircle size={18} />} title="Gateway notice">
            {error}
          </Notice>
        </div>
      ) : null}

      {!canExecute ? (
        <div className="ak-ai-chat-notice">
          <Notice tone="warning" icon={<ShieldCheck size={18} />} title="Read-only access">
            Your role can inspect the AI workspace but cannot execute governed AI tasks.
          </Notice>
        </div>
      ) : null}

      <div className="ak-ai-chat-grid">
        <aside className="ak-ai-chat-card ak-ai-chat-history">
          <div className="ak-ai-chat-panel-title">
            <h2>Chats</h2>
          </div>

          <button type="button" className="ak-ai-chat-new" onClick={newAnalysis}>
            <Plus size={16} weight="bold" />
            New Chat
          </button>

          <label className="ak-ai-chat-search">
            <MagnifyingGlass size={16} />
            <input
              value={historyQuery}
              onChange={(event) => setHistoryQuery(event.target.value)}
              aria-label="Search AI execution history"
              placeholder="Search conversations..."
            />
          </label>

          <div className="ak-ai-chat-history-scroll">
            {visibleExecutions.length ? (
              <>
                <div className="ak-ai-chat-history-label">
                  <i className="icon-star" />
                  Recent
                </div>
                <div className="ak-ai-chat-history-list">
                  {visibleExecutions.map((item, index) => (
                    <button
                      type="button"
                      key={item.id}
                      className={`ak-ai-chat-history-item ${
                        selectedExecutionId === item.id || (!selectedExecutionId && index === 0)
                          ? "is-active"
                          : ""
                      }`}
                      onClick={() => openExecution(item)}
                    >
                      <span className="ak-ai-chat-history-copy">
                        <strong>{item.input_preview}</strong>
                        <small>{formatRelativeTime(item.created_at)}</small>
                      </span>
                      <span className="ak-ai-chat-count">{item.total_tokens}</span>
                    </button>
                  ))}
                </div>
              </>
            ) : (
              <div className="ak-ai-chat-empty-history">
                <Sparkle size={22} />
                <strong>No conversations yet</strong>
                <span>Run your first governed analysis to start the history.</span>
              </div>
            )}
          </div>
        </aside>

        <section className="ak-ai-chat-card ak-ai-chat-thread">
          <div className="ak-ai-chat-thread-header">
            <div className="ak-ai-chat-agent">
              <span className="ak-ai-chat-agent-icon">
                <Sparkle size={18} weight="fill" />
              </span>
              <span>
                <strong>AK World Intelligence</strong>
                <small>Safe analysis · live route · no external actions</small>
              </span>
            </div>
            <div className="ak-ai-chat-live">
              <span />
              Live
            </div>
          </div>

          <div className="ak-ai-chat-suggestions">
            {promptSuggestions.map((prompt, index) => (
              <button
                type="button"
                key={prompt}
                onClick={() => {
                  setComposer(prompt);
                  if (index === promptSuggestions.length - 1 && canRetrieve) {
                    setUseBrain(true);
                  }
                }}
              >
                <i className={index === 0 ? "icon-sparkles" : index === 1 ? "icon-file-text" : index === 2 ? "icon-shield-check" : "icon-brain"} />
                {prompt}
              </button>
            ))}
          </div>

          <div className="ak-ai-chat-messages">
            {messages.map((message) => {
              const citations = getBrainCitations(message.execution);

              if (message.role === "user") {
                return (
                  <div key={message.id} className="ak-ai-chat-message is-user">
                    <div className="ak-ai-chat-message-column">
                      <div className="ak-ai-chat-user-bubble">{message.text}</div>
                      <span className="ak-ai-chat-time">You · just now</span>
                    </div>
                    <img
                      alt="User"
                      className="ak-ai-chat-user-avatar"
                      src="/ui-original/dreams/assets/avatar-01-C0dz1640.jpg"
                    />
                  </div>
                );
              }

              return (
                <div key={message.id} className="ak-ai-chat-message is-assistant">
                  <span className="ak-ai-chat-assistant-avatar">
                    <Sparkle size={15} weight="fill" />
                  </span>

                  <div className="ak-ai-chat-message-column">
                    <div className="ak-ai-chat-assistant-bubble">
                      <div className="ak-ai-chat-answer-header">
                        <strong>AK World Intelligence</strong>
                        <span>Governed response</span>
                      </div>
                      <p>{message.text}</p>

                      {citations.length ? (
                        <div className="ak-ai-chat-citations">
                          {citations.map((citation) => (
                            <div key={citation.citation_id} className="ak-ai-chat-citation">
                              <div>
                                <strong>[{citation.rank}] {citation.source_name}</strong>
                                <span>
                                  {citation.filename}
                                  {citation.page_number ? ` · p.${citation.page_number}` : ""}
                                </span>
                              </div>
                              <p>{citation.excerpt}</p>
                            </div>
                          ))}
                        </div>
                      ) : null}
                    </div>

                    <div className="ak-ai-chat-message-tools">
                      <button
                        type="button"
                        onClick={() => void copyMessage(message)}
                        aria-label="Copy response"
                        title="Copy response"
                      >
                        <i className={copiedId === message.id ? "icon-check" : "icon-copy"} />
                      </button>
                      <button
                        type="button"
                        onClick={() => setComposer(message.text)}
                        aria-label="Use response as a new prompt"
                        title="Use again"
                      >
                        <i className="icon-refresh-cw" />
                      </button>
                      {message.execution ? (
                        <span>
                          {message.execution.model_name} · {message.execution.total_tokens} tokens ·{" "}
                          {formatCost(message.execution.cost_microusd)} · {message.execution.latency_ms} ms
                        </span>
                      ) : null}
                    </div>
                  </div>
                </div>
              );
            })}

            {sending ? (
              <div className="ak-ai-chat-message is-assistant">
                <span className="ak-ai-chat-assistant-avatar">
                  <Sparkle size={15} weight="fill" />
                </span>
                <div className="ak-ai-chat-typing">
                  <span />
                  <span />
                  <span />
                  Routing and metering the safe analysis...
                </div>
              </div>
            ) : null}
          </div>

          <div className="ak-ai-chat-composer">
            <div className="ak-ai-chat-composer-row">
              <button
                type="button"
                disabled
                className="ak-ai-chat-tool-button"
                aria-label="File attachment is not enabled"
                title="File attachment is not enabled"
              >
                <Paperclip size={18} />
              </button>

              <button
                type="button"
                disabled={!canRetrieve}
                className={`ak-ai-chat-tool-button ${useBrain ? "is-active" : ""}`}
                onClick={() => setUseBrain((value) => !value)}
                aria-pressed={useBrain}
                aria-label={useBrain ? "Disable Company Brain" : "Enable Company Brain"}
                title={useBrain ? "Company Brain enabled" : "Enable Company Brain"}
              >
                <Brain size={18} weight={useBrain ? "fill" : "regular"} />
              </button>

              <textarea
                value={composer}
                onChange={(event) => setComposer(event.target.value)}
                onKeyDown={(event) => {
                  if ((event.ctrlKey || event.metaKey) && event.key === "Enter") {
                    void executeAnalysis();
                  }
                }}
                rows={1}
                maxLength={activeRoute?.max_input_chars ?? 12000}
                aria-label="Safe AI analysis input"
                placeholder={
                  useBrain
                    ? "Ask using approved Company Brain evidence..."
                    : "Type your message..."
                }
              />

              <button
                type="button"
                disabled={!composer.trim() || !canExecute || sending}
                className="ak-ai-chat-send"
                onClick={() => void executeAnalysis()}
                aria-label="Run governed AI analysis"
                title="Send message"
              >
                <ArrowUp size={18} weight="bold" />
              </button>
            </div>
            <div className="ak-ai-chat-composer-meta">
              <span>{useBrain ? "Company Brain route" : "Safe analysis route"}</span>
              <span>Ctrl/Cmd + Enter to send · external actions disabled</span>
            </div>
          </div>
        </section>

        <aside className="ak-ai-chat-card ak-ai-chat-settings">
          <div className="ak-ai-chat-panel-title">
            <h2>AI Settings</h2>
            <span className="ak-ai-chat-status-dot" />
          </div>

          <div className="ak-ai-chat-setting">
            <label>Model</label>
            <select value={activeRoute?.primary_model_key ?? ""} disabled>
              <option value={activeRoute?.primary_model_key ?? ""}>
                {activeRoute?.primary_model_key ?? "No active route"}
              </option>
            </select>
            <small>{activeProvider?.display_name ?? "No active provider"}</small>
          </div>

          <div className="ak-ai-chat-setting">
            <div className="ak-ai-chat-setting-line">
              <label>Temperature</label>
              <span>Policy managed</span>
            </div>
            <input type="range" min="0" max="2" step="0.1" value="0.2" disabled readOnly />
            <div className="ak-ai-chat-range-labels">
              <span>0.0</span>
              <span>2.0</span>
            </div>
          </div>

          <div className="ak-ai-chat-setting">
            <label>Max Input</label>
            <input
              type="text"
              value={`${activeRoute?.max_input_chars ?? 12000} characters`}
              disabled
              readOnly
            />
          </div>

          <div className="ak-ai-chat-setting">
            <label>System Prompt</label>
            <textarea
              rows={4}
              value={
                useBrain
                  ? "Use only approved Company Brain evidence and preserve citation traceability."
                  : "Summarize business context, identify key points and flag governance or attention risks."
              }
              readOnly
            />
          </div>

          <div className="ak-ai-chat-setting">
            <label>Attached Files</label>
            <div className="ak-ai-chat-disabled-file">
              <FileText size={17} />
              <span>
                <strong>No files attached</strong>
                <small>Uploads are disabled in this sprint.</small>
              </span>
            </div>
          </div>

          <div className="ak-ai-chat-setting">
            <label>Token Usage</label>
            <div className="ak-ai-chat-token-card">
              <div>
                <span>30-day total</span>
                <strong>{usage?.total_tokens ?? 0} tokens</strong>
              </div>
              <div className="ak-ai-chat-progress">
                <span
                  style={{
                    width: `${Math.min(100, ((usage?.total_tokens ?? 0) / 128000) * 100)}%`
                  }}
                />
              </div>
            </div>
          </div>

          <div className="ak-ai-chat-mini-grid">
            <div>
              <Gauge size={17} />
              <strong>{usage?.execution_count ?? 0}</strong>
              <span>Executions</span>
            </div>
            <div>
              <Coins size={17} />
              <strong>{formatCost(usage?.cost_microusd ?? 0)}</strong>
              <span>Estimated cost</span>
            </div>
          </div>

          <div className="ak-ai-chat-safety">
            <div>
              <ShieldCheck size={17} />
              <strong>Safety boundary</strong>
            </div>
            {(gateway?.safety_rules ?? []).slice(0, 3).map((rule) => (
              <p key={rule}>
                <CheckCircle size={14} />
                {rule}
              </p>
            ))}
            <div className="ak-ai-chat-route-meta">
              <Cpu size={15} />
              {activeRoute?.capability_class ?? "No capability"} · no external actions
            </div>
          </div>
        </aside>
      </div>
    </div>
  );
}
