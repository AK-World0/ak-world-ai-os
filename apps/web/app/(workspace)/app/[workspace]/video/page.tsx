import { Subtitles } from "@phosphor-icons/react/dist/ssr/Subtitles";
import { CheckCircle } from "@phosphor-icons/react/dist/ssr/CheckCircle";
import { Clock } from "@phosphor-icons/react/dist/ssr/Clock";
import { FilmSlate } from "@phosphor-icons/react/dist/ssr/FilmSlate";
import { MagicWand } from "@phosphor-icons/react/dist/ssr/MagicWand";
import { MicrophoneStage } from "@phosphor-icons/react/dist/ssr/MicrophoneStage";
import { Play } from "@phosphor-icons/react/dist/ssr/Play";
import { Plus } from "@phosphor-icons/react/dist/ssr/Plus";
import { ShareNetwork } from "@phosphor-icons/react/dist/ssr/ShareNetwork";
import { Stack } from "@phosphor-icons/react/dist/ssr/Stack";
import { VideoCamera } from "@phosphor-icons/react/dist/ssr/VideoCamera";
import { WarningCircle } from "@phosphor-icons/react/dist/ssr/WarningCircle";
import { Badge, Button, Card, CardHeader, KpiCard, Progress } from "@ak-world/ui";

const projects = [
  { name: "AI Business OS — 45s Explainer", format: "16:9 + 9:16", stage: "Scene production", progress: 64, owner: "Video Production Agent", due: "Jul 15" },
  { name: "Website Audit — 20s Reel", format: "9:16", stage: "Rendering", progress: 88, owner: "Creative Team", due: "Today" },
  { name: "AI Revenue Team — Product Story", format: "16:9", stage: "Script approval", progress: 32, owner: "Video Script Agent", due: "Jul 18" }
];

const scenes = [
  { no: "01", title: "Problem hook", duration: "0:00–0:05", visual: "Busy owner switching between tools", status: "Approved" },
  { no: "02", title: "System reveal", duration: "0:05–0:12", visual: "Unified OS command center and AI workforce", status: "Approved" },
  { no: "03", title: "Autonomous workflow", duration: "0:12–0:25", visual: "Lead → AI agent → approval → CRM handoff", status: "Generating" },
  { no: "04", title: "Proof of value", duration: "0:25–0:36", visual: "Tasks, time saved, revenue influence metrics", status: "Draft" },
  { no: "05", title: "Closing CTA", duration: "0:36–0:45", visual: "AK World system positioning and next action", status: "Draft" }
];

const jobs = [
  { job: "Scene 03 motion render", provider: "Video provider route A", status: "Running", cost: "$1.84", eta: "4m" },
  { job: "English narration V2", provider: "Voice provider route B", status: "Complete", cost: "$0.21", eta: "—" },
  { job: "Subtitle timing", provider: "Internal media worker", status: "Queued", cost: "$0.00", eta: "8m" }
];

