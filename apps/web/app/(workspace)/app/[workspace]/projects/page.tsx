"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { useParams } from "next/navigation";
import { ArrowRight } from "@phosphor-icons/react/ArrowRight";
import { Briefcase } from "@phosphor-icons/react/Briefcase";
import { CalendarBlank } from "@phosphor-icons/react/CalendarBlank";
import { CheckCircle } from "@phosphor-icons/react/CheckCircle";
import { Plus } from "@phosphor-icons/react/Plus";
import { Robot } from "@phosphor-icons/react/Robot";
import { User } from "@phosphor-icons/react/User";
import { WarningCircle } from "@phosphor-icons/react/WarningCircle";
import { Badge, Button, Card, CardHeader, EmptyState, Input, Notice, PageHeader, Progress, Skeleton, cn } from "@ak-world/ui";
import { useAuth } from "../../../../../components/auth/auth-provider";
import { apiFetch, formatRelativeTime } from "../../../../../lib/api-client";
import type { ProjectRead, TaskRead, TaskStatus } from "../../../../../lib/api-types";

const selectClass = "h-10 w-full rounded-[var(--radius-md)] border border-[var(--border-subtle)] bg-[var(--surface-card)] px-3 text-sm outline-none focus:border-[var(--ak-brand-500)]";
const columns: Array<{ key: TaskStatus; label: string }> = [
  { key: "todo", label: "To do" },
  { key: "in_progress", label: "In progress" },
  { key: "review", label: "Review" },
  { key: "done", label: "Done" },
  { key: "blocked", label: "Blocked" }
];

function priorityTone(priority: TaskRead["priority"] | ProjectRead["priority"]) {
  return priority === "P1" ? "danger" as const : priority === "P2" ? "warning" as const : priority === "P3" ? "info" as const : "neutral" as const;
}

function nextStatus(status: TaskStatus): TaskStatus {
  if (status === "todo") return "in_progress";
  if (status === "in_progress") return "review";
  if (status === "review") return "done";
  if (status === "blocked") return "todo";
  return "done";
}

