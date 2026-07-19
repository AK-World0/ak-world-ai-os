"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { useParams } from "next/navigation";
import { ArrowsClockwise } from "@phosphor-icons/react/ArrowsClockwise";
import { Brain } from "@phosphor-icons/react/Brain";
import { Briefcase } from "@phosphor-icons/react/Briefcase";
import { CheckCircle } from "@phosphor-icons/react/CheckCircle";
import { CurrencyDollar } from "@phosphor-icons/react/CurrencyDollar";
import { MagnifyingGlass } from "@phosphor-icons/react/MagnifyingGlass";
import { Pause } from "@phosphor-icons/react/Pause";
import { Play } from "@phosphor-icons/react/Play";
import { Plus } from "@phosphor-icons/react/Plus";
import { Pulse } from "@phosphor-icons/react/Pulse";
import { ShieldCheck } from "@phosphor-icons/react/ShieldCheck";
import { Sparkle } from "@phosphor-icons/react/Sparkle";
import { WarningCircle } from "@phosphor-icons/react/WarningCircle";
import { Badge, Button, Card, CardHeader, Input, Notice, Skeleton } from "@ak-world/ui";
import { useAuth } from "../../../../../../components/auth/auth-provider";
import { apiFetch } from "../../../../../../lib/api-client";
import type { AIEmployeeRead, AgentStatus, OperatingTeamRead } from "../../../../../../lib/api-types";

type AgentFilter = "all" | "active" | "review" | "paused";

const avatarAssets = [
  "/ui-original/dreams/assets/avatar-01-C0dz1640.jpg",
  "/ui-original/dreams/assets/avatar-02-CrDLg8sF.jpg",
  "/ui-original/dreams/assets/avatar-03-CMAwRMpe.jpg",
  "/ui-original/dreams/assets/avatar-04-a9Y1EXhu.jpg",
  "/ui-original/dreams/assets/avatar-05-C9uvGOoI.jpg",
  "/ui-original/dreams/assets/avatar-06-Cr67UvUS.jpg"
];

const departmentOptions = [
  "Executive",
  "Revenue",
  "Marketing",
  "Support",
  "Delivery",
  "Operations",
  "Control",
  "Finance"
];

function statusTone(status: AgentStatus) {
  return status === "working"
    ? "success" as const
    : status === "review"
      ? "warning" as const
      : status === "paused"
        ? "danger" as const
        : "neutral" as const;
}

function humanStatus(status: AgentStatus) {
  return status.charAt(0).toUpperCase() + status.slice(1);
}

function avatarFor(index: number) {
  return avatarAssets[index % avatarAssets.length];
}

