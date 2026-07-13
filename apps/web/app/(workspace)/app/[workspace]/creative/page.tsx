import { Article } from "@phosphor-icons/react/dist/ssr/Article";
import { CheckCircle } from "@phosphor-icons/react/dist/ssr/CheckCircle";
import { FilePpt } from "@phosphor-icons/react/dist/ssr/FilePpt";
import { Image } from "@phosphor-icons/react/dist/ssr/Image";
import { MagicWand } from "@phosphor-icons/react/dist/ssr/MagicWand";
import { Microphone } from "@phosphor-icons/react/dist/ssr/Microphone";
import { PaintBrush } from "@phosphor-icons/react/dist/ssr/PaintBrush";
import { Plus } from "@phosphor-icons/react/dist/ssr/Plus";
import { Sparkle } from "@phosphor-icons/react/dist/ssr/Sparkle";
import { Stack } from "@phosphor-icons/react/dist/ssr/Stack";
import { WarningCircle } from "@phosphor-icons/react/dist/ssr/WarningCircle";
import { Badge, Button, Card, CardHeader, KpiCard, Progress } from "@ak-world/ui";

const tools = [
  { title: "Image & Poster", description: "Generate or edit campaign visuals, posters and social assets.", icon: Image, jobs: "4 active" },
  { title: "Content & Copy", description: "Create briefs, ad copy, landing content and repurposed formats.", icon: Article, jobs: "6 active" },
  { title: "Presentation", description: "Build structured decks from an approved brief and evidence set.", icon: FilePpt, jobs: "2 active" },
  { title: "Voice & Audio", description: "Prepare voice, narration and transcription assets for approved projects.", icon: Microphone, jobs: "1 active" }
];

const activeJobs = [
  { name: "AI Workforce Campaign Pack", type: "Poster + carousel + copy", stage: "QA review", progress: 86, owner: "Design Agent", due: "Today" },
  { name: "Website Audit Lead Magnet", type: "PDF + landing visuals", stage: "Production", progress: 58, owner: "Creative Team", due: "Tomorrow" },
  { name: "AK World Capability Deck", type: "Presentation", stage: "Brand review", progress: 73, owner: "Presentation Agent", due: "Jul 15" }
];

const assets = [
  { name: "AI Revenue Team — Hero V3", type: "Poster", size: "1488 × 1086", state: "Approved" },
  { name: "Business OS — 6-slide carousel", type: "Carousel", size: "6 assets", state: "Approved" },
  { name: "Website Audit — Lead magnet cover", type: "PDF cover", size: "A4", state: "Review" },
  { name: "Founder voice sample — EN", type: "Voice", size: "00:42", state: "Draft" }
];

