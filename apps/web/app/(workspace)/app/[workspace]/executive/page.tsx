"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { ArrowRight } from "@phosphor-icons/react/ArrowRight";
import { ArrowsClockwise } from "@phosphor-icons/react/ArrowsClockwise";
import { BellRinging } from "@phosphor-icons/react/BellRinging";
import { Brain } from "@phosphor-icons/react/Brain";
import { CalendarCheck } from "@phosphor-icons/react/CalendarCheck";
import { ChartLineUp } from "@phosphor-icons/react/ChartLineUp";
import { CheckCircle } from "@phosphor-icons/react/CheckCircle";
import { ClockCountdown } from "@phosphor-icons/react/ClockCountdown";
import { Compass } from "@phosphor-icons/react/Compass";
import { CurrencyDollar } from "@phosphor-icons/react/CurrencyDollar";
import { DownloadSimple } from "@phosphor-icons/react/DownloadSimple";
import { Gavel } from "@phosphor-icons/react/Gavel";
import { Lightbulb } from "@phosphor-icons/react/Lightbulb";
import { Pulse } from "@phosphor-icons/react/Pulse";
import { Robot } from "@phosphor-icons/react/Robot";
import { ShieldWarning } from "@phosphor-icons/react/ShieldWarning";
import { Sparkle } from "@phosphor-icons/react/Sparkle";
import { Target } from "@phosphor-icons/react/Target";
import { TrendUp } from "@phosphor-icons/react/TrendUp";
import { UsersThree } from "@phosphor-icons/react/UsersThree";
import { WarningCircle } from "@phosphor-icons/react/WarningCircle";
import { Badge, Button, Notice, Progress, Skeleton } from "@ak-world/ui";
import { useAuth } from "../../../../../components/auth/auth-provider";
import { apiFetch, formatRelativeTime, humanizeAction } from "../../../../../lib/api-client";
import type { CommandCenterSnapshot } from "../../../../../lib/api-types";

type Tone = "neutral" | "brand" | "success" | "warning" | "danger" | "info";

function clamp(value: number) {
  return Math.max(0, Math.min(100, Math.round(value)));
}

function formatCurrency(valueInCents: number) {
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    maximumFractionDigits: 0
  }).format(valueInCents / 100);
}

function formatCompactNumber(value: number) {
  return new Intl.NumberFormat("en-US", {
    notation: "compact",
    maximumFractionDigits: 1
  }).format(value);
}

function outcomeTone(outcome: string): Tone {
  const value = outcome.toLowerCase();
  if (["success", "approved", "completed", "allowed"].some((item) => value.includes(item))) return "success";
  if (["failed", "failure", "blocked", "denied", "error"].some((item) => value.includes(item))) return "danger";
  if (["pending", "held", "warning", "review"].some((item) => value.includes(item))) return "warning";
  return "info";
}

