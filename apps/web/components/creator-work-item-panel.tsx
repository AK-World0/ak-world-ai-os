"use client";

import { useState } from "react";
import type { FormEvent } from "react";
import { Briefcase } from "@phosphor-icons/react/Briefcase";
import { Plus } from "@phosphor-icons/react/Plus";
import { WarningCircle } from "@phosphor-icons/react/WarningCircle";
import { Badge, Button, Card, CardHeader, Input, Notice } from "@ak-world/ui";
import { apiFetch } from "../lib/api-client";
import type { ProjectRead, TaskRead } from "../lib/api-types";

type CreatorWorkItemPanelProps = {
  workspace: string;
  moduleKey: string;
  moduleLabel: string;
  projects: ProjectRead[];
  canManage: boolean;
  defaultTitle: string;
  defaultDescription: string;
  labels: string[];
  onProjectCreated: (project: ProjectRead) => void;
  onTaskCreated: (task: TaskRead) => void;
};

const selectClass = "h-10 w-full rounded-[var(--radius-md)] border border-[var(--border-subtle)] bg-[var(--surface-card)] px-3 text-sm outline-none focus:border-[var(--ak-brand-500)]";

export function CreatorWorkItemPanel({
  workspace,
  moduleKey,
  moduleLabel,
  projects,
  canManage,
  defaultTitle,
  defaultDescription,
  labels,
  onProjectCreated,
  onTaskCreated
}: CreatorWorkItemPanelProps) {
  const [open, setOpen] = useState(false);
  const [kind, setKind] = useState<"task" | "project">("task");
  const [title, setTitle] = useState(defaultTitle);
  const [description, setDescription] = useState(defaultDescription);
  const [priority, setPriority] = useState<ProjectRead["priority"]>("P3");
  const [projectId, setProjectId] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!canManage || !title.trim()) return;

    setSaving(true);
    setError(null);
    setMessage(null);

    try {
      const apiBase = `/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}`;
      const metadata = {
        created_from: "creator_module",
        creator_module: moduleKey,
        external_action: false
      };

      if (kind === "project") {
        const suffix = Date.now().toString().slice(-8);
        const keyBase = `${moduleKey}-${title}`
          .toLowerCase()
          .replace(/[^a-z0-9]+/g, "-")
          .replace(/^-|-$/g, "")
          .slice(0, 100);
        const created = await apiFetch<ProjectRead>(`${apiBase}/projects`, {
          method: "POST",
          body: JSON.stringify({
            project_key: `${keyBase || moduleKey}-${suffix}`,
            name: title.trim(),
            description: description.trim(),
            status: "planned",
            priority,
            progress: 0,
            owner_type: "human",
            metadata
          })
        });
        onProjectCreated(created);
        setProjectId(created.id);
        setMessage(`${moduleLabel} project created in persistent Projects & Tasks.`);
      } else {
        const created = await apiFetch<TaskRead>(`${apiBase}/tasks`, {
          method: "POST",
          body: JSON.stringify({
            project_id: projectId || null,
            title: title.trim(),
            description: description.trim(),
            status: "todo",
            priority,
            progress: 0,
            assignee_type: "unassigned",
            assignee_id: null,
            labels: Array.from(new Set([...labels, moduleKey, "creator-work-item"])).slice(0, 40),
            dependencies: [],
            metadata
          })
        });
        onTaskCreated(created);
        setMessage(`${moduleLabel} task created in persistent Projects & Tasks.`);
      }

      setOpen(false);
      setTitle(defaultTitle);
      setDescription(defaultDescription);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : `Unable to create ${moduleLabel} work item.`);
    } finally {
      setSaving(false);
    }
  }

  return (
    <Card>
      <CardHeader
        title={`Persistent ${moduleLabel} work`}
        description="Creates a real tenant-scoped Project or Task record. It does not claim to generate, render, publish or deploy creator output."
        action={<Badge tone="success">Live Projects API</Badge>}
      />
      <div className="space-y-4 p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2 text-sm text-[var(--text-secondary)]">
            <Briefcase size={18} />
            <span>Use existing governed Projects & Tasks persistence for delivery planning.</span>
          </div>
          <Button
            variant="secondary"
            disabled={!canManage}
            onClick={() => {
              setOpen((value) => !value);
              setError(null);
              setMessage(null);
            }}
          >
            <Plus size={16} /> {open ? "Close" : `Create ${moduleLabel} work`}
          </Button>
        </div>

        {!canManage ? (
          <Notice tone="warning" icon={<WarningCircle size={18} />} title="Creation permission required">
            Your role needs projects.manage to create persistent work from this module.
          </Notice>
        ) : null}

        {message ? <Notice tone="info" title="Persistent work item created">{message}</Notice> : null}
        {error ? <Notice tone="danger" icon={<WarningCircle size={18} />} title="Work item creation failed">{error}</Notice> : null}

        {open ? (
          <form onSubmit={submit} className="grid gap-4 rounded-[var(--radius-lg)] border border-[var(--border-subtle)] bg-[var(--surface-muted)]/40 p-4 md:grid-cols-2 xl:grid-cols-4">
            <label className="text-xs font-semibold">
              Record type
              <select className={`${selectClass} mt-2`} value={kind} onChange={(event) => setKind(event.target.value as "task" | "project")}>
                <option value="task">Task</option>
                <option value="project">Project</option>
              </select>
            </label>

            <label className="text-xs font-semibold xl:col-span-2">
              {kind === "project" ? "Project name" : "Task title"}
              <Input className="mt-2" value={title} onChange={(event) => setTitle(event.target.value)} required />
            </label>

            <label className="text-xs font-semibold">
              Priority
              <select className={`${selectClass} mt-2`} value={priority} onChange={(event) => setPriority(event.target.value as ProjectRead["priority"])}>
                {(["P1", "P2", "P3", "P4"] as const).map((item) => <option key={item} value={item}>{item}</option>)}
              </select>
            </label>

            {kind === "task" ? (
              <label className="text-xs font-semibold md:col-span-2">
                Project
                <select className={`${selectClass} mt-2`} value={projectId} onChange={(event) => setProjectId(event.target.value)}>
                  <option value="">No project</option>
                  {projects.map((project) => <option key={project.id} value={project.id}>{project.name}</option>)}
                </select>
              </label>
            ) : null}

            <label className="text-xs font-semibold md:col-span-2 xl:col-span-4">
              Description
              <Input className="mt-2" value={description} onChange={(event) => setDescription(event.target.value)} />
            </label>

            <div className="flex flex-wrap gap-2 md:col-span-2 xl:col-span-4">
              <Button type="submit" disabled={saving || !title.trim()}>{saving ? "Creating..." : `Create ${kind}`}</Button>
              <Button type="button" variant="secondary" onClick={() => setOpen(false)}>Cancel</Button>
            </div>
          </form>
        ) : null}
      </div>
    </Card>
  );
}
