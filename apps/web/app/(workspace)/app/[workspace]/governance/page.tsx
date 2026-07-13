import { CheckCircle } from "@phosphor-icons/react/dist/ssr/CheckCircle";
import { CurrencyDollar } from "@phosphor-icons/react/dist/ssr/CurrencyDollar";
import { Gavel } from "@phosphor-icons/react/dist/ssr/Gavel";
import { Key } from "@phosphor-icons/react/dist/ssr/Key";
import { Pulse } from "@phosphor-icons/react/dist/ssr/Pulse";
import { Robot } from "@phosphor-icons/react/dist/ssr/Robot";
import { ShieldCheck } from "@phosphor-icons/react/dist/ssr/ShieldCheck";
import { Users } from "@phosphor-icons/react/dist/ssr/Users";
import { WarningCircle } from "@phosphor-icons/react/dist/ssr/WarningCircle";
import { Badge, Button, Card, CardHeader, KpiCard, Progress } from "@ak-world/ui";

const roles = [
  { subject: "Owner / Super Admin", kind: "Human", scope: "All tenant controls", level: "Level 4", permissions: "Read · Write · Execute · Approve", tone: "brand" },
  { subject: "Sales Manager AI", kind: "AI Agent", scope: "Revenue workspace", level: "Level 3", permissions: "Read · Prepare · Rule-based execute", tone: "success" },
  { subject: "Publishing Agent", kind: "AI Agent", scope: "Marketing / social", level: "Level 3", permissions: "Publish only approved assets", tone: "success" },
  { subject: "Creative Specialist", kind: "Human", scope: "Creative department", level: "Human role", permissions: "Read · Edit · Submit approval", tone: "info" }
] as const;

const audit = [
  { time: "09:18", actor: "Sales Manager AI", action: "Prepared follow-up draft", resource: "Northstar Labs opportunity", status: "Allowed", tone: "success" },
  { time: "09:02", actor: "Publishing Agent", action: "Requested publish action", resource: "LinkedIn asset #24", status: "Held", tone: "warning" },
  { time: "08:41", actor: "Finance Analyst", action: "Read usage cost data", resource: "Tenant AI cost ledger", status: "Allowed", tone: "success" },
  { time: "08:12", actor: "Unknown token", action: "API authentication failed", resource: "Developer endpoint", status: "Blocked", tone: "danger" }
] as const;


const autonomyRules = [
  ["Observe", "Level 1", "Read, research and analyze only", "success"],
  ["Prepare", "Level 2", "Draft and stage work without external execution", "info"],
  ["Execute by rule", "Level 3", "Automatic action only inside approved policy", "brand"],
  ["High-risk approval", "Level 4", "Human approval mandatory before execution", "warning"]
] as const;

const usage = [
  { label: "AI credits", used: 68, detail: "68,240 / 100,000 included credits" },
  { label: "Storage", used: 31, detail: "31 GB / 100 GB" },
  { label: "Automation runs", used: 54, detail: "5,420 / 10,000 monthly runs" },
  { label: "Team seats", used: 40, detail: "4 / 10 active human seats" }
] as const;

