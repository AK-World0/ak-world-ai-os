"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { ArrowsClockwise } from "@phosphor-icons/react/ArrowsClockwise";
import { ChartLineUp } from "@phosphor-icons/react/ChartLineUp";
import { CheckCircle } from "@phosphor-icons/react/CheckCircle";
import { CurrencyDollar } from "@phosphor-icons/react/CurrencyDollar";
import { Gavel } from "@phosphor-icons/react/Gavel";
import { Key } from "@phosphor-icons/react/Key";
import { LockKey } from "@phosphor-icons/react/LockKey";
import { Pulse } from "@phosphor-icons/react/Pulse";
import { Robot } from "@phosphor-icons/react/Robot";
import { ShieldCheck } from "@phosphor-icons/react/ShieldCheck";
import { Users } from "@phosphor-icons/react/Users";
import { WarningCircle } from "@phosphor-icons/react/WarningCircle";
import { Badge, Button, Card, CardHeader, EmptyState, Notice, PageHeader, Skeleton } from "@ak-world/ui";
import { useAuth } from "../../../../../components/auth/auth-provider";
import { apiFetch, formatRelativeTime, humanizeAction } from "../../../../../lib/api-client";
import type { AIUsageSummary, ApprovalRead } from "../../../../../lib/api-types";

type Tone = "neutral" | "brand" | "success" | "warning" | "danger" | "info";

interface AuditEventRead {
  id: string;
  action: string;
  resource_type: string;
  resource_id: string | null;
  actor_user_id: string | null;
  outcome: string;
  metadata: Record<string, unknown>;
  created_at: string;
}

const accessPolicyPreview = [
  { subject: "Owner / Super Admin", kind: "Human", scope: "Tenant-wide administration", level: "Level 4", permissions: "Read · Write · Execute · Approve", tone: "brand" as Tone },
  { subject: "Sales Manager AI", kind: "AI Agent", scope: "Revenue workspace", level: "Level 3", permissions: "Read · Prepare · Governed execution", tone: "success" as Tone },
  { subject: "Publishing Agent", kind: "AI Agent", scope: "Marketing and social", level: "Level 3", permissions: "Approved publishing boundary", tone: "success" as Tone },
  { subject: "Creative Specialist", kind: "Human", scope: "Creative department", level: "Human role", permissions: "Read · Edit · Submit approval", tone: "info" as Tone }
];

const autonomyRules = [
  ["Observe", "Level 1", "Read, research and analyze only", "success"],
  ["Prepare", "Level 2", "Draft and stage work without external execution", "info"],
  ["Execute by rule", "Level 3", "Automatic action only inside an approved policy", "brand"],
  ["High-risk approval", "Level 4", "Human approval mandatory before execution", "warning"]
] as const;

function toneForOutcome(outcome: string): Tone {
  const value = outcome.toLowerCase();
  if (["success", "allowed", "completed", "approved"].some((item) => value.includes(item))) return "success";
  if (["failed", "failure", "blocked", "denied", "error"].some((item) => value.includes(item))) return "danger";
  if (["held", "pending", "warning", "review"].some((item) => value.includes(item))) return "warning";
  return "info";
}

function formatCompactNumber(value: number) {
  return new Intl.NumberFormat("en-US", { notation: "compact", maximumFractionDigits: 1 }).format(value);
}

function formatMoney(value: number) {
  return new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", minimumFractionDigits: 2, maximumFractionDigits: 4 }).format(value);
}

function resourceLabel(event: AuditEventRead) {
  return event.resource_id ? `${humanizeAction(event.resource_type)} · ${event.resource_id.slice(0, 10)}` : humanizeAction(event.resource_type);
}

