"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { useParams } from "next/navigation";
import { BellRinging } from "@phosphor-icons/react/BellRinging";
import { CheckCircle } from "@phosphor-icons/react/CheckCircle";
import { ClockCountdown } from "@phosphor-icons/react/ClockCountdown";
import { Gavel } from "@phosphor-icons/react/Gavel";
import { Plus } from "@phosphor-icons/react/Plus";
import { ShieldWarning } from "@phosphor-icons/react/ShieldWarning";
import { WarningCircle } from "@phosphor-icons/react/WarningCircle";
import { XCircle } from "@phosphor-icons/react/XCircle";
import { Badge, Button, Card, CardHeader, EmptyState, KpiCard, Notice, PageHeader, Skeleton } from "@ak-world/ui";
import { useAuth } from "../../../../../components/auth/auth-provider";
import { apiFetch, formatRelativeTime, humanizeAction } from "../../../../../lib/api-client";
import type { ApprovalRead } from "../../../../../lib/api-types";

function toneForRisk(risk: ApprovalRead["risk_level"]) {
  return risk === "P1" ? "danger" as const : risk === "P2" ? "warning" as const : risk === "P3" ? "info" as const : "neutral" as const;
}

export default function ApprovalCenterPage() {
  const params = useParams<{ workspace: string }>();
  const workspace = params.workspace ?? "ak-world";
  const { hasPermission } = useAuth();
  const canManage = hasPermission("approvals.manage");
  const [items, setItems] = useState<ApprovalRead[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actingId, setActingId] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setItems(await apiFetch<ApprovalRead[]>(`/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/approvals`));
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to load approvals.");
    } finally {
      setLoading(false);
    }
  }, [workspace]);

  useEffect(() => {
    void load();
  }, [load]);

  const pending = useMemo(() => items.filter((item) => item.status === "pending").sort((a, b) => a.risk_level.localeCompare(b.risk_level)), [items]);
  const history = useMemo(() => items.filter((item) => item.status !== "pending"), [items]);

  async function decide(item: ApprovalRead, decision: "approved" | "rejected") {
    if (!canManage) return;
    const confirmed = window.confirm(`${decision === "approved" ? "Approve" : "Reject"} “${item.title}”?`);
    if (!confirmed) return;
    setActingId(item.id);
    setError(null);
    try {
      const updated = await apiFetch<ApprovalRead>(`/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/approvals/${item.id}/decision`, {
        method: "POST",
        body: JSON.stringify({ decision, note: `${decision === "approved" ? "Approved" : "Rejected"} from the secure AK World frontend.` })
      });
      setItems((current) => current.map((entry) => entry.id === updated.id ? updated : entry));
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to record this decision.");
    } finally {
      setActingId(null);
    }
  }

  async function createTestApproval() {
    if (!canManage) return;
    setActingId("create");
    setError(null);
    try {
      const created = await apiFetch<ApprovalRead>(`/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/approvals`, {
        method: "POST",
        body: JSON.stringify({
          action_type: "frontend.governance_test",
          risk_level: "P3",
          title: "Review governed frontend test request",
          summary: "This database-backed request verifies the secure approval workflow without executing an external action.",
          evidence: { source: "frontend", external_action: false },
          required_permission: "approvals.manage",
          requested_by_agent_id: "frontend-validation-agent"
        })
      });
      setItems((current) => [created, ...current]);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to create a test approval.");
    } finally {
      setActingId(null);
    }
  }

  if (loading) return <div className="space-y-6"><Skeleton className="h-28" /><div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">{Array.from({ length: 4 }).map((_, index) => <Skeleton key={index} className="h-36" />)}</div><Skeleton className="h-[520px]" /></div>;

  return (
    <div className="space-y-6">
      <PageHeader
        badges={<><Badge tone="brand">Global control surface</Badge><Badge tone={pending.some((item) => item.risk_level === "P1") ? "danger" : "warning"}>{pending.length} pending</Badge><Badge>Live API</Badge></>}
        title="Approval & Escalation Center"
        description="A tenant-scoped queue for actions that exceed agent authority, require human judgment or cross policy, spend, publishing, security or production boundaries."
        actions={<Button onClick={() => void createTestApproval()} disabled={!canManage || actingId === "create"}><Plus size={16} /> {actingId === "create" ? "Creating..." : "Create safe test request"}</Button>}
      />

      {error ? <Notice tone="danger" icon={<WarningCircle size={19} />} title="Approval request failed"><div className="flex items-center justify-between gap-3"><span>{error}</span><Button size="sm" variant="secondary" onClick={() => void load()}>Reload</Button></div></Notice> : null}
      {!canManage ? <Notice tone="warning" icon={<ShieldWarning size={19} />} title="Read-only permission">Your current role can view approvals but cannot approve, reject or create requests.</Notice> : null}

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard label="Pending approvals" value={String(pending.length)} change={`${pending.filter((item) => item.risk_level === "P1").length} critical`} icon={<Gavel size={20} weight="duotone" />} />
        <KpiCard label="Resolved" value={String(history.length)} change="Auditable decisions" icon={<CheckCircle size={20} weight="duotone" />} />
        <KpiCard label="P1 / P2 queue" value={String(pending.filter((item) => item.risk_level === "P1" || item.risk_level === "P2").length)} change="Human review" icon={<BellRinging size={20} weight="duotone" />} />
        <KpiCard label="Oldest pending" value={pending.length ? formatRelativeTime(pending[pending.length - 1].created_at) : "None"} change="Live timestamp" icon={<ClockCountdown size={20} weight="duotone" />} />
      </div>

      <div className="grid gap-6 2xl:grid-cols-[1.45fr_.75fr]">
        <Card>
          <CardHeader title="Pending decision queue" description="Priority, evidence and policy boundary loaded from PostgreSQL/SQLite" action={<Badge tone="info">Tenant scoped</Badge>} />
          {pending.length ? <div className="divide-y divide-[var(--border-subtle)]">{pending.map((item) => (
            <article key={item.id} className="p-5">
              <div className="flex flex-col gap-4 xl:flex-row xl:items-start xl:justify-between">
                <div className="flex min-w-0 gap-3"><Badge tone={toneForRisk(item.risk_level)} className="h-fit">{item.risk_level}</Badge><div className="min-w-0"><div className="flex flex-wrap items-center gap-2"><h2 className="text-sm font-bold">{item.title}</h2><Badge>{humanizeAction(item.action_type)}</Badge></div><p className="mt-2 text-xs leading-5 text-[var(--text-secondary)]">{item.summary}</p><div className="mt-4 grid gap-3 md:grid-cols-2"><div className="rounded-[var(--radius-md)] bg-[var(--warning-bg)] p-3"><p className="text-[10px] font-bold uppercase tracking-[0.08em] text-[var(--warning-text)]">Policy boundary</p><p className="mt-1 text-xs leading-5 text-[var(--text-secondary)]">{item.required_permission ?? "Human decision required"}</p></div><div className="rounded-[var(--radius-md)] bg-[var(--surface-muted)] p-3"><p className="text-[10px] font-bold uppercase tracking-[0.08em] text-[var(--text-tertiary)]">Evidence</p><pre className="mt-1 overflow-x-auto whitespace-pre-wrap text-[11px] leading-5 text-[var(--text-secondary)]">{JSON.stringify(item.evidence, null, 2)}</pre></div></div><p className="mt-3 text-[10px] font-semibold text-[var(--text-tertiary)]">Requested by {item.requested_by_agent_id ?? item.requested_by_user_id ?? "system"} · {formatRelativeTime(item.created_at)}</p></div></div>
                <div className="flex shrink-0 flex-wrap gap-2 xl:w-40 xl:flex-col"><Button size="sm" className="flex-1" disabled={!canManage || actingId === item.id} onClick={() => void decide(item, "approved")}><CheckCircle size={15} /> Approve</Button><Button size="sm" variant="danger" className="flex-1" disabled={!canManage || actingId === item.id} onClick={() => void decide(item, "rejected")}><XCircle size={15} /> Reject</Button></div>
              </div>
            </article>
          ))}</div> : <div className="p-5"><EmptyState icon={<CheckCircle size={32} weight="duotone" />} title="No pending approvals" description="All governed requests have been resolved. Create a safe test request to validate the live workflow." /></div>}
        </Card>

        <div className="space-y-6">
          <Card><CardHeader title="Escalation policy" description="Priority ladder preserved from the blueprint" /><div className="space-y-4 p-5">{[["P1", "Immediate app/WhatsApp and call escalation", "danger"], ["P2", "Repeated alert and assigned human task", "warning"], ["P3", "Dashboard notification", "info"], ["P4", "Daily or weekly report", "neutral"]].map(([priority, action, tone]) => <div key={priority} className="flex gap-3"><Badge tone={tone as "danger" | "warning" | "info" | "neutral"}>{priority}</Badge><p className="text-xs leading-5 text-[var(--text-secondary)]">{action}</p></div>)}</div></Card>
          <Card><CardHeader title="Safety boundary" description="Always approval-gated" /><div className="space-y-3 p-5 text-xs text-[var(--text-secondary)]">{["Spend money or change billing", "Delete data or destructive actions", "Production changes", "Sensitive external communication", "Credential or permission elevation", "Legal commitments"].map((item) => <div key={item} className="flex items-start gap-2"><span className="mt-1 h-1.5 w-1.5 rounded-full bg-[var(--danger-text)]" /><span>{item}</span></div>)}</div></Card>
        </div>
      </div>

      <Card>
        <CardHeader title="Recent decision audit" description="Resolved requests remain attributable" />
        <div className="overflow-x-auto"><table className="w-full min-w-[760px] text-left text-xs"><thead className="bg-[var(--surface-muted)]/55 text-[10px] uppercase tracking-[0.08em] text-[var(--text-tertiary)]"><tr>{["Resolved", "Decision", "Request", "Resolution note", "Requested by"].map((label) => <th key={label} className="px-5 py-3 font-bold">{label}</th>)}</tr></thead><tbody>{history.length ? history.map((item) => <tr key={item.id} className="border-t border-[var(--border-subtle)]"><td className="px-5 py-4 text-[var(--text-secondary)]">{item.resolved_at ? formatRelativeTime(item.resolved_at) : "—"}</td><td className="px-5 py-4"><Badge tone={item.status === "approved" ? "success" : "danger"}>{item.status}</Badge></td><td className="px-5 py-4 font-semibold">{item.title}</td><td className="px-5 py-4 text-[var(--text-secondary)]">{item.resolution_note ?? "—"}</td><td className="px-5 py-4 text-[var(--text-secondary)]">{item.requested_by_agent_id ?? item.requested_by_user_id ?? "system"}</td></tr>) : <tr><td colSpan={5} className="px-5 py-8 text-center text-[var(--text-secondary)]">No resolved request yet.</td></tr>}</tbody></table></div>
      </Card>
    </div>
  );
}
