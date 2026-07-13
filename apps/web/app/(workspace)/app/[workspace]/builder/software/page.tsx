import { BracketsCurly } from "@phosphor-icons/react/dist/ssr/BracketsCurly";
import { Bug } from "@phosphor-icons/react/dist/ssr/Bug";
import { CheckCircle } from "@phosphor-icons/react/dist/ssr/CheckCircle";
import { Code } from "@phosphor-icons/react/dist/ssr/Code";
import { Database } from "@phosphor-icons/react/dist/ssr/Database";
import { GitBranch } from "@phosphor-icons/react/dist/ssr/GitBranch";
import { LockKey } from "@phosphor-icons/react/dist/ssr/LockKey";
import { Monitor } from "@phosphor-icons/react/dist/ssr/Monitor";
import { Play } from "@phosphor-icons/react/dist/ssr/Play";
import { Robot } from "@phosphor-icons/react/dist/ssr/Robot";
import { RocketLaunch } from "@phosphor-icons/react/dist/ssr/RocketLaunch";
import { ShieldCheck } from "@phosphor-icons/react/dist/ssr/ShieldCheck";
import { Sparkle } from "@phosphor-icons/react/dist/ssr/Sparkle";
import { Stack } from "@phosphor-icons/react/dist/ssr/Stack";
import { WarningCircle } from "@phosphor-icons/react/dist/ssr/WarningCircle";
import { Badge, Button, Card, CardHeader, KpiCard, Progress } from "@ak-world/ui";

const architecture = [
  { layer: "Frontend", choice: "Next.js + TypeScript", note: "Tenant-aware web application" },
  { layer: "API", choice: "FastAPI", note: "Business logic and tool adapters" },
  { layer: "Data", choice: "PostgreSQL", note: "Tenant-scoped structured data" },
  { layer: "Jobs", choice: "Redis + workers", note: "Durable background execution" }
];

const backlog = [
  { id: "SOFT-118", title: "Add tenant-aware project permissions", owner: "Backend Agent", status: "Running", priority: "P1", progress: 64 },
  { id: "SOFT-119", title: "Build deployment event timeline", owner: "Frontend Agent", status: "Review", priority: "P2", progress: 88 },
  { id: "SOFT-120", title: "Add integration contract tests", owner: "Testing Agent", status: "Queued", priority: "P2", progress: 24 },
  { id: "SOFT-121", title: "Threat-model privileged actions", owner: "Security Agent", status: "Blocked", priority: "P1", progress: 35 }
];

const testSuites = [
  { name: "Type checks", passed: 142, total: 142, state: "Pass", tone: "success" as const },
  { name: "Unit tests", passed: 284, total: 291, state: "Review", tone: "warning" as const },
  { name: "Integration tests", passed: 68, total: 72, state: "Review", tone: "warning" as const },
  { name: "Security checks", passed: 31, total: 31, state: "Pass", tone: "success" as const }
];

const agents = [
  { role: "Requirements Agent", task: "Acceptance criteria & edge cases", state: "Complete" },
  { role: "UX Agent", task: "Interaction and empty-state review", state: "Complete" },
  { role: "Frontend Agent", task: "Release timeline interface", state: "Working" },
  { role: "Backend Agent", task: "Permission policy service", state: "Working" },
  { role: "Testing Agent", task: "Contract and regression suite", state: "Queued" },
  { role: "Security Agent", task: "Privileged action threat model", state: "Blocked" }
];

const releases = [
  { version: "0.12.0-beta.3", environment: "Development", state: "Current", note: "Permissions + release workflow" },
  { version: "0.12.0-beta.2", environment: "Staging", state: "Stable", note: "Audit timeline and job run history" },
  { version: "0.11.4", environment: "Production", state: "Previous", note: "Workflow editor reliability fixes" }
];

