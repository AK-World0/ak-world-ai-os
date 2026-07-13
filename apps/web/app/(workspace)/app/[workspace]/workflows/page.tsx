"use client";

import { useMemo, useState } from "react";
import { ArrowRight } from "@phosphor-icons/react/ArrowRight";
import { Bell } from "@phosphor-icons/react/Bell";
import { BracketsCurly } from "@phosphor-icons/react/BracketsCurly";
import { CheckCircle } from "@phosphor-icons/react/CheckCircle";
import { Clock } from "@phosphor-icons/react/Clock";
import { DiamondsFour } from "@phosphor-icons/react/DiamondsFour";
import { FlowArrow } from "@phosphor-icons/react/FlowArrow";
import { GitBranch } from "@phosphor-icons/react/GitBranch";
import { Lightning } from "@phosphor-icons/react/Lightning";
import { MagnifyingGlass } from "@phosphor-icons/react/MagnifyingGlass";
import { Pause } from "@phosphor-icons/react/Pause";
import { Play } from "@phosphor-icons/react/Play";
import { Plus } from "@phosphor-icons/react/Plus";
import { Robot } from "@phosphor-icons/react/Robot";
import { ShieldCheck } from "@phosphor-icons/react/ShieldCheck";
import { User } from "@phosphor-icons/react/User";
import { WebhooksLogo } from "@phosphor-icons/react/WebhooksLogo";
import { X } from "@phosphor-icons/react/X";
import { Badge, Button, Card, CardHeader, Input, KpiCard, cn } from "@ak-world/ui";

type WorkflowNode = {
  id: string;
  type: "Trigger" | "AI Agent" | "Condition" | "Approval" | "Human Task" | "Integration";
  title: string;
  detail: string;
  status: "Ready" | "Running" | "Waiting" | "Protected";
};

const workflows = [
  { id: "lead", name: "Qualified Lead → Human Handover", category: "Revenue", status: "Active", runs: 128, success: "96.1%", lastRun: "12 min ago" },
  { id: "campaign", name: "Content Brief → QA → Approval → Publish", category: "Marketing", status: "Active", runs: 47, success: "93.6%", lastRun: "2h ago" },
  { id: "support", name: "Customer Message → Intent → AI Reply / Human", category: "Support", status: "Active", runs: 284, success: "97.4%", lastRun: "8 min ago" },
  { id: "delivery", name: "Website Build → QA → Staging → Approval", category: "Delivery", status: "Draft", runs: 9, success: "88.9%", lastRun: "Yesterday" }
];

const baseNodes: WorkflowNode[] = [
  { id: "trigger", type: "Trigger", title: "Lead qualified", detail: "Starts when qualification score is 80 or higher.", status: "Ready" },
  { id: "agent", type: "AI Agent", title: "Prepare handover brief", detail: "Sales agent summarizes evidence, need, budget signal and next-best action.", status: "Ready" },
  { id: "condition", type: "Condition", title: "High-value opportunity?", detail: "Checks expected value, urgency and confidence before routing.", status: "Ready" },
  { id: "approval", type: "Approval", title: "Owner approval", detail: "Sensitive or high-value outreach cannot proceed without owner approval.", status: "Protected" },
  { id: "human", type: "Human Task", title: "Negotiate with prospect", detail: "Assigns a concise brief, deadline and contact context to the owner.", status: "Waiting" },
  { id: "integration", type: "Integration", title: "Update CRM", detail: "Writes handover status and next follow-up date to the CRM record.", status: "Ready" }
];

const runHistory = [
  ["#128", "Success", "42s", "12 min ago", "Owner handover created"],
  ["#127", "Success", "37s", "3h ago", "Lead routed to follow-up agent"],
  ["#126", "Waiting", "—", "Yesterday", "Approval required"],
  ["#125", "Success", "51s", "Yesterday", "CRM updated and owner notified"]
];

function nodeIcon(type: WorkflowNode["type"]) {
  if (type === "Trigger") return Lightning;
  if (type === "AI Agent") return Robot;
  if (type === "Condition") return GitBranch;
  if (type === "Approval") return ShieldCheck;
  if (type === "Human Task") return User;
  return WebhooksLogo;
}

