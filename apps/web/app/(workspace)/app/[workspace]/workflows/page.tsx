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
import { Badge, Button, Input } from "@ak-world/ui";

type WorkflowNode = {
  id: string;
  type:
    | "Trigger"
    | "AI Agent"
    | "Condition"
    | "Approval"
    | "Human Task"
    | "Integration";
  title: string;
  detail: string;
  status: "Ready" | "Running" | "Waiting" | "Protected";
};

type WorkflowDefinition = {
  id: string;
  name: string;
  category: string;
  status: "Active" | "Draft";
  runs: number;
  success: string;
  lastRun: string;
};

const workflows: WorkflowDefinition[] = [
  {
    id: "lead",
    name: "Qualified Lead → Human Handover",
    category: "Revenue",
    status: "Active",
    runs: 128,
    success: "96.1%",
    lastRun: "12 min ago"
  },
  {
    id: "campaign",
    name: "Content Brief → QA → Approval → Publish",
    category: "Marketing",
    status: "Active",
    runs: 47,
    success: "93.6%",
    lastRun: "2h ago"
  },
  {
    id: "support",
    name: "Customer Message → Intent → AI Reply / Human",
    category: "Support",
    status: "Active",
    runs: 284,
    success: "97.4%",
    lastRun: "8 min ago"
  },
  {
    id: "delivery",
    name: "Website Build → QA → Staging → Approval",
    category: "Delivery",
    status: "Draft",
    runs: 9,
    success: "88.9%",
    lastRun: "Yesterday"
  }
];

