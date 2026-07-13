import { ArrowRight } from "@phosphor-icons/react/dist/ssr/ArrowRight";
import { ChartLineUp } from "@phosphor-icons/react/dist/ssr/ChartLineUp";
import { CheckCircle } from "@phosphor-icons/react/dist/ssr/CheckCircle";
import { Eye } from "@phosphor-icons/react/dist/ssr/Eye";
import { Flask } from "@phosphor-icons/react/dist/ssr/Flask";
import { GlobeHemisphereWest } from "@phosphor-icons/react/dist/ssr/GlobeHemisphereWest";
import { Lightbulb } from "@phosphor-icons/react/dist/ssr/Lightbulb";
import { Megaphone } from "@phosphor-icons/react/dist/ssr/Megaphone";
import { Robot } from "@phosphor-icons/react/dist/ssr/Robot";
import { Sparkle } from "@phosphor-icons/react/dist/ssr/Sparkle";
import { Target } from "@phosphor-icons/react/dist/ssr/Target";
import { TrendUp } from "@phosphor-icons/react/dist/ssr/TrendUp";
import { WarningCircle } from "@phosphor-icons/react/dist/ssr/WarningCircle";
import { Badge, Button, Card, CardHeader, KpiCard, Progress } from "@ak-world/ui";

const campaigns = [
  { name: "AI Workforce for Agencies", market: "USA · UK", channel: "LinkedIn + Email", stage: "Live", progress: 72, leads: 38, roi: "3.4x", tone: "success" },
  { name: "Website Growth Audit", market: "UAE", channel: "Google + Landing Page", stage: "Learning", progress: 48, leads: 21, roi: "2.1x", tone: "info" },
  { name: "Business OS Founder Series", market: "Global", channel: "Organic Social", stage: "Approval", progress: 83, leads: 12, roi: "—", tone: "warning" }
] as const;

const signals = [
  { source: "Competitor intelligence", title: "Agency automation positioning is increasing in US mid-market", detail: "AI employee language is outperforming generic automation claims in recent competitor messaging.", confidence: 91, action: "Test AI Revenue Team angle" },
  { source: "Search demand", title: "Commercial intent rising for AI workflow consulting", detail: "Opportunity cluster connects implementation, integrations, governance and managed AI operations.", confidence: 84, action: "Create service-led landing page" },
  { source: "Campaign learning", title: "Proof-of-value creatives outperform feature-heavy posts", detail: "Time saved, leads qualified and work completed are generating higher engagement than tool lists.", confidence: 88, action: "Shift creative brief template" }
];

const priorities = [
  ["P1", "Launch owner-approved AI Workforce campaign", "Creative pack ready · 1 approval pending", "warning"],
  ["P2", "Build UAE website audit landing experiment", "Research complete · copy in production", "info"],
  ["P2", "Refresh retargeting proof points", "Use ROI Dashboard metrics, not generic claims", "brand"]
] as const;

