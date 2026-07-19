"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import { useParams } from "next/navigation";
import { ArrowRight } from "@phosphor-icons/react/ArrowRight";
import { Bell } from "@phosphor-icons/react/Bell";
import { BracketsCurly } from "@phosphor-icons/react/BracketsCurly";
import { CheckCircle } from "@phosphor-icons/react/CheckCircle";
import { Clock } from "@phosphor-icons/react/Clock";
import { DiamondsFour } from "@phosphor-icons/react/DiamondsFour";
import { FlowArrow } from "@phosphor-icons/react/FlowArrow";
import { MagnifyingGlass } from "@phosphor-icons/react/MagnifyingGlass";
import { Pause } from "@phosphor-icons/react/Pause";
import { Play } from "@phosphor-icons/react/Play";
import { Plus } from "@phosphor-icons/react/Plus";
import { ShieldCheck } from "@phosphor-icons/react/ShieldCheck";
import { WarningCircle } from "@phosphor-icons/react/WarningCircle";
import { X } from "@phosphor-icons/react/X";
import { Badge, Button, Input, Notice, Skeleton } from "@ak-world/ui";
import { useAuth } from "../../../../../components/auth/auth-provider";
import { apiFetch, formatRelativeTime, humanizeAction } from "../../../../../lib/api-client";
import type {
  ApprovalRead,
  JobRead,
  JobRuntimeRead,
  JobScheduleRead
} from "../../../../../lib/api-types";

type WorkflowNodeType =
  | "Trigger"
  | "AI Agent"
  | "Condition"
  | "Approval"
  | "Human Task"
  | "Integration";

interface WorkflowNode {
  id: string;
  type: WorkflowNodeType;
  title: string;
  detail: string;
  status: "Ready" | "Waiting" | "Protected";
}

interface WorkflowBlueprint {
  id: string;
  name: string;
  category: string;
  description: string;
  nodes: WorkflowNode[];
}

const workflowBlueprints: WorkflowBlueprint[] = [
  {
    id: "lead",
    name: "Qualified Lead Handoff",
    category: "Revenue",
    description: "Inspect a governed lead-to-sales handoff pattern with AI analysis, approval and human ownership.",
    nodes: [
      { id: "lead-trigger", type: "Trigger", title: "Qualified lead signal", detail: "Starts when a lead reaches the qualified stage.", status: "Ready" },
      { id: "lead-agent", type: "AI Agent", title: "Research & scoring", detail: "Prepares account context and a concise evidence-backed score.", status: "Ready" },
      { id: "lead-condition", type: "Condition", title: "Threshold check", detail: "Routes only leads that meet the approved qualification threshold.", status: "Ready" },
      { id: "lead-approval", type: "Approval", title: "Owner approval", detail: "Requires human review before any protected external follow-up.", status: "Protected" },
      { id: "lead-human", type: "Human Task", title: "Sales handoff", detail: "Assigns an accountable human owner and records the handoff evidence.", status: "Waiting" },
      { id: "lead-integration", type: "Integration", title: "CRM evidence", detail: "Represents a future governed CRM update after approval.", status: "Protected" }
    ]
  },
  {
    id: "inbox",
    name: "Customer Inbox Triage",
    category: "Customer Experience",
    description: "Inspect a safe classification, drafting and escalation pattern for incoming customer messages.",
    nodes: [
      { id: "inbox-trigger", type: "Trigger", title: "Inbound message", detail: "Starts from a tenant-scoped customer conversation event.", status: "Ready" },
      { id: "inbox-agent", type: "AI Agent", title: "Intent classification", detail: "Classifies topic, urgency and evidence requirements.", status: "Ready" },
      { id: "inbox-condition", type: "Condition", title: "Risk routing", detail: "Separates routine requests from sensitive or urgent cases.", status: "Ready" },
      { id: "inbox-approval", type: "Approval", title: "Sensitive reply review", detail: "Protects external communication that exceeds agent authority.", status: "Protected" },
      { id: "inbox-human", type: "Human Task", title: "Case ownership", detail: "Escalates the conversation to an accountable human.", status: "Waiting" },
      { id: "inbox-integration", type: "Integration", title: "Reply channel", detail: "Represents future outbound delivery after approval.", status: "Protected" }
    ]
  },
  {
    id: "calendar",
    name: "Calendar Operations Review",
    category: "Operations",
    description: "Inspect the read-only calendar evidence flow and the approval boundary for future scheduling actions.",
    nodes: [
      { id: "calendar-trigger", type: "Trigger", title: "Calendar sync", detail: "Starts from the existing read-only Google Calendar synchronization.", status: "Ready" },
      { id: "calendar-agent", type: "AI Agent", title: "Meeting analysis", detail: "Summarizes upcoming meetings and preparation needs.", status: "Ready" },
      { id: "calendar-condition", type: "Condition", title: "Conflict check", detail: "Flags timing conflicts and missing preparation evidence.", status: "Ready" },
      { id: "calendar-approval", type: "Approval", title: "Schedule change review", detail: "Future create, edit, invite or RSVP actions remain approval-gated and unavailable.", status: "Protected" },
      { id: "calendar-human", type: "Human Task", title: "Owner follow-up", detail: "Assigns preparation or conflict resolution to a human owner.", status: "Waiting" },
      { id: "calendar-integration", type: "Integration", title: "Calendar provider", detail: "Current provider connection remains read-only.", status: "Protected" }
    ]
  },
  {
    id: "brain",
    name: "Company Brain Ingestion",
    category: "Knowledge",
    description: "Inspect a governed document ingestion, review and retrieval preparation pattern.",
    nodes: [
      { id: "brain-trigger", type: "Trigger", title: "Document submitted", detail: "Starts after an authenticated workspace document upload.", status: "Ready" },
      { id: "brain-agent", type: "AI Agent", title: "Extraction & indexing", detail: "Processes text and prepares tenant-scoped retrieval evidence.", status: "Ready" },
      { id: "brain-condition", type: "Condition", title: "Safety validation", detail: "Checks malware, sensitivity and ingestion status.", status: "Ready" },
      { id: "brain-approval", type: "Approval", title: "Restricted-source review", detail: "Requires human judgment for restricted or exceptional material.", status: "Protected" },
      { id: "brain-human", type: "Human Task", title: "Knowledge owner review", detail: "Routes review work to an accountable knowledge owner.", status: "Waiting" },
      { id: "brain-integration", type: "Integration", title: "Retrieval index", detail: "Represents the existing controlled Company Brain index.", status: "Ready" }
    ]
  }
];