function nodeTone(type: WorkflowNode["type"]) {
  if (type === "Trigger") return "bg-[var(--info-bg)] text-[var(--info-text)]";
  if (type === "AI Agent") return "bg-[var(--ak-brand-50)] text-[var(--ak-brand-700)]";
  if (type === "Condition") return "bg-violet-50 text-violet-700";
  if (type === "Approval") return "bg-[var(--warning-bg)] text-[var(--warning-text)]";
  if (type === "Human Task") return "bg-emerald-50 text-emerald-700";
  return "bg-slate-100 text-slate-700";
}

export default function WorkflowBuilderPage() {
  const [selectedWorkflow, setSelectedWorkflow] = useState("lead");
  const [selectedNode, setSelectedNode] = useState<WorkflowNode>(baseNodes[1]);
  const [query, setQuery] = useState("");
  const [running, setRunning] = useState(false);
  const [panelOpen, setPanelOpen] = useState(true);

  const visibleWorkflows = useMemo(() => {
    const q = query.trim().toLowerCase();
    return workflows.filter((workflow) => !q || `${workflow.name} ${workflow.category}`.toLowerCase().includes(q));
  }, [query]);

  const activeWorkflow = workflows.find((workflow) => workflow.id === selectedWorkflow) ?? workflows[0];

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 xl:flex-row xl:items-end xl:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2"><Badge tone="brand">Module 06</Badge><Badge tone="success">Visual workflow foundation</Badge><Badge>Mock execution</Badge></div>
          <h1 className="mt-3 text-2xl font-bold tracking-tight md:text-3xl">Workflow Builder</h1>
          <p className="mt-2 max-w-3xl text-sm leading-6 text-[var(--text-secondary)]">Design governed workflows that connect triggers, AI employees, conditions, human tasks, approval gates and business integrations.</p>
        </div>
        <div className="flex flex-wrap gap-2"><Button variant="secondary"><BracketsCurly size={16} /> View definition</Button><Button><Plus size={16} /> New workflow</Button></div>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard label="Active workflows" value="12" change="3 departments" icon={<FlowArrow size={20} weight="duotone" />} />
        <KpiCard label="Runs today" value="184" change="+21% vs yesterday" icon={<Play size={20} weight="duotone" />} />
        <KpiCard label="Success rate" value="96.4%" change="Across active workflows" icon={<CheckCircle size={20} weight="duotone" />} />
        <KpiCard label="Waiting approvals" value="4" change="1 high priority" icon={<ShieldCheck size={20} weight="duotone" />} />
      </div>

      <Card className="overflow-hidden">
        <div className="grid min-h-[760px] xl:grid-cols-[290px_minmax(0,1fr)_330px]">
          <aside className="border-b border-[var(--border-subtle)] bg-[var(--surface-card)] xl:border-b-0 xl:border-r">
            <div className="border-b border-[var(--border-subtle)] p-4">
              <p className="text-xs font-bold">Workflows</p>
              <div className="relative mt-3"><MagnifyingGlass className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-[var(--text-tertiary)]" size={16} /><Input value={query} onChange={(event) => setQuery(event.target.value)} className="h-9 pl-9 text-xs" placeholder="Search workflows" /></div>
            </div>
            <div className="ak-scrollbar max-h-[690px] overflow-y-auto p-3">
              {visibleWorkflows.map((workflow) => (
                <button type="button" key={workflow.id} onClick={() => setSelectedWorkflow(workflow.id)} className={cn("mb-2 w-full rounded-[var(--radius-lg)] border p-3 text-left transition", selectedWorkflow === workflow.id ? "border-[var(--ak-brand-500)] bg-[var(--ak-brand-50)]" : "border-transparent hover:border-[var(--border-subtle)] hover:bg-[var(--surface-muted)]")}>
                  <div className="flex items-start justify-between gap-2"><Badge tone={workflow.status === "Active" ? "success" : "neutral"}>{workflow.status}</Badge><span className="text-[9px] font-semibold text-[var(--text-tertiary)]">{workflow.category}</span></div>
                  <p className="mt-3 text-xs font-bold leading-5">{workflow.name}</p>
                  <div className="mt-3 flex items-center justify-between text-[9px] text-[var(--text-tertiary)]"><span>{workflow.runs} runs</span><span>{workflow.success}</span></div>
                </button>
              ))}
            </div>
          </aside>

          <section className="min-w-0 bg-[var(--surface-muted)]/45">
            <div className="flex flex-col gap-3 border-b border-[var(--border-subtle)] bg-[var(--surface-card)] p-4 md:flex-row md:items-center md:justify-between">
              <div><div className="flex flex-wrap items-center gap-2"><p className="text-sm font-bold">{activeWorkflow.name}</p><Badge tone={activeWorkflow.status === "Active" ? "success" : "neutral"}>{activeWorkflow.status}</Badge></div><p className="mt-1 text-[10px] text-[var(--text-tertiary)]">Last run {activeWorkflow.lastRun} · {activeWorkflow.success} success</p></div>
              <div className="flex flex-wrap gap-2"><Button variant="secondary" size="sm"><Pause size={14} /> Pause</Button><Button size="sm" onClick={() => setRunning((value) => !value)}>{running ? <Pause size={14} /> : <Play size={14} />} {running ? "Stop test" : "Test run"}</Button></div>
            </div>

            {running ? <div className="border-b border-[var(--border-subtle)] bg-[var(--info-bg)] px-4 py-3 text-xs font-semibold text-[var(--info-text)]"><span className="inline-flex items-center gap-2"><span className="h-2 w-2 animate-pulse rounded-full bg-[var(--info-text)]" /> Mock test run in progress. No external actions will execute.</span></div> : null}

            <div className="ak-scrollbar overflow-x-auto p-5 md:p-8">
              <div className="min-w-[1220px]">
                <div className="mb-8 flex items-center justify-between">
                  <div><p className="text-xs font-bold">Main flow</p><p className="mt-1 text-[10px] text-[var(--text-tertiary)]">Click any node to inspect its configuration.</p></div>
                  <div className="flex items-center gap-2 text-[10px] font-semibold text-[var(--text-tertiary)]"><DiamondsFour size={15} /> 6 nodes · 5 connections</div>
                </div>

                <div className="flex items-center">
                  {baseNodes.map((node, index) => {
                    const Icon = nodeIcon(node.type);
                    const active = selectedNode.id === node.id;
                    const isRunning = running && index === 1;
                    return (
                      <div key={node.id} className="flex items-center">
                        <button type="button" onClick={() => { setSelectedNode(node); setPanelOpen(true); }} className={cn("relative w-[180px] rounded-[var(--radius-lg)] border bg-[var(--surface-card)] p-4 text-left shadow-[var(--shadow-card)] transition hover:-translate-y-0.5", active ? "border-[var(--ak-brand-500)] ring-2 ring-[var(--ak-brand-50)]" : "border-[var(--border-subtle)]", isRunning && "ring-2 ring-[var(--info-text)]")}>
                          {isRunning ? <span className="absolute right-3 top-3 h-2 w-2 animate-pulse rounded-full bg-[var(--info-text)]" /> : null}
                          <span className={cn("flex h-9 w-9 items-center justify-center rounded-xl", nodeTone(node.type))}><Icon size={18} weight="duotone" /></span>
                          <p className="mt-4 text-[10px] font-bold uppercase tracking-wide text-[var(--text-tertiary)]">{node.type}</p>
                          <p className="mt-1 text-xs font-bold leading-5">{node.title}</p>
                          <div className="mt-3"><Badge tone={node.status === "Protected" ? "warning" : node.status === "Waiting" ? "neutral" : "success"}>{node.status}</Badge></div>
                        </button>
                        {index < baseNodes.length - 1 ? <div className="flex w-8 items-center justify-center"><div className="h-px flex-1 bg-[var(--border-strong)]" /><ArrowRight size={14} className="-ml-1 text-[var(--text-tertiary)]" /></div> : null}
                      </div>
                    );
                  })}
                </div>

                <div className="mt-10 rounded-[var(--radius-lg)] border border-dashed border-[var(--border-strong)] bg-[var(--surface-card)]/50 p-6 text-center">
                  <button type="button" className="inline-flex items-center gap-2 text-xs font-bold text-[var(--ak-brand-600)]"><Plus size={15} /> Add branch, delay, integration or escalation path</button>
                </div>
              </div>
            </div>

            <div className="border-t border-[var(--border-subtle)] bg-[var(--surface-card)]">
              <div className="flex items-center justify-between px-5 py-4"><div><p className="text-xs font-bold">Recent runs</p><p className="mt-1 text-[10px] text-[var(--text-tertiary)]">Execution history and evidence summary</p></div><Button variant="ghost" size="sm">Open all runs</Button></div>
              <div className="overflow-x-auto"><table className="w-full min-w-[720px] text-left"><thead className="border-y border-[var(--border-subtle)] bg-[var(--surface-muted)]/50 text-[9px] uppercase tracking-wide text-[var(--text-tertiary)]"><tr>{["Run", "Status", "Duration", "Started", "Outcome"].map((heading) => <th key={heading} className="px-5 py-3 font-bold">{heading}</th>)}</tr></thead><tbody className="divide-y divide-[var(--border-subtle)]">{runHistory.map(([run, status, duration, started, outcome]) => <tr key={run} className="text-xs"><td className="px-5 py-4 font-bold">{run}</td><td className="px-5 py-4"><Badge tone={status === "Success" ? "success" : "warning"}>{status}</Badge></td><td className="px-5 py-4 text-[var(--text-secondary)]">{duration}</td><td className="px-5 py-4 text-[var(--text-secondary)]">{started}</td><td className="px-5 py-4 font-medium">{outcome}</td></tr>)}</tbody></table></div>
            </div>
          </section>

          <aside className={cn("border-t border-[var(--border-subtle)] bg-[var(--surface-card)] xl:border-l xl:border-t-0", panelOpen ? "block" : "hidden xl:block")}>
            <div className="flex items-center justify-between border-b border-[var(--border-subtle)] p-4"><div><p className="text-xs font-bold">Node configuration</p><p className="mt-1 text-[10px] text-[var(--text-tertiary)]">{selectedNode.type}</p></div><button type="button" onClick={() => setPanelOpen(false)} className="rounded-lg p-2 text-[var(--text-tertiary)] hover:bg-[var(--surface-muted)] xl:hidden"><X size={16} /></button></div>
            <div className="space-y-5 p-5">
              <div><label className="text-[10px] font-bold uppercase tracking-wide text-[var(--text-tertiary)]">Node name</label><Input className="mt-2" value={selectedNode.title} readOnly /></div>
              <div><label className="text-[10px] font-bold uppercase tracking-wide text-[var(--text-tertiary)]">Purpose</label><div className="mt-2 rounded-[var(--radius-md)] border border-[var(--border-subtle)] bg-[var(--surface-muted)]/45 p-3 text-xs leading-5 text-[var(--text-secondary)]">{selectedNode.detail}</div></div>
              <div className="grid grid-cols-2 gap-3"><div className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-3"><p className="text-[9px] uppercase tracking-wide text-[var(--text-tertiary)]">Status</p><p className="mt-1 text-xs font-bold">{selectedNode.status}</p></div><div className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-3"><p className="text-[9px] uppercase tracking-wide text-[var(--text-tertiary)]">Retries</p><p className="mt-1 text-xs font-bold">2 max</p></div></div>
              <Card>
                <CardHeader title="Governance" description="Execution boundary" />
                <div className="divide-y divide-[var(--border-subtle)] px-4">
                  <div className="flex items-center justify-between py-3"><span className="text-[10px] font-semibold">Audit evidence</span><Badge tone="success">Required</Badge></div>
                  <div className="flex items-center justify-between py-3"><span className="text-[10px] font-semibold">Cost limit</span><span className="text-[10px] text-[var(--text-secondary)]">$2.00 / run</span></div>
                  <div className="flex items-center justify-between py-3"><span className="text-[10px] font-semibold">Human approval</span><Badge tone={selectedNode.type === "Approval" ? "warning" : "neutral"}>{selectedNode.type === "Approval" ? "Mandatory" : "Inherited"}</Badge></div>
                </div>
              </Card>
              <div><p className="text-[10px] font-bold uppercase tracking-wide text-[var(--text-tertiary)]">Failure handling</p><div className="mt-2 space-y-2">{[[Clock, "Retry twice with backoff"], [Bell, "Alert department manager"], [ShieldCheck, "Escalate protected actions"]].map(([Icon, label]) => { const ItemIcon = Icon as typeof Clock; return <div key={String(label)} className="flex items-center gap-2 rounded-[var(--radius-md)] bg-[var(--surface-muted)] p-3"><ItemIcon size={15} className="text-[var(--ak-brand-600)]" /><span className="text-[10px] font-semibold">{String(label)}</span></div>; })}</div></div>
              <Button className="w-full">Save node configuration</Button>
            </div>
          </aside>
        </div>
      </Card>
    </div>
  );
}
