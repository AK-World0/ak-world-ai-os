"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { useParams } from "next/navigation";
import { ArrowUp } from "@phosphor-icons/react/ArrowUp";
import { Brain } from "@phosphor-icons/react/Brain";
import { BracketsCurly } from "@phosphor-icons/react/BracketsCurly";
import { CheckCircle } from "@phosphor-icons/react/CheckCircle";
import { FileText } from "@phosphor-icons/react/FileText";
import { Paperclip } from "@phosphor-icons/react/Paperclip";
import { Robot } from "@phosphor-icons/react/Robot";
import { ShieldCheck } from "@phosphor-icons/react/ShieldCheck";
import { Sparkle } from "@phosphor-icons/react/Sparkle";
import { User } from "@phosphor-icons/react/User";
import { WarningCircle } from "@phosphor-icons/react/WarningCircle";
import { Badge } from "@ak-world/ui";
import { useAuth } from "../../../../../components/auth/auth-provider";
import { apiFetch } from "../../../../../lib/api-client";
import type {
  AIExecutionRead,
  AIGatewayStatus,
  AIProviderRead
} from "../../../../../lib/api-types";

type AgentId =
  | "coding"
  | "research"
  | "proposal"
  | "presentation"
  | "content"
  | "policy"
  | "career";

type AgentProfile = {
  id: AgentId;
  title: string;
  shortTitle: string;
  description: string;
  icon: typeof Robot;
  instruction: string;
  placeholder: string;
  starters: string[];
};

type Message = {
  id: string;
  role: "user" | "assistant";
  text: string;
  execution?: AIExecutionRead;
};


function cleanAgentOutput(value: string | null | undefined): string {
  const raw = (value ?? "").trim();
  if (!raw) return "The AI response completed without a stored text result.";

  let cleaned = raw
    .replace(/^Safe text analysis\s*/i, "")
    .split(/\n\s*Requested analysis focus:/i)[0]
    .split(/\n\s*Execution boundary:/i)[0]
    .trim();

  cleaned = cleaned
    .replace(/^Summary:\s*/i, "")
    .replace(/\n\s*Attention\s*\/\s*governance:[\s\S]*$/i, "")
    .trim();

  return cleaned || "The AI response completed without a stored text result.";
}

const agents: AgentProfile[] = [
  {
    id: "coding",
    title: "Coding Agent",
    shortTitle: "Coding",
    description: "Plan, explain, review and improve code without automatically running or deploying it.",
    icon: BracketsCurly,
    instruction:
      "Act as a careful senior software engineering assistant. Help with architecture, implementation plans, code review, debugging, refactoring, tests and technical explanations. Be precise about assumptions. Do not claim code was executed, deployed, written to a repository, or tested unless the user explicitly provides that evidence. Do not perform external actions.",
    placeholder: "Ask the Coding Agent to plan, explain, review or debug code...",
    starters: [
      "Review this code and explain the most important problems",
      "Design a clean architecture for this feature",
      "Help me debug this error step by step"
    ]
  },
  {
    id: "research",
    title: "Research Agent",
    shortTitle: "Research",
    description: "Structure research, compare evidence and turn complex information into decision-ready analysis.",
    icon: Brain,
    instruction:
      "Act as a careful business research analyst. Structure the supplied evidence, separate facts from assumptions, compare options, identify missing information, and return a concise decision-ready analysis. Do not fabricate sources, browse the web, or claim external research was performed unless that capability is explicitly available in the request.",
    placeholder: "Ask the Research Agent to analyze, compare or summarize information...",
    starters: [
      "Compare these options and recommend the strongest one",
      "Summarize this research into key findings and risks",
      "Turn these notes into a decision-ready brief"
    ]
  },
  {
    id: "proposal",
    title: "Proposal Agent",
    shortTitle: "Proposal",
    description: "Create professional proposal drafts and scope structures from approved project information.",
    icon: FileText,
    instruction:
      "Act as a professional proposal strategist. Use only the information supplied by the user. Draft clear proposal text covering client problem, objectives, scope, deliverables, assumptions, timeline considerations and next steps. Do not invent guarantees, proof, pricing, testimonials or external actions.",
    placeholder: "Describe the client, project and proposal you need...",
    starters: [
      "Turn these discovery notes into a client proposal",
      "Create a scope and deliverables section",
      "Rewrite this proposal to sound more professional"
    ]
  },
  {
    id: "presentation",
    title: "Presentation Agent",
    shortTitle: "Presentation",
    description: "Build slide outlines, presentation narratives and speaker-note drafts.",
    icon: FileText,
    instruction:
      "Act as an executive presentation architect. Create a clear slide-by-slide text outline, narrative flow, evidence checklist and concise speaker-note guidance from the supplied information. Do not claim to create, render, export or attach a PowerPoint file.",
    placeholder: "Describe the presentation, audience and goal...",
    starters: [
      "Create a 10-slide company capability presentation outline",
      "Turn this report into an executive presentation",
      "Build a pitch deck narrative from these notes"
    ]
  },
  {
    id: "content",
    title: "Content Agent",
    shortTitle: "Content",
    description: "Create professional campaign copy, content plans and flyer text structures.",
    icon: Sparkle,
    instruction:
      "Act as a professional content strategist. Produce accurate, review-ready marketing copy and content structures from the supplied brief. Avoid unsupported claims, guarantees and fake evidence. Do not claim media was designed, rendered or published.",
    placeholder: "Describe the content, audience and objective...",
    starters: [
      "Create professional flyer copy from this service brief",
      "Build a one-week social content plan",
      "Rewrite this marketing copy to be clearer"
    ]
  },
  {
    id: "policy",
    title: "Policy Agent",
    shortTitle: "Policy",
    description: "Draft and review internal policy language with clear governance boundaries.",
    icon: ShieldCheck,
    instruction:
      "Act as an internal governance policy reviewer. Draft or review policy text with clear scope, responsibilities, controls, exceptions, review cadence and approval requirements. Flag ambiguity and do not present legal advice as fact.",
    placeholder: "Describe the policy or paste the text you want reviewed...",
    starters: [
      "Draft an internal approval policy",
      "Review this policy and flag missing controls",
      "Create a clear responsibilities section"
    ]
  },
  {
    id: "career",
    title: "Career Agent",
    shortTitle: "Career",
    description: "Create resume and cover-letter drafts using verified experience only.",
    icon: User,
    instruction:
      "Act as a professional career writer. Use only verified experience supplied by the user. Produce concise resume or cover-letter text tailored to the target role without inventing achievements, employers, credentials, metrics or references.",
    placeholder: "Paste the job description and your verified experience...",
    starters: [
      "Tailor my verified experience for this job",
      "Draft a concise cover letter",
      "Improve these resume bullet points"
    ]
  }
];

