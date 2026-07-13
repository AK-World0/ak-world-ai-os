import { ArrowClockwise } from "@phosphor-icons/react/dist/ssr/ArrowClockwise";
import { Browser } from "@phosphor-icons/react/dist/ssr/Browser";
import { CheckCircle } from "@phosphor-icons/react/dist/ssr/CheckCircle";
import { Code } from "@phosphor-icons/react/dist/ssr/Code";
import { Desktop } from "@phosphor-icons/react/dist/ssr/Desktop";
import { DeviceMobile } from "@phosphor-icons/react/dist/ssr/DeviceMobile";
import { DeviceTablet } from "@phosphor-icons/react/dist/ssr/DeviceTablet";
import { FileCode } from "@phosphor-icons/react/dist/ssr/FileCode";
import { GitBranch } from "@phosphor-icons/react/dist/ssr/GitBranch";
import { GlobeHemisphereWest } from "@phosphor-icons/react/dist/ssr/GlobeHemisphereWest";
import { Lightning } from "@phosphor-icons/react/dist/ssr/Lightning";
import { RocketLaunch } from "@phosphor-icons/react/dist/ssr/RocketLaunch";
import { ShieldCheck } from "@phosphor-icons/react/dist/ssr/ShieldCheck";
import { Sparkle } from "@phosphor-icons/react/dist/ssr/Sparkle";
import { WarningCircle } from "@phosphor-icons/react/dist/ssr/WarningCircle";
import { Badge, Button, Card, CardHeader, KpiCard, Progress } from "@ak-world/ui";

const lifecycle = [
  { label: "Requirements", status: "Complete", tone: "success" as const },
  { label: "Architecture", status: "Complete", tone: "success" as const },
  { label: "UX & Content", status: "In review", tone: "warning" as const },
  { label: "Build", status: "In progress", tone: "brand" as const },
  { label: "QA", status: "Queued", tone: "info" as const },
  { label: "Staging", status: "Locked", tone: "neutral" as const },
  { label: "Deploy", status: "Approval", tone: "neutral" as const }
];

const files = [
  { name: "app/page.tsx", type: "Page", status: "Modified" },
  { name: "components/hero.tsx", type: "Component", status: "Ready" },
  { name: "components/services.tsx", type: "Component", status: "Ready" },
  { name: "components/lead-form.tsx", type: "Component", status: "Review" },
  { name: "styles/tokens.css", type: "Design", status: "Ready" },
  { name: "lib/analytics.ts", type: "Logic", status: "Pending" }
];

const tasks = [
  { title: "Normalize homepage hero spacing", owner: "Frontend Agent", status: "Running", progress: 76 },
  { title: "Check lead form accessibility", owner: "QA Agent", status: "Queued", progress: 20 },
  { title: "Prepare SEO metadata", owner: "SEO Agent", status: "Ready", progress: 100 },
  { title: "Verify analytics events", owner: "Testing Agent", status: "Blocked", progress: 35 }
];

const versions = [
  { version: "v0.8.4", label: "Current working version", author: "Frontend Agent", state: "Current" },
  { version: "v0.8.3", label: "Hero + services responsive pass", author: "UX Agent", state: "Stable" },
  { version: "v0.8.2", label: "Lead form integration shell", author: "Backend Agent", state: "Stable" },
  { version: "v0.8.1", label: "Initial homepage composition", author: "Website Requirements Agent", state: "Archived" }
];

const qaChecks = [
  { label: "Responsive layout", value: 92, state: "Pass", tone: "success" as const },
  { label: "Accessibility", value: 84, state: "Needs review", tone: "warning" as const },
  { label: "Performance budget", value: 89, state: "Pass", tone: "success" as const },
  { label: "SEO readiness", value: 80, state: "In progress", tone: "info" as const }
];

