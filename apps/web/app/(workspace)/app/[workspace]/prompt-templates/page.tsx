"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { useParams } from "next/navigation";
import { CheckCircle } from "@phosphor-icons/react/CheckCircle";
import { FileText } from "@phosphor-icons/react/FileText";
import { MagnifyingGlass } from "@phosphor-icons/react/MagnifyingGlass";
import { Plus } from "@phosphor-icons/react/Plus";
import { Sparkle } from "@phosphor-icons/react/Sparkle";
import { WarningCircle } from "@phosphor-icons/react/WarningCircle";
import { X } from "@phosphor-icons/react/X";
import { Badge } from "@ak-world/ui";
import { useAuth } from "../../../../../components/auth/auth-provider";
import { apiFetch, formatRelativeTime } from "../../../../../lib/api-client";
import type { PromptTemplateRead } from "../../../../../lib/api-types";

type Category = "Text" | "Image" | "Video" | "Voice";
type Industry = "Marketing" | "Social Media" | "Technology" | "Service";
type Difficulty = "Beginner" | "Intermediate" | "Advanced";
type SortMode = "Newest" | "Oldest" | "Last Modified";
type AccessTier = "Plan 1+" | "Plan 2+" | "Plan 3+" | "Plan 4+" | "Complete OS";

type EditorDraft = {
  title: string;
  description: string;
  category: Category;
  industry: Industry;
  difficulty: Difficulty;
  variables: string;
  prompt: string;
  access: AccessTier;
};

const emptyDraft: EditorDraft = {
  title: "", description: "", category: "Text", industry: "Marketing",
  difficulty: "Beginner", variables: "", prompt: "", access: "Plan 1+"
};

function difficultyTone(difficulty: string): "success" | "warning" | "danger" {
  if (difficulty === "Beginner") return "success";
  if (difficulty === "Intermediate") return "warning";
  return "danger";
}

function renderPrompt(prompt: string, values: Record<string, string>) {
  return prompt.replace(/\{\{([^}]+)\}\}/g, (_, key: string) => values[key.trim()] || `[${key.trim()}]`);
}

function templateKey(title: string): string {
  const normalized = title.trim().toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "");
  return `${normalized || "prompt"}-${Date.now().toString().slice(-8)}`;
}