const baseNodes: WorkflowNode[] = [
  {
    id: "trigger",
    type: "Trigger",
    title: "Lead qualified",
    detail: "Starts when qualification score is 80 or higher.",
    status: "Ready"
  },
  {
    id: "agent",
    type: "AI Agent",
    title: "Prepare handover brief",
    detail:
      "Sales agent summarizes evidence, need, budget signal and next-best action.",
    status: "Ready"
  },
  {
    id: "condition",
    type: "Condition",
    title: "High-value opportunity?",
    detail:
      "Checks expected value, urgency and confidence before routing.",
    status: "Ready"
  },
  {
    id: "approval",
    type: "Approval",
    title: "Owner approval",
    detail:
      "Sensitive or high-value outreach cannot proceed without owner approval.",
    status: "Protected"
  },
  {
    id: "human",
    type: "Human Task",
    title: "Negotiate with prospect",
    detail:
      "Assigns a concise brief, deadline and contact context to the owner.",
    status: "Waiting"
  },
  {
    id: "integration",
    type: "Integration",
    title: "Update CRM",
    detail:
      "Writes handover status and next follow-up date to the CRM record.",
    status: "Ready"
  }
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

function nodeClass(type: WorkflowNode["type"]) {
  if (type === "Trigger") return "is-trigger";
  if (type === "AI Agent") return "is-agent";
  if (type === "Condition") return "is-condition";
  if (type === "Approval") return "is-approval";
  if (type === "Human Task") return "is-human";
  return "is-integration";
}

export default function WorkflowBuilderPage() {
  const [selectedWorkflow, setSelectedWorkflow] = useState("lead");
  const [selectedNode, setSelectedNode] = useState<WorkflowNode>(baseNodes[1]);
  const [query, setQuery] = useState("");
  const [running, setRunning] = useState(false);
  const [paused, setPaused] = useState(false);
  const [panelOpen, setPanelOpen] = useState(true);
  const [definitionOpen, setDefinitionOpen] = useState(false);
  const [savedAt, setSavedAt] = useState("2 minutes ago");

  const visibleWorkflows = useMemo(() => {
    const normalized = query.trim().toLowerCase();

    return workflows.filter(
      (workflow) =>
        !normalized
        || `${workflow.name} ${workflow.category}`
          .toLowerCase()
          .includes(normalized)
    );
  }, [query]);

  const activeWorkflow =
    workflows.find((workflow) => workflow.id === selectedWorkflow)
    ?? workflows[0];

  const activeCount = workflows.filter(
    (workflow) => workflow.status === "Active"
  ).length;

  return (
    <div className="ak-workflow-page">
      <div className="ak-workflow-heading">
        <div>
          <div className="ak-workflow-breadcrumb">
            <span>Home</span>
            <span>/</span>
            <span>AI Agents</span>
            <span>/</span>
            <strong>Workflow Builder</strong>
          </div>
          <h1>Workflow Builder</h1>
          <p>
            Design governed flows that connect triggers, AI employees,
            conditions, approvals, human tasks and business integrations.
          </p>
        </div>

        <div className="ak-workflow-heading-actions">
          <button
            type="button"
            className="ak-workflow-secondary-action"
            onClick={() => setDefinitionOpen((value) => !value)}
          >
            <BracketsCurly size={16} />
            View Definition
          </button>
          <button
            type="button"
            className="ak-workflow-primary-action"
            onClick={() => setSavedAt("just now")}
          >
            <Plus size={16} weight="bold" />
            New Workflow
          </button>
        </div>
      </div>

      <div className="ak-workflow-summary">
        <article className="ak-workflow-stat is-purple">
          <span><FlowArrow size={21} weight="duotone" /></span>
          <div>
            <small>Active Workflows</small>
            <strong>{activeCount}</strong>
            <p>Across 4 departments</p>
          </div>
        </article>

        <article className="ak-workflow-stat is-blue">
          <span><Play size={21} weight="duotone" /></span>
          <div>
            <small>Runs Today</small>
            <strong>184</strong>
            <p>Mock registry snapshot</p>
          </div>
        </article>

        <article className="ak-workflow-stat is-green">
          <span><CheckCircle size={21} weight="duotone" /></span>
          <div>
            <small>Success Rate</small>
            <strong>96.4%</strong>
            <p>Across active workflows</p>
          </div>
        </article>

        <article className="ak-workflow-stat is-orange">
          <span><ShieldCheck size={21} weight="duotone" /></span>
          <div>
            <small>Waiting Approvals</small>
            <strong>4</strong>
            <p>1 high priority</p>
          </div>
        </article>
      </div>

      {definitionOpen ? (
        <section className="ak-workflow-definition">
          <div>
            <h2>Safe Preview Definition</h2>
            <p>
              This module is currently a visual workflow foundation. Test runs
              are simulated and no external business action is executed.
            </p>
          </div>
          <pre>
            {JSON.stringify(
              {
                workflow: activeWorkflow,
                nodes: baseNodes,
                execution_mode: "mock_only",
                external_actions: false,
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
              <h2>Workflows</h2>
              <p>Choose a flow to inspect</p>
            </div>
            <span>{visibleWorkflows.length}</span>
          </div>

          <label className="ak-workflow-search">
            <MagnifyingGlass size={16} />
            <input
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Search workflows"
              aria-label="Search workflows"
            />
          </label>

          <div className="ak-workflow-list">
            {visibleWorkflows.map((workflow) => (
              <button
                type="button"
                key={workflow.id}
                className={
                  selectedWorkflow === workflow.id ? "is-active" : ""
                }
                onClick={() => setSelectedWorkflow(workflow.id)}
              >
                <div className="ak-workflow-list-top">
                  <Badge
                    tone={
                      workflow.status === "Active" ? "success" : "neutral"
                    }
                  >
                    {workflow.status}
                  </Badge>
                  <span>{workflow.category}</span>
                </div>

                <h3>{workflow.name}</h3>

                <div className="ak-workflow-list-meta">
                  <span>{workflow.runs} runs</span>
                  <span>{workflow.success}</span>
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
                <Badge
                  tone={
                    activeWorkflow.status === "Active" ? "success" : "neutral"
                  }
                >
                  {activeWorkflow.status}
                </Badge>
              </div>
              <p>
                Last run {activeWorkflow.lastRun} · {activeWorkflow.success} success
              </p>
            </div>

            <div className="ak-workflow-toolbar-actions">
              <button
                type="button"
                className="ak-workflow-control is-secondary"
                onClick={() => setPaused((value) => !value)}
              >
                {paused ? <Play size={14} /> : <Pause size={14} />}
                {paused ? "Resume" : "Pause"}
              </button>

              <button
                type="button"
                className="ak-workflow-control is-primary"
                onClick={() => setRunning((value) => !value)}
                disabled={paused}
              >
                {running ? <Pause size={14} /> : <Play size={14} />}
                {running ? "Stop Test" : "Run"}
              </button>

              <button
                type="button"
                className="ak-workflow-control is-save"
                onClick={() => setSavedAt("just now")}
              >
                Save
              </button>
            </div>
          </div>

          {running ? (
            <div className="ak-workflow-running-banner">
              <span />
              Mock test run in progress. No external actions will execute.
            </div>
          ) : null}

          {paused ? (
            <div className="ak-workflow-paused-banner">
              <Pause size={15} />
              Visual workflow paused. Mock run controls are disabled.
            </div>
          ) : null}

          <div className="ak-workflow-canvas">
            <div className="ak-workflow-canvas-head">
              <div>
                <h3>Main Flow</h3>
                <p>Click any node to inspect its configuration.</p>
              </div>

              <div>
                <DiamondsFour size={15} />
                6 nodes · 5 connections
              </div>
            </div>

            <div className="ak-workflow-flowline">
              {baseNodes.map((node, index) => {
                const Icon = nodeIcon(node.type);
                const selected = selectedNode.id === node.id;
                const activeRun = running && index === 1;

                return (
                  <div key={node.id} className="ak-workflow-node-group">
                    <button
                      type="button"
                      className={[
                        "ak-workflow-node",
                        nodeClass(node.type),
                        selected ? "is-selected" : "",
                        activeRun ? "is-running" : ""
                      ].join(" ")}
                      onClick={() => {
                        setSelectedNode(node);
                        setPanelOpen(true);
                      }}
                    >
                      {activeRun ? (
                        <span className="ak-workflow-node-pulse" />
                      ) : null}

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

                    {index < baseNodes.length - 1 ? (
                      <div className="ak-workflow-connector">
                        <span />
                        <ArrowRight size={14} />
                      </div>
                    ) : null}
                  </div>
                );
              })}
            </div>

            <button type="button" className="ak-workflow-add-path">
              <Plus size={15} />
              Add branch, delay, integration or escalation path
            </button>
          </div>

          <section className="ak-workflow-runs">
            <div className="ak-workflow-runs-head">
              <div>
                <h3>Recent Runs</h3>
                <p>Execution history and evidence summary</p>
              </div>
              <button type="button">Open All Runs</button>
            </div>

            <div className="ak-workflow-table-wrap">
              <table>
                <thead>
                  <tr>
                    {["Run", "Status", "Duration", "Started", "Outcome"].map(
                      (heading) => (
                        <th key={heading}>{heading}</th>
                      )
                    )}
                  </tr>
                </thead>
                <tbody>
                  {runHistory.map(
                    ([run, status, duration, started, outcome]) => (
                      <tr key={run}>
                        <td><strong>{run}</strong></td>
                        <td>
                          <Badge
                            tone={status === "Success" ? "success" : "warning"}
                          >
                            {status}
                          </Badge>
                        </td>
                        <td>{duration}</td>
                        <td>{started}</td>
                        <td><strong>{outcome}</strong></td>
                      </tr>
                    )
                  )}
                </tbody>
              </table>
            </div>
          </section>

          <div className="ak-workflow-statusbar">
            <span>6 nodes, 5 connections</span>
            <span>Last saved: {savedAt}</span>
            <span>Execution mode: Mock only</span>
          </div>
        </main>

        <aside
          className={[
            "ak-workflow-config",
            panelOpen ? "is-open" : "is-closed"
          ].join(" ")}
        >
          <div className="ak-workflow-config-head">
            <div>
              <h2>Node Configuration</h2>
              <p>{selectedNode.type}</p>
            </div>
            <button
              type="button"
              onClick={() => setPanelOpen(false)}
              aria-label="Close node configuration"
            >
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
              <div className="ak-workflow-purpose">
                {selectedNode.detail}
              </div>
            </div>

            <div className="ak-workflow-config-grid">
              <article>
                <span>Status</span>
                <strong>{selectedNode.status}</strong>
              </article>
              <article>
                <span>Retries</span>
                <strong>2 max</strong>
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
                <span>Cost limit</span>
                <strong>$2.00 / run</strong>
              </div>
              <div className="ak-workflow-governance-row">
                <span>Human approval</span>
                <Badge
                  tone={
                    selectedNode.type === "Approval" ? "warning" : "neutral"
                  }
                >
                  {selectedNode.type === "Approval" ? "Mandatory" : "Inherited"}
                </Badge>
              </div>
            </section>

            <section className="ak-workflow-failure">
              <h3>Failure Handling</h3>

              {[
                [Clock, "Retry twice with backoff"],
                [Bell, "Alert department manager"],
                [ShieldCheck, "Escalate protected actions"]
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
              <span>Test Input</span>
              <textarea
                rows={4}
                defaultValue="Create a concise handover brief from the qualified lead evidence."
              />
            </label>

            <Button
              className="w-full"
              onClick={() => setSavedAt("just now")}
            >
              Save Node Configuration
            </Button>
          </div>
        </aside>
      </section>
    </div>
  );
}