export default function MarketingCommandCenterPage() {
  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 xl:flex-row xl:items-end xl:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone="brand">Module 13</Badge>
            <Badge tone="success">Research → strategy → campaign → learning</Badge>
            <Badge>Mock marketing data</Badge>
          </div>
          <h1 className="mt-3 text-2xl font-bold tracking-tight md:text-3xl">Marketing Command Center</h1>
          <p className="mt-2 max-w-3xl text-sm leading-6 text-[var(--text-secondary)]">
            Coordinate market research, strategy, campaigns, creative production, performance measurement and the learning loop from one governed workspace.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button variant="secondary"><Eye size={16} /> Open intelligence brief</Button>
          <Button><Megaphone size={16} /> Create campaign</Button>
        </div>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard label="Active campaigns" value="7" change="3 markets covered" icon={<Megaphone size={20} weight="duotone" />} />
        <KpiCard label="Qualified demand" value="71" change="+18% vs prior period" icon={<Target size={20} weight="duotone" />} />
        <KpiCard label="Blended ROI" value="2.8x" change="Inside target range" icon={<ChartLineUp size={20} weight="duotone" />} />
        <KpiCard label="Learning experiments" value="6" change="4 currently active" icon={<Flask size={20} weight="duotone" />} />
      </div>

      <div className="grid gap-6 2xl:grid-cols-[1.55fr_1fr]">
        <Card>
          <CardHeader title="Campaign operating board" description="One view for strategy, execution progress, demand contribution and current learning state." action={<Badge tone="success">$96K influenced pipeline</Badge>} />
          <div className="overflow-x-auto">
            <table className="min-w-full text-left text-sm">
              <thead className="bg-[var(--surface-muted)] text-[11px] uppercase tracking-wide text-[var(--text-tertiary)]">
                <tr><th className="px-5 py-3 font-semibold">Campaign</th><th className="px-4 py-3 font-semibold">Market / channel</th><th className="px-4 py-3 font-semibold">Stage</th><th className="px-4 py-3 font-semibold">Progress</th><th className="px-4 py-3 font-semibold">Demand</th><th className="px-5 py-3 font-semibold">ROI</th></tr>
              </thead>
              <tbody className="divide-y divide-[var(--border-subtle)]">
                {campaigns.map((campaign) => (
                  <tr key={campaign.name}>
                    <td className="px-5 py-4"><p className="font-semibold">{campaign.name}</p><p className="mt-1 text-xs text-[var(--text-secondary)]">Owner: Marketing Manager AI</p></td>
                    <td className="px-4 py-4"><p>{campaign.market}</p><p className="mt-1 text-xs text-[var(--text-tertiary)]">{campaign.channel}</p></td>
                    <td className="px-4 py-4"><Badge tone={campaign.tone}>{campaign.stage}</Badge></td>
                    <td className="min-w-[190px] px-4 py-4"><Progress value={campaign.progress} label={`${campaign.progress}% complete`} /></td>
                    <td className="px-4 py-4 font-semibold">{campaign.leads}</td>
                    <td className="px-5 py-4 font-semibold">{campaign.roi}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>

        <Card>
          <CardHeader title="Executive marketing priorities" description="What needs action now, ranked by urgency and business impact." />
          <div className="space-y-3 p-5">
            {priorities.map(([priority, title, detail, tone]) => (
              <div key={title} className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4">
                <div className="flex items-start gap-3"><Badge tone={tone}>{priority}</Badge><div><p className="text-sm font-semibold">{title}</p><p className="mt-1 text-xs leading-5 text-[var(--text-secondary)]">{detail}</p></div></div>
              </div>
            ))}
            <div className="rounded-[var(--radius-md)] bg-[var(--ak-brand-50)] p-4 text-[var(--ak-brand-700)]">
              <div className="flex items-start gap-3"><Robot size={20} weight="duotone" className="mt-0.5 shrink-0" /><div><p className="text-sm font-bold">AI Marketing Manager recommendation</p><p className="mt-1 text-xs leading-5">Pause low-evidence feature posts and redirect the next creative batch toward measurable outcomes, proof and vertical-specific pain points.</p></div></div>
            </div>
          </div>
        </Card>
      </div>

      <div className="grid gap-6 xl:grid-cols-3">
        {signals.map((signal) => (
          <Card key={signal.title} className="p-5">
            <div className="flex items-start justify-between gap-4"><div className="flex h-10 w-10 items-center justify-center rounded-[var(--radius-md)] bg-[var(--info-bg)] text-[var(--info-text)]"><Lightbulb size={20} weight="duotone" /></div><Badge tone="info">{signal.confidence}% confidence</Badge></div>
            <p className="mt-4 text-xs font-semibold uppercase tracking-wide text-[var(--text-tertiary)]">{signal.source}</p>
            <h2 className="mt-2 text-base font-bold leading-6">{signal.title}</h2>
            <p className="mt-2 text-sm leading-6 text-[var(--text-secondary)]">{signal.detail}</p>
            <div className="mt-4 rounded-[var(--radius-md)] bg-[var(--surface-muted)] p-3"><p className="text-[11px] font-semibold uppercase tracking-wide text-[var(--text-tertiary)]">Recommended next action</p><p className="mt-1 text-xs font-semibold">{signal.action}</p></div>
          </Card>
        ))}
      </div>

      <div className="grid gap-6 2xl:grid-cols-[1.35fr_1fr]">
        <Card>
          <CardHeader title="Continuous marketing learning loop" description="Every campaign should feed measurable evidence back into the next strategy decision." />
          <div className="grid gap-3 p-5 md:grid-cols-5">
            {[
              ["1", "Research", "Market, audience, competitors", GlobeHemisphereWest],
              ["2", "Plan", "Positioning, offer, channel", Target],
              ["3", "Produce", "Copy, design, video", Sparkle],
              ["4", "Measure", "Demand, revenue, quality", TrendUp],
              ["5", "Learn", "Update strategy and memory", Lightbulb]
            ].map(([step, label, text, Icon], index) => (
              <div key={String(label)} className="relative rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4">
                <div className="flex items-center justify-between"><div className="flex h-9 w-9 items-center justify-center rounded-[var(--radius-md)] bg-[var(--ak-brand-50)] text-[var(--ak-brand-600)]"><Icon size={18} weight="duotone" /></div><span className="text-xs font-bold text-[var(--text-tertiary)]">0{step as string}</span></div>
                <p className="mt-4 text-sm font-bold">{label as string}</p><p className="mt-1 text-xs leading-5 text-[var(--text-secondary)]">{text as string}</p>
                {index < 4 ? <ArrowRight size={16} className="absolute -right-5 top-1/2 z-10 hidden -translate-y-1/2 text-[var(--text-tertiary)] md:block" /> : null}
              </div>
            ))}
          </div>
        </Card>

        <Card>
          <CardHeader title="Governance & quality" description="Campaign autonomy stays inside brand, policy and evidence boundaries." />
          <div className="space-y-4 p-5">
            {[
              [CheckCircle, "Approved claims only", "Public copy must use verified company capabilities and approved proof points.", "success"],
              [WarningCircle, "Human approval for major launches", "High-impact paid campaigns or sensitive public messaging wait for approval.", "warning"],
              [CheckCircle, "Learning stored with evidence", "Winning and losing experiments update Company Brain only with traceable metrics.", "success"]
            ].map(([Icon, title, text, tone]) => (
              <div key={String(title)} className="flex items-start gap-3 rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4"><Icon size={19} className={tone === "warning" ? "mt-0.5 shrink-0 text-[var(--warning-text)]" : "mt-0.5 shrink-0 text-[var(--success-text)]"} /><div><p className="text-sm font-semibold">{title as string}</p><p className="mt-1 text-xs leading-5 text-[var(--text-secondary)]">{text as string}</p></div></div>
            ))}
          </div>
        </Card>
      </div>
    </div>
  );
}
