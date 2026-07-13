import { CalendarDots } from "@phosphor-icons/react/dist/ssr/CalendarDots";
import { ChartBar } from "@phosphor-icons/react/dist/ssr/ChartBar";
import { CheckCircle } from "@phosphor-icons/react/dist/ssr/CheckCircle";
import { Clock } from "@phosphor-icons/react/dist/ssr/Clock";
import { InstagramLogo } from "@phosphor-icons/react/dist/ssr/InstagramLogo";
import { LinkedinLogo } from "@phosphor-icons/react/dist/ssr/LinkedinLogo";
import { Megaphone } from "@phosphor-icons/react/dist/ssr/Megaphone";
import { Plus } from "@phosphor-icons/react/dist/ssr/Plus";
import { Robot } from "@phosphor-icons/react/dist/ssr/Robot";
import { Sparkle } from "@phosphor-icons/react/dist/ssr/Sparkle";
import { TiktokLogo } from "@phosphor-icons/react/dist/ssr/TiktokLogo";
import { TrendUp } from "@phosphor-icons/react/dist/ssr/TrendUp";
import { WarningCircle } from "@phosphor-icons/react/dist/ssr/WarningCircle";
import { YoutubeLogo } from "@phosphor-icons/react/dist/ssr/YoutubeLogo";
import { Badge, Button, Card, CardHeader, KpiCard, Progress } from "@ak-world/ui";

const schedule = [
  { day: "Mon 13", items: [{ time: "11:00", title: "AI Workforce carousel", platform: "LinkedIn", state: "Approved", tone: "success" }] },
  { day: "Tue 14", items: [{ time: "19:30", title: "Website audit reel", platform: "Instagram", state: "Rendering", tone: "info" }] },
  { day: "Wed 15", items: [{ time: "10:00", title: "Founder insight: autonomous ops", platform: "LinkedIn", state: "Review", tone: "warning" }, { time: "20:00", title: "Before / after website short", platform: "TikTok", state: "Draft", tone: "neutral" }] },
  { day: "Thu 16", items: [{ time: "18:00", title: "Client proof story", platform: "Instagram", state: "Planned", tone: "brand" }] },
  { day: "Fri 17", items: [{ time: "17:30", title: "AI Business OS explainer", platform: "YouTube", state: "Script", tone: "info" }] }
] as const;

const queue = [
  { title: "AI Workforce carousel", platform: "LinkedIn", status: "Ready to publish", owner: "Publishing Agent", approval: "Approved", time: "Mon · 11:00" },
  { title: "Website audit reel", platform: "Instagram", status: "Video rendering", owner: "Video Production Agent", approval: "Auto after QA", time: "Tue · 19:30" },
  { title: "Autonomous ops founder insight", platform: "LinkedIn", status: "Waiting review", owner: "Copywriter Agent", approval: "Owner", time: "Wed · 10:00" }
];

const experiments = [
  { name: "Outcome headline vs feature headline", metric: "Qualified clicks", lift: "+31%", status: "Winning" },
  { name: "Founder voice vs brand voice", metric: "Comments", lift: "+18%", status: "Learning" },
  { name: "15 sec vs 30 sec service reel", metric: "Completion", lift: "+12%", status: "Learning" }
];