function nodeIcon(type: WorkflowNodeType) {
  if (type === "Trigger") return Play;
  if (type === "AI Agent") return DiamondsFour;
  if (type === "Condition") return FlowArrow;
  if (type === "Approval") return ShieldCheck;
  if (type === "Human Task") return Bell;
  return BracketsCurly;
}

function nodeClass(type: WorkflowNodeType) {
  if (type === "Trigger") return "is-trigger";
  if (type === "AI Agent") return "is-agent";
  if (type === "Condition") return "is-condition";
  if (type === "Approval") return "is-approval";
  if (type === "Human Task") return "is-human";
  return "is-integration";
}

function jobTone(status: JobRead["status"]): "success" | "warning" | "danger" | "info" | "neutral" {
  if (status === "completed") return "success";
  if (status === "failed" || status === "cancelled") return "danger";
  if (status === "waiting_approval" || status === "paused") return "warning";
  if (status === "running" || status === "queued" || status === "scheduled") return "info";
  return "neutral";
}

function jobOutcome(job: JobRead): string {
  if (job.error_message) return job.error_message;
  const message = job.result?.message;
  if (typeof message === "string" && message.trim()) return message;
  if (job.status === "completed") return "Completed with auditable runtime evidence.";
  if (job.status === "waiting_approval") return "Waiting for a governed human decision.";
  return `${humanizeAction(job.status)} runtime state.`;
}