export default function SoftwareBuilderPage() {
  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 xl:flex-row xl:items-end xl:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone="brand">Module 18</Badge>
            <Badge tone="success">Software delivery workspace</Badge>
            <Badge>Mock execution only</Badge>
          </div>
          <h1 className="mt-3 text-2xl font-bold tracking-tight md:text-3xl">Software Builder</h1>
          <p className="mt-2 max-w-3xl text-sm leading-6 text-[var(--text-secondary)]">
            Convert a product requirement into architecture, scoped engineering tasks, code, tests, previews, versioned releases and controlled deployment with multiple AI specialists and human approval gates.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button variant="secondary"><GitBranch size={16} /> Open release history</Button>
          <Button><Sparkle size={16} /> Ask Engineering AI</Button>
        </div>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard label="Sprint progress" value="74%" change="19 of 26 tasks complete" icon={<Stack size={20} weight="duotone" />} />
        <KpiCard label="Build health" value="94%" change="3 checks need review" icon={<CheckCircle size={20} weight="duotone" />} />
        <KpiCard label="Open defects" value="7" change="0 critical · 2 high" icon={<Bug size={20} weight="duotone" />} />
        <KpiCard label="Release gate" value="Blocked" change="Security review required" icon={<LockKey size={20} weight="duotone" />} />
      </div>

      <div className="grid gap-6 2xl:grid-cols-[1.25fr_1fr]">
        <Card>
          <CardHeader title="Product requirement & architecture" description="The builder starts with an explicit product contract, not direct code generation." action={<Badge tone="brand">Tenant Operations Console</Badge>} />
          <div className="grid gap-4 p-5 lg:grid-cols-[1.2fr_1fr]">
            <div className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-5">
              <p className="text-xs font-semibold uppercase tracking-wide text-[var(--text-tertiary)]">Product requirement</p>
              <h2 className="mt-3 text-lg font-bold">Give workspace admins a safe way to manage tenant permissions and deployment evidence.</h2>
              <p className="mt-3 text-sm leading-6 text-[var(--text-secondary)]">Users need role-aware access, immutable audit evidence, approval gates for privileged changes and a release timeline that explains what changed, who approved it and whether rollback is available.</p>
              <div className="mt-5 flex flex-wrap gap-2"><Badge tone="success">Acceptance criteria defined</Badge><Badge tone="info">12 edge cases</Badge><Badge tone="warning">1 security decision open</Badge></div>
            </div>
            <div className="grid gap-3 sm:grid-cols-2">
              {architecture.map(item => (
                <div key={item.layer} className="rounded-[var(--radius-md)] bg-[var(--surface-muted)] p-4">
                  <p className="text-xs font-semibold uppercase tracking-wide text-[var(--text-tertiary)]">{item.layer}</p>
                  <p className="mt-2 text-sm font-bold">{item.choice}</p>
                  <p className="mt-1 text-xs leading-5 text-[var(--text-secondary)]">{item.note}</p>
                </div>
              ))}
            </div>
          </div>
        </Card>

        <Card>
          <CardHeader title="AI engineering team" description="Specialists coordinate through scoped tasks and shared evidence." action={<Badge tone="info">6 roles active</Badge>} />
          <div className="divide-y divide-[var(--border-subtle)]">
            {agents.map(agent => (
              <div key={agent.role} className="flex items-start gap-3 px-5 py-3.5">
                <Robot size={18} className="mt-0.5 shrink-0 text-[var(--ak-brand-600)]" />
                <div className="min-w-0 flex-1"><p className="text-sm font-semibold">{agent.role}</p><p className="mt-1 text-xs text-[var(--text-secondary)]">{agent.task}</p></div>
                <Badge tone={agent.state === "Complete" ? "success" : agent.state === "Working" ? "brand" : agent.state === "Blocked" ? "warning" : "info"}>{agent.state}</Badge>
              </div>
            ))}
          </div>
        </Card>
      </div>

      <div className="grid gap-6 2xl:grid-cols-[0.78fr_1.42fr_0.9fr]">
        <Card>
          <CardHeader title="Engineering backlog" description="Scoped tasks with owners, priority and execution state." />
          <div className="space-y-3 p-5">
            {backlog.map(task => (
              <div key={task.id} className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4">
                <div className="flex items-start justify-between gap-3"><div><p className="text-[11px] font-bold text-[var(--text-tertiary)]">{task.id}</p><p className="mt-1 text-sm font-semibold">{task.title}</p></div><Badge tone={task.priority === "P1" ? "warning" : "info"}>{task.priority}</Badge></div>
                <div className="mt-3 flex items-center justify-between gap-3 text-xs text-[var(--text-secondary)]"><span>{task.owner}</span><Badge tone={task.status === "Running" ? "brand" : task.status === "Review" ? "warning" : task.status === "Blocked" ? "warning" : "info"}>{task.status}</Badge></div>
                <div className="mt-4"><Progress value={task.progress} label={`${task.progress}%`} /></div>
              </div>
            ))}
          </div>
        </Card>

        <Card>
          <CardHeader title="Code workspace" description="Reference editor surface for files, code and engineering evidence." action={<Badge tone="success">Branch: feat/tenant-permissions</Badge>} />
          <div className="grid min-h-[520px] lg:grid-cols-[210px_1fr]">
            <div className="border-b border-[var(--border-subtle)] bg-[var(--surface-muted)] p-4 lg:border-b-0 lg:border-r">
              <p className="text-[11px] font-bold uppercase tracking-wide text-[var(--text-tertiary)]">Explorer</p>
              <div className="mt-4 space-y-1.5 text-xs">
                {["apps/web", "apps/api", "packages/ui", "packages/schemas", "tests", "infra"].map((item,index) => <div key={item} className={`flex items-center gap-2 rounded-[var(--radius-sm)] px-2.5 py-2 ${index === 1 ? "bg-[var(--surface-base)] font-semibold shadow-[var(--shadow-sm)]" : "text-[var(--text-secondary)]"}`}><BracketsCurly size={14} />{item}</div>)}
              </div>
            </div>
            <div className="min-w-0 bg-slate-950 text-slate-200">
              <div className="flex items-center justify-between border-b border-white/10 px-4 py-3 text-xs"><span className="font-semibold">apps/api/policies/tenant_access.py</span><span className="text-slate-500">Python</span></div>
              <pre className="overflow-x-auto p-5 text-[12px] leading-6"><code>{`from dataclasses import dataclass\nfrom enum import Enum\n\nclass ActionRisk(str, Enum):\n    LOW = \"low\"\n    HIGH = \"high\"\n    CRITICAL = \"critical\"\n\n@dataclass(frozen=True)\nclass PolicyDecision:\n    allowed: bool\n    requires_approval: bool\n    reason: str\n\ndef evaluate_tenant_action(*, role, action, risk):\n    if risk is ActionRisk.CRITICAL:\n        return PolicyDecision(\n            allowed=False,\n            requires_approval=True,\n            reason=\"Owner approval required\",\n        )\n\n    return policy_engine.evaluate(role, action, risk)`}</code></pre>
              <div className="border-t border-white/10 bg-slate-900 px-4 py-3 text-xs text-emerald-300">✓ Type contract validated · audit event required · 1 policy test pending</div>
            </div>
          </div>
        </Card>

        <Card>
          <CardHeader title="Application preview" description="Current product behavior before release." action={<Button variant="secondary" size="sm"><Play size={14} /> Preview</Button>} />
          <div className="p-5">
            <div className="overflow-hidden rounded-[var(--radius-lg)] border border-[var(--border-subtle)] bg-[var(--surface-muted)]">
              <div className="flex items-center gap-2 border-b border-[var(--border-subtle)] bg-[var(--surface-base)] px-3 py-2.5"><span className="h-2 w-2 rounded-full bg-red-400" /><span className="h-2 w-2 rounded-full bg-amber-400" /><span className="h-2 w-2 rounded-full bg-emerald-400" /><span className="ml-2 text-[10px] text-[var(--text-tertiary)]">preview.local/admin/permissions</span></div>
              <div className="grid min-h-[360px] grid-cols-[72px_1fr] bg-[var(--surface-base)]">
                <div className="border-r border-[var(--border-subtle)] p-3"><div className="h-7 w-7 rounded-lg bg-[var(--ak-brand-600)]" /><div className="mt-5 space-y-3">{[1,2,3,4,5].map(i => <div key={i} className="h-7 rounded-lg bg-[var(--surface-muted)]" />)}</div></div>
                <div className="p-4"><div className="flex items-center justify-between"><div><p className="text-[10px] uppercase tracking-wide text-[var(--text-tertiary)]">Workspace settings</p><p className="mt-1 text-sm font-bold">Permissions & approval rules</p></div><Badge tone="success">Saved</Badge></div><div className="mt-5 space-y-3">{["Workspace Administrator","AI Operations Manager","Sales Manager"].map((role,index)=><div key={role} className="rounded-xl border border-[var(--border-subtle)] p-3"><div className="flex items-center justify-between gap-2"><div><p className="text-xs font-semibold">{role}</p><p className="mt-1 text-[10px] text-[var(--text-tertiary)]">{index === 0 ? "8 permissions · critical approval enabled" : "5 permissions · scoped access"}</p></div><div className={`h-5 w-9 rounded-full p-0.5 ${index === 2 ? "bg-slate-300" : "bg-[var(--ak-brand-600)]"}`}><div className={`h-4 w-4 rounded-full bg-white ${index === 2 ? "" : "ml-auto"}`} /></div></div></div>)}</div></div>
              </div>
            </div>
            <div className="mt-4 rounded-[var(--radius-md)] bg-[var(--ak-brand-50)] p-4 text-[var(--ak-brand-700)]"><div className="flex items-start gap-3"><Sparkle size={19} weight="duotone" className="mt-0.5 shrink-0" /><div><p className="text-sm font-bold">Engineering AI recommendation</p><p className="mt-1 text-xs leading-5">Add a forced re-authentication step before critical permission changes. This improves defense against stale admin sessions.</p></div></div></div>
          </div>
        </Card>
      </div>

      <div className="grid gap-6 2xl:grid-cols-[1.25fr_1fr]">
        <Card>
          <CardHeader title="Quality, test & security gates" description="A release is blocked when required checks or approvals fail." action={<Badge tone="warning">11 checks need attention</Badge>} />
          <div className="grid gap-4 p-5 sm:grid-cols-2">
            {testSuites.map(suite => {
              const percent = Math.round((suite.passed / suite.total) * 100);
              return <div key={suite.name} className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4"><div className="flex items-center justify-between gap-3"><div><p className="text-sm font-semibold">{suite.name}</p><p className="mt-1 text-xs text-[var(--text-secondary)]">{suite.passed} / {suite.total} passed</p></div><Badge tone={suite.tone}>{suite.state}</Badge></div><div className="mt-4"><Progress value={percent} label={`${percent}%`} /></div></div>;
            })}
          </div>
          <div className="grid gap-3 border-t border-[var(--border-subtle)] p-5 md:grid-cols-3">
            <div className="flex items-start gap-3 rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4"><ShieldCheck size={19} className="mt-0.5 shrink-0 text-[var(--success-text)]" /><div><p className="text-sm font-semibold">Security by design</p><p className="mt-1 text-xs leading-5 text-[var(--text-secondary)]">Secrets, tenant access and privileged actions are reviewed before production.</p></div></div>
            <div className="flex items-start gap-3 rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4"><Bug size={19} className="mt-0.5 shrink-0 text-[var(--warning-text)]" /><div><p className="text-sm font-semibold">Defect threshold</p><p className="mt-1 text-xs leading-5 text-[var(--text-secondary)]">Critical defects block release; high-severity defects require explicit disposition.</p></div></div>
            <div className="flex items-start gap-3 rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4"><WarningCircle size={19} className="mt-0.5 shrink-0 text-[var(--warning-text)]" /><div><p className="text-sm font-semibold">Human production gate</p><p className="mt-1 text-xs leading-5 text-[var(--text-secondary)]">AI may prepare a release, but production deployment remains approval-controlled.</p></div></div>
          </div>
        </Card>

        <Card>
          <CardHeader title="Releases & deployment pipeline" description="Versioned delivery with staging evidence and rollback awareness." />
          <div className="divide-y divide-[var(--border-subtle)]">
            {releases.map(release => (
              <div key={release.version} className="flex items-start gap-3 px-5 py-4">
                <GitBranch size={18} className="mt-0.5 shrink-0 text-[var(--ak-brand-600)]" />
                <div className="min-w-0 flex-1"><div className="flex flex-wrap items-center gap-2"><p className="text-sm font-semibold">{release.version}</p><Badge tone={release.state === "Current" ? "brand" : release.state === "Stable" ? "success" : "neutral"}>{release.state}</Badge></div><p className="mt-1 text-xs text-[var(--text-secondary)]">{release.note}</p><p className="mt-1 text-[11px] text-[var(--text-tertiary)]">Environment: {release.environment}</p></div>
              </div>
            ))}
          </div>
          <div className="border-t border-[var(--border-subtle)] p-5">
            <div className="grid gap-2 text-xs font-semibold sm:grid-cols-5">
              {["Branch", "CI", "Review", "Staging", "Production"].map((stage,index)=><div key={stage} className={`rounded-[var(--radius-sm)] px-3 py-3 text-center ${index < 3 ? "bg-[var(--success-bg)] text-[var(--success-text)]" : index === 3 ? "bg-[var(--warning-bg)] text-[var(--warning-text)]" : "bg-[var(--surface-muted)] text-[var(--text-secondary)]"}`}>{stage}</div>)}
            </div>
            <div className="mt-4 flex items-start gap-3 rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4"><RocketLaunch size={19} className="mt-0.5 shrink-0 text-[var(--ak-brand-600)]" /><div><p className="text-sm font-semibold">Production deploy is currently blocked</p><p className="mt-1 text-xs leading-5 text-[var(--text-secondary)]">Resolve the P1 threat-model decision, finish required tests and collect human approval before release.</p></div></div>
          </div>
        </Card>
      </div>

      <Card>
        <CardHeader title="Builder operating principle" description="The software builder orchestrates specialists; it does not pretend a complex application is complete after one prompt." />
        <div className="grid gap-4 p-5 md:grid-cols-4">
          {[{ icon: <Monitor size={20} />, title: "Plan", text: "Requirements, architecture, UX and acceptance criteria first." },{ icon: <Code size={20} />, title: "Build", text: "Small scoped tasks, typed contracts and reviewable changes." },{ icon: <Database size={20} />, title: "Verify", text: "Tests, security, performance and integration evidence." },{ icon: <RocketLaunch size={20} />, title: "Release", text: "Staging, approval, controlled deployment and rollback." }].map(item => <div key={item.title} className="rounded-[var(--radius-md)] bg-[var(--surface-muted)] p-4"><div className="text-[var(--ak-brand-600)]">{item.icon}</div><p className="mt-3 text-sm font-bold">{item.title}</p><p className="mt-1 text-xs leading-5 text-[var(--text-secondary)]">{item.text}</p></div>)}
        </div>
      </Card>
    </div>
  );
}