export default function GovernancePage() {
  const params = useParams<{ workspace: string }>();
  const router = useRouter();
  const workspace = params.workspace ?? "ak-world";
  const { hasPermission, workspace: workspaceContext } = useAuth();
  const canViewAudit = hasPermission("audit.view");
  const canViewUsage = hasPermission("ai.usage.view");
  const canViewApprovals = hasPermission("approvals.view");

  const [auditEvents, setAuditEvents] = useState<AuditEventRead[]>([]);
  const [usage, setUsage] = useState<AIUsageSummary | null>(null);
  const [approvals, setApprovals] = useState<ApprovalRead[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [auditData, usageData, approvalData] = await Promise.all([
        canViewAudit
          ? apiFetch<AuditEventRead[]>(`/api/backend/api/v1/workspaces/${workspace}/audit?limit=20`)
          : Promise.resolve([]),
        canViewUsage
          ? apiFetch<AIUsageSummary>(`/api/backend/api/v1/workspaces/${workspace}/ai/usage?period_days=30`)
          : Promise.resolve(null),
        canViewApprovals
          ? apiFetch<ApprovalRead[]>(`/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/approvals`)
          : Promise.resolve([])
      ]);
      setAuditEvents(auditData);
      setUsage(usageData);
      setApprovals(approvalData);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to load security and usage evidence.");
    } finally {
      setLoading(false);
    }
  }, [canViewApprovals, canViewAudit, canViewUsage, workspace]);

  useEffect(() => { void load(); }, [load]);

  const blockedOrFailed = useMemo(
    () => auditEvents.filter((event) => ["failed", "failure", "blocked", "denied", "error"].some((item) => event.outcome.toLowerCase().includes(item))).length,
    [auditEvents]
  );
  const pendingApprovals = useMemo(() => approvals.filter((item) => item.status === "pending"), [approvals]);
  const resolvedApprovals = useMemo(() => approvals.filter((item) => item.status !== "pending"), [approvals]);

  function exportAuditCsv() {
    const rows = [
      ["created_at", "actor_user_id", "action", "resource_type", "resource_id", "outcome"],
      ...auditEvents.map((event) => [
        event.created_at,
        event.actor_user_id ?? "",
        event.action,
        event.resource_type,
        event.resource_id ?? "",
        event.outcome
      ])
    ];
    const csv = rows.map((row) => row.map((value) => `"${String(value).replaceAll('"', '""')}"`).join(",")).join("\n");
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = `${workspace}-audit-evidence.csv`;
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
    URL.revokeObjectURL(url);
  }

  if (loading) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-28" />
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">{Array.from({ length: 4 }).map((_, index) => <Skeleton key={index} className="h-32" />)}</div>
        <Skeleton className="h-[520px]" />
      </div>
    );
  }

  return (
    <div className="ak-tail-governance space-y-6">
      <PageHeader
        badges={<><Badge tone="brand">Module 24</Badge><Badge tone="success">Live audit + AI usage</Badge><Badge tone="info">Live approvals + workspace access</Badge></>}
        title="Security, Audit & Usage"
        description="Review tenant-scoped audit evidence, AI token and estimated-cost usage, and the governance boundaries that separate observation, preparation, governed execution and human approval."
        actions={
          <div className="ak-tail-governance-header-actions">
            <Button variant="secondary" onClick={() => void load()}><ArrowsClockwise size={16} /> Refresh</Button>
            <Button variant="secondary" disabled={!canViewAudit || !auditEvents.length} onClick={exportAuditCsv}><Pulse size={16} /> Export CSV</Button>
          </div>
        }
      />

      {error ? <Notice tone="danger" icon={<WarningCircle size={19} />} title="Governance data could not load">{error}</Notice> : null}
      {!canViewAudit || !canViewUsage || !canViewApprovals ? (
        <Notice tone="warning" icon={<ShieldCheck size={19} />} title="Permission-limited view">
          {!canViewAudit ? "Audit evidence requires audit.view. " : ""}
          {!canViewUsage ? "AI usage evidence requires ai.usage.view. " : ""}
          {!canViewApprovals ? "Approval evidence requires approvals.view." : ""}
        </Notice>
      ) : null}
      <Notice tone="info" icon={<LockKey size={19} />} title="Governed safety boundary">
        Workspace membership and built-in role assignment are live through Team & Access, while provider secrets remain server-side and active-session administration is reserved for the final security-hardening batch.
      </Notice>

      <div className="ak-tail-governance-kpis">
        <article><span><Pulse size={21} weight="duotone" /></span><div><small>Audit evidence loaded</small><strong>{formatCompactNumber(auditEvents.length)}</strong><p>Latest tenant-scoped events</p></div></article>
        <article><span><WarningCircle size={21} weight="duotone" /></span><div><small>Failed or blocked</small><strong>{formatCompactNumber(blockedOrFailed)}</strong><p>From the loaded audit window</p></div></article>
        <article><span><ChartLineUp size={21} weight="duotone" /></span><div><small>AI tokens · 30 days</small><strong>{formatCompactNumber(usage?.total_tokens ?? 0)}</strong><p>{usage?.execution_count ?? 0} recorded executions</p></div></article>
        <article><span><CurrencyDollar size={21} weight="duotone" /></span><div><small>Estimated AI cost</small><strong>{formatMoney(usage?.cost_usd ?? 0)}</strong><p>Ledger estimate · 30 days</p></div></article>
      </div>

      <div className="ak-tail-governance-primary">
        <Card className="ak-tail-governance-access">
          <CardHeader
            title="Human & AI access model"
            description="Policy reference plus a live tenant-scoped member and built-in role administration surface."
            action={<Button variant="secondary" onClick={() => router.push(`/app/${encodeURIComponent(workspace)}/team-access`)}><Key size={15} /> Open Team & Access</Button>}
          />
          <div className="overflow-x-auto">
            <table className="min-w-full text-left text-sm">
              <thead className="bg-[var(--surface-muted)] text-[11px] uppercase tracking-wide text-[var(--text-tertiary)]">
                <tr><th className="px-5 py-3 font-semibold">Identity</th><th className="px-4 py-3 font-semibold">Type</th><th className="px-4 py-3 font-semibold">Scope</th><th className="px-4 py-3 font-semibold">Autonomy</th><th className="px-5 py-3 font-semibold">Permissions</th></tr>
              </thead>
              <tbody className="divide-y divide-[var(--border-subtle)]">
                {accessPolicyPreview.map((role) => (
                  <tr key={role.subject}>
                    <td className="px-5 py-4 font-semibold">{role.subject}</td>
                    <td className="px-4 py-4"><Badge tone={role.kind === "AI Agent" ? "brand" : "info"}>{role.kind}</Badge></td>
                    <td className="px-4 py-4 text-[var(--text-secondary)]">{role.scope}</td>
                    <td className="px-4 py-4"><Badge tone={role.tone}>{role.level}</Badge></td>
                    <td className="px-5 py-4 text-xs text-[var(--text-secondary)]">{role.permissions}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>

        <Card className="ak-tail-governance-autonomy">
          <CardHeader title="Four autonomy levels" description="Governance policy reference — not a live permission editor." action={<Badge>Policy reference</Badge>} />
          <div className="space-y-3 p-5">
            {autonomyRules.map(([name, level, detail, tone]) => (
              <div key={name} className="ak-tail-governance-rule">
                <div className="flex items-center justify-between gap-3"><p className="text-sm font-semibold">{name}</p><Badge tone={tone}>{level}</Badge></div>
                <p className="mt-2 text-xs leading-5 text-[var(--text-secondary)]">{detail}</p>
              </div>
            ))}
          </div>
        </Card>
      </div>

      <Card className="ak-tail-governance-audit">
        <CardHeader title="Audit & evidence timeline" description="Live tenant-scoped evidence from the audit service." action={<Badge tone="success">{auditEvents.length} loaded</Badge>} />
        {auditEvents.length ? (
          <div className="overflow-x-auto">
            <table className="min-w-full text-left text-sm">
              <thead className="bg-[var(--surface-muted)] text-[11px] uppercase tracking-wide text-[var(--text-tertiary)]">
                <tr><th className="px-5 py-3 font-semibold">Time / actor</th><th className="px-4 py-3 font-semibold">Action</th><th className="px-4 py-3 font-semibold">Resource</th><th className="px-5 py-3 font-semibold">Outcome</th></tr>
              </thead>
              <tbody className="divide-y divide-[var(--border-subtle)]">
                {auditEvents.map((event) => (
                  <tr key={event.id}>
                    <td className="px-5 py-4"><p className="font-semibold">{event.actor_user_id ? `User ${event.actor_user_id.slice(0, 8)}` : "System"}</p><p className="mt-1 text-xs text-[var(--text-tertiary)]">{formatRelativeTime(event.created_at)}</p></td>
                    <td className="px-4 py-4">{humanizeAction(event.action)}</td>
                    <td className="px-4 py-4 text-[var(--text-secondary)]">{resourceLabel(event)}</td>
                    <td className="px-5 py-4"><Badge tone={toneForOutcome(event.outcome)}>{event.outcome || "recorded"}</Badge></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : <div className="p-5"><EmptyState icon={<Pulse size={29} />} title="No audit events available" description={canViewAudit ? "No tenant audit events were returned." : "Your role does not have audit.view permission."} /></div>}
      </Card>

      <div className="ak-tail-governance-lower">
        <Card className="ak-tail-governance-usage">
          <CardHeader title="AI usage & estimated cost" description="Live 30-day token, execution and estimated-cost ledger." action={<Badge tone="brand">{usage?.period_days ?? 30} days</Badge>} />
          {usage ? (
            <div className="space-y-5 p-5">
              <div className="ak-tail-governance-usage-summary">
                <div><small>Executions</small><strong>{formatCompactNumber(usage.execution_count)}</strong><p>{usage.successful_count} successful · {usage.failed_count} failed</p></div>
                <div><small>Input tokens</small><strong>{formatCompactNumber(usage.input_tokens)}</strong><p>Tenant-scoped ledger</p></div>
                <div><small>Output tokens</small><strong>{formatCompactNumber(usage.output_tokens)}</strong><p>Tenant-scoped ledger</p></div>
                <div><small>Estimated cost</small><strong>{formatMoney(usage.cost_usd)}</strong><p>Not a provider invoice</p></div>
              </div>
              <div>
                <p className="text-xs font-semibold uppercase tracking-wide text-[var(--text-tertiary)]">Usage by model</p>
                <div className="mt-3 space-y-3">
                  {usage.by_model.length ? usage.by_model.map((model) => (
                    <div key={model.model_key} className="ak-tail-governance-model">
                      <div><p className="text-sm font-semibold">{model.model_name}</p><p className="mt-1 text-xs text-[var(--text-secondary)]">{model.execution_count} executions · {formatCompactNumber(model.total_tokens)} tokens</p></div>
                      <Badge>{formatMoney(model.cost_microusd / 1_000_000)}</Badge>
                    </div>
                  )) : <p className="text-sm text-[var(--text-secondary)]">No model usage recorded in this period.</p>}
                </div>
              </div>
            </div>
          ) : <div className="p-5"><EmptyState icon={<ChartLineUp size={29} />} title="AI usage unavailable" description={canViewUsage ? "The usage endpoint returned no summary." : "Your role does not have ai.usage.view permission."} /></div>}
        </Card>

        <Card className="ak-tail-governance-controls">
          <CardHeader title="Security controls" description="System boundaries currently enforced or intentionally unavailable." action={<Badge tone="success">Fail-safe</Badge>} />
          <div className="space-y-3 p-5">
            <div className="ak-tail-governance-control"><CheckCircle size={19} /><div><p>Secrets remain masked</p><span>Credential payloads must not appear in normal logs, audit summaries or agent prompts.</span></div></div>
            <div className="ak-tail-governance-control"><WarningCircle size={19} /><div><p>Critical actions require approval</p><span>Payments, destructive changes, billing/security changes and protected production actions cannot auto-execute.</span></div></div>
            <div className="ak-tail-governance-control"><Robot size={19} /><div><p>Agent and automation pause boundary</p><span>Runtime controls preserve configuration and audit history when execution is paused.</span></div></div>
            <div className="ak-tail-governance-control"><LockKey size={19} /><div><p>Restricted controls stay server-governed</p><span>Provider secrets and active-session administration remain server-controlled; membership, audit export and billing controls stay permission-gated.</span></div></div>
          </div>
        </Card>
      </div>

      <Card className="ak-tail-governance-entitlements">
        <CardHeader title="Workspace governance evidence" description="Live role, permission scope and approval evidence for the current tenant. Commercial billing and quota data are not fabricated here." action={<Badge tone="success">Live evidence</Badge>} />
        <div className="grid gap-4 p-5 sm:grid-cols-2 xl:grid-cols-4">
          <div className="ak-tail-governance-entitlement">
            <div className="flex items-center justify-between gap-3"><p className="text-sm font-semibold">Workspace role</p><Badge tone="brand">{workspaceContext.role}</Badge></div>
            <p className="mt-2 text-xs leading-5 text-[var(--text-secondary)]">{workspaceContext.name} · {workspaceContext.status}</p>
          </div>
          <div className="ak-tail-governance-entitlement">
            <div className="flex items-center justify-between gap-3"><p className="text-sm font-semibold">Granted permissions</p><span className="text-sm font-bold">{workspaceContext.permissions.length}</span></div>
            <p className="mt-2 text-xs leading-5 text-[var(--text-secondary)]">Live permission codes resolved for the current workspace membership.</p>
          </div>
          <div className="ak-tail-governance-entitlement">
            <div className="flex items-center justify-between gap-3"><p className="text-sm font-semibold">Pending approvals</p><span className="text-sm font-bold">{canViewApprovals ? pendingApprovals.length : "Restricted"}</span></div>
            <p className="mt-2 text-xs leading-5 text-[var(--text-secondary)]">{canViewApprovals ? "Tenant-scoped requests awaiting a human decision." : "approvals.view permission is required."}</p>
          </div>
          <div className="ak-tail-governance-entitlement">
            <div className="flex items-center justify-between gap-3"><p className="text-sm font-semibold">Resolved approvals</p><span className="text-sm font-bold">{canViewApprovals ? resolvedApprovals.length : "Restricted"}</span></div>
            <p className="mt-2 text-xs leading-5 text-[var(--text-secondary)]">{canViewApprovals ? "Recorded approved or rejected decisions from the live approval service." : "approvals.view permission is required."}</p>
          </div>
        </div>
        <div className="border-t border-[var(--border-subtle)] px-5 py-4">
          <p className="text-[10px] font-bold uppercase tracking-[0.08em] text-[var(--text-tertiary)]">Current permission codes</p>
          <div className="mt-3 flex flex-wrap gap-2">
            {workspaceContext.permissions.length ? workspaceContext.permissions.map((permission) => <Badge key={permission}>{permission}</Badge>) : <span className="text-xs text-[var(--text-secondary)]">No permission codes returned for this workspace membership.</span>}
          </div>
        </div>
      </Card>

      <Card className="ak-tail-governance-architecture">
        <CardHeader title="Governance architecture" description="Control sits across the operating system instead of inside one isolated admin screen." />
        <div className="grid gap-3 p-5 md:grid-cols-5">
          {[
            [Users, "Identity", "Human, agent and service identities"],
            [ShieldCheck, "Policy", "Role, tenant and action rules"],
            [Gavel, "Approval", "High-risk human decision gates"],
            [Pulse, "Audit", "Evidence and action history"],
            [CurrencyDollar, "Usage", "Token, estimated cost and entitlement control"]
          ].map(([Icon, title, text]) => (
            <div key={String(title)} className="ak-tail-governance-architecture-item">
              <div><Icon size={18} weight="duotone" /></div>
              <p>{title as string}</p>
              <span>{text as string}</span>
            </div>
          ))}
        </div>
      </Card>
    </div>
  );
}