export default function AiEmployeesPage() {
  const params = useParams<{ workspace: string }>();
  const workspace = params.workspace ?? "ak-world";
  const { hasPermission, user } = useAuth();
  const canManage = hasPermission("agents.manage");

  const [agents, setAgents] = useState<AIEmployeeRead[]>([]);
  const [operatingTeam, setOperatingTeam] = useState<OperatingTeamRead | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [department, setDepartment] = useState("All");
  const [statusFilter, setStatusFilter] = useState<AgentFilter>("all");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actingId, setActingId] = useState<string | null>(null);
  const [showCreate, setShowCreate] = useState(false);
  const [form, setForm] = useState({
    display_name: "",
    role_title: "",
    department: "Revenue"
  });

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [data, team] = await Promise.all([
        apiFetch<AIEmployeeRead[]>(
          `/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/agents`
        ),
        workspace === "ak-world"
          ? apiFetch<OperatingTeamRead>(
              `/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/agents/operating-team`
            )
          : Promise.resolve(null)
      ]);
      setAgents(data);
      setOperatingTeam(team);
      setSelectedId((current) =>
        current && data.some((item) => item.id === current)
          ? current
          : data[0]?.id ?? null
      );
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to load AI employees.");
    } finally {
      setLoading(false);
    }
  }, [workspace]);

  useEffect(() => {
    void load();
  }, [load]);

  const departments = useMemo(
    () => ["All", ...Array.from(new Set(agents.map((agent) => agent.department))).sort()],
    [agents]
  );

  const filtered = useMemo(() => {
    const normalized = query.trim().toLowerCase();

    return agents.filter((agent) => {
      const matchesQuery = !normalized || [
        agent.display_name,
        agent.role_title,
        agent.department,
        agent.current_work,
        ...agent.skills
      ].join(" ").toLowerCase().includes(normalized);

      const matchesDepartment =
        department === "All" || agent.department === department;

      const matchesStatus =
        statusFilter === "all"
        || (statusFilter === "active" && agent.is_active && ["working", "idle"].includes(agent.status))
        || (statusFilter === "review" && agent.status === "review")
        || (statusFilter === "paused" && agent.status === "paused");

      return matchesQuery && matchesDepartment && matchesStatus;
    });
  }, [agents, department, query, statusFilter]);

  const selected = agents.find((agent) => agent.id === selectedId)
    ?? filtered[0]
    ?? agents[0]
    ?? null;

  const selectedIndex = selected
    ? Math.max(0, agents.findIndex((agent) => agent.id === selected.id))
    : 0;

  const metrics = useMemo(() => {
    const active = agents.filter(
      (agent) => agent.is_active && ["working", "review"].includes(agent.status)
    ).length;
    const tasks = agents.reduce((sum, agent) => sum + agent.tasks_completed, 0);
    const success = agents.length
      ? agents.reduce((sum, agent) => sum + agent.success_rate, 0) / agents.length
      : 0;
    const cost = agents.reduce(
      (sum, agent) => sum + agent.monthly_cost_cents,
      0
    ) / 100;

    return { active, tasks, success, cost };
  }, [agents]);

  async function updateStatus(agent: AIEmployeeRead, status: AgentStatus) {
    if (!canManage) return;

    setActingId(agent.id);
    setError(null);

    try {
      const updated = await apiFetch<AIEmployeeRead>(
        `/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/agents/${agent.id}`,
        {
          method: "PATCH",
          body: JSON.stringify({
            status,
            current_work:
              status === "paused"
                ? "Paused by an authorized human"
                : agent.current_work
          })
        }
      );

      setAgents((current) =>
        current.map((item) => item.id === updated.id ? updated : item)
      );
    } catch (caught) {
      setError(
        caught instanceof Error
          ? caught.message
          : "Unable to update this AI employee."
      );
    } finally {
      setActingId(null);
    }
  }

  async function reconcileOperatingTeam() {
    if (!canManage || workspace !== "ak-world" || !user.is_platform_admin) return;

    setActingId("operating-team");
    setError(null);

    try {
      const team = await apiFetch<OperatingTeamRead>(
        `/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/agents/operating-team/bootstrap`,
        { method: "POST" }
      );
      setOperatingTeam(team);
      await load();
    } catch (caught) {
      setError(
        caught instanceof Error
          ? caught.message
          : "Unable to reconcile the AK World operating team."
      );
    } finally {
      setActingId(null);
    }
  }

  async function createAgent(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();

    if (
      !canManage
      || !form.display_name.trim()
      || !form.role_title.trim()
    ) {
      return;
    }

    setActingId("create");
    setError(null);

    try {
      const keyBase = `${form.department}-${form.display_name}`
        .toLowerCase()
        .replace(/[^a-z0-9]+/g, "-")
        .replace(/^-|-$/g, "");

      const created = await apiFetch<AIEmployeeRead>(
        `/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/agents`,
        {
          method: "POST",
          body: JSON.stringify({
            agent_key: `${keyBase}-${Date.now().toString().slice(-6)}`,
            display_name: form.display_name.trim(),
            role_title: form.role_title.trim(),
            department: form.department,
            status: "idle",
            current_work: "Awaiting first governed assignment",
            skills: ["Planning", "Evidence"],
            autonomy_level: 1,
            permission_codes: ["workspace.view"],
            brain_access: [],
            kpis: { onboarding: "pending" }
          })
        }
      );

      setAgents((current) => [...current, created]);
      setSelectedId(created.id);
      setForm({
        display_name: "",
        role_title: "",
        department: "Revenue"
      });
      setShowCreate(false);
    } catch (caught) {
      setError(
        caught instanceof Error
          ? caught.message
          : "Unable to register this AI employee."
      );
    } finally {
      setActingId(null);
    }
  }

  if (loading) {
    return (
      <div className="ak-agents-loading">
        <Skeleton className="h-24" />
        <div className="ak-agents-loading-metrics">
          {Array.from({ length: 4 }).map((_, index) => (
            <Skeleton key={index} className="h-28" />
          ))}
        </div>
        <Skeleton className="h-[620px]" />
      </div>
    );
  }

  return (
    <div className="ak-agents-page">
      <div className="ak-agents-heading">
        <div>
          <div className="ak-agents-breadcrumb">
            <span>Home</span>
            <span>/</span>
            <strong>All Agents</strong>
          </div>
          <h1>AI Employees</h1>
          <p>
            Create, supervise and measure tenant-scoped AI employees with
            governed permissions and human control.
          </p>
        </div>

        <button
          type="button"
          className="ak-agents-primary-action"
          onClick={() => setShowCreate((value) => !value)}
          disabled={!canManage}
        >
          <Plus size={16} weight="bold" />
          Create Agent
        </button>
      </div>

      {error ? (
        <div className="ak-agents-notice">
          <Notice
            tone="danger"
            icon={<WarningCircle size={19} />}
            title="AI employee operation failed"
          >
            <div className="ak-agents-notice-row">
              <span>{error}</span>
              <Button size="sm" variant="secondary" onClick={() => void load()}>
                Reload
              </Button>
            </div>
          </Notice>
        </div>
      ) : null}

      {!canManage ? (
        <div className="ak-agents-notice">
          <Notice
            tone="warning"
            icon={<ShieldCheck size={19} />}
            title="Read-only permission"
          >
            Your role can view the registry but cannot create or change AI employees.
          </Notice>
        </div>
      ) : null}

      {workspace === "ak-world" && user.is_platform_admin ? (
        <Card>
          <CardHeader
            title="AK World internal operating team"
            description="Five easy-to-understand AI employee roles with real tenant-scoped schedules and internal evidence reviews."
            action={
              <Button
                size="sm"
                variant="secondary"
                onClick={() => void reconcileOperatingTeam()}
                disabled={!canManage || actingId !== null}
              >
                <ArrowsClockwise size={15} />
                {actingId === "operating-team" ? "Reconciling..." : "Reconcile 5-agent team"}
              </Button>
            }
          />
          <div className="grid gap-3 p-5 md:grid-cols-2 xl:grid-cols-5">
            {(operatingTeam?.members ?? []).map((member) => (
              <div key={member.agent_key} className="rounded-[var(--radius-lg)] border border-[var(--border-subtle)] p-4">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <p className="text-sm font-bold">{member.display_name}</p>
                    <p className="mt-1 text-xs text-[var(--text-secondary)]">{member.role_title}</p>
                  </div>
                  <Badge tone={member.schedule_enabled ? "success" : "warning"}>
                    {member.schedule_enabled ? "Scheduled" : "Needs setup"}
                  </Badge>
                </div>
                <p className="mt-3 text-xs text-[var(--text-tertiary)]">{member.department}</p>
              </div>
            ))}
          </div>
          <div className="px-5 pb-5">
            <Notice
              tone={operatingTeam?.configured ? "success" : "warning"}
              icon={<ShieldCheck size={19} />}
              title={operatingTeam?.configured ? "Internal orchestration foundation is active" : "Operating team setup is incomplete"}
            >
              These schedules perform real read-only internal operational reviews using persistent AK World records. External AI reasoning, web research, email sending and other outbound actions remain disabled until approved provider integrations are connected.
            </Notice>
          </div>
        </Card>
      ) : null}

      {showCreate ? (
        <section className="ak-agents-create-card">
          <div className="ak-agents-create-intro">
            <span className="ak-agents-create-icon">
              <Sparkle size={19} weight="fill" />
            </span>
            <div>
              <h2>Build a custom AI agent</h2>
              <p>
                Register a governed AI employee for a specific role and department.
              </p>
            </div>
          </div>

          <form onSubmit={createAgent} className="ak-agents-create-form">
            <label>
              Agent name
              <Input
                value={form.display_name}
                onChange={(event) =>
                  setForm((current) => ({
                    ...current,
                    display_name: event.target.value
                  }))
                }
                placeholder="Example: Sara"
                required
              />
            </label>

            <label>
              Role title
              <Input
                value={form.role_title}
                onChange={(event) =>
                  setForm((current) => ({
                    ...current,
                    role_title: event.target.value
                  }))
                }
                placeholder="Example: Research Agent"
                required
              />
            </label>

            <label>
              Department
              <select
                value={form.department}
                onChange={(event) =>
                  setForm((current) => ({
                    ...current,
                    department: event.target.value
                  }))
                }
              >
                {departmentOptions.map((item) => (
                  <option key={item}>{item}</option>
                ))}
              </select>
            </label>

            <div className="ak-agents-create-actions">
              <button
                type="submit"
                className="ak-agents-form-submit"
                disabled={actingId === "create"}
              >
                {actingId === "create" ? "Registering..." : "Register Agent"}
              </button>
              <button
                type="button"
                className="ak-agents-form-cancel"
                onClick={() => setShowCreate(false)}
              >
                Cancel
              </button>
            </div>
          </form>
        </section>
      ) : null}

      <div className="ak-agents-kpis">
        <article className="ak-agents-kpi is-purple">
          <span><Pulse size={21} weight="duotone" /></span>
          <div>
            <small>Active Agents</small>
            <strong>{metrics.active}</strong>
            <p>Working or under review</p>
          </div>
        </article>

        <article className="ak-agents-kpi is-blue">
          <span><Briefcase size={21} weight="duotone" /></span>
          <div>
            <small>Tasks Completed</small>
            <strong>{metrics.tasks.toLocaleString()}</strong>
            <p>Registry lifetime total</p>
          </div>
        </article>

        <article className="ak-agents-kpi is-green">
          <span><CheckCircle size={21} weight="duotone" /></span>
          <div>
            <small>Success Rate</small>
            <strong>{metrics.success.toFixed(1)}%</strong>
            <p>Average across agents</p>
          </div>
        </article>

        <article className="ak-agents-kpi is-orange">
          <span><CurrencyDollar size={21} weight="duotone" /></span>
          <div>
            <small>Tracked AI Cost</small>
            <strong>${metrics.cost.toFixed(2)}</strong>
            <p>Current monthly registry</p>
          </div>
        </article>
      </div>

      <section className="ak-agents-workspace">
        <div className="ak-agents-toolbar">
          <div className="ak-agents-tabs" role="tablist" aria-label="Agent status filters">
            {([
              ["all", "All"],
              ["active", "Active"],
              ["review", "In Review"],
              ["paused", "Paused"]
            ] as Array<[AgentFilter, string]>).map(([value, label]) => (
              <button
                type="button"
                key={value}
                className={statusFilter === value ? "is-active" : ""}
                onClick={() => setStatusFilter(value)}
              >
                {label}
              </button>
            ))}
          </div>

          <div className="ak-agents-toolbar-controls">
            <label className="ak-agents-search">
              <MagnifyingGlass size={16} />
              <input
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                placeholder="Search Agents"
                aria-label="Search AI agents"
              />
            </label>

            <select
              value={department}
              onChange={(event) => setDepartment(event.target.value)}
              aria-label="Filter agents by department"
            >
              {departments.map((item) => (
                <option key={item}>{item}</option>
              ))}
            </select>
          </div>
        </div>

        <div className="ak-agents-layout">
          <div className="ak-agents-grid">
            {filtered.length ? (
              filtered.map((agent) => {
                const sourceIndex = Math.max(
                  0,
                  agents.findIndex((item) => item.id === agent.id)
                );

                return (
                  <button
                    type="button"
                    key={agent.id}
                    className={`ak-agent-card ${
                      selected?.id === agent.id ? "is-selected" : ""
                    }`}
                    onClick={() => setSelectedId(agent.id)}
                  >
                    <div className="ak-agent-card-top">
                      <div className="ak-agent-card-avatar-wrap">
                        <img
                          src={avatarFor(sourceIndex)}
                          alt=""
                          className="ak-agent-card-avatar"
                        />
                        <span className={`ak-agent-presence is-${agent.status}`} />
                      </div>

                      <span className={`ak-agent-status is-${agent.status}`}>
                        {humanStatus(agent.status)}
                      </span>
                    </div>

                    <div className="ak-agent-card-copy">
                      <h3>{agent.display_name}</h3>
                      <p className="ak-agent-role">{agent.role_title}</p>
                      <p className="ak-agent-work">
                        {agent.current_work || "No current work assigned"}
                      </p>
                    </div>

                    <div className="ak-agent-skills">
                      {agent.skills.slice(0, 3).map((skill) => (
                        <span key={skill}>{skill}</span>
                      ))}
                    </div>

                    <div className="ak-agent-card-metrics">
                      <div>
                        <strong>{agent.tasks_completed}</strong>
                        <span>Tasks</span>
                      </div>
                      <div>
                        <strong>{agent.success_rate}%</strong>
                        <span>Success</span>
                      </div>
                      <div>
                        <strong>L{agent.autonomy_level}</strong>
                        <span>Autonomy</span>
                      </div>
                    </div>

                    <div className="ak-agent-card-footer">
                      <span>{agent.department}</span>
                      <span>${(agent.monthly_cost_cents / 100).toFixed(2)} / mo</span>
                    </div>
                  </button>
                );
              })
            ) : (
              <div className="ak-agents-empty">
                <MagnifyingGlass size={28} />
                <strong>No matching AI employees</strong>
                <p>Adjust the status, department or search filters.</p>
              </div>
            )}
          </div>

          <aside className="ak-agent-detail">
            {selected ? (
              <>
                <div className="ak-agent-detail-profile">
                  <img src={avatarFor(selectedIndex)} alt="" />
                  <div>
                    <div className="ak-agent-detail-name">
                      <h2>{selected.display_name}</h2>
                      <Badge tone={statusTone(selected.status)}>
                        {humanStatus(selected.status)}
                      </Badge>
                    </div>
                    <p>{selected.role_title}</p>
                    <span>{selected.department} Department</span>
                  </div>
                </div>

                <div className="ak-agent-detail-section">
                  <div className="ak-agent-detail-section-title">
                    <Pulse size={16} />
                    <strong>Current Assignment</strong>
                  </div>
                  <p>
                    {selected.current_work || "No active assignment"}
                  </p>
                </div>

                <div className="ak-agent-performance">
                  <div>
                    <span>Performance Analytics</span>
                    <strong>{selected.success_rate}%</strong>
                  </div>
                  <div className="ak-agent-performance-track">
                    <span style={{ width: `${Math.min(100, selected.success_rate)}%` }} />
                  </div>
                  <div className="ak-agent-performance-meta">
                    <span>{selected.tasks_completed} completed tasks</span>
                    <span>Autonomy L{selected.autonomy_level}</span>
                  </div>
                </div>

                <div className="ak-agent-detail-section">
                  <div className="ak-agent-detail-section-title">
                    <Brain size={16} />
                    <strong>Company Brain Access</strong>
                  </div>
                  <div className="ak-agent-detail-tags">
                    {selected.brain_access.length ? (
                      selected.brain_access.map((item) => (
                        <span key={item}>{item}</span>
                      ))
                    ) : (
                      <em>No source access assigned</em>
                    )}
                  </div>
                </div>

                <div className="ak-agent-detail-section">
                  <div className="ak-agent-detail-section-title">
                    <ShieldCheck size={16} />
                    <strong>Permissions</strong>
                  </div>
                  <div className="ak-agent-detail-tags">
                    {selected.permission_codes.length ? (
                      selected.permission_codes.map((item) => (
                        <span key={item}>{item}</span>
                      ))
                    ) : (
                      <em>No permissions assigned</em>
                    )}
                  </div>
                </div>

                <div className="ak-agent-detail-section">
                  <div className="ak-agent-detail-section-title">
                    <Sparkle size={16} />
                    <strong>Tracked KPI Data</strong>
                  </div>
                  <pre>{JSON.stringify(selected.kpis, null, 2)}</pre>
                </div>

                <div className="ak-agent-detail-actions">
                  {selected.status === "paused" ? (
                    <Button
                      size="sm"
                      disabled={!canManage || actingId === selected.id}
                      onClick={() => void updateStatus(selected, "working")}
                    >
                      <Play size={15} />
                      Resume
                    </Button>
                  ) : (
                    <Button
                      size="sm"
                      variant="danger"
                      disabled={!canManage || actingId === selected.id}
                      onClick={() => void updateStatus(selected, "paused")}
                    >
                      <Pause size={15} />
                      Pause
                    </Button>
                  )}

                  <Button
                    size="sm"
                    variant="secondary"
                    disabled={!canManage || actingId === selected.id}
                    onClick={() => void updateStatus(selected, "review")}
                  >
                    <CheckCircle size={15} />
                    Send to Review
                  </Button>
                </div>
              </>
            ) : (
              <div className="ak-agents-empty is-detail">
                <Brain size={30} />
                <strong>No AI employees registered</strong>
                <p>Register the first governed AI employee for this workspace.</p>
              </div>
            )}
          </aside>
        </div>
      </section>
    </div>
  );
}