export default function SocialMediaStudioPage() {
  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 xl:flex-row xl:items-end xl:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2"><Badge tone="brand">Module 14</Badge><Badge tone="success">Plan → create → approve → publish → learn</Badge><Badge>Mock publishing queue</Badge></div>
          <h1 className="mt-3 text-2xl font-bold tracking-tight md:text-3xl">Social Media Studio</h1>
          <p className="mt-2 max-w-3xl text-sm leading-6 text-[var(--text-secondary)]">Plan channel-specific content, coordinate AI production, manage approval gates, schedule publishing and measure the learning loop across platforms.</p>
        </div>
        <div className="flex flex-wrap gap-2"><Button variant="secondary"><CalendarDots size={16} /> Calendar view</Button><Button><Plus size={16} /> Create content</Button></div>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard label="Scheduled posts" value="18" change="Next 14 days" icon={<CalendarDots size={20} weight="duotone" />} />
        <KpiCard label="Content in production" value="9" change="4 AI-assisted assets" icon={<Sparkle size={20} weight="duotone" />} />
        <KpiCard label="Engagement trend" value="+24%" change="Month over month" icon={<TrendUp size={20} weight="duotone" />} />
        <KpiCard label="Approval queue" value="3" change="1 owner decision" icon={<WarningCircle size={20} weight="duotone" />} />
      </div>

      <Card>
        <CardHeader title="Multi-platform publishing calendar" description="A single operating view for planned content, current production state and approval readiness." action={<div className="flex gap-2"><Badge tone="info">Week of 13 July</Badge><Button variant="ghost" size="sm">Open full calendar</Button></div>} />
        <div className="grid gap-3 p-5 lg:grid-cols-5">
          {schedule.map((day) => (
            <div key={day.day} className="rounded-[var(--radius-md)] bg-[var(--surface-muted)] p-3">
              <p className="px-1 pb-3 text-xs font-bold">{day.day}</p>
              <div className="space-y-3">
                {day.items.map((item) => (
                  <div key={item.title} className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] bg-[var(--surface-card)] p-3 shadow-[var(--shadow-card)]">
                    <div className="flex items-center justify-between gap-2"><span className="text-[11px] font-semibold text-[var(--text-tertiary)]">{item.time}</span><Badge tone={item.tone}>{item.state}</Badge></div>
                    <p className="mt-3 text-xs font-bold leading-5">{item.title}</p><p className="mt-1 text-[11px] text-[var(--text-secondary)]">{item.platform}</p>
                  </div>
                ))}
              </div>
            </div>
          ))}
        </div>
      </Card>

      <div className="grid gap-6 2xl:grid-cols-[1.45fr_1fr]">
        <Card>
          <CardHeader title="Publishing queue" description="Content moves through production, QA and approval before any external publish action is allowed." />
          <div className="divide-y divide-[var(--border-subtle)]">
            {queue.map((item) => (
              <div key={item.title} className="grid gap-4 p-5 md:grid-cols-[1.4fr_1fr_1fr_auto] md:items-center">
                <div><p className="text-sm font-semibold">{item.title}</p><p className="mt-1 text-xs text-[var(--text-secondary)]">{item.platform} · {item.time}</p></div>
                <div><p className="text-[11px] font-semibold uppercase tracking-wide text-[var(--text-tertiary)]">Current state</p><p className="mt-1 text-xs font-semibold">{item.status}</p></div>
                <div><p className="text-[11px] font-semibold uppercase tracking-wide text-[var(--text-tertiary)]">Owner / approval</p><p className="mt-1 text-xs font-semibold">{item.owner}</p><p className="mt-1 text-[11px] text-[var(--text-secondary)]">{item.approval}</p></div>
                <Button variant="secondary" size="sm">Open</Button>
              </div>
            ))}
          </div>
        </Card>

        <Card>
          <CardHeader title="Channel health" description="Current publishing readiness and channel-specific operating state." />
          <div className="space-y-3 p-5">
            {[
              [LinkedinLogo, "LinkedIn", "Connected", "7 scheduled", "success"],
              [InstagramLogo, "Instagram", "Connected", "5 scheduled", "success"],
              [TiktokLogo, "TikTok", "Draft mode", "3 planned", "warning"],
              [YoutubeLogo, "YouTube", "Connected", "3 planned", "success"]
            ].map(([Icon, name, status, detail, tone]) => (
              <div key={String(name)} className="flex items-center gap-3 rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4">
                <div className="flex h-10 w-10 items-center justify-center rounded-[var(--radius-md)] bg-[var(--surface-muted)]"><Icon size={20} /></div>
                <div className="min-w-0 flex-1"><p className="text-sm font-semibold">{name as string}</p><p className="mt-1 text-xs text-[var(--text-secondary)]">{detail as string}</p></div><Badge tone={tone as "success" | "warning"}>{status as string}</Badge>
              </div>
            ))}
            <p className="text-[11px] leading-5 text-[var(--text-secondary)]">Connection states are frontend mock data. No real social API or publishing credential is active.</p>
          </div>
        </Card>
      </div>

      <div className="grid gap-6 xl:grid-cols-3">
        {experiments.map((experiment) => (
          <Card key={experiment.name} className="p-5">
            <div className="flex items-center justify-between gap-3"><Badge tone={experiment.status === "Winning" ? "success" : "info"}>{experiment.status}</Badge><ChartBar size={20} className="text-[var(--ak-brand-600)]" /></div>
            <h2 className="mt-4 text-sm font-bold leading-6">{experiment.name}</h2><p className="mt-2 text-xs text-[var(--text-secondary)]">Primary metric: {experiment.metric}</p>
            <div className="mt-4 rounded-[var(--surface-muted)] bg-[var(--surface-muted)] p-4"><p className="text-[11px] font-semibold uppercase tracking-wide text-[var(--text-tertiary)]">Current lift</p><p className="mt-1 text-2xl font-bold">{experiment.lift}</p></div>
          </Card>
        ))}
      </div>

      <div className="grid gap-6 2xl:grid-cols-[1.2fr_1fr]">
        <Card>
          <CardHeader title="AI content operating chain" description="Specialist agents prepare work, but publication remains governed by brand rules and approval policy." />
          <div className="grid gap-3 p-5 md:grid-cols-4">
            {[
              ["1", "Research Agent", "Trends, audience and competitor signals"],
              ["2", "Content + Design", "Platform-native copy and creative assets"],
              ["3", "QA / Brand Gate", "Claims, visual rules and quality checks"],
              ["4", "Publishing Agent", "Schedule or publish inside approved rules"]
            ].map(([step, title, text]) => (
              <div key={title} className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4"><div className="flex items-center justify-between"><Robot size={20} className="text-[var(--ak-brand-600)]" /><span className="text-xs font-bold text-[var(--text-tertiary)]">0{step}</span></div><p className="mt-4 text-sm font-bold">{title}</p><p className="mt-1 text-xs leading-5 text-[var(--text-secondary)]">{text}</p></div>
            ))}
          </div>
        </Card>
        <Card>
          <CardHeader title="Publishing safety" description="No content should publish because an AI simply generated it." />
          <div className="space-y-3 p-5">
            <div className="flex items-start gap-3 rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4"><CheckCircle size={19} className="mt-0.5 shrink-0 text-[var(--success-text)]" /><div><p className="text-sm font-semibold">Routine approved content</p><p className="mt-1 text-xs leading-5 text-[var(--text-secondary)]">May publish automatically only when campaign, channel and claim rules explicitly allow it.</p></div></div>
            <div className="flex items-start gap-3 rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4"><WarningCircle size={19} className="mt-0.5 shrink-0 text-[var(--warning-text)]" /><div><p className="text-sm font-semibold">Sensitive or major public content</p><p className="mt-1 text-xs leading-5 text-[var(--text-secondary)]">Routes to human approval before any external action.</p></div></div>
          </div>
        </Card>
      </div>
    </div>
  );
}