export default function GovernancePage() {
  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 xl:flex-row xl:items-end xl:justify-between"><div><div className="flex flex-wrap items-center gap-2"><Badge tone="brand">Module 24</Badge><Badge tone="success">Permissions + audit + usage + billing</Badge><Badge>Mock governance data</Badge></div><h1 className="mt-3 text-2xl font-bold tracking-tight md:text-3xl">Security, Audit, Usage & Billing</h1><p className="mt-2 max-w-3xl text-sm leading-6 text-[var(--text-secondary)]">Govern human and AI access, review important actions, enforce autonomy boundaries, meter usage and connect plan limits to actual system behavior.</p></div><div className="flex flex-wrap gap-2"><Button variant="secondary"><Pulse size={16} /> Export audit evidence</Button><Button><ShieldCheck size={16} /> Review security posture</Button></div></div>

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard label="Security posture" value="92 / 100" change="No critical open finding" icon={<ShieldCheck size={20} weight="duotone" />} />
        <KpiCard label="Pending approvals" value="3" change="1 high-priority action" icon={<Gavel size={20} weight="duotone" />} />
        <KpiCard label="AI usage this cycle" value="68%" change="Inside Business plan allowance" icon={<CurrencyDollar size={20} weight="duotone" />} />
        <KpiCard label="Audit events" value="12.4K" change="Important actions traceable" icon={<Pulse size={20} weight="duotone" />} />
      </div>

      <div className="grid gap-6 2xl:grid-cols-[1.45fr_1fr]">
        <Card><CardHeader title="Human & AI access matrix" description="Every identity gets explicit scope, autonomy and permission boundaries." action={<Button variant="secondary"><Key size={15} /> Manage permissions</Button>} /><div className="overflow-x-auto"><table className="min-w-full text-left text-sm"><thead className="bg-[var(--surface-muted)] text-[11px] uppercase tracking-wide text-[var(--text-tertiary)]"><tr><th className="px-5 py-3 font-semibold">Identity</th><th className="px-4 py-3 font-semibold">Type</th><th className="px-4 py-3 font-semibold">Scope</th><th className="px-4 py-3 font-semibold">Autonomy</th><th className="px-5 py-3 font-semibold">Permissions</th></tr></thead><tbody className="divide-y divide-[var(--border-subtle)]">{roles.map(role=><tr key={role.subject}><td className="px-5 py-4 font-semibold">{role.subject}</td><td className="px-4 py-4"><Badge tone={role.kind === "AI Agent" ? "brand" : "info"}>{role.kind}</Badge></td><td className="px-4 py-4 text-[var(--text-secondary)]">{role.scope}</td><td className="px-4 py-4"><Badge tone={role.tone}>{role.level}</Badge></td><td className="px-5 py-4 text-xs text-[var(--text-secondary)]">{role.permissions}</td></tr>)}</tbody></table></div></Card>
        <Card><CardHeader title="Four autonomy levels" description="The OS separates observation, preparation, rule-based execution and high-risk approval." /><div className="space-y-3 p-5">{autonomyRules.map(([name,level,detail,tone])=><div key={name} className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4"><div className="flex items-center justify-between gap-3"><p className="text-sm font-semibold">{name}</p><Badge tone={tone}>{level}</Badge></div><p className="mt-2 text-xs leading-5 text-[var(--text-secondary)]">{detail}</p></div>)}</div></Card>
      </div>

      <Card><CardHeader title="Audit & evidence timeline" description="Who did what, on which resource, under which authority and with what result." action={<Badge tone="success">Evidence-first audit pattern</Badge>} /><div className="overflow-x-auto"><table className="min-w-full text-left text-sm"><thead className="bg-[var(--surface-muted)] text-[11px] uppercase tracking-wide text-[var(--text-tertiary)]"><tr><th className="px-5 py-3 font-semibold">Time / actor</th><th className="px-4 py-3 font-semibold">Action</th><th className="px-4 py-3 font-semibold">Resource</th><th className="px-5 py-3 font-semibold">Decision</th></tr></thead><tbody className="divide-y divide-[var(--border-subtle)]">{audit.map(event=><tr key={`${event.time}-${event.action}`}><td className="px-5 py-4"><p className="font-semibold">{event.actor}</p><p className="mt-1 text-xs text-[var(--text-tertiary)]">{event.time}</p></td><td className="px-4 py-4">{event.action}</td><td className="px-4 py-4 text-[var(--text-secondary)]">{event.resource}</td><td className="px-5 py-4"><Badge tone={event.tone}>{event.status}</Badge></td></tr>)}</tbody></table></div></Card>

      <div className="grid gap-6 2xl:grid-cols-[1.35fr_1fr]">
        <Card><CardHeader title="Plan entitlements & usage" description="Commercial limits govern modules, agents, credits, seats and automation through data-driven rules." action={<Badge tone="brand">Business plan</Badge>} /><div className="grid gap-4 p-5 sm:grid-cols-2">{usage.map(item=><div key={item.label} className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4"><div className="flex items-center justify-between gap-3"><p className="text-sm font-semibold">{item.label}</p><span className="text-sm font-bold">{item.used}%</span></div><p className="mt-1 text-xs text-[var(--text-secondary)]">{item.detail}</p><div className="mt-3"><Progress value={item.used} /></div></div>)}</div></Card>
        <Card><CardHeader title="Security controls" description="Credentials and critical actions need stronger controls than ordinary data access." /><div className="space-y-4 p-5"><div className="flex items-start gap-3 rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4"><CheckCircle size={19} className="mt-0.5 shrink-0 text-[var(--success-text)]" /><div><p className="text-sm font-semibold">Secrets remain masked</p><p className="mt-1 text-xs leading-5 text-[var(--text-secondary)]">API keys and credentials should never appear in normal logs or agent prompts.</p></div></div><div className="flex items-start gap-3 rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4"><WarningCircle size={19} className="mt-0.5 shrink-0 text-[var(--warning-text)]" /><div><p className="text-sm font-semibold">Critical actions require owner approval</p><p className="mt-1 text-xs leading-5 text-[var(--text-secondary)]">Payments, destructive changes, billing/security changes and protected production actions cannot auto-execute.</p></div></div><div className="flex items-start gap-3 rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4"><Robot size={19} className="mt-0.5 shrink-0 text-[var(--info-text)]" /><div><p className="text-sm font-semibold">Agent pause / kill switch</p><p className="mt-1 text-xs leading-5 text-[var(--text-secondary)]">Agents and automations can be paused without deleting configuration or audit history.</p></div></div></div></Card>
      </div>

      <Card><CardHeader title="Governance architecture" description="Control must sit across the entire OS, not inside one isolated admin page." /><div className="grid gap-3 p-5 md:grid-cols-5">{[
        [Users,"Identity","Human, agent and service identities"],[ShieldCheck,"Policy","Role, tenant and action rules"],[Gavel,"Approval","High-risk human decision gates"],[Pulse,"Audit","Evidence and action history"],[CurrencyDollar,"Usage","Cost, limits and entitlement control"]
      ].map(([Icon,title,text])=><div key={String(title)} className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4"><div className="flex h-9 w-9 items-center justify-center rounded-[var(--radius-md)] bg-[var(--ak-brand-50)] text-[var(--ak-brand-600)]"><Icon size={18} weight="duotone" /></div><p className="mt-3 text-sm font-bold">{title as string}</p><p className="mt-1 text-xs leading-5 text-[var(--text-secondary)]">{text as string}</p></div>)}</div></Card>
    </div>
  );
}
