"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { ArrowRight } from "@phosphor-icons/react/ArrowRight";
import { CheckCircle } from "@phosphor-icons/react/CheckCircle";
import { ClockCounterClockwise } from "@phosphor-icons/react/ClockCounterClockwise";
import { Gavel } from "@phosphor-icons/react/Gavel";
import { Pulse } from "@phosphor-icons/react/Pulse";
import { Queue } from "@phosphor-icons/react/Queue";
import { Robot } from "@phosphor-icons/react/Robot";
import { ListChecks } from "@phosphor-icons/react/ListChecks";
import { Database } from "@phosphor-icons/react/Database";
import { WarningCircle } from "@phosphor-icons/react/WarningCircle";
import { Target } from "@phosphor-icons/react/Target";
import { CurrencyDollar } from "@phosphor-icons/react/CurrencyDollar";
import { Handshake } from "@phosphor-icons/react/Handshake";
import { Badge, Button, Card, CardHeader, KpiCard, Notice, PageHeader, Skeleton } from "@ak-world/ui";
import { useAuth } from "../../../../../components/auth/auth-provider";
import { apiFetch, formatRelativeTime, humanizeAction } from "../../../../../lib/api-client";
import type { CommandCenterSnapshot } from "../../../../../lib/api-types";

export default function CommandCenterPage() {
  const params = useParams<{ workspace: string }>();
  const workspaceSlug = params.workspace ?? "ak-world";
  const { user, workspace } = useAuth();
  const [snapshot, setSnapshot] = useState<CommandCenterSnapshot | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setSnapshot(await apiFetch<CommandCenterSnapshot>(`/api/backend/api/v1/workspaces/${encodeURIComponent(workspaceSlug)}/command-center`));
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to load command-center data.");
    } finally {
      setLoading(false);
    }
  }, [workspaceSlug]);

  useEffect(() => {
    void load();
  }, [load]);

  if (loading) {
    return <div className="space-y-6"><Skeleton className="h-32 w-full" /><div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">{Array.from({ length: 4 }).map((_, index) => <Skeleton key={index} className="h-36" />)}</div><Skeleton className="h-96" /></div>;
  }

  if (!snapshot || error) {
    return <Notice tone="danger" icon={<WarningCircle size={20} />} title="Command Center unavailable"><div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between"><span>{error ?? "No command-center snapshot was returned."}</span><Button size="sm" onClick={() => void load()}>Retry</Button></div></Notice>;
  }

  const base = `/app/${workspaceSlug}`;
  const attention = snapshot.system_status === "attention";

  return (
    <div className="space-y-6">
      <PageHeader
        badges={<><Badge tone="brand">{snapshot.tenant_number}</Badge><Badge tone={attention ? "warning" : "success"}>{attention ? "Needs attention" : "System healthy"}</Badge><Badge>Live backend</Badge></>}
        title={`Good morning, ${user.full_name.split(" ")[0]}.`}
        description={`Live governed snapshot for ${workspace.name}. Counts below come from the Tenant 001 database, approval registry, job registry and audit log.`}
        actions={<><Link href={`${base}/approvals`} className="inline-flex h-10 items-center justify-center gap-2 rounded-[var(--radius-md)] border border-[var(--border-subtle)] bg-[var(--surface-card)] px-4 text-sm font-semibold hover:bg-[var(--surface-muted)]">View approvals</Link><Link href={`${base}/jobs`} className="inline-flex h-10 items-center justify-center gap-2 rounded-[var(--radius-md)] bg-[var(--ak-brand-600)] px-4 text-sm font-semibold text-white hover:bg-[var(--ak-brand-700)]">Open Job Center <ArrowRight size={16} /></Link></>}
      />

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard label="Pending approvals" value={String(snapshot.pending_approvals)} change={snapshot.critical_approvals ? `${snapshot.critical_approvals} critical` : "No P1 request"} icon={<Gavel size={20} weight="duotone" />} />
        <KpiCard label="Running jobs" value={String(snapshot.running_jobs)} change="Live registry" icon={<Pulse size={20} weight="duotone" />} />
        <KpiCard label="Queued jobs" value={String(snapshot.queued_jobs)} change="Awaiting execution" icon={<Queue size={20} weight="duotone" />} />
        <KpiCard label="Audit events (24h)" value={String(snapshot.audit_events_24h)} change="Tenant scoped" icon={<ClockCounterClockwise size={20} weight="duotone" />} />
        <KpiCard label="Active AI employees" value={String(snapshot.metrics.find((item) => item.key === "active_agents")?.value ?? 0)} change="Registry-backed" icon={<Robot size={20} weight="duotone" />} />
        <KpiCard label="Open tasks" value={String(snapshot.metrics.find((item) => item.key === "open_tasks")?.value ?? 0)} change="Human + AI work" icon={<ListChecks size={20} weight="duotone" />} />
        <KpiCard label="Brain sources" value={String(snapshot.metrics.find((item) => item.key === "knowledge_sources")?.value ?? 0)} change="Metadata registry" icon={<Database size={20} weight="duotone" />} />
        <KpiCard label="Qualified leads" value={String(snapshot.metrics.find((item) => item.key === "qualified_leads")?.value ?? 0)} change="Revenue OS" icon={<Target size={20} weight="duotone" />} />
        <KpiCard label="Open opportunities" value={String(snapshot.metrics.find((item) => item.key === "open_opportunities")?.value ?? 0)} change="CRM pipeline" icon={<Handshake size={20} weight="duotone" />} />
        <KpiCard label="Pipeline value" value={`$${(((snapshot.metrics.find((item) => item.key === "pipeline_value")?.value ?? 0) / 100)).toLocaleString()}`} change="Open opportunity value" icon={<CurrencyDollar size={20} weight="duotone" />} />
        <KpiCard label="System status" value={attention ? "Attention" : "Healthy"} change="Governance signal" icon={<CheckCircle size={20} weight="duotone" />} />
      </div>

      {attention ? <Notice tone="warning" icon={<WarningCircle size={20} />} title="Owner attention required">{snapshot.critical_approvals ? `${snapshot.critical_approvals} critical approval request(s) are waiting. ` : ""}{snapshot.failed_jobs ? `${snapshot.failed_jobs} job(s) are currently failed.` : ""}</Notice> : <Notice tone="success" icon={<CheckCircle size={20} />} title="Governance foundation healthy">No critical approval or failed job is currently recorded for this workspace.</Notice>}

      <div className="grid gap-6 2xl:grid-cols-[1.2fr_.8fr]">
        <Card>
          <CardHeader title="Recent governed activity" description="Live tenant-scoped audit evidence" action={<Badge tone="info">{snapshot.recent_activity.length} events</Badge>} />
          <div className="divide-y divide-[var(--border-subtle)] px-5">
            {snapshot.recent_activity.length ? snapshot.recent_activity.map((item) => (
              <div key={item.id} className="flex gap-3 py-4">
                <span className="mt-1 h-2 w-2 shrink-0 rounded-full bg-[var(--ak-brand-500)]" />
                <div className="min-w-0 flex-1"><div className="flex flex-wrap items-center justify-between gap-2"><p className="text-sm font-semibold">{humanizeAction(item.action)}</p><span className="text-[10px] font-semibold text-[var(--text-tertiary)]">{formatRelativeTime(item.created_at)}</span></div><p className="mt-1 text-xs text-[var(--text-secondary)]">{humanizeAction(item.resource_type)}{item.resource_id ? ` · ${item.resource_id.slice(0, 8)}` : ""}</p></div>
                <Badge tone={item.outcome === "success" ? "success" : "warning"}>{item.outcome}</Badge>
              </div>
            )) : <p className="py-8 text-center text-sm text-[var(--text-secondary)]">No audit activity has been recorded yet.</p>}
          </div>
        </Card>

        <div className="space-y-6">
          <Card>
            <CardHeader title="Live control status" description="Backend primitives connected in this sprint" />
            <div className="space-y-3 p-5 text-sm">
              {["HTTP-only authenticated session", "Tenant membership and role context", "Persistent AI employee registry", "Persistent projects and human/AI tasks", "Company Brain ingestion, retrieval and citations", "Provider-neutral AI gateway and usage ledger", "Controlled worker, approval and audit primitives", "Revenue Intelligence, leads, CRM pipeline and sales handoffs"].map((item) => <div key={item} className="flex items-center gap-2"><CheckCircle size={17} className="text-[var(--success-text)]" /><span>{item}</span></div>)}
            </div>
          </Card>
          <Card>
            <CardHeader title="Still intentionally disabled" description="No fake execution claims" />
            <div className="space-y-3 p-5 text-xs leading-5 text-[var(--text-secondary)]">{["External OpenAI, Anthropic or Gemini execution", "Gmail, WhatsApp, calling and social publishing", "Automatic external calendar booking or proposal sending", "Payments, signatures and production deployment", "Unrestricted browser or personal-computer control"].map((item) => <div key={item} className="flex items-start gap-2"><span className="mt-1.5 h-1.5 w-1.5 rounded-full bg-[var(--warning-text)]" /><span>{item}</span></div>)}</div>
          </Card>
        </div>
      </div>
    </div>
  );
}