export default function AiToolsPage() {
  const params = useParams<{ workspace: string }>();
  const workspace = params.workspace ?? "ak-world";
  const { hasPermission } = useAuth();
  const canExecute = hasPermission("ai.execute");

  const [selectedAgentId, setSelectedAgentId] = useState<AgentId>("coding");
  const [composer, setComposer] = useState("");
  const [messages, setMessages] = useState<Message[]>([]);
  const [gateway, setGateway] = useState<AIGatewayStatus | null>(null);
  const [providers, setProviders] = useState<AIProviderRead[]>([]);
  const [loading, setLoading] = useState(true);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const selectedAgent = useMemo(
    () => agents.find((agent) => agent.id === selectedAgentId) ?? agents[0],
    [selectedAgentId]
  );

  const activeProvider = useMemo(
    () => providers.find((provider) => provider.status === "active") ?? null,
    [providers]
  );

  const externalProviderReady = Boolean(gateway?.external_provider_execution_enabled);
  const runtimeReady = Boolean(gateway && activeProvider && externalProviderReady);

  const loadRuntime = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const base = `/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/ai`;
      const [gatewayData, providerData] = await Promise.all([
        apiFetch<AIGatewayStatus>(`${base}/status`),
        apiFetch<AIProviderRead[]>(`${base}/providers`)
      ]);
      setGateway(gatewayData);
      setProviders(providerData);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to load the governed AI runtime.");
    } finally {
      setLoading(false);
    }
  }, [workspace]);

  useEffect(() => {
    void loadRuntime();
  }, [loadRuntime]);

  function changeAgent(agent: AgentProfile) {
    setSelectedAgentId(agent.id);
    setComposer("");
    setMessages([]);
    setError(null);
  }

  function newChat() {
    setComposer("");
    setMessages([]);
    setError(null);
  }

  async function runAgent() {
    const input = composer.trim();
    if (!input || !canExecute || !runtimeReady || sending) return;

    setMessages((current) => [
      ...current,
      { id: `user-${Date.now()}`, role: "user", text: input }
    ]);
    setComposer("");
    setSending(true);
    setError(null);

    try {
      const execution = await apiFetch<AIExecutionRead>(
        `/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/ai/execute`,
        {
          method: "POST",
          body: JSON.stringify({
            task_type: "text.safe_analysis",
            input_text: input,
            instruction: selectedAgent.instruction,
            idempotency_key: `ai-tools-${selectedAgent.id}-${Date.now()}-${Math.random().toString(16).slice(2)}`,
            metadata: {
              surface: "ai-tools-simple-agent-workspace",
              agent_profile: selectedAgent.id,
              external_actions_requested: false,
              specialized_tool_runtime: false
            }
          })
        }
      );

      setMessages((current) => [
        ...current,
        {
          id: execution.id,
          role: "assistant",
          text: cleanAgentOutput(execution.output_text),
          execution
        }
      ]);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to run the governed AI draft.");
    } finally {
      setSending(false);
    }
  }

  const sendDisabled = !composer.trim() || !canExecute || !runtimeReady || sending;

  return (
    <div className="ak-ai-tools-page">
      <div className="mx-auto w-full max-w-6xl">
        <header className="flex flex-col gap-3 pb-6 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <div className="flex items-center gap-2">
              <Badge tone="brand">Dreams AI Suite</Badge>
              <Badge tone={runtimeReady ? "success" : "warning"}>
                {loading
                  ? "Checking runtime"
                  : runtimeReady
                    ? "AI ready"
                    : gateway && !externalProviderReady
                      ? "Provider integration pending"
                      : "AI unavailable"}
              </Badge>
            </div>
            <h1 className="mt-3 text-2xl font-bold tracking-[-0.025em] sm:text-3xl">AI Tools</h1>
          </div>

          <button
            type="button"
            onClick={newChat}
            className="inline-flex min-h-10 items-center justify-center rounded-lg border border-[var(--border-subtle)] bg-[var(--surface-card)] px-4 text-xs font-semibold shadow-sm transition hover:border-[#7a13f0]"
          >
            New chat
          </button>
        </header>

        <main className="mx-auto max-w-4xl">
          {messages.length === 0 ? (
            <section className="pt-6 text-center sm:pt-10">
              <span className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-[rgba(122,19,240,0.08)] text-[#7a13f0]">
                <Robot size={25} weight="duotone" />
              </span>
              <h2 className="mt-5 text-3xl font-bold tracking-[-0.035em] sm:text-4xl">
                What would you like to work on?
              </h2>
              <p className="mx-auto mt-3 max-w-2xl text-sm leading-6 text-[var(--text-secondary)]">
                Choose an agent, describe your task, and AK World AI will prepare a governed text response.
              </p>

              <div className="mt-7 flex flex-wrap justify-center gap-2">
                {agents.map((agent) => {
                  const Icon = agent.icon;
                  const selected = selectedAgent.id === agent.id;
                  return (
                    <button
                      type="button"
                      key={agent.id}
                      onClick={() => changeAgent(agent)}
                      className={`inline-flex min-h-10 items-center gap-2 rounded-full border px-4 text-xs font-semibold transition ${
                        selected
                          ? "border-[#7a13f0] bg-[rgba(122,19,240,0.08)] text-[#7a13f0]"
                          : "border-[var(--border-subtle)] bg-[var(--surface-card)] text-[var(--text-secondary)] hover:border-[#7a13f0] hover:text-[#7a13f0]"
                      }`}
                    >
                      <Icon size={15} weight="duotone" />
                      {agent.shortTitle}
                    </button>
                  );
                })}
              </div>
            </section>
          ) : (
            <section className="space-y-5 pb-6">
              <div className="flex items-center justify-between gap-3 border-b border-[var(--border-subtle)] pb-4">
                <div>
                  <p className="text-sm font-bold">{selectedAgent.title}</p>
                  <p className="mt-1 text-xs text-[var(--text-secondary)]">{selectedAgent.description}</p>
                </div>
                <button
                  type="button"
                  onClick={() => setMessages([])}
                  className="text-xs font-semibold text-[#7a13f0]"
                >
                  Change task
                </button>
              </div>

              {messages.map((message) => (
                <div
                  key={message.id}
                  className={`flex gap-3 ${message.role === "user" ? "justify-end" : "justify-start"}`}
                >
                  {message.role === "assistant" ? (
                    <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-[rgba(122,19,240,0.08)] text-[#7a13f0]">
                      <Robot size={17} weight="duotone" />
                    </span>
                  ) : null}

                  <div
                    className={`max-w-[88%] rounded-2xl px-4 py-3 text-sm leading-6 ${
                      message.role === "user"
                        ? "bg-[#6f19e8] text-white"
                        : "border border-[var(--border-subtle)] bg-[var(--surface-card)] text-[var(--text-primary)] shadow-sm"
                    }`}
                  >
                    <p className="whitespace-pre-wrap">{message.text}</p>
                    {message.execution ? (
                      <div className="mt-3 flex items-center gap-2 border-t border-[var(--border-subtle)] pt-2 text-[10px] text-[var(--text-tertiary)]">
                        <CheckCircle size={13} />
                        Governed AI response · External actions blocked
                      </div>
                    ) : null}
                  </div>
                </div>
              ))}

              {sending ? (
                <div className="flex items-center gap-3">
                  <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-[rgba(122,19,240,0.08)] text-[#7a13f0]">
                    <Robot size={17} weight="duotone" />
                  </span>
                  <div className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--surface-card)] px-4 py-3 text-sm text-[var(--text-secondary)] shadow-sm">
                    Thinking…
                  </div>
                </div>
              ) : null}
            </section>
          )}

          {error ? (
            <div className="mb-4 flex items-start gap-3 rounded-xl border border-red-200 bg-red-50 p-3 text-red-700">
              <WarningCircle size={18} className="mt-0.5 shrink-0" />
              <p className="text-xs leading-5">{error}</p>
            </div>
          ) : null}

          <section className="sticky bottom-4 mt-8">
            <div className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--surface-card)] p-3 shadow-[0_18px_55px_rgba(20,16,33,0.10)] focus-within:border-[#7a13f0]">
              <div className="mb-2 flex items-center justify-between gap-3">
                <div className="flex items-center gap-2">
                  <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-[rgba(122,19,240,0.08)] text-[#7a13f0]">
                    <selectedAgent.icon size={15} weight="duotone" />
                  </span>
                  <div>
                    <p className="text-[11px] font-bold">{selectedAgent.title}</p>
                    <p className="text-[9px] text-[var(--text-tertiary)]">{selectedAgent.description}</p>
                  </div>
                </div>
              </div>

              <textarea
                rows={4}
                value={composer}
                onChange={(event) => setComposer(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === "Enter" && !event.shiftKey) {
                    event.preventDefault();
                    void runAgent();
                  }
                }}
                placeholder={selectedAgent.placeholder}
                aria-label={`Message ${selectedAgent.title}`}
                className="w-full resize-none bg-transparent px-1 text-sm leading-6 outline-none placeholder:text-[var(--text-tertiary)]"
              />

              <div className="mt-2 flex items-center justify-between border-t border-[var(--border-subtle)] pt-2">
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    disabled
                    aria-label="Attachments unavailable"
                    title="Attachments are not connected on this surface"
                    className="flex h-8 w-8 cursor-not-allowed items-center justify-center rounded-lg text-[var(--text-tertiary)] opacity-40"
                  >
                    <Paperclip size={17} />
                  </button>
                  <span className="hidden text-[9px] text-[var(--text-tertiary)] sm:inline">
                    {runtimeReady
                      ? "Text-only governed AI · no external actions"
                      : "External AI provider pending · execution disabled"}
                  </span>
                </div>

                <button
                  type="button"
                  onClick={() => void runAgent()}
                  disabled={sendDisabled}
                  aria-label="Send message to selected AI agent"
                  className={`inline-flex min-h-10 items-center justify-center gap-2 rounded-xl px-4 text-xs font-bold transition ${
                    sendDisabled
                      ? "cursor-not-allowed border border-blue-100 bg-blue-50 text-blue-300"
                      : "bg-blue-600 text-white shadow-sm hover:bg-blue-700 hover:shadow-md"
                  }`}
                >
                  <ArrowUp size={16} weight="bold" />
                  <span>{sending ? "Sending..." : "Send"}</span>
                </button>
              </div>
            </div>

            {messages.length === 0 ? (
              <div className="mt-4 flex flex-wrap justify-center gap-2">
                {selectedAgent.starters.map((starter) => (
                  <button
                    type="button"
                    key={starter}
                    onClick={() => setComposer(starter)}
                    className="rounded-full border border-[var(--border-subtle)] bg-[var(--surface-card)] px-3 py-2 text-[10px] text-[var(--text-secondary)] shadow-sm transition hover:border-[#7a13f0] hover:text-[#7a13f0]"
                  >
                    {starter}
                  </button>
                ))}
              </div>
            ) : null}
          </section>

          <section className="mt-10 border-t border-[var(--border-subtle)] pt-5 text-center">
            <p className="text-[10px] text-[var(--text-tertiary)]">
              Coding and research are text-assistance profiles in this phase. Code execution, deployment, web browsing, file generation and autonomous external actions are not connected on this screen.
            </p>
          </section>
        </main>
      </div>
    </div>
  );
}