export default function VideoStudioPage() {
  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 xl:flex-row xl:items-end xl:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2"><Badge tone="brand">Module 16</Badge><Badge tone="success">Script → storyboard → media → QA → publish handoff</Badge><Badge>Mock media jobs</Badge></div>
          <h1 className="mt-3 text-2xl font-bold tracking-tight md:text-3xl">Video Studio</h1>
          <p className="mt-2 max-w-3xl text-sm leading-6 text-[var(--text-secondary)]">Manage scripts, storyboards, scenes, generation jobs, voice, subtitles, versions, QA and publishing handoffs in one production workspace.</p>
        </div>
        <div className="flex flex-wrap gap-2"><Button variant="secondary"><Stack size={16} /> Media library</Button><Button><Plus size={16} /> New video project</Button></div>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard label="Active video projects" value="6" change="3 due this week" icon={<VideoCamera size={20} weight="duotone" />} />
        <KpiCard label="Generation jobs" value="4" change="1 currently running" icon={<MagicWand size={20} weight="duotone" />} />
        <KpiCard label="QA pass rate" value="91%" change="Last 20 outputs" icon={<CheckCircle size={20} weight="duotone" />} />
        <KpiCard label="Media spend" value="$42.60" change="Monthly mock usage" icon={<FilmSlate size={20} weight="duotone" />} />
      </div>

      <Card>
        <CardHeader title="Video production portfolio" description="Each project is tracked across script, storyboard, generation, editing, QA and publishing handoff." />
        <div className="divide-y divide-[var(--border-subtle)]">
          {projects.map((project) => (
            <div key={project.name} className="grid gap-4 p-5 md:grid-cols-[1.45fr_1fr_220px_auto] md:items-center">
              <div><p className="text-sm font-semibold">{project.name}</p><p className="mt-1 text-xs text-[var(--text-secondary)]">{project.format}</p></div>
              <div><p className="text-[11px] font-semibold uppercase tracking-wide text-[var(--text-tertiary)]">Owner / stage</p><p className="mt-1 text-xs font-semibold">{project.owner}</p><p className="mt-1 text-[11px] text-[var(--text-secondary)]">{project.stage} · due {project.due}</p></div>
              <Progress value={project.progress} label={`${project.progress}% complete`} />
              <Button variant="secondary" size="sm">Open project</Button>
            </div>
          ))}
        </div>
      </Card>

      <div className="grid gap-6 2xl:grid-cols-[1.55fr_1fr]">
        <Card>
          <CardHeader title="Storyboard — AI Business OS Explainer" description="Scene-level production plan with duration, visual intent and readiness state." action={<Badge tone="info">45 seconds</Badge>} />
          <div className="space-y-3 p-5">
            {scenes.map((scene) => (
              <div key={scene.no} className="grid gap-4 rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4 md:grid-cols-[52px_1fr_160px_auto] md:items-center">
                <div className="flex h-11 w-11 items-center justify-center rounded-[var(--radius-md)] bg-[var(--surface-muted)] text-sm font-bold">{scene.no}</div>
                <div><p className="text-sm font-semibold">{scene.title}</p><p className="mt-1 text-xs leading-5 text-[var(--text-secondary)]">{scene.visual}</p></div>
                <div><p className="text-[11px] font-semibold uppercase tracking-wide text-[var(--text-tertiary)]">Timeline</p><p className="mt-1 text-xs font-semibold">{scene.duration}</p></div>
                <Badge tone={scene.status === "Approved" ? "success" : scene.status === "Generating" ? "info" : "neutral"}>{scene.status}</Badge>
              </div>
            ))}
          </div>
        </Card>

        <Card>
          <CardHeader title="Preview & production controls" description="Unified scene review surface for the current version." action={<Badge tone="brand">Version 3</Badge>} />
          <div className="p-5">
            <div className="flex aspect-video items-center justify-center rounded-[var(--radius-lg)] border border-dashed border-[var(--border-strong)] bg-[var(--surface-muted)]">
              <div className="text-center"><button type="button" className="mx-auto flex h-14 w-14 items-center justify-center rounded-full bg-[var(--ak-brand-600)] text-white" aria-label="Play mock preview"><Play size={24} weight="fill" /></button><p className="mt-3 text-sm font-semibold">Mock preview surface</p><p className="mt-1 text-xs text-[var(--text-secondary)]">No video file is rendered in this frontend build.</p></div>
            </div>
            <div className="mt-4 grid gap-3 sm:grid-cols-3">
              <div className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-3"><MicrophoneStage size={18} className="text-[var(--ak-brand-600)]" /><p className="mt-2 text-xs font-semibold">Voice</p><p className="mt-1 text-[11px] text-[var(--text-secondary)]">EN · V2 approved</p></div>
              <div className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-3"><Subtitles size={18} className="text-[var(--ak-brand-600)]" /><p className="mt-2 text-xs font-semibold">Subtitles</p><p className="mt-1 text-[11px] text-[var(--text-secondary)]">EN queued</p></div>
              <div className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-3"><ShareNetwork size={18} className="text-[var(--ak-brand-600)]" /><p className="mt-2 text-xs font-semibold">Formats</p><p className="mt-1 text-[11px] text-[var(--text-secondary)]">16:9 + 9:16</p></div>
            </div>
            <Button className="mt-4 w-full"><MagicWand size={16} /> Prepare next render</Button>
          </div>
        </Card>
      </div>

      <div className="grid gap-6 2xl:grid-cols-[1.35fr_1fr]">
        <Card>
          <CardHeader title="Generation & media job queue" description="Provider-neutral routing keeps media jobs observable, cost-aware and replaceable." />
          <div className="overflow-x-auto">
            <table className="min-w-full text-left text-sm">
              <thead className="bg-[var(--surface-muted)] text-[11px] uppercase tracking-wide text-[var(--text-tertiary)]"><tr><th className="px-5 py-3 font-semibold">Job</th><th className="px-4 py-3 font-semibold">Provider route</th><th className="px-4 py-3 font-semibold">Status</th><th className="px-4 py-3 font-semibold">Cost</th><th className="px-5 py-3 font-semibold">ETA</th></tr></thead>
              <tbody className="divide-y divide-[var(--border-subtle)]">
                {jobs.map((job) => <tr key={job.job}><td className="px-5 py-4 font-semibold">{job.job}</td><td className="px-4 py-4 text-xs text-[var(--text-secondary)]">{job.provider}</td><td className="px-4 py-4"><Badge tone={job.status === "Complete" ? "success" : job.status === "Running" ? "info" : "neutral"}>{job.status}</Badge></td><td className="px-4 py-4 font-semibold">{job.cost}</td><td className="px-5 py-4 text-xs">{job.eta}</td></tr>)}
              </tbody>
            </table>
          </div>
        </Card>

        <Card>
          <CardHeader title="Release gates & publishing handoff" description="A generated video is not automatically a publishable video." />
          <div className="space-y-3 p-5">
            {[
              [CheckCircle, "Script & claim review", "All public claims trace back to approved business context.", "success"],
              [CheckCircle, "Visual & audio QA", "Scene continuity, readability, audio levels and export quality pass.", "success"],
              [WarningCircle, "High-impact publish approval", "Major campaign video waits for owner approval before external publishing.", "warning"],
              [Clock, "Publishing handoff", "Approved output moves to Social Media Studio or campaign queue.", "info"]
            ].map(([Icon, title, text, tone]) => (
              <div key={String(title)} className="flex items-start gap-3 rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4"><Icon size={19} className={tone === "warning" ? "mt-0.5 shrink-0 text-[var(--warning-text)]" : tone === "info" ? "mt-0.5 shrink-0 text-[var(--info-text)]" : "mt-0.5 shrink-0 text-[var(--success-text)]"} /><div><p className="text-sm font-semibold">{title as string}</p><p className="mt-1 text-xs leading-5 text-[var(--text-secondary)]">{text as string}</p></div></div>
            ))}
            <p className="text-[11px] leading-5 text-[var(--text-secondary)]">All media provider, rendering and publishing states on this page are frontend mock data. No external media generation or social publishing call is active.</p>
          </div>
        </Card>
      </div>
    </div>
  );
}