export default function WorkflowBuilderPage() {
  const params = useParams<{ workspace: string }>();
  const workspaceSlug = params.workspace ?? "ak-world";
  const { hasPermission } = useAuth();
  const canViewJobs = hasPermission("jobs.view");
  const canViewApprovals = hasPermission("approvals.view");

  const [selectedWorkflow, setSelectedWorkflow] = useState(workflowBlueprints[0].id);
  const [selectedNodeId, setSelectedNodeId] = useState(workflowBlueprints[0].nodes[1].id);
  const [query, setQuery] = useState("");
  const [panelOpen, setPanelOpen] = useState(true);
  const [definitionOpen, setDefinitionOpen] = useState(false);
  const [jobs, setJobs] = useState<JobRead[]>([]);
  const [runtime, setRuntime] = useState<JobRuntimeRead | null>(null);
  const [schedules, setSchedules] = useState<JobScheduleRead[]>([]);
  const [approvals, setApprovals] = useState<ApprovalRead[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const base = `/app/${workspaceSlug}`;
  const apiBase = `/api/backend/api/v1/workspaces/${encodeURIComponent(workspaceSlug)}`;

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);

    try {
      const [jobItems, runtimeSnapshot, scheduleItems, approvalItems] = await Promise.all([
        canViewJobs
          ? apiFetch<JobRead[]>(`${apiBase}/jobs`)
          : Promise.resolve<JobRead[]>([]),
        canViewJobs
          ? apiFetch<JobRuntimeRead>(`${apiBase}/jobs/runtime`)
          : Promise.resolve<JobRuntimeRead | null>(null),
        canViewJobs
          ? apiFetch<JobScheduleRead[]>(`${apiBase}/jobs/schedules`)
          : Promise.resolve<JobScheduleRead[]>([]),
        canViewApprovals
          ? apiFetch<ApprovalRead[]>(`${apiBase}/approvals`)
          : Promise.resolve<ApprovalRead[]>([])
      ]);

      setJobs(jobItems);
      setRuntime(runtimeSnapshot);
      setSchedules(scheduleItems);
      setApprovals(approvalItems);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to load governed runtime evidence.");
    } finally {
      setLoading(false);
    }
  }, [apiBase, canViewApprovals, canViewJobs]);

  useEffect(() => {
    void load();
  }, [load]);

  const visibleWorkflows = useMemo(() => {
    const normalized = query.trim().toLowerCase();
    return workflowBlueprints.filter((workflow) =>
      !normalized
      || `${workflow.name} ${workflow.category} ${workflow.description}`
        .toLowerCase()
        .includes(normalized)
    );
  }, [query]);

  const activeWorkflow =
    workflowBlueprints.find((workflow) => workflow.id === selectedWorkflow)
    ?? workflowBlueprints[0];

  const selectedNode =
    activeWorkflow.nodes.find((node) => node.id === selectedNodeId)
    ?? activeWorkflow.nodes[0];

  const pendingApprovals = approvals.filter((item) => item.status === "pending");
  const activeJobs = jobs.filter((item) =>
    ["waiting_approval", "scheduled", "queued", "running", "paused"].includes(item.status)
  );
  const completedJobs = jobs.filter((item) => item.status === "completed");
  const failedJobs = jobs.filter((item) => item.status === "failed");
  const resolvedRuntimeJobs = completedJobs.length + failedJobs.length;
  const successRate = resolvedRuntimeJobs
    ? Math.round((completedJobs.length / resolvedRuntimeJobs) * 1000) / 10
    : 0;
  const activeWorkers = runtime?.workers.filter((worker) => !worker.is_stale && worker.status !== "offline").length ?? 0;
  const enabledSchedules = schedules.filter((schedule) => schedule.enabled).length;
  const maxAttempts = jobs.length ? Math.max(...jobs.map((job) => job.max_attempts)) : 0;
  const recentJobs = [...jobs]
    .sort((a, b) => Date.parse(b.created_at) - Date.parse(a.created_at))
    .slice(0, 6);

  function chooseWorkflow(workflow: WorkflowBlueprint) {
    setSelectedWorkflow(workflow.id);
    setSelectedNodeId(workflow.nodes[0].id);
    setPanelOpen(true);
  }

  if (loading) {
    return (
      <div className="space-y-5">
        <Skeleton className="h-32" />
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {Array.from({ length: 4 }).map((_, index) => <Skeleton key={index} className="h-32" />)}
        </div>
        <Skeleton className="h-[660px]" />
      </div>
    );
  }

  return (
    <div className="ak-workflow-page">
      <div className="ak-workflow-heading">
        <div>
          <div className="ak-workflow-breadcrumb">
            <span>Home</span>
            <span>/</span>
            <span>AI Workforce</span>
            <span>/</span>
            <strong>Workflow Builder</strong>
          </div>
          <h1>Workflow Builder</h1>
          <p>
            Inspect governed workflow blueprints beside live, tenant-scoped job,
            schedule, worker and approval evidence.
          </p>
        </div>

        <div className="ak-workflow-heading-actions">
          <button
            type="button"
            className="ak-workflow-secondary-action"
            onClick={() => setDefinitionOpen((value) => !value)}
          >
            <BracketsCurly size={16} />
            {definitionOpen ? "Hide Definition" : "View Definition"}
          </button>
          <Link className="ak-workflow-primary-action" href={`${base}/jobs`}>
            <Play size={16} weight="bold" />
            Job / Run Center
          </Link>
        </div>
      </div>

      {error ? (
        <Notice tone="danger" icon={<WarningCircle size={19} />} title="Runtime evidence unavailable">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <span>{error}</span>
            <Button size="sm" variant="secondary" onClick={() => void load()}>Retry</Button>
          </div>
        </Notice>
      ) : null}

      {!canViewJobs || !canViewApprovals ? (
        <Notice tone="warning" icon={<ShieldCheck size={19} />} title="Permission-aware evidence">
          This page only loads evidence allowed by your current role.
          {!canViewJobs ? " Job runtime evidence is hidden." : ""}
          {!canViewApprovals ? " Approval evidence is hidden." : ""}
        </Notice>
      ) : null}

      <div className="ak-workflow-live-notice">
        <div>
          <ShieldCheck size={20} weight="duotone" />
          <span>
            <strong>Governed preview boundary</strong>
            <small>
              Dedicated workflow creation, editing, publishing and execution are not connected.
              Real operational evidence below is read-only and comes from existing Jobs and Approvals APIs.
            </small>
          </span>
        </div>
        <div>
          <Badge tone="info">Live evidence</Badge>
          <Badge tone="warning">Blueprint only</Badge>
        </div>
      </div>

      <div className="ak-workflow-summary">
        <article className="ak-workflow-stat is-purple">
          <span><FlowArrow size={21} weight="duotone" /></span>
          <div>
            <small>Visual blueprints</small>
            <strong>{workflowBlueprints.length}</strong>
            <p>Read-only governed patterns</p>
          </div>
        </article>

        <article className="ak-workflow-stat is-blue">
          <span><Play size={21} weight="duotone" /></span>
          <div>
            <small>Active runtime jobs</small>
            <strong>{canViewJobs ? activeJobs.length : "Restricted"}</strong>
            <p>{canViewJobs ? `${activeWorkers} active workers · live API` : "jobs.view permission required"}</p>
          </div>
        </article>

        <article className="ak-workflow-stat is-green">
          <span><CheckCircle size={21} weight="duotone" /></span>
          <div>
            <small>Job success rate</small>
            <strong>{canViewJobs ? (resolvedRuntimeJobs ? `${successRate}%` : "—") : "Restricted"}</strong>
            <p>{canViewJobs ? `${completedJobs.length} completed · ${failedJobs.length} failed` : "jobs.view permission required"}</p>
          </div>
        </article>

        <article className="ak-workflow-stat is-orange">
          <span><ShieldCheck size={21} weight="duotone" /></span>
          <div>
            <small>Waiting approvals</small>
            <strong>{canViewApprovals ? pendingApprovals.length : "Restricted"}</strong>
            <p>{canViewJobs ? `${enabledSchedules} enabled schedules` : "Schedule evidence restricted"}</p>
          </div>
        </article>
      </div>

      {definitionOpen ? (
        <section className="ak-workflow-definition">
          <div>
            <h2>Safe Preview Definition</h2>
            <p>
              This JSON describes the selected visual blueprint and its current safety boundary.
              It is not a persisted or executable workflow definition.
            </p>
          </div>
          <pre>
            {JSON.stringify(
              {
                workflow: activeWorkflow,
                execution_mode: "preview_only",
                persisted_workflow: false,
                external_actions: false,
                live_evidence: {
                  jobs: canViewJobs,
                  runtime: canViewJobs,
                  schedules: canViewJobs,
                  approvals: canViewApprovals
                },
                approval_gate: "mandatory_for_protected_actions"
              },
              null,
              2
            )}
          </pre>
        </section>
      ) : null}

      <section className="ak-workflow-builder">
        <aside className="ak-workflow-library">
          <div className="ak-workflow-library-head">
            <div>
              <h2>Blueprints</h2>
              <p>Select a pattern to inspect</p>
            </div>
            <span>{visibleWorkflows.length}</span>
          </div>

          <label className="ak-workflow-search">
            <MagnifyingGlass size={16} />
            <input
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Search blueprints"
              aria-label="Search workflow blueprints"
            />
          </label>

          <div className="ak-workflow-list">
            {visibleWorkflows.map((workflow) => (
              <button
                type="button"
                key={workflow.id}
                className={selectedWorkflow === workflow.id ? "is-active" : ""}
                onClick={() => chooseWorkflow(workflow)}
              >
                <div className="ak-workflow-list-top">
                  <Badge tone="warning">Blueprint</Badge>
                  <span>{workflow.category}</span>
                </div>
                <h3>{workflow.name}</h3>
                <div className="ak-workflow-list-meta">
                  <span>{workflow.nodes.length} nodes</span>
                  <span>Read-only</span>
                </div>
              </button>
            ))}
          </div>
        </aside>

        <main className="ak-workflow-canvas-column">
          <div className="ak-workflow-toolbar">
            <div>
              <div className="ak-workflow-title-row">
                <h2>{activeWorkflow.name}</h2>
                <Badge tone="warning">Blueprint</Badge>
              </div>
              <p>{activeWorkflow.description}</p>
            </div>

            <div className="ak-workflow-toolbar-actions">
              <Link className="ak-workflow-control is-secondary" href={`${base}/approvals`}>
                <ShieldCheck size={14} />
                Approvals
              </Link>
              <button
                type="button"
                className="ak-workflow-control is-primary"
                disabled
                title="Dedicated workflow execution is not connected"
              >
                <Play size={14} />
                Run unavailable
              </button>
              <button
                type="button"
                className="ak-workflow-control is-save"
                disabled
                title="Workflow persistence is not connected"
              >
                Save unavailable
              </button>
            </div>
          </div>

          <div className="ak-workflow-paused-banner">
            <Pause size={15} />
            Visual inspection mode. No workflow state changes or external actions can execute here.
          </div>

          <div className="ak-workflow-canvas">
            <div className="ak-workflow-canvas-head">
              <div>
                <h3>Main Flow</h3>
                <p>Select a node to inspect its proposed configuration and governance boundary.</p>
              </div>
              <div>
                <DiamondsFour size={15} />
                {activeWorkflow.nodes.length} nodes · {Math.max(activeWorkflow.nodes.length - 1, 0)} connections
              </div>
            </div>

            <div className="ak-workflow-flowline">
              {activeWorkflow.nodes.map((node, index) => {
                const Icon = nodeIcon(node.type);
                const selected = selectedNode.id === node.id;

                return (
                  <div key={node.id} className="ak-workflow-node-group">
                    <button
                      type="button"
                      className={[
                        "ak-workflow-node",
                        nodeClass(node.type),
                        selected ? "is-selected" : ""
                      ].join(" ")}
                      onClick={() => {
                        setSelectedNodeId(node.id);
                        setPanelOpen(true);
                      }}
                    >
                      <span className="ak-workflow-node-icon">
                        <Icon size={19} weight="duotone" />
                      </span>
                      <span className="ak-workflow-node-type">{node.type}</span>
                      <strong>{node.title}</strong>
                      <span
                        className={[
                          "ak-workflow-node-status",
                          node.status === "Protected"
                            ? "is-protected"
                            : node.status === "Waiting"
                              ? "is-waiting"
                              : "is-ready"
                        ].join(" ")}
                      >
                        {node.status}
                      </span>
                    </button>

                    {index < activeWorkflow.nodes.length - 1 ? (
                      <div className="ak-workflow-connector">
                        <span />
                        <ArrowRight size={14} />
                      </div>
                    ) : null}
                  </div>
                );
              })}
            </div>

            <button
              type="button"
              className="ak-workflow-add-path"
              disabled
              title="Workflow editing will be enabled after a dedicated workflow engine is implemented"
            >
              <Plus size={15} />
              Add path unavailable — workflow engine not connected
            </button>
          </div>

          <section className="ak-workflow-runs">
            <div className="ak-workflow-runs-head">
              <div>
                <h3>Live Job Evidence</h3>
                <p>Recent tenant-scoped runtime records; these are not claimed as workflow executions.</p>
              </div>
              <Link href={`${base}/jobs`}>Open Job / Run Center</Link>
            </div>

            <div className="ak-workflow-table-wrap">
              <table>
                <thead>
                  <tr>
                    {["Job", "Status", "Progress", "Created", "Outcome"].map((heading) => (
                      <th key={heading}>{heading}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {recentJobs.length ? recentJobs.map((job) => (
                    <tr key={job.id}>
                      <td>
                        <strong>{job.name}</strong>
                        <small>{humanizeAction(job.handler_key)}</small>
                      </td>
                      <td><Badge tone={jobTone(job.status)}>{humanizeAction(job.status)}</Badge></td>
                      <td>{job.progress}%</td>
                      <td>{formatRelativeTime(job.created_at)}</td>
                      <td><strong>{jobOutcome(job)}</strong></td>
                    </tr>
                  )) : (
                    <tr>
                      <td colSpan={5}>
                        <div className="ak-workflow-empty-evidence">
                          {canViewJobs
                            ? "No job evidence is available for this workspace."
                            : "Job evidence is restricted for your current role."}
                        </div>
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </section>

          <div className="ak-workflow-statusbar">
            <span>{activeWorkflow.nodes.length} blueprint nodes</span>
            <span>{canViewJobs ? `${jobs.length} live jobs · ${schedules.length} schedules` : "Job and schedule evidence: Restricted"}</span>
            <span>Dedicated workflow engine: Not connected</span>
          </div>
        </main>

        <aside className={["ak-workflow-config", panelOpen ? "is-open" : "is-closed"].join(" ")}>
          <div className="ak-workflow-config-head">
            <div>
              <h2>Node Inspection</h2>
              <p>{selectedNode.type} · preview only</p>
            </div>
            <button type="button" onClick={() => setPanelOpen(false)} aria-label="Close node inspection">
              <X size={16} />
            </button>
          </div>

          <div className="ak-workflow-config-body">
            <label className="ak-workflow-field">
              <span>Node Name</span>
              <Input value={selectedNode.title} readOnly />
            </label>

            <div className="ak-workflow-field">
              <span>Purpose</span>
              <div className="ak-workflow-purpose">{selectedNode.detail}</div>
            </div>

            <div className="ak-workflow-config-grid">
              <article>
                <span>Blueprint status</span>
                <strong>{selectedNode.status}</strong>
              </article>
              <article>
                <span>Live max attempts</span>
                <strong>{maxAttempts || "—"}</strong>
              </article>
            </div>

            <section className="ak-workflow-governance">
              <div className="ak-workflow-config-section-title">
                <ShieldCheck size={17} weight="duotone" />
                <div>
                  <h3>Governance</h3>
                  <p>Execution boundary</p>
                </div>
              </div>

              <div className="ak-workflow-governance-row">
                <span>Audit evidence</span>
                <Badge tone="success">Required</Badge>
              </div>
              <div className="ak-workflow-governance-row">
                <span>Runtime source</span>
                <strong>Job / Run Center</strong>
              </div>
              <div className="ak-workflow-governance-row">
                <span>Human approval</span>
                <Badge tone={selectedNode.type === "Approval" || selectedNode.status === "Protected" ? "warning" : "neutral"}>
                  {selectedNode.type === "Approval" || selectedNode.status === "Protected" ? "Mandatory" : "Inherited"}
                </Badge>
              </div>
            </section>

            <section className="ak-workflow-failure">
              <h3>Safety Handling</h3>
              {[
                [Clock, "Retries follow the controlled job runtime"],
                [Bell, "Owner attention remains visible in Jobs"],
                [ShieldCheck, "Protected actions remain approval-gated"]
              ].map(([Icon, label]) => {
                const ItemIcon = Icon as typeof Clock;
                return (
                  <div key={String(label)}>
                    <ItemIcon size={15} />
                    <span>{String(label)}</span>
                  </div>
                );
              })}
            </section>

            <label className="ak-workflow-test-input">
              <span>Example Input</span>
              <textarea
                rows={4}
                readOnly
                value="Create a concise handover brief from the qualified lead evidence."
              />
            </label>

            <Button className="w-full" disabled>
              Save unavailable — preview only
            </Button>
          </div>
        </aside>
      </section>
    </div>
  );
}