export default function ProjectsPage() {
  const params = useParams<{ workspace: string }>();
  const workspace = params.workspace ?? "ak-world";
  const { hasPermission } = useAuth();
  const canManage = hasPermission("projects.manage");
  const [projects, setProjects] = useState<ProjectRead[]>([]);
  const [tasks, setTasks] = useState<TaskRead[]>([]);
  const [selectedProjectId, setSelectedProjectId] = useState<string>("all");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actingId, setActingId] = useState<string | null>(null);
  const [createMode, setCreateMode] = useState<"none" | "project" | "task">("none");
  const [projectForm, setProjectForm] = useState({ name: "", description: "", priority: "P3" as ProjectRead["priority"] });
  const [taskForm, setTaskForm] = useState({ title: "", project_id: "", priority: "P3" as TaskRead["priority"], assignee_type: "agent" as TaskRead["assignee_type"], assignee_id: "" });

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [projectData, taskData] = await Promise.all([
        apiFetch<ProjectRead[]>(`/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/projects`),
        apiFetch<TaskRead[]>(`/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/tasks`)
      ]);
      setProjects(projectData);
      setTasks(taskData);
      setTaskForm((current) => ({ ...current, project_id: current.project_id || projectData[0]?.id || "" }));
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to load projects and tasks.");
    } finally {
      setLoading(false);
    }
  }, [workspace]);

  useEffect(() => { void load(); }, [load]);

  const visibleTasks = useMemo(() => selectedProjectId === "all" ? tasks : tasks.filter((task) => task.project_id === selectedProjectId), [selectedProjectId, tasks]);
  const selectedProject = projects.find((project) => project.id === selectedProjectId) ?? null;
  const counts = useMemo(() => ({
    activeProjects: projects.filter((project) => project.status === "active").length,
    openTasks: tasks.filter((task) => task.status !== "done").length,
    blocked: tasks.filter((task) => task.status === "blocked").length,
    human: tasks.filter((task) => task.assignee_type === "human" && task.status !== "done").length
  }), [projects, tasks]);

  async function createProject(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!canManage || !projectForm.name.trim()) return;
    setActingId("create-project");
    setError(null);
    try {
      const key = `${projectForm.name}-${Date.now().toString().slice(-6)}`.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
      const created = await apiFetch<ProjectRead>(`/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/projects`, {
        method: "POST",
        body: JSON.stringify({
          project_key: key,
          name: projectForm.name.trim(),
          description: projectForm.description.trim(),
          status: "planned",
          priority: projectForm.priority,
          progress: 0,
          owner_type: "human",
          metadata: { created_from: "frontend" }
        })
      });
      setProjects((current) => [created, ...current]);
      setSelectedProjectId(created.id);
      setTaskForm((current) => ({ ...current, project_id: created.id }));
      setProjectForm({ name: "", description: "", priority: "P3" });
      setCreateMode("none");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to create this project.");
    } finally {
      setActingId(null);
    }
  }

  async function createTask(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!canManage || !taskForm.title.trim()) return;
    setActingId("create-task");
    setError(null);
    try {
      const created = await apiFetch<TaskRead>(`/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/tasks`, {
        method: "POST",
        body: JSON.stringify({
          project_id: taskForm.project_id || null,
          title: taskForm.title.trim(),
          status: "todo",
          priority: taskForm.priority,
          assignee_type: taskForm.assignee_type,
          assignee_id: taskForm.assignee_id.trim() || null,
          labels: ["frontend-created"],
          metadata: { external_action: false }
        })
      });
      setTasks((current) => [created, ...current]);
      setTaskForm((current) => ({ ...current, title: "", assignee_id: "" }));
      setCreateMode("none");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to create this task.");
    } finally {
      setActingId(null);
    }
  }

  async function advanceTask(task: TaskRead) {
    if (!canManage || task.status === "done") return;
    setActingId(task.id);
    setError(null);
    try {
      const status = nextStatus(task.status);
      const updated = await apiFetch<TaskRead>(`/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/tasks/${task.id}`, {
        method: "PATCH",
        body: JSON.stringify({ status, progress: status === "in_progress" ? Math.max(task.progress, 25) : status === "review" ? Math.max(task.progress, 80) : status === "done" ? 100 : task.progress })
      });
      setTasks((current) => current.map((item) => item.id === updated.id ? updated : item));
      void load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to update this task.");
    } finally {
      setActingId(null);
    }
  }

  if (loading) return <div className="space-y-6"><Skeleton className="h-28" /><div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">{Array.from({ length: 4 }).map((_, index) => <Skeleton key={index} className="h-36" />)}</div><Skeleton className="h-[620px]" /></div>;

  return (
    <div className="ak-tail-projects space-y-6">
      <PageHeader
        badges={<><Badge tone="brand">Module 19</Badge><Badge tone="success">{projects.length} projects</Badge><Badge>Live API</Badge></>}
        title="Projects & Tasks"
        description="Persistent human + AI work management with tenant-scoped projects, task ownership, priorities, progress, deadlines, handoffs and auditable state changes."
        actions={<div className="flex flex-wrap gap-2"><Button variant="secondary" disabled={!canManage} onClick={() => setCreateMode(createMode === "project" ? "none" : "project")}><Plus size={16} /> New project</Button><Button disabled={!canManage} onClick={() => setCreateMode(createMode === "task" ? "none" : "task")}><Plus size={16} /> New task</Button></div>}
      />

      {error ? <Notice tone="danger" icon={<WarningCircle size={19} />} title="Project operation failed"><div className="flex items-center justify-between gap-3"><span>{error}</span><Button size="sm" variant="secondary" onClick={() => void load()}>Reload</Button></div></Notice> : null}
      {!canManage ? <Notice tone="warning" icon={<WarningCircle size={19} />} title="Read-only permission">Your role can view project work but cannot create or update it.</Notice> : null}

      {createMode === "project" ? <Card className="ak-tail-projects-form"><CardHeader title="Create project" description="Creates a persistent workspace project record." /><form onSubmit={createProject} className="grid gap-4 p-5 md:grid-cols-3"><label className="text-xs font-semibold">Project name<Input className="mt-2" value={projectForm.name} onChange={(event) => setProjectForm((current) => ({ ...current, name: event.target.value }))} required /></label><label className="text-xs font-semibold">Priority<select className={`${selectClass} mt-2`} value={projectForm.priority} onChange={(event) => setProjectForm((current) => ({ ...current, priority: event.target.value as ProjectRead["priority"] }))}>{["P1", "P2", "P3", "P4"].map((item) => <option key={item}>{item}</option>)}</select></label><label className="text-xs font-semibold md:col-span-1">Description<Input className="mt-2" value={projectForm.description} onChange={(event) => setProjectForm((current) => ({ ...current, description: event.target.value }))} /></label><div className="flex gap-2 md:col-span-3"><Button type="submit" disabled={actingId === "create-project"}>{actingId === "create-project" ? "Creating..." : "Create project"}</Button><Button variant="secondary" onClick={() => setCreateMode("none")}>Cancel</Button></div></form></Card> : null}

      {createMode === "task" ? <Card className="ak-tail-projects-form"><CardHeader title="Create task" description="Assign to a human, AI employee or leave unassigned." /><form onSubmit={createTask} className="grid gap-4 p-5 md:grid-cols-2 xl:grid-cols-5"><label className="text-xs font-semibold xl:col-span-2">Task title<Input className="mt-2" value={taskForm.title} onChange={(event) => setTaskForm((current) => ({ ...current, title: event.target.value }))} required /></label><label className="text-xs font-semibold">Project<select className={`${selectClass} mt-2`} value={taskForm.project_id} onChange={(event) => setTaskForm((current) => ({ ...current, project_id: event.target.value }))}><option value="">No project</option>{projects.map((project) => <option key={project.id} value={project.id}>{project.name}</option>)}</select></label><label className="text-xs font-semibold">Assignee type<select className={`${selectClass} mt-2`} value={taskForm.assignee_type} onChange={(event) => setTaskForm((current) => ({ ...current, assignee_type: event.target.value as TaskRead["assignee_type"] }))}>{["agent", "human", "unassigned"].map((item) => <option key={item} value={item}>{item}</option>)}</select></label><label className="text-xs font-semibold">Assignee ID<Input className="mt-2" value={taskForm.assignee_id} onChange={(event) => setTaskForm((current) => ({ ...current, assignee_id: event.target.value }))} placeholder="agent key or user id" /></label><div className="flex gap-2 xl:col-span-5"><Button type="submit" disabled={actingId === "create-task"}>{actingId === "create-task" ? "Creating..." : "Create task"}</Button><Button variant="secondary" onClick={() => setCreateMode("none")}>Cancel</Button></div></form></Card> : null}

      <section className="ak-tail-projects-metrics" aria-label="Projects overview">
        <article><span><Briefcase size={20} weight="duotone" /></span><div><small>Active Projects</small><strong>{counts.activeProjects}</strong><p>Persistent project state</p></div></article>
        <article><span><CheckCircle size={20} weight="duotone" /></span><div><small>Open Tasks</small><strong>{counts.openTasks}</strong><p>{tasks.length} total records</p></div></article>
        <article><span><WarningCircle size={20} weight="duotone" /></span><div><small>Blocked</small><strong>{counts.blocked}</strong><p>Needs intervention</p></div></article>
        <article><span><User size={20} weight="duotone" /></span><div><small>Human Handoffs</small><strong>{counts.human}</strong><p>Open human-owned work</p></div></article>
      </section>

      <div className="ak-tail-projects-layout">
        <Card className="ak-tail-projects-portfolio">
          <CardHeader title="Project portfolio" description="Select a project to filter the task board" action={<Badge tone="info">{projects.length} records</Badge>} />
          <div className="p-4"><button type="button" onClick={() => setSelectedProjectId("all")} className={cn("ak-tail-projects-all mb-3 w-full rounded-[var(--radius-md)] border p-3 text-left text-xs font-semibold", selectedProjectId === "all" ? "border-[var(--ak-brand-500)] bg-[var(--ak-brand-50)]" : "border-[var(--border-subtle)]")}>All workspace tasks</button><div className="space-y-3">{projects.map((project) => <button key={project.id} type="button" onClick={() => setSelectedProjectId(project.id)} className={cn("ak-tail-projects-project w-full rounded-[var(--radius-lg)] border p-4 text-left transition", selectedProjectId === project.id ? "border-[var(--ak-brand-500)] bg-[var(--ak-brand-50)]/60" : "border-[var(--border-subtle)] hover:bg-[var(--surface-muted)]/60")}><div className="flex items-start justify-between gap-3"><div><p className="text-sm font-bold">{project.name}</p><p className="mt-1 text-[11px] text-[var(--text-secondary)]">{project.owner_type}: {project.owner_id ?? "unassigned"}</p></div><Badge tone={priorityTone(project.priority)}>{project.priority}</Badge></div><Progress value={project.progress} label={`${project.completed_task_count}/${project.task_count} tasks done`} className="mt-4" /><div className="mt-3 flex items-center justify-between text-[10px] text-[var(--text-tertiary)]"><span>{project.status}</span><span>{project.due_at ? `Due ${formatRelativeTime(project.due_at)}` : "No deadline"}</span></div></button>)}</div>{!projects.length ? <EmptyState icon={<Briefcase size={30} />} title="No projects yet" description="Create the first persistent workspace project." /> : null}</div>
        </Card>

        <Card className="ak-tail-projects-board">
          <CardHeader title={selectedProject?.name ?? "Workspace task board"} description={selectedProject?.description || "All tenant-scoped tasks across humans and AI employees"} action={<Badge tone="brand">{visibleTasks.length} tasks</Badge>} />
          <div className="ak-tail-projects-kanban ak-scrollbar grid min-w-[1100px] grid-cols-5 gap-3 overflow-x-auto p-4">{columns.map((column) => {
            const items = visibleTasks.filter((task) => task.status === column.key);
            return <section key={column.key} className="ak-tail-projects-column min-h-[440px] rounded-[var(--radius-lg)] bg-[var(--surface-muted)]/60 p-3"><div className="mb-3 flex items-center justify-between"><p className="text-xs font-bold">{column.label}</p><Badge>{items.length}</Badge></div><div className="space-y-3">{items.map((task) => <article key={task.id} className="ak-tail-projects-task-card rounded-[var(--radius-md)] border border-[var(--border-subtle)] bg-[var(--surface-card)] p-3 shadow-sm"><div className="flex items-start justify-between gap-2"><Badge tone={priorityTone(task.priority)}>{task.priority}</Badge><Badge tone={task.assignee_type === "agent" ? "brand" : task.assignee_type === "human" ? "warning" : "neutral"}>{task.assignee_type}</Badge></div><h3 className="mt-3 text-xs font-bold leading-5">{task.title}</h3><p className="mt-2 line-clamp-2 text-[11px] leading-5 text-[var(--text-secondary)]">{task.description || "No description"}</p><Progress value={task.progress} className="mt-3" /><div className="mt-3 flex items-center gap-2 text-[10px] text-[var(--text-tertiary)]">{task.assignee_type === "agent" ? <Robot size={13} /> : <User size={13} />}<span className="truncate">{task.assignee_id ?? "Unassigned"}</span></div>{task.due_at ? <div className="mt-2 flex items-center gap-2 text-[10px] text-[var(--text-tertiary)]"><CalendarBlank size={13} /> {formatRelativeTime(task.due_at)}</div> : null}{task.labels.length ? <div className="mt-3 flex flex-wrap gap-1">{task.labels.slice(0, 3).map((label) => <Badge key={label}>{label}</Badge>)}</div> : null}{task.status !== "done" ? <Button size="sm" variant={task.status === "blocked" ? "secondary" : "ghost"} className="mt-3 w-full" disabled={!canManage || actingId === task.id} onClick={() => void advanceTask(task)}>{task.status === "blocked" ? "Unblock" : "Advance"}<ArrowRight size={14} /></Button> : <div className="mt-3 flex items-center gap-2 text-xs font-semibold text-[var(--success-text)]"><CheckCircle size={15} /> Completed</div>}</article>)}</div></section>;
          })}</div>
        </Card>
      </div>
    </div>
  );
}