export default function ExecutiveCenterPage() {
  const params = useParams<{ workspace: string }>();
  const workspaceSlug = params.workspace ?? "ak-world";
  const router = useRouter();
  const { user, workspace, hasPermission } = useAuth();
  const canView = hasPermission("workspace.view");

  const [snapshot, setSnapshot] = useState<CommandCenterSnapshot | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (!canView) {
      setSnapshot(null);
      setLoading(false);
      return;
    }

    setLoading(true);
    setError(null);
    try {
      setSnapshot(
        await apiFetch<CommandCenterSnapshot>(
          `/api/backend/api/v1/workspaces/${encodeURIComponent(workspaceSlug)}/command-center`
        )
      );
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to load the executive snapshot.");
    } finally {
      setLoading(false);
    }
  }, [canView, workspaceSlug]);

  useEffect(() => {
    void load();
  }, [load]);

  function exportSnapshot() {
    if (!snapshot) return;
    const blob = new Blob([JSON.stringify(snapshot, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = `ak-world-ai-ceo-${new Date().toISOString().slice(0, 10)}.json`;
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
    URL.revokeObjectURL(url);
  }

  if (loading) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-16 w-full rounded-lg" />
        <Skeleton className="h-[280px] w-full rounded-lg" />
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {Array.from({ length: 4 }).map((_, index) => <Skeleton key={index} className="h-32 rounded-lg" />)}
        </div>
        <Skeleton className="h-[520px] w-full rounded-lg" />
      </div>
    );
  }

  if (!canView) {
    return (
      <Notice tone="warning" icon={<ShieldWarning size={20} />} title="Executive Center unavailable">
        Your role requires workspace.view permission to inspect the tenant executive snapshot.
      </Notice>
    );
  }

  if (!snapshot || error) {
    return (
      <Notice tone="danger" icon={<WarningCircle size={20} />} title="Executive snapshot unavailable">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <span>{error ?? "No executive snapshot was returned."}</span>
          <Button size="sm" onClick={() => void load()}>Retry</Button>
        </div>
      </Notice>
    );
  }

  const base = `/app/${workspaceSlug}`;
  const metric = (key: string) => snapshot.metrics.find((item) => item.key === key)?.value ?? 0;

  const activeAgents = metric("active_agents");
  const activeHumans = metric("active_humans");
  const openTasks = metric("open_tasks");
  const openHandoffs = metric("open_handoffs");
  const qualifiedLeads = metric("qualified_leads");
  const openOpportunities = metric("open_opportunities");
  const pipelineValue = metric("pipeline_value");
  const salesActionsDue = metric("sales_actions_due");
  const upcomingMeetings = metric("upcoming_sales_meetings");
  const proposalsInReview = metric("proposals_in_review");
  const unreadMessages = metric("unread_customer_messages");
  const criticalCases = metric("critical_customer_cases");
  const openEscalations = metric("open_customer_escalations");
  const openConversations = metric("open_customer_conversations");
  const brainSources = metric("knowledge_sources");
  const indexedDocuments = metric("indexed_documents");

  const activeWork = snapshot.running_jobs + snapshot.queued_jobs;
  const riskCount = snapshot.critical_approvals + snapshot.failed_jobs + criticalCases + openEscalations;
  const ownerDecisions = snapshot.pending_approvals + proposalsInReview;
  const healthScore = clamp(100 - snapshot.failed_jobs * 12 - snapshot.critical_approvals * 8 - criticalCases * 10 - openEscalations * 6);
  const revenueScore = clamp(40 + qualifiedLeads * 8 + openOpportunities * 5 + Math.min(25, pipelineValue / 100000));
  const deliveryScore = clamp(100 - snapshot.failed_jobs * 18 - Math.max(0, openTasks - 8) * 2 - openHandoffs * 3);
  const customerScore = clamp(100 - criticalCases * 18 - openEscalations * 12 - Math.min(25, unreadMessages * 2));
  const automationScore = clamp(100 - snapshot.failed_jobs * 20 + Math.min(10, snapshot.running_jobs * 3));

  const firstName = user.full_name.split(" ")[0] || "Owner";

  const priorities: Array<{
    priority: "P1" | "P2" | "P3";
    tone: Tone;
    title: string;
    detail: string;
    owner: string;
    href: string;
  }> = [];

  if (snapshot.critical_approvals > 0) {
    priorities.push({
      priority: "P1",
      tone: "danger",
      title: `${snapshot.critical_approvals} critical approval request${snapshot.critical_approvals === 1 ? "" : "s"} need owner authority`,
      detail: "Protected actions remain held until a permitted human decision is recorded.",
      owner: "Approval Center",
      href: `${base}/approvals`
    });
  }
  if (snapshot.failed_jobs > 0) {
    priorities.push({
      priority: "P1",
      tone: "danger",
      title: `${snapshot.failed_jobs} failed job${snapshot.failed_jobs === 1 ? "" : "s"} require runtime review`,
      detail: "Inspect failure evidence before retrying or changing the execution state.",
      owner: "Job / Run Center",
      href: `${base}/jobs`
    });
  }
  if (criticalCases + openEscalations > 0) {
    priorities.push({
      priority: "P1",
      tone: "danger",
      title: `${criticalCases + openEscalations} critical customer item${criticalCases + openEscalations === 1 ? "" : "s"} need attention`,
      detail: "Customer risk is visible in critical cases and open escalations.",
      owner: "Customer Experience",
      href: `${base}/customers/experience`
    });
  }
  if (salesActionsDue > 0) {
    priorities.push({
      priority: "P2",
      tone: "warning",
      title: `${salesActionsDue} sales follow-up${salesActionsDue === 1 ? "" : "s"} are due`,
      detail: "Qualified revenue work is waiting for the next governed human or AI action.",
      owner: "CRM & Sales",
      href: `${base}/revenue/crm`
    });
  }
  if (proposalsInReview > 0) {
    priorities.push({
      priority: "P2",
      tone: "warning",
      title: `${proposalsInReview} proposal${proposalsInReview === 1 ? "" : "s"} await review`,
      detail: "Proposal evidence is ready for review before any external commitment.",
      owner: "CRM & Sales",
      href: `${base}/revenue/crm`
    });
  }
  if (openHandoffs > 0) {
    priorities.push({
      priority: "P2",
      tone: "warning",
      title: `${openHandoffs} human handoff${openHandoffs === 1 ? "" : "s"} remain open`,
      detail: "AI-to-human work is waiting for acceptance, progress or completion.",
      owner: "Human Workforce",
      href: `${base}/workforce/humans`
    });
  }
  if (!priorities.length) {
    priorities.push({
      priority: "P3",
      tone: "success",
      title: "No critical owner intervention is currently recorded",
      detail: "The live command-center snapshot has no critical approvals, failed jobs, critical cases or escalations.",
      owner: "Command Center",
      href: `${base}/home`
    });
  }

  const decisions = [
    snapshot.pending_approvals > 0 ? {
      title: "Approval decisions",
      detail: `${snapshot.pending_approvals} pending request${snapshot.pending_approvals === 1 ? "" : "s"} · ${snapshot.critical_approvals} critical`,
      type: "Human authority",
      href: `${base}/approvals`,
      tone: snapshot.critical_approvals ? "danger" as Tone : "warning" as Tone
    } : null,
    proposalsInReview > 0 ? {
      title: "Proposal review",
      detail: `${proposalsInReview} proposal${proposalsInReview === 1 ? "" : "s"} waiting for review`,
      type: "Revenue",
      href: `${base}/revenue/crm`,
      tone: "warning" as Tone
    } : null,
    openHandoffs > 0 ? {
      title: "Human work handoffs",
      detail: `${openHandoffs} open handoff${openHandoffs === 1 ? "" : "s"} across the workforce`,
      type: "Operations",
      href: `${base}/workforce/humans`,
      tone: "info" as Tone
    } : null
  ].filter((item): item is NonNullable<typeof item> => item !== null);

  const recommendations = [
    qualifiedLeads > 0 || openOpportunities > 0 ? {
      impact: "Revenue",
      score: revenueScore,
      title: "Prioritize qualified pipeline movement",
      detail: `${qualifiedLeads} qualified lead${qualifiedLeads === 1 ? "" : "s"} and ${openOpportunities} open opportunit${openOpportunities === 1 ? "y" : "ies"} are recorded.`,
      href: `${base}/revenue/crm`
    } : {
      impact: "Revenue",
      score: 55,
      title: "Build the next qualified opportunity set",
      detail: "No qualified lead or open opportunity is currently recorded in the executive snapshot.",
      href: `${base}/revenue/leads`
    },
    unreadMessages > 0 || openConversations > 0 ? {
      impact: "Customer",
      score: customerScore,
      title: "Reduce the customer response queue",
      detail: `${unreadMessages} unread message${unreadMessages === 1 ? "" : "s"} across ${openConversations} open conversation${openConversations === 1 ? "" : "s"}.`,
      href: `${base}/inbox`
    } : {
      impact: "Customer",
      score: customerScore,
      title: "Maintain the healthy response position",
      detail: "No unread customer messages are currently recorded in the command-center snapshot.",
      href: `${base}/customers/experience`
    },
    snapshot.failed_jobs > 0 || openTasks > 0 ? {
      impact: "Operations",
      score: deliveryScore,
      title: "Review delivery and runtime load",
      detail: `${openTasks} open task${openTasks === 1 ? "" : "s"}, ${snapshot.running_jobs} running job${snapshot.running_jobs === 1 ? "" : "s"} and ${snapshot.failed_jobs} failed.`,
      href: snapshot.failed_jobs ? `${base}/jobs` : `${base}/projects`
    } : {
      impact: "Operations",
      score: deliveryScore,
      title: "Keep the operating queue controlled",
      detail: "No open task or failed runtime item is currently recorded.",
      href: `${base}/projects`
    }
  ];

  const briefHeadline = riskCount
    ? `${riskCount} critical operating signal${riskCount === 1 ? "" : "s"} need owner attention.`
    : ownerDecisions
      ? `${ownerDecisions} governed decision${ownerDecisions === 1 ? "" : "s"} are waiting, with no critical runtime risk.`
      : "The current operating snapshot is healthy with no critical owner intervention recorded.";

  return (
    <div className="dreams-original-dashboard dreams-ai-ceo">
      <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
        <nav aria-label="Breadcrumb">
          <ol className="flex items-center gap-2 text-[13px]">
            <li><Link href={`${base}/home`} className="text-[#6a7282] hover:text-[#7a13f0]">Home</Link></li>
            <li className="text-[#a7a0ae]">/</li>
            <li aria-current="page" className="font-medium text-[#17131e] dark:text-white">AI CEO</li>
          </ol>
        </nav>

        <div className="flex flex-wrap items-center gap-2">
          <button type="button" onClick={() => void load()} className="dreams-date-control">
            <ArrowsClockwise size={15} />
            <span>Refresh</span>
          </button>
          <button type="button" onClick={exportSnapshot} className="dreams-export-button">
            <DownloadSimple size={15} /> Export snapshot
          </button>
        </div>
      </div>

      <section className="dreams-ai-ceo-hero">
        <div className="relative z-10 max-w-[760px]">
          <div className="flex flex-wrap items-center gap-2">
            <Badge className="bg-white/12 text-white">Module 02</Badge>
            <Badge className="bg-white/12 text-white">Live executive snapshot</Badge>
            <Badge className="bg-white/12 text-white">Read-only command center</Badge>
          </div>
          <p className="mt-5 text-xs font-semibold uppercase tracking-[0.12em] text-white/70">
            AI CEO briefing for {workspace.name}
          </p>
          <h1 className="mt-3 text-2xl font-bold tracking-tight text-white md:text-[32px]">
            Welcome {firstName}. {briefHeadline}
          </h1>
          <p className="mt-3 max-w-3xl text-sm leading-6 text-white/75">
            This briefing is derived from tenant-scoped approvals, jobs, tasks, workforce, revenue, customer and audit metrics. It does not execute external actions.
          </p>
          <div className="mt-6 flex flex-wrap gap-2">
            <Button onClick={() => router.push(`${base}/ai`)}><Sparkle size={16} weight="fill" /> Ask AI CEO</Button>
            <Button variant="secondary" onClick={() => router.push(`${base}/calendar`)}><CalendarCheck size={16} /> Open review calendar</Button>
          </div>
        </div>
        <div className="dreams-ai-ceo-hero-status">
          <span className={snapshot.system_status === "healthy" ? "is-healthy" : "is-attention"} />
          <div>
            <small>System status</small>
            <strong>{snapshot.system_status}</strong>
            <p>{snapshot.audit_events_24h} audit events in 24 hours</p>
          </div>
        </div>
        <img alt="" className="dreams-dashboard-bg" src="/ui-original/dreams/assets/dashboard-bg-CterT6EB.png" />
      </section>

      {snapshot.system_status === "attention" ? (
        <Notice tone="warning" icon={<WarningCircle size={20} />} title="Owner attention is required">
          {snapshot.critical_approvals ? `${snapshot.critical_approvals} critical approval request(s). ` : ""}
          {snapshot.failed_jobs ? `${snapshot.failed_jobs} failed job(s). ` : ""}
          {criticalCases ? `${criticalCases} critical customer case(s). ` : ""}
          {openEscalations ? `${openEscalations} open customer escalation(s).` : ""}
        </Notice>
      ) : (
        <Notice tone="success" icon={<CheckCircle size={20} />} title="No critical operating risk is currently recorded">
          The live command-center snapshot reports no critical approval, failed job, critical customer case or open escalation.
        </Notice>
      )}

      <section className="dreams-ai-ceo-kpis" aria-label="Executive overview">
        <article>
          <span><TrendUp size={21} weight="duotone" /></span>
          <div><small>Operational health</small><strong>{healthScore}/100</strong><p>Derived from current critical signals</p></div>
        </article>
        <article>
          <span><BellRinging size={21} weight="duotone" /></span>
          <div><small>Owner decisions</small><strong>{ownerDecisions}</strong><p>{snapshot.critical_approvals} critical approval requests</p></div>
        </article>
        <article>
          <span><Pulse size={21} weight="duotone" /></span>
          <div><small>Active work</small><strong>{activeWork}</strong><p>{snapshot.running_jobs} running · {snapshot.queued_jobs} queued</p></div>
        </article>
        <article>
          <span><CurrencyDollar size={21} weight="duotone" /></span>
          <div><small>Open pipeline</small><strong>{formatCurrency(pipelineValue)}</strong><p>{openOpportunities} open opportunities</p></div>
        </article>
      </section>

      <section className="dreams-ai-ceo-main-grid">
        <article className="dreams-ai-ceo-panel">
          <div className="dreams-ai-ceo-panel-heading">
            <div><h2>What needs you now</h2><p>Live priority queue derived from current operating signals</p></div>
            <Badge tone={riskCount ? "warning" : "success"}>{Math.min(3, priorities.length)} shown</Badge>
          </div>
          <div className="dreams-ai-ceo-priority-list">
            {priorities.slice(0, 3).map((item) => (
              <Link key={item.title} href={item.href} className="dreams-ai-ceo-priority">
                <Badge tone={item.tone}>{item.priority}</Badge>
                <div><strong>{item.title}</strong><p>{item.detail}</p><small>{item.owner}</small></div>
                <ArrowRight size={17} />
              </Link>
            ))}
          </div>
        </article>

        <article className="dreams-ai-ceo-panel">
          <div className="dreams-ai-ceo-panel-heading">
            <div><h2>Strategic pulse</h2><p>Derived operational indicators</p></div>
            <Compass size={20} className="text-primary" />
          </div>
          <div className="space-y-5 p-5">
            {[
              ["Revenue momentum", revenueScore, `${qualifiedLeads} qualified · ${openOpportunities} opportunities`],
              ["Delivery confidence", deliveryScore, `${openTasks} open tasks · ${snapshot.failed_jobs} failed jobs`],
              ["Customer response", customerScore, `${unreadMessages} unread · ${criticalCases} critical cases`],
              ["Automation reliability", automationScore, `${snapshot.running_jobs} running · ${snapshot.queued_jobs} queued`]
            ].map(([label, value, detail]) => (
              <div key={String(label)}>
                <div className="mb-2 flex items-center justify-between gap-3">
                  <span className="text-xs font-semibold">{label}</span>
                  <span className="text-[10px] font-bold text-[var(--text-tertiary)]">{value}/100</span>
                </div>
                <Progress value={Number(value)} />
                <p className="mt-2 text-[10px] leading-4 text-[var(--text-secondary)]">{detail}</p>
              </div>
            ))}
          </div>
        </article>
      </section>

      <section className="dreams-ai-ceo-secondary-grid">
        <article className="dreams-ai-ceo-panel">
          <div className="dreams-ai-ceo-panel-heading">
            <div><h2>Executive operating metrics</h2><p>Live metrics from the command-center snapshot</p></div>
            <ChartLineUp size={20} className="text-primary" />
          </div>
          <div className="dreams-ai-ceo-metric-grid">
            {[
              ["Qualified leads", qualifiedLeads, "Revenue", `${base}/revenue/leads`],
              ["Sales follow-ups due", salesActionsDue, "Revenue", `${base}/revenue/crm`],
              ["Upcoming meetings", upcomingMeetings, "Calendar", `${base}/calendar`],
              ["Active AI employees", activeAgents, "Workforce", `${base}/workforce/agents`],
              ["Available humans", activeHumans, "Workforce", `${base}/workforce/humans`],
              ["Brain sources", brainSources, "Knowledge", `${base}/brain`],
              ["Indexed documents", indexedDocuments, "Knowledge", `${base}/brain`],
              ["Open customer conversations", openConversations, "Customer", `${base}/inbox`]
            ].map(([label, value, group, href]) => (
              <Link key={String(label)} href={String(href)} className="dreams-ai-ceo-metric">
                <small>{group}</small><strong>{formatCompactNumber(Number(value))}</strong><p>{label}</p><ArrowRight size={14} />
              </Link>
            ))}
          </div>
        </article>

        <article className="dreams-ai-ceo-panel">
          <div className="dreams-ai-ceo-panel-heading">
            <div><h2>Pending decisions</h2><p>Real governed work requiring review</p></div>
            <ShieldWarning size={20} className="text-[var(--warning-text)]" />
          </div>
          {decisions.length ? (
            <div className="dreams-ai-ceo-decision-list">
              {decisions.map((item) => (
                <Link key={item.title} href={item.href} className="dreams-ai-ceo-decision">
                  <span><Gavel size={18} weight="duotone" /></span>
                  <div><strong>{item.title}</strong><p>{item.detail}</p><small>{item.type}</small></div>
                  <Badge tone={item.tone}>Review</Badge>
                </Link>
              ))}
            </div>
          ) : (
            <div className="dreams-ai-ceo-empty">
              <CheckCircle size={28} weight="duotone" />
              <strong>No pending executive decision is currently recorded</strong>
              <p>Approval, proposal-review and human-handoff queues are clear in this snapshot.</p>
            </div>
          )}
        </article>
      </section>

      <section className="dreams-ai-ceo-activity-grid">
        <article className="dreams-ai-ceo-panel">
          <div className="dreams-ai-ceo-panel-heading">
            <div><h2>Recent company activity</h2><p>Live tenant audit evidence</p></div>
            <Badge tone="info">{snapshot.recent_activity.length} updates</Badge>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[660px] text-left">
              <thead>
                <tr><th>Activity</th><th>Resource</th><th>Outcome</th><th className="text-right">Time</th></tr>
              </thead>
              <tbody>
                {snapshot.recent_activity.length ? snapshot.recent_activity.map((item) => (
                  <tr key={item.id}>
                    <td><div className="flex items-center gap-3"><span className="dreams-ai-ceo-activity-icon"><ClockCountdown size={15} /></span><strong>{humanizeAction(item.action)}</strong></div></td>
                    <td>{humanizeAction(item.resource_type)}{item.resource_id ? ` · ${item.resource_id.slice(0, 8)}` : ""}</td>
                    <td><Badge tone={outcomeTone(item.outcome)}>{item.outcome}</Badge></td>
                    <td className="text-right">{formatRelativeTime(item.created_at)}</td>
                  </tr>
                )) : (
                  <tr><td colSpan={4} className="py-12 text-center">No recent activity is recorded.</td></tr>
                )}
              </tbody>
            </table>
          </div>
        </article>

        <article className="dreams-ai-ceo-panel">
          <div className="dreams-ai-ceo-panel-heading">
            <div><h2>Operating control loop</h2><p>Current live state across the OS</p></div>
            <Brain size={20} className="text-primary" />
          </div>
          <div className="dreams-ai-ceo-loop">
            {[
              ["Observe", `${snapshot.audit_events_24h} events`, snapshot.audit_events_24h > 0],
              ["Analyze", snapshot.system_status, true],
              ["Plan", `${openTasks} open tasks`, openTasks > 0],
              ["Assign", `${activeAgents + activeHumans} available`, activeAgents + activeHumans > 0],
              ["Execute", `${snapshot.running_jobs} running`, snapshot.running_jobs > 0],
              ["Verify", `${snapshot.pending_approvals} approvals`, snapshot.pending_approvals > 0],
              ["Escalate", `${riskCount} critical`, riskCount > 0],
              ["Report", "Live snapshot", true]
            ].map(([step, state, active], index) => (
              <div key={String(step)}>
                <span>{String(index + 1).padStart(2, "0")}</span>
                <i className={active ? "is-active" : ""} />
                <strong>{step}</strong>
                <p>{state}</p>
              </div>
            ))}
          </div>
        </article>
      </section>

      <article className="dreams-ai-ceo-panel">
        <div className="dreams-ai-ceo-panel-heading">
          <div><h2>AI CEO recommendations</h2><p>Deterministic recommendations derived from current command-center metrics</p></div>
          <Lightbulb size={20} className="text-[var(--ak-accent-500)]" />
        </div>
        <div className="dreams-ai-ceo-recommendations">
          {recommendations.map((item) => (
            <Link key={item.title} href={item.href}>
              <div className="flex items-center justify-between gap-3"><Badge tone="brand">{item.impact}</Badge><strong>{item.score}/100</strong></div>
              <h3>{item.title}</h3>
              <p>{item.detail}</p>
              <span>Open related workspace <ArrowRight size={14} /></span>
            </Link>
          ))}
        </div>
      </article>

      <section className="dreams-ai-ceo-footer-pulse">
        <Link href={`${base}/calendar`}><CalendarCheck size={20} /><div><strong>Review calendar</strong><p>{upcomingMeetings} upcoming sales meeting{upcomingMeetings === 1 ? "" : "s"}</p></div></Link>
        <Link href={`${base}/workforce/humans`}><UsersThree size={20} /><div><strong>Human handovers</strong><p>{openHandoffs} open handoff{openHandoffs === 1 ? "" : "s"}</p></div></Link>
        <Link href={`${base}/jobs`}><Robot size={20} /><div><strong>Runtime queue</strong><p>{activeWork} active · {snapshot.failed_jobs} failed</p></div></Link>
        <Link href={`${base}/revenue/crm`}><Target size={20} /><div><strong>Revenue pipeline</strong><p>{formatCurrency(pipelineValue)} open value</p></div></Link>
      </section>
    </div>
  );
}