export default function WebsiteBuilderPage() {
  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 xl:flex-row xl:items-end xl:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone="brand">Module 17</Badge>
            <Badge tone="success">Builder workspace</Badge>
            <Badge>Frontend mock only</Badge>
          </div>
          <h1 className="mt-3 text-2xl font-bold tracking-tight md:text-3xl">Website Builder</h1>
          <p className="mt-2 max-w-3xl text-sm leading-6 text-[var(--text-secondary)]">
            Turn a business requirement into a governed website project with planning, files, live preview, AI/human task handoffs, QA, versions and controlled deployment.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button variant="secondary"><GitBranch size={16} /> Version history</Button>
          <Button><Sparkle size={16} /> Ask Builder AI</Button>
        </div>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard label="Project health" value="86 / 100" change="2 blockers remain" icon={<CheckCircle size={20} weight="duotone" />} />
        <KpiCard label="Build progress" value="68%" change="12 of 18 tasks done" icon={<Lightning size={20} weight="duotone" />} />
        <KpiCard label="Project files" value="46" change="6 modified today" icon={<FileCode size={20} weight="duotone" />} />
        <KpiCard label="Deploy readiness" value="Not ready" change="QA + owner approval required" icon={<RocketLaunch size={20} weight="duotone" />} />
      </div>

      <Card>
        <CardHeader title="Requirement-to-deployment lifecycle" description="A website is built through controlled stages rather than one giant prompt." action={<Badge tone="brand">AK World business website</Badge>} />
        <div className="grid gap-3 p-5 md:grid-cols-4 2xl:grid-cols-7">
          {lifecycle.map((step, index) => (
            <div key={step.label} className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4">
              <div className="flex items-center justify-between gap-3">
                <span className="flex h-7 w-7 items-center justify-center rounded-full bg-[var(--surface-muted)] text-xs font-bold">{index + 1}</span>
                <Badge tone={step.tone}>{step.status}</Badge>
              </div>
              <p className="mt-4 text-sm font-semibold">{step.label}</p>
            </div>
          ))}
        </div>
      </Card>

      <div className="grid gap-6 2xl:grid-cols-[0.82fr_1.55fr_0.9fr]">
        <Card>
          <CardHeader title="Project files & plan" description="Selected project structure and implementation work." />
          <div className="border-b border-[var(--border-subtle)] p-5">
            <div className="rounded-[var(--radius-md)] bg-[var(--surface-muted)] p-4">
              <p className="text-xs font-semibold uppercase tracking-wide text-[var(--text-tertiary)]">Current project</p>
              <p className="mt-2 text-sm font-bold">AK World International Service Site</p>
              <p className="mt-1 text-xs leading-5 text-[var(--text-secondary)]">Responsive business website with lead capture, service pages, analytics and SEO foundations.</p>
            </div>
          </div>
          <div className="divide-y divide-[var(--border-subtle)]">
            {files.map(file => (
              <div key={file.name} className="flex items-center gap-3 px-5 py-3.5">
                <Code size={17} className="shrink-0 text-[var(--ak-brand-600)]" />
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-semibold">{file.name}</p>
                  <p className="mt-0.5 text-xs text-[var(--text-tertiary)]">{file.type}</p>
                </div>
                <Badge tone={file.status === "Ready" ? "success" : file.status === "Review" ? "warning" : file.status === "Pending" ? "info" : "brand"}>{file.status}</Badge>
              </div>
            ))}
          </div>
        </Card>

        <Card>
          <CardHeader
            title="Live preview"
            description="Responsive preview shell for the current working version."
            action={<div className="flex items-center gap-1 rounded-[var(--radius-sm)] border border-[var(--border-subtle)] p-1"><Button variant="ghost" size="sm"><Desktop size={15} /></Button><Button variant="ghost" size="sm"><DeviceTablet size={15} /></Button><Button variant="ghost" size="sm"><DeviceMobile size={15} /></Button></div>}
          />
          <div className="p-5">
            <div className="overflow-hidden rounded-[var(--radius-lg)] border border-[var(--border-subtle)] bg-[var(--surface-muted)] shadow-[var(--shadow-md)]">
              <div className="flex items-center gap-2 border-b border-[var(--border-subtle)] bg-[var(--surface-base)] px-4 py-3">
                <span className="h-2.5 w-2.5 rounded-full bg-red-400" />
                <span className="h-2.5 w-2.5 rounded-full bg-amber-400" />
                <span className="h-2.5 w-2.5 rounded-full bg-emerald-400" />
                <div className="ml-3 flex min-w-0 flex-1 items-center gap-2 rounded-full bg-[var(--surface-muted)] px-3 py-1.5 text-xs text-[var(--text-secondary)]"><GlobeHemisphereWest size={14} /> staging.akworld.example</div>
                <ArrowClockwise size={15} className="text-[var(--text-tertiary)]" />
              </div>
              <div className="min-h-[470px] bg-white text-slate-950">
                <div className="border-b border-slate-200 px-6 py-4"><div className="flex items-center justify-between"><div className="text-sm font-black tracking-tight">AK WORLD</div><div className="hidden gap-5 text-xs font-medium text-slate-500 md:flex"><span>Services</span><span>Work</span><span>About</span><span>Contact</span></div><div className="rounded-full bg-slate-950 px-4 py-2 text-xs font-semibold text-white">Start a project</div></div></div>
                <div className="grid gap-8 px-6 py-10 lg:grid-cols-[1.2fr_0.8fr] lg:items-center lg:px-10 lg:py-14">
                  <div><p className="text-xs font-bold uppercase tracking-[0.18em] text-blue-600">AI-enabled digital execution</p><h2 className="mt-4 max-w-xl text-3xl font-black leading-tight md:text-5xl">Build, market and scale your business from one delivery partner.</h2><p className="mt-5 max-w-xl text-sm leading-6 text-slate-600">A structured service experience for websites, software, growth and AI operations.</p><div className="mt-7 flex flex-wrap gap-3"><div className="rounded-full bg-blue-600 px-5 py-2.5 text-xs font-bold text-white">Explore services</div><div className="rounded-full border border-slate-300 px-5 py-2.5 text-xs font-bold">View work</div></div></div>
                  <div className="rounded-3xl bg-gradient-to-br from-slate-950 via-blue-950 to-blue-700 p-6 text-white shadow-2xl"><p className="text-xs font-semibold text-blue-200">PROJECT CONTROL</p><p className="mt-3 text-xl font-bold">Design, engineering and growth in one managed workflow.</p><div className="mt-8 grid grid-cols-2 gap-3">{["Website","SEO","Software","AI Ops"].map(item => <div key={item} className="rounded-2xl border border-white/15 bg-white/10 p-4 text-xs font-semibold">{item}</div>)}</div></div>
                </div>
                <div className="grid gap-4 border-t border-slate-200 bg-slate-50 px-6 py-7 sm:grid-cols-3 lg:px-10">{[["18+","Delivery capabilities"],["Global","Client focus"],["24/7","AI-assisted operations"]].map(([value,label]) => <div key={label}><p className="text-2xl font-black">{value}</p><p className="mt-1 text-xs text-slate-500">{label}</p></div>)}</div>
              </div>
            </div>
          </div>
        </Card>

        <Card>
          <CardHeader title="Builder AI & work queue" description="Multi-agent delivery status with human review boundaries." action={<Badge tone="warning">2 blockers</Badge>} />
          <div className="space-y-3 p-5">
            {tasks.map(task => (
              <div key={task.title} className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4">
                <div className="flex items-start justify-between gap-3"><div><p className="text-sm font-semibold">{task.title}</p><p className="mt-1 text-xs text-[var(--text-secondary)]">{task.owner}</p></div><Badge tone={task.status === "Ready" ? "success" : task.status === "Blocked" ? "warning" : task.status === "Running" ? "brand" : "info"}>{task.status}</Badge></div>
                <div className="mt-4"><Progress value={task.progress} label={`${task.progress}%`} /></div>
              </div>
            ))}
            <div className="rounded-[var(--radius-md)] bg-[var(--ak-brand-50)] p-4 text-[var(--ak-brand-700)]">
              <div className="flex items-start gap-3"><Sparkle size={20} weight="duotone" className="mt-0.5 shrink-0" /><div><p className="text-sm font-bold">Builder AI recommendation</p><p className="mt-1 text-xs leading-5">Finish accessibility review before connecting the lead form. Deployment should remain locked until QA evidence is complete.</p></div></div>
            </div>
          </div>
        </Card>
      </div>

      <div className="grid gap-6 2xl:grid-cols-[1.35fr_1fr]">
        <Card>
          <CardHeader title="QA & release readiness" description="Quality gates must pass before staging or production deployment." action={<Badge tone="warning">Not production ready</Badge>} />
          <div className="grid gap-4 p-5 sm:grid-cols-2">
            {qaChecks.map(check => (
              <div key={check.label} className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4">
                <div className="flex items-center justify-between gap-3"><p className="text-sm font-semibold">{check.label}</p><Badge tone={check.tone}>{check.state}</Badge></div>
                <div className="mt-4"><Progress value={check.value} label={`${check.value}%`} /></div>
              </div>
            ))}
          </div>
          <div className="grid gap-3 border-t border-[var(--border-subtle)] p-5 md:grid-cols-3">
            <div className="flex items-start gap-3 rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4"><ShieldCheck size={19} className="mt-0.5 shrink-0 text-[var(--success-text)]" /><div><p className="text-sm font-semibold">Security review</p><p className="mt-1 text-xs leading-5 text-[var(--text-secondary)]">No secrets in browser code; forms and deploy credentials remain backend-controlled.</p></div></div>
            <div className="flex items-start gap-3 rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4"><WarningCircle size={19} className="mt-0.5 shrink-0 text-[var(--warning-text)]" /><div><p className="text-sm font-semibold">Human approval gate</p><p className="mt-1 text-xs leading-5 text-[var(--text-secondary)]">Production deploy, domain changes and destructive operations require explicit approval.</p></div></div>
            <div className="flex items-start gap-3 rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4"><Browser size={19} className="mt-0.5 shrink-0 text-[var(--ak-brand-600)]" /><div><p className="text-sm font-semibold">Browser validation</p><p className="mt-1 text-xs leading-5 text-[var(--text-secondary)]">Visual QA must validate real routes and responsive states, not only code output.</p></div></div>
          </div>
        </Card>

        <Card>
          <CardHeader title="Versions & deployment pipeline" description="Every meaningful change remains traceable and reversible." />
          <div className="divide-y divide-[var(--border-subtle)]">
            {versions.map(version => (
              <div key={version.version} className="flex items-start gap-3 px-5 py-4">
                <GitBranch size={18} className="mt-0.5 shrink-0 text-[var(--ak-brand-600)]" />
                <div className="min-w-0 flex-1"><div className="flex flex-wrap items-center gap-2"><p className="text-sm font-semibold">{version.version}</p><Badge tone={version.state === "Current" ? "brand" : version.state === "Stable" ? "success" : "neutral"}>{version.state}</Badge></div><p className="mt-1 text-xs text-[var(--text-secondary)]">{version.label}</p><p className="mt-1 text-[11px] text-[var(--text-tertiary)]">By {version.author}</p></div>
              </div>
            ))}
          </div>
          <div className="border-t border-[var(--border-subtle)] p-5">
            <div className="grid gap-2 text-xs font-semibold sm:grid-cols-4">
              {["Branch", "Tests", "Staging", "Production"].map((stage, index) => <div key={stage} className={`rounded-[var(--radius-sm)] px-3 py-3 text-center ${index < 2 ? "bg-[var(--success-bg)] text-[var(--success-text)]" : "bg-[var(--surface-muted)] text-[var(--text-secondary)]"}`}>{stage}</div>)}
            </div>
          </div>
        </Card>
      </div>
    </div>
  );
}