export default function PromptTemplatesPage() {
  const params = useParams<{ workspace: string }>();
  const workspace = params.workspace ?? "ak-world";
  const { hasPermission } = useAuth();
  const canView = hasPermission("prompts.view");
  const canManage = hasPermission("prompts.manage");

  const [templates, setTemplates] = useState<PromptTemplateRead[]>([]);
  const [query, setQuery] = useState("");
  const [category, setCategory] = useState<"All" | Category>("All");
  const [industry, setIndustry] = useState<"All" | Industry>("All");
  const [sortMode, setSortMode] = useState<SortMode>("Newest");
  const [editor, setEditor] = useState<"create" | "edit" | null>(null);
  const [editingTemplate, setEditingTemplate] = useState<PromptTemplateRead | null>(null);
  const [draft, setDraft] = useState<EditorDraft>(emptyDraft);
  const [testTemplate, setTestTemplate] = useState<PromptTemplateRead | null>(null);
  const [testValues, setTestValues] = useState<Record<string, string>>({});
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);

  const base = `/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/prompt-templates`;

  const load = useCallback(async () => {
    if (!canView) { setLoading(false); return; }
    setLoading(true);
    setError(null);
    try {
      setTemplates(await apiFetch<PromptTemplateRead[]>(base));
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to load prompt templates.");
    } finally {
      setLoading(false);
    }
  }, [base, canView]);

  useEffect(() => { void load(); }, [load]);

  const visibleTemplates = useMemo(() => {
    const normalized = query.trim().toLowerCase();
    const filtered = templates.filter((template) => {
      const text = `${template.title} ${template.description} ${template.category} ${template.industry} ${template.variables.join(" ")}`.toLowerCase();
      return (!normalized || text.includes(normalized))
        && (category === "All" || template.category === category)
        && (industry === "All" || template.industry === industry);
    });
    return [...filtered].sort((a, b) => {
      const first = new Date(a.updated_at).getTime();
      const second = new Date(b.updated_at).getTime();
      return sortMode === "Oldest" ? first - second : second - first;
    });
  }, [category, industry, query, sortMode, templates]);

  const builtInCount = templates.filter((item) => item.is_builtin).length;
  const customCount = templates.length - builtInCount;

  function openCreate() {
    if (!canManage) return;
    setEditingTemplate(null);
    setDraft(emptyDraft);
    setEditor("create");
  }

  function openEdit(template: PromptTemplateRead) {
    if (!canManage || template.is_builtin) return;
    setEditingTemplate(template);
    setDraft({
      title: template.title,
      description: template.description,
      category: template.category,
      industry: template.industry,
      difficulty: template.difficulty,
      variables: template.variables.join(", "),
      prompt: template.prompt,
      access: template.access_tier
    });
    setEditor("edit");
  }

  async function saveDraft() {
    const title = draft.title.trim();
    const description = draft.description.trim();
    const prompt = draft.prompt.trim();
    const variables = draft.variables.split(",").map((item) => item.trim()).filter(Boolean);
    if (!title || !description || !prompt) { setError("Title, description and prompt are required."); return; }

    setSaving(true);
    setError(null);
    try {
      if (editor === "edit" && editingTemplate) {
        await apiFetch<PromptTemplateRead>(`${base}/${editingTemplate.id}`, {
          method: "PATCH",
          body: JSON.stringify({
            title, description, category: draft.category, industry: draft.industry,
            difficulty: draft.difficulty, variables, prompt, access_tier: draft.access
          })
        });
        setNotice("Custom prompt template updated.");
      } else {
        await apiFetch<PromptTemplateRead>(base, {
          method: "POST",
          body: JSON.stringify({
            template_key: templateKey(title), title, description, category: draft.category,
            industry: draft.industry, difficulty: draft.difficulty, variables, prompt,
            access_tier: draft.access, metadata: { source: "workspace-ui" }
          })
        });
        setNotice("Custom prompt template created.");
      }
      setEditor(null);
      setEditingTemplate(null);
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to save prompt template.");
    } finally {
      setSaving(false);
    }
  }

  async function copyTemplate(template: PromptTemplateRead) {
    try {
      await navigator.clipboard.writeText(template.prompt);
      setNotice(`Copied “${template.title}” prompt.`);
    } catch {
      setError("Clipboard permission was unavailable.");
    }
  }

  async function removeTemplate(template: PromptTemplateRead) {
    if (!canManage || template.is_builtin) return;
    if (!window.confirm(`Delete custom template “${template.title}”?`)) return;
    try {
      await apiFetch<void>(`${base}/${template.id}`, { method: "DELETE" });
      setNotice(`Deleted custom template “${template.title}”.`);
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to delete prompt template.");
    }
  }

  function openTest(template: PromptTemplateRead) {
    setTestTemplate(template);
    setTestValues(Object.fromEntries(template.variables.map((variable) => [variable, ""])));
  }

  function exportTemplates() {
    const blob = new Blob([JSON.stringify(visibleTemplates, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = "ak-world-prompt-templates.json";
    anchor.click();
    URL.revokeObjectURL(url);
    setNotice(`Exported ${visibleTemplates.length} visible templates as JSON.`);
  }

  return (
    <div className="ak-prompts-page">
      <div className="ak-prompts-breadcrumb"><span>Home</span><span>/</span><span>AI Studio</span><span>/</span><strong>Prompt Templates</strong></div>

      <section className="ak-prompts-header">
        <div>
          <Badge tone="brand">Dreams AI Suite</Badge>
          <h1>Prompt Templates</h1>
          <p>Manage a tenant-scoped persistent prompt library. Built-in templates remain protected while authorized users can maintain custom templates.</p>
        </div>
        <div className="ak-prompts-header-actions">
          <button type="button" onClick={exportTemplates} disabled={!templates.length}>Export JSON</button>
          <button type="button" onClick={() => visibleTemplates[0] && openTest(visibleTemplates[0])} disabled={!visibleTemplates.length}>
            <Sparkle size={15} weight="fill" /> Test Prompt
          </button>
        </div>
      </section>

      <section className="ak-prompts-status">
        <article><span className="is-purple"><FileText size={20} weight="duotone" /></span><div><small>Persistent library</small><strong>{loading ? "Loading…" : `${templates.length} templates`}</strong></div></article>
        <article><span className="is-green"><CheckCircle size={20} weight="duotone" /></span><div><small>Built-in / Custom</small><strong>{builtInCount} protected · {customCount} custom</strong></div></article>
        <article><span className="is-orange"><WarningCircle size={20} weight="duotone" /></span><div><small>Live AI execution</small><strong>Deferred to provider phase</strong></div></article>
      </section>

      {notice ? <div className="ak-prompts-notice" role="status"><CheckCircle size={17} weight="fill" /><span>{notice}</span><button type="button" onClick={() => setNotice(null)} aria-label="Dismiss notice"><X size={15} /></button></div> : null}
      {error ? <section className="ak-prompts-boundary"><WarningCircle size={20} weight="duotone" /><div><h2>Prompt Templates notice</h2><p>{error}</p></div></section> : null}

      <section className="ak-prompts-filters" aria-label="Filter prompt templates">
        <select value={category} onChange={(event) => setCategory(event.target.value as "All" | Category)}><option value="All">All Categories</option><option value="Text">Text</option><option value="Image">Image</option><option value="Video">Video</option><option value="Voice">Voice</option></select>
        <select value={industry} onChange={(event) => setIndustry(event.target.value as "All" | Industry)}><option value="All">All Industries</option><option value="Marketing">Marketing</option><option value="Social Media">Social Media</option><option value="Technology">Technology</option><option value="Service">Service</option></select>
        <label><MagnifyingGlass size={16} /><input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search Templates" aria-label="Search prompt templates" /></label>
        <select value={sortMode} onChange={(event) => setSortMode(event.target.value as SortMode)}><option value="Newest">Newest</option><option value="Oldest">Oldest</option><option value="Last Modified">Last Modified</option></select>
      </section>

      <section className="ak-prompts-grid">
        {canManage ? <button type="button" className="ak-prompt-create-card" onClick={openCreate}><span><Plus size={24} /></span><strong>Create Custom Template</strong><small>Stored persistently in this workspace</small><em>Create New</em></button> : null}

        {visibleTemplates.map((template) => (
          <article key={template.id} className="ak-prompt-card">
            <div className="ak-prompt-card-top"><span>{template.category}</span><div><Badge>{template.is_builtin ? "Built-in" : "Custom"}</Badge><Badge tone={difficultyTone(template.difficulty)}>{template.difficulty}</Badge></div></div>
            <h2>{template.title}</h2>
            <p>{template.description}</p>
            <div className="ak-prompt-card-section"><strong>Variables</strong><div>{template.variables.map((variable) => <span key={variable}>{variable}</span>)}</div></div>
            <div className="ak-prompt-card-meta"><span>Updated {formatRelativeTime(template.updated_at)}</span><span>{template.industry}</span><span>{template.access_tier}</span></div>
            <div className="ak-prompt-card-actions">
              {!template.is_builtin && canManage ? <button type="button" onClick={() => openEdit(template)}>Edit</button> : null}
              <button type="button" onClick={() => void copyTemplate(template)}>Copy</button>
              <button type="button" onClick={() => openTest(template)}>Test</button>
              {!template.is_builtin && canManage ? <button type="button" onClick={() => void removeTemplate(template)}>Delete</button> : null}
            </div>
          </article>
        ))}
      </section>

      {!loading && !visibleTemplates.length ? <section className="ak-prompts-empty"><MagnifyingGlass size={28} /><h2>No templates found</h2><p>{canView ? "Change the search, category or industry filter." : "You do not have permission to view prompt templates."}</p></section> : null}

      <section className="ak-prompts-boundary"><WarningCircle size={20} weight="duotone" /><div><h2>Execution boundary</h2><p>Templates are stored persistently with tenant isolation and audit events. Test mode renders variable replacement only. Real model execution will be connected after the approved external AI provider phase.</p></div></section>

      {editor ? (
        <div className="ak-prompts-modal-backdrop">
          <section className="ak-prompts-modal" role="dialog" aria-modal="true">
            <header><div><Badge tone="brand">{editor === "create" ? "New custom template" : "Edit custom template"}</Badge><h2>{editor === "create" ? "Create Prompt Template" : "Edit Prompt Template"}</h2></div><button type="button" onClick={() => setEditor(null)} aria-label="Close editor"><X size={18} /></button></header>
            <main><div className="ak-prompts-form-grid">
              <label className="is-wide"><span>Template name</span><input value={draft.title} onChange={(event) => setDraft({ ...draft, title: event.target.value })} /></label>
              <label className="is-wide"><span>Description</span><input value={draft.description} onChange={(event) => setDraft({ ...draft, description: event.target.value })} /></label>
              <label><span>Category</span><select value={draft.category} onChange={(event) => setDraft({ ...draft, category: event.target.value as Category })}><option>Text</option><option>Image</option><option>Video</option><option>Voice</option></select></label>
              <label><span>Industry</span><select value={draft.industry} onChange={(event) => setDraft({ ...draft, industry: event.target.value as Industry })}><option>Marketing</option><option>Social Media</option><option>Technology</option><option>Service</option></select></label>
              <label><span>Difficulty</span><select value={draft.difficulty} onChange={(event) => setDraft({ ...draft, difficulty: event.target.value as Difficulty })}><option>Beginner</option><option>Intermediate</option><option>Advanced</option></select></label>
              <label><span>Plan access</span><select value={draft.access} onChange={(event) => setDraft({ ...draft, access: event.target.value as AccessTier })}><option>Plan 1+</option><option>Plan 2+</option><option>Plan 3+</option><option>Plan 4+</option><option>Complete OS</option></select></label>
              <label className="is-wide"><span>Variables, comma separated</span><input value={draft.variables} onChange={(event) => setDraft({ ...draft, variables: event.target.value })} placeholder="topic, audience, tone" /></label>
              <label className="is-wide"><span>Prompt</span><textarea rows={6} value={draft.prompt} onChange={(event) => setDraft({ ...draft, prompt: event.target.value })} placeholder="Use variables like {{topic}}" /></label>
            </div></main>
            <footer><button type="button" onClick={() => setEditor(null)}>Cancel</button><button type="button" onClick={() => void saveDraft()} disabled={saving}>{saving ? "Saving…" : "Save Template"}</button></footer>
          </section>
        </div>
      ) : null}

      {testTemplate ? (
        <div className="ak-prompts-modal-backdrop">
          <section className="ak-prompts-modal" role="dialog" aria-modal="true">
            <header><div><Badge tone="brand">Safe test mode</Badge><h2>{testTemplate.title}</h2></div><button type="button" onClick={() => setTestTemplate(null)} aria-label="Close test"><X size={18} /></button></header>
            <main>
              <div className="ak-prompts-test-grid">
                <div><h3>Variables</h3>{testTemplate.variables.map((variable) => <label key={variable}><span>{variable}</span><input value={testValues[variable] ?? ""} onChange={(event) => setTestValues({ ...testValues, [variable]: event.target.value })} placeholder={`Enter ${variable}`} /></label>)}</div>
                <div><h3>Rendered prompt</h3><pre>{renderPrompt(testTemplate.prompt, testValues)}</pre></div>
              </div>
              <div className="ak-prompts-test-notice"><WarningCircle size={18} /><p>No AI provider is called from this test. It only previews variable replacement.</p></div>
            </main>
            <footer><button type="button" onClick={() => setTestTemplate(null)}>Close</button><button type="button" disabled aria-disabled="true">Live AI execution deferred</button></footer>
          </section>
        </div>
      ) : null}
    </div>
  );
}