export default function CreativeStudioPage() {
  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 xl:flex-row xl:items-end xl:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2"><Badge tone="brand">Module 15</Badge><Badge tone="success">Brief → create → QA → approve → handoff</Badge><Badge>Mock generation jobs</Badge></div>
          <h1 className="mt-3 text-2xl font-bold tracking-tight md:text-3xl">Creative Studio</h1>
          <p className="mt-2 max-w-3xl text-sm leading-6 text-[var(--text-secondary)]">A governed production workspace for brand-aware images, posters, copy, presentations, voice and reusable campaign assets.</p>
        </div>
        <div className="flex flex-wrap gap-2"><Button variant="secondary"><Stack size={16} /> Asset library</Button><Button><Plus size={16} /> New creative brief</Button></div>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard label="Active creative jobs" value="13" change="5 due this week" icon={<MagicWand size={20} weight="duotone" />} />
        <KpiCard label="Assets approved" value="42" change="This month" icon={<CheckCircle size={20} weight="duotone" />} />
        <KpiCard label="Brand QA pass" value="94%" change="Target ≥ 90%" icon={<PaintBrush size={20} weight="duotone" />} />
        <KpiCard label="Human approvals" value="4" change="2 high-impact assets" icon={<WarningCircle size={20} weight="duotone" />} />
      </div>

      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        {tools.map(({ title, description, icon: Icon, jobs }) => (
          <Card key={title} className="p-5">
            <div className="flex items-start justify-between gap-4"><div className="flex h-11 w-11 items-center justify-center rounded-[var(--radius-md)] bg-[var(--ak-brand-50)] text-[var(--ak-brand-600)]"><Icon size={22} weight="duotone" /></div><Badge>{jobs}</Badge></div>
            <h2 className="mt-4 text-base font-bold">{title}</h2><p className="mt-2 text-sm leading-6 text-[var(--text-secondary)]">{description}</p><Button variant="secondary" size="sm" className="mt-5 w-full">Open studio</Button>
          </Card>
        ))}
      </div>

      <div className="grid gap-6 2xl:grid-cols-[1.4fr_1fr]">
        <Card>
          <CardHeader title="Active production queue" description="Each creative job has a brief, owner, stage, quality gate and approval boundary." />
          <div className="divide-y divide-[var(--border-subtle)]">
            {activeJobs.map((job) => (
              <div key={job.name} className="grid gap-4 p-5 md:grid-cols-[1.4fr_1fr_180px_auto] md:items-center">
                <div><p className="text-sm font-semibold">{job.name}</p><p className="mt-1 text-xs text-[var(--text-secondary)]">{job.type}</p></div>
                <div><p className="text-[11px] font-semibold uppercase tracking-wide text-[var(--text-tertiary)]">Owner / stage</p><p className="mt-1 text-xs font-semibold">{job.owner}</p><p className="mt-1 text-[11px] text-[var(--text-secondary)]">{job.stage} · due {job.due}</p></div>
                <Progress value={job.progress} label={`${job.progress}% complete`} />
                <Button variant="secondary" size="sm">Open</Button>
              </div>
            ))}
          </div>
        </Card>

        <Card>
          <CardHeader title="Selected brief — AI Workforce Campaign" description="The brief is the control surface for strategy, brand context and output boundaries." action={<Badge tone="info">V4</Badge>} />
          <div className="space-y-4 p-5">
            <div className="rounded-[var(--radius-md)] bg-[var(--surface-muted)] p-4"><p className="text-[11px] font-semibold uppercase tracking-wide text-[var(--text-tertiary)]">Objective</p><p className="mt-2 text-sm font-semibold">Show business owners how a governed AI revenue team can extend a small human team.</p></div>
            <div className="grid gap-3 sm:grid-cols-2">
              <div className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4"><p className="text-[11px] font-semibold text-[var(--text-tertiary)]">Audience</p><p className="mt-2 text-sm font-semibold">Agencies · SMB founders</p></div>
              <div className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4"><p className="text-[11px] font-semibold text-[var(--text-tertiary)]">Markets</p><p className="mt-2 text-sm font-semibold">USA · UK · UAE</p></div>
            </div>
            <div><p className="text-xs font-semibold uppercase tracking-wide text-[var(--text-tertiary)]">Required outputs</p><div className="mt-2 flex flex-wrap gap-2"><Badge>1 hero poster</Badge><Badge>6-slide carousel</Badge><Badge>3 caption variants</Badge><Badge>Story crop</Badge></div></div>
            <div><p className="text-xs font-semibold uppercase tracking-wide text-[var(--text-tertiary)]">Brand context</p><div className="mt-2 flex flex-wrap gap-2"><Badge tone="brand">Deep royal blue</Badge><Badge tone="brand">White</Badge><Badge tone="warning">Bright orange accent</Badge><Badge>Human-designed look</Badge></div></div>
            <Button className="w-full"><Sparkle size={16} /> Prepare next version</Button>
            <p className="text-[11px] leading-5 text-[var(--text-secondary)]">The button is frontend-only. No image, voice or content generation API is connected.</p>
          </div>
        </Card>
      </div>

      <div className="grid gap-6 2xl:grid-cols-[1.35fr_1fr]">
        <Card>
          <CardHeader title="Approved asset library" description="Reusable assets remain linked to the brief, version, brand context and approval history." action={<Button variant="ghost" size="sm">View all assets</Button>} />
          <div className="grid gap-3 p-5 md:grid-cols-2">
            {assets.map((asset) => (
              <div key={asset.name} className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4">
                <div className="flex items-start gap-3"><div className="flex h-12 w-12 items-center justify-center rounded-[var(--radius-md)] bg-[var(--surface-muted)]"><Image size={22} /></div><div className="min-w-0 flex-1"><p className="text-sm font-semibold leading-5">{asset.name}</p><p className="mt-1 text-xs text-[var(--text-secondary)]">{asset.type} · {asset.size}</p></div><Badge tone={asset.state === "Approved" ? "success" : asset.state === "Review" ? "warning" : "neutral"}>{asset.state}</Badge></div>
              </div>
            ))}
          </div>
        </Card>

        <Card>
          <CardHeader title="Creative QA gates" description="Generation is only one step; the production system must verify the result before release." />
          <div className="space-y-3 p-5">
            {[
              ["Brand rules", "Logo, typography, colors, tone and approved design language", "success"],
              ["Claim safety", "No unsupported guarantees, fake evidence or unapproved public claims", "success"],
              ["Technical quality", "Correct size, readable text, export readiness and platform fit", "success"],
              ["High-impact approval", "Major campaign assets wait for human approval before publishing", "warning"]
            ].map(([title, text, tone]) => (
              <div key={title} className="flex items-start gap-3 rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4">{tone === "warning" ? <WarningCircle size={19} className="mt-0.5 shrink-0 text-[var(--warning-text)]" /> : <CheckCircle size={19} className="mt-0.5 shrink-0 text-[var(--success-text)]" />}<div><p className="text-sm font-semibold">{title}</p><p className="mt-1 text-xs leading-5 text-[var(--text-secondary)]">{text}</p></div></div>
            ))}
          </div>
        </Card>
      </div>
    </div>
  );
}
