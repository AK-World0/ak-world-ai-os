import { ArrowRight } from "@phosphor-icons/react/dist/ssr/ArrowRight";
import { BellRinging } from "@phosphor-icons/react/dist/ssr/BellRinging";
import { Brain } from "@phosphor-icons/react/dist/ssr/Brain";
import { CalendarCheck } from "@phosphor-icons/react/dist/ssr/CalendarCheck";
import { ChartLineUp } from "@phosphor-icons/react/dist/ssr/ChartLineUp";
import { CheckCircle } from "@phosphor-icons/react/dist/ssr/CheckCircle";
import { ClockCountdown } from "@phosphor-icons/react/dist/ssr/ClockCountdown";
import { Compass } from "@phosphor-icons/react/dist/ssr/Compass";
import { CurrencyDollar } from "@phosphor-icons/react/dist/ssr/CurrencyDollar";
import { Flag } from "@phosphor-icons/react/dist/ssr/Flag";
import { Lightbulb } from "@phosphor-icons/react/dist/ssr/Lightbulb";
import { ShieldWarning } from "@phosphor-icons/react/dist/ssr/ShieldWarning";
import { Sparkle } from "@phosphor-icons/react/dist/ssr/Sparkle";
import { Target } from "@phosphor-icons/react/dist/ssr/Target";
import { TrendUp } from "@phosphor-icons/react/dist/ssr/TrendUp";
import { UsersThree } from "@phosphor-icons/react/dist/ssr/UsersThree";
import { Badge, Button, Card, CardHeader, KpiCard, PageHeader, Progress } from "@ak-world/ui";

const priorities = [
  {
    priority: "P1",
    tone: "danger" as const,
    title: "Respond to high-value website redesign opportunity",
    detail: "Lead scored 92/100 and has been waiting 38 minutes for human negotiation.",
    owner: "Owner",
    due: "Now"
  },
  {
    priority: "P2",
    tone: "warning" as const,
    title: "Approve July international social campaign",
    detail: "Strategy, creative brief and publishing schedule passed QA and are ready for approval.",
    owner: "Marketing",
    due: "10:30 AM"
  },
  {
    priority: "P2",
    tone: "warning" as const,
    title: "Resolve delivery capacity risk",
    detail: "Two client website tasks overlap with one human review window this afternoon.",
    owner: "Delivery",
    due: "12:00 PM"
  }
];

const decisions = [
  ["Campaign publication", "Publish 12 approved posts across 3 platforms", "Approval", "Today"],
  ["Lead handover", "Owner negotiation requested for a qualified US prospect", "Human", "38 min"],
  ["Agent autonomy", "Increase Lead Researcher from Level 2 to Level 3", "Policy", "This week"]
];

const overnight = [
  ["06:42", "Revenue", "18 prospects researched", "14 passed evidence completeness; 6 reached qualification threshold."],
  ["05:18", "Marketing", "Campaign QA completed", "One claim was softened and all 12 assets are ready for owner approval."],
  ["03:04", "Operations", "Renewal monitor completed", "Two software subscriptions require a keep/cancel decision before renewal."],
  ["00:47", "Executive", "Work queue reprioritized", "Three tasks were moved forward after deadline and client-impact analysis."]
];

const opportunities = [
  { title: "US legal-services web redesign demand", impact: "High", score: 88, detail: "Strong match with AK World web + SEO delivery capabilities." },
  { title: "UAE agency white-label delivery", impact: "Medium", score: 76, detail: "Potential recurring design and development partnership." },
  { title: "AI workforce managed service", impact: "Strategic", score: 84, detail: "Existing client conversations suggest demand for a packaged AI team offer." }
];

export default function ExecutiveCenterPage() {
  return (
    <div className="space-y-6">
      <PageHeader
        badges={<>
          <Badge tone="brand">Module 02</Badge>
          <Badge tone="success">Executive brief ready</Badge>
          <Badge>Prototype data</Badge>
        </>}
        title="AI CEO / Executive Center"
        description="One executive surface for priorities, risks, approvals, company goals, strategic recommendations and the exact items that need owner attention."
        actions={<>
          <Button variant="secondary"><CalendarCheck size={16} /> Weekly review</Button>
          <Button><Sparkle size={16} weight="fill" /> Ask AI CEO</Button>
        </>}
      />

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard label="Company health" value="86 / 100" change="Stable · +4 this week" icon={<TrendUp size={20} weight="duotone" />} />
        <KpiCard label="Goals on track" value="7 / 9" change="2 need intervention" icon={<Target size={20} weight="duotone" />} />
        <KpiCard label="Owner decisions" value="3" change="1 urgent" icon={<BellRinging size={20} weight="duotone" />} />
        <KpiCard label="Revenue influenced" value="$18.4K" change="Current mock period" icon={<CurrencyDollar size={20} weight="duotone" />} />
      </div>

      <div className="grid gap-6 2xl:grid-cols-[1.45fr_.85fr]">
        <Card className="overflow-hidden">
          <div className="border-b border-[var(--border-subtle)] bg-gradient-to-r from-[var(--ak-brand-600)] to-[#15388f] p-5 text-white md:p-6">
            <div className="flex flex-col gap-5 lg:flex-row lg:items-start lg:justify-between">
              <div className="max-w-3xl">
                <div className="flex items-center gap-2 text-xs font-semibold text-white/80"><Sparkle size={16} weight="fill" /> Morning briefing · 07:15 PKT</div>
                <h2 className="mt-3 text-xl font-bold tracking-tight md:text-2xl">The company is healthy, but three decisions should be handled before noon.</h2>
                <p className="mt-3 text-sm leading-6 text-white/75">Overnight automation completed normally. Lead research produced a strong sales opportunity, marketing assets passed QA, and delivery capacity is the only operational risk requiring intervention.</p>
              </div>
              <Badge className="bg-white/12 text-white">Confidence 92%</Badge>
            </div>
          </div>
          <div className="grid gap-0 lg:grid-cols-[1.3fr_.7fr]">
            <div className="p-5 md:p-6">
              <div className="mb-4 flex items-center justify-between gap-3">
                <div><p className="text-sm font-bold">What needs you now</p><p className="mt-1 text-xs text-[var(--text-secondary)]">Priority-ordered owner queue</p></div>
                <Badge tone="warning">3 items</Badge>
              </div>
              <div className="space-y-3">
                {priorities.map((item) => (
                  <button type="button" key={item.title} className="group flex w-full items-start gap-3 rounded-[var(--radius-lg)] border border-[var(--border-subtle)] bg-[var(--surface-card)] p-4 text-left transition hover:border-[var(--ak-brand-500)] hover:shadow-[var(--shadow-card)]">
                    <Badge tone={item.tone}>{item.priority}</Badge>
                    <div className="min-w-0 flex-1">
                      <p className="text-sm font-bold leading-5">{item.title}</p>
                      <p className="mt-1 text-xs leading-5 text-[var(--text-secondary)]">{item.detail}</p>
                      <div className="mt-3 flex flex-wrap items-center gap-3 text-[10px] font-semibold text-[var(--text-tertiary)]"><span>{item.owner}</span><span>•</span><span>{item.due}</span></div>
                    </div>
                    <ArrowRight size={17} className="mt-1 shrink-0 text-[var(--text-tertiary)] transition group-hover:translate-x-0.5 group-hover:text-[var(--ak-brand-600)]" />
                  </button>
                ))}
              </div>
            </div>
            <div className="border-t border-[var(--border-subtle)] bg-[var(--surface-muted)]/45 p-5 lg:border-l lg:border-t-0 md:p-6">
              <p className="text-sm font-bold">Today&apos;s executive agenda</p>
              <div className="mt-4 space-y-4">
                {[
                  ["08:30", "Review high-value lead handover", "Owner"],
                  ["10:30", "Approve marketing campaign", "Marketing"],
                  ["12:00", "Delivery capacity decision", "Operations"],
                  ["16:30", "Daily performance review", "AI CEO"]
                ].map(([time, title, owner]) => (
                  <div key={`${time}-${title}`} className="flex gap-3">
                    <span className="w-11 shrink-0 text-[10px] font-bold text-[var(--text-tertiary)]">{time}</span>
                    <span className="mt-1 h-2 w-2 shrink-0 rounded-full bg-[var(--ak-brand-500)]" />
                    <div><p className="text-xs font-semibold">{title}</p><p className="mt-1 text-[10px] text-[var(--text-tertiary)]">{owner}</p></div>
                  </div>
                ))}
              </div>
              <Button variant="secondary" className="mt-5 w-full">Open full calendar</Button>
            </div>
          </div>
        </Card>

        <Card>
          <CardHeader title="Strategic pulse" description="AI CEO view of current business direction" action={<Compass size={19} className="text-[var(--ak-brand-600)]" />} />
          <div className="space-y-5 p-5">
            {[
              ["Revenue momentum", 78, "+12%", "Qualified pipeline is growing faster than delivery risk."],
              ["Delivery confidence", 71, "Watch", "One capacity overlap could affect a client deadline."],
              ["Marketing readiness", 92, "Strong", "Campaign is QA-approved and waiting only for owner approval."],
              ["Automation reliability", 96, "Healthy", "No failed critical jobs in the current overnight cycle."]
            ].map(([label, value, status, detail]) => (
              <div key={String(label)}>
                <div className="mb-1.5 flex items-center justify-between gap-3"><span className="text-xs font-semibold">{label}</span><span className="text-[10px] font-bold text-[var(--text-tertiary)]">{status}</span></div>
                <Progress value={Number(value)} />
                <p className="mt-2 text-[10px] leading-4 text-[var(--text-secondary)]">{detail}</p>
              </div>
            ))}
          </div>
        </Card>
      </div>

      <div className="grid gap-6 2xl:grid-cols-[1.1fr_.9fr]">
        <Card>
          <CardHeader title="Company goals" description="Executive goals with measurable progress and next intervention" action={<Button variant="ghost" size="sm">Manage goals</Button>} />
          <div className="divide-y divide-[var(--border-subtle)] px-5">
            {[
              ["Reach 10 qualified international opportunities this month", 74, "Revenue", "On track"],
              ["Launch unified AK World AI OS frontend foundation", 58, "Product", "In progress"],
              ["Reduce client response time below 15 minutes", 83, "Customer Experience", "On track"],
              ["Publish 3-platform content system consistently", 64, "Marketing", "Needs approval"]
            ].map(([title, value, owner, status]) => (
              <div key={String(title)} className="py-4">
                <div className="flex flex-col gap-2 md:flex-row md:items-center md:justify-between">
                  <div className="min-w-0"><p className="text-sm font-semibold">{title}</p><p className="mt-1 text-[10px] text-[var(--text-tertiary)]">Owner: {owner}</p></div>
                  <Badge tone={status === "Needs approval" ? "warning" : "success"}>{status}</Badge>
                </div>
                <Progress value={Number(value)} className="mt-3" />
              </div>
            ))}
          </div>
        </Card>

        <Card>
          <CardHeader title="Pending decisions" description="Items requiring human authority or policy review" action={<ShieldWarning size={19} className="text-[var(--warning-text)]" />} />
          <div className="divide-y divide-[var(--border-subtle)] px-5">
            {decisions.map(([title, detail, type, due]) => (
              <button type="button" key={title} className="flex w-full items-center gap-3 py-4 text-left">
                <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-[var(--warning-bg)] text-[var(--warning-text)]"><CheckCircle size={18} weight="duotone" /></span>
                <span className="min-w-0 flex-1"><span className="block text-xs font-bold">{title}</span><span className="mt-1 block text-[10px] leading-4 text-[var(--text-secondary)]">{detail}</span><span className="mt-2 flex gap-2 text-[9px] font-semibold text-[var(--text-tertiary)]"><span>{type}</span><span>•</span><span>{due}</span></span></span>
                <ArrowRight size={15} className="text-[var(--text-tertiary)]" />
              </button>
            ))}
          </div>
        </Card>
      </div>

      <div className="grid gap-6 xl:grid-cols-3">
        <Card className="xl:col-span-2">
          <CardHeader title="Overnight company activity" description="Executive evidence trail across departments" action={<Badge tone="success">4 major events</Badge>} />
          <div className="divide-y divide-[var(--border-subtle)] px-5">
            {overnight.map(([time, department, title, detail]) => (
              <div key={`${time}-${title}`} className="grid gap-3 py-4 md:grid-cols-[56px_110px_1fr] md:items-start">
                <span className="text-xs font-bold text-[var(--text-tertiary)]">{time}</span>
                <Badge className="w-fit">{department}</Badge>
                <div><p className="text-sm font-semibold">{title}</p><p className="mt-1 text-xs leading-5 text-[var(--text-secondary)]">{detail}</p></div>
              </div>
            ))}
          </div>
        </Card>

        <Card>
          <CardHeader title="Company operating loop" description="Current autonomous cycle" action={<Brain size={19} className="text-[var(--ak-brand-600)]" />} />
          <div className="p-5">
            <div className="grid grid-cols-2 gap-2">
              {[
                ["Observe", "Complete"], ["Analyze", "Complete"], ["Plan", "Complete"], ["Assign", "Complete"], ["Execute", "Running"], ["Verify", "Queued"], ["Escalate", "1 item"], ["Report", "07:15"]
              ].map(([step, state], index) => (
                <div key={step} className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] bg-[var(--surface-muted)]/45 p-3">
                  <div className="flex items-center justify-between"><span className="text-[10px] font-bold text-[var(--text-tertiary)]">{String(index + 1).padStart(2, "0")}</span><span className={`h-2 w-2 rounded-full ${state === "Complete" ? "bg-emerald-500" : state === "Running" ? "bg-[var(--ak-brand-500)]" : "bg-[var(--ak-accent-500)]"}`} /></div>
                  <p className="mt-2 text-xs font-bold">{step}</p><p className="mt-1 text-[9px] text-[var(--text-tertiary)]">{state}</p>
                </div>
              ))}
            </div>
          </div>
        </Card>
      </div>

      <Card>
        <CardHeader title="AI CEO recommendations" description="Strategic opportunities derived from current mock business signals" action={<Lightbulb size={19} className="text-[var(--ak-accent-500)]" />} />
        <div className="grid gap-4 p-5 md:grid-cols-3">
          {opportunities.map((item) => (
            <div key={item.title} className="rounded-[var(--radius-lg)] border border-[var(--border-subtle)] bg-[var(--surface-card)] p-4">
              <div className="flex items-center justify-between gap-3"><Badge tone="brand">{item.impact}</Badge><span className="text-xs font-bold text-[var(--ak-brand-600)]">{item.score}/100</span></div>
              <p className="mt-4 text-sm font-bold leading-5">{item.title}</p>
              <p className="mt-2 text-xs leading-5 text-[var(--text-secondary)]">{item.detail}</p>
              <button type="button" className="mt-4 flex items-center gap-2 text-xs font-bold text-[var(--ak-brand-600)]">Review recommendation <ArrowRight size={14} /></button>
            </div>
          ))}
        </div>
      </Card>

      <div className="grid gap-4 md:grid-cols-3">
        <div className="flex items-center gap-3 rounded-[var(--radius-lg)] border border-[var(--border-subtle)] bg-[var(--surface-card)] p-4"><Flag size={20} className="text-[var(--ak-brand-600)]" /><div><p className="text-xs font-bold">Next formal review</p><p className="mt-1 text-[10px] text-[var(--text-tertiary)]">Weekly business review · Monday 09:00</p></div></div>
        <div className="flex items-center gap-3 rounded-[var(--radius-lg)] border border-[var(--border-subtle)] bg-[var(--surface-card)] p-4"><UsersThree size={20} className="text-[var(--ak-brand-600)]" /><div><p className="text-xs font-bold">Human handovers</p><p className="mt-1 text-[10px] text-[var(--text-tertiary)]">2 owner tasks · 3 employee tasks</p></div></div>
        <div className="flex items-center gap-3 rounded-[var(--radius-lg)] border border-[var(--border-subtle)] bg-[var(--surface-card)] p-4"><ClockCountdown size={20} className="text-[var(--ak-brand-600)]" /><div><p className="text-xs font-bold">Next autonomous cycle</p><p className="mt-1 text-[10px] text-[var(--text-tertiary)]">Scheduled in 43 minutes</p></div></div>
      </div>
    </div>
  );
}
