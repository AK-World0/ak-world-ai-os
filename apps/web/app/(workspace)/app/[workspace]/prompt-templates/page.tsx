"use client";

import { useMemo, useState } from "react";
import { CheckCircle } from "@phosphor-icons/react/CheckCircle";
import { FileText } from "@phosphor-icons/react/FileText";
import { MagnifyingGlass } from "@phosphor-icons/react/MagnifyingGlass";
import { Plus } from "@phosphor-icons/react/Plus";
import { Sparkle } from "@phosphor-icons/react/Sparkle";
import { WarningCircle } from "@phosphor-icons/react/WarningCircle";
import { X } from "@phosphor-icons/react/X";
import { Badge } from "@ak-world/ui";
import { useAuth } from "../../../../../components/auth/auth-provider";

type Category = "Text" | "Image" | "Video" | "Voice";
type Industry = "Marketing" | "Social Media" | "Technology" | "Service";
type Difficulty = "Beginner" | "Intermediate" | "Advanced";
type SortMode = "Newest" | "Oldest" | "Recently Created" | "Last Modified";
type AccessTier = "Plan 1+" | "Plan 2+" | "Plan 3+" | "Plan 4+" | "Complete OS";

type PromptTemplate = {
  id: string;
  title: string;
  description: string;
  category: Category;
  industry: Industry;
  difficulty: Difficulty;
  variables: string[];
  prompt: string;
  updatedMinutes: number;
  access: AccessTier;
};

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

const initialTemplates: PromptTemplate[] = [
  {
    id: "seo-blog",
    title: "SEO Blog Post Writer",
    description: "Generate structured, search-aware blog drafts from approved topics and evidence.",
    category: "Text",
    industry: "Marketing",
    difficulty: "Intermediate",
    variables: ["topic", "target_keywords", "audience"],
    prompt: "Write an SEO blog post about {{topic}} for {{audience}} using {{target_keywords}}. Do not invent claims.",
    updatedMinutes: 20,
    access: "Plan 2+"
  },
  {
    id: "social-visual",
    title: "Social Media Visual Content",
    description: "Prepare brand-aligned visual direction and production prompts for social campaigns.",
    category: "Image",
    industry: "Social Media",
    difficulty: "Beginner",
    variables: ["platform", "brand_colors", "campaign_theme"],
    prompt: "Create a visual brief for {{platform}} using {{brand_colors}} and the campaign theme {{campaign_theme}}.",
    updatedMinutes: 30,
    access: "Plan 2+"
  },
  {
    id: "product-demo",
    title: "Product Demo Video Generator",
    description: "Create a concise demo-video script and shot plan from verified product information.",
    category: "Video",
    industry: "Technology",
    difficulty: "Intermediate",
    variables: ["product_name", "key_features", "video_length"],
    prompt: "Build a {{video_length}} demo script for {{product_name}} covering {{key_features}} with accurate claims only.",
    updatedMinutes: 60,
    access: "Plan 3+"
  },
  {
    id: "sound-effects",
    title: "Interface Sound Effects Brief",
    description: "Define clean sound-effect requirements for app interactions and system notifications.",
    category: "Voice",
    industry: "Technology",
    difficulty: "Advanced",
    variables: ["interaction", "duration", "tone"],
    prompt: "Prepare a sound-effect brief for {{interaction}}, duration {{duration}}, with a {{tone}} tone.",
    updatedMinutes: 95,
    access: "Plan 4+"
  },
  {
    id: "ivr-response",
    title: "Customer Support Voice Response",
    description: "Write natural voice-response scripts for IVR and governed support automation.",
    category: "Voice",
    industry: "Service",
    difficulty: "Beginner",
    variables: ["business_name", "request_type", "next_step"],
    prompt: "Write a friendly IVR response for {{business_name}} about {{request_type}} and clearly state {{next_step}}.",
    updatedMinutes: 125,
    access: "Plan 2+"
  },
  {
    id: "press-release",
    title: "Product Launch Press Release",
    description: "Prepare a professional press-release draft with verified facts and review boundaries.",
    category: "Text",
    industry: "Marketing",
    difficulty: "Advanced",
    variables: ["product", "audience", "approved_facts"],
    prompt: "Draft a press release for {{product}} aimed at {{audience}} using only {{approved_facts}}.",
    updatedMinutes: 180,
    access: "Plan 3+"
  }
];

const emptyDraft: EditorDraft = {
  title: "",
  description: "",
  category: "Text",
  industry: "Marketing",
  difficulty: "Beginner",
  variables: "",
  prompt: "",
  access: "Plan 1+"
};

function formatUpdated(minutes: number) {
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.floor(minutes / 60);
  return `${hours}h ago`;
}

function difficultyTone(difficulty: Difficulty): "success" | "warning" | "danger" {
  if (difficulty === "Beginner") return "success";
  if (difficulty === "Intermediate") return "warning";
  return "danger";
}

function renderPrompt(prompt: string, values: Record<string, string>) {
  return prompt.replace(/\{\{([^}]+)\}\}/g, (_, key: string) => {
    const normalized = key.trim();
    return values[normalized] || `[${normalized}]`;
  });
}

export default function PromptTemplatesPage() {
  const { hasPermission } = useAuth();
  const canExecute = hasPermission("ai.execute");

  const [templates, setTemplates] = useState(initialTemplates);
  const [query, setQuery] = useState("");
  const [category, setCategory] = useState<"All" | Category>("All");
  const [industry, setIndustry] = useState<"All" | Industry>("All");
  const [sortMode, setSortMode] = useState<SortMode>("Newest");
  const [editor, setEditor] = useState<"create" | "edit" | null>(null);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [draft, setDraft] = useState<EditorDraft>(emptyDraft);
  const [testTemplate, setTestTemplate] = useState<PromptTemplate | null>(null);
  const [testValues, setTestValues] = useState<Record<string, string>>({});
  const [notice, setNotice] = useState<string | null>(null);

  const visibleTemplates = useMemo(() => {
    const normalized = query.trim().toLowerCase();
    const filtered = templates.filter((template) => {
      const matchesQuery =
        !normalized ||
        `${template.title} ${template.description} ${template.category} ${template.industry} ${template.variables.join(" ")}`
          .toLowerCase()
          .includes(normalized);
      const matchesCategory = category === "All" || template.category === category;
      const matchesIndustry = industry === "All" || template.industry === industry;
      return matchesQuery && matchesCategory && matchesIndustry;
    });

    return [...filtered].sort((a, b) => {
      if (sortMode === "Oldest") return b.updatedMinutes - a.updatedMinutes;
      if (sortMode === "Recently Created") return a.id.localeCompare(b.id);
      if (sortMode === "Last Modified") return a.updatedMinutes - b.updatedMinutes;
      return a.updatedMinutes - b.updatedMinutes;
    });
  }, [category, industry, query, sortMode, templates]);

  function openCreate() {
    setEditingId(null);
    setDraft(emptyDraft);
    setEditor("create");
  }

  function openEdit(template: PromptTemplate) {
    setEditingId(template.id);
    setDraft({
      title: template.title,
      description: template.description,
      category: template.category,
      industry: template.industry,
      difficulty: template.difficulty,
      variables: template.variables.join(", "),
      prompt: template.prompt,
      access: template.access
    });
    setEditor("edit");
  }

  function saveDraft() {
    const title = draft.title.trim();
    const description = draft.description.trim();
    const prompt = draft.prompt.trim();
    const variables = draft.variables
      .split(",")
      .map((item) => item.trim())
      .filter(Boolean);

    if (!title || !description || !prompt) {
      setNotice("Title, description and prompt are required.");
      return;
    }

    if (editor === "edit" && editingId) {
      setTemplates((current) =>
        current.map((template) =>
          template.id === editingId
            ? {
                ...template,
                ...draft,
                title,
                description,
                prompt,
                variables,
                updatedMinutes: 0
              }
            : template
        )
      );
      setNotice("Template updated in this browser session.");
    } else {
      setTemplates((current) => [
        {
          id: `local-${Date.now()}`,
          ...draft,
          title,
          description,
          prompt,
          variables,
          updatedMinutes: 0
        },
        ...current
      ]);
      setNotice("Template created in this browser session.");
    }

    setEditor(null);
    setEditingId(null);
  }

  async function copyTemplate(template: PromptTemplate) {
    try {
      await navigator.clipboard.writeText(template.prompt);
      setNotice(`Copied “${template.title}” prompt.`);
    } catch {
      setNotice("Clipboard permission was unavailable.");
    }
  }

  function removeTemplate(template: PromptTemplate) {
    setTemplates((current) => current.filter((item) => item.id !== template.id));
    setNotice(`Removed “${template.title}” from this browser session.`);
  }

  function openTest(template: PromptTemplate) {
    setTestTemplate(template);
    setTestValues(Object.fromEntries(template.variables.map((variable) => [variable, ""])));
  }

  function exportTemplates() {
    const payload = JSON.stringify(visibleTemplates, null, 2);
    const blob = new Blob([payload], { type: "application/json" });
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
      <div className="ak-prompts-breadcrumb">
        <span>Home</span><span>/</span><span>AI Studio</span><span>/</span><strong>Prompt Templates</strong>
      </div>

      <section className="ak-prompts-header">
        <div>
          <Badge tone="brand">Dreams AI Suite</Badge>
          <h1>Prompt Templates</h1>
          <p>
            Build a reusable prompt library for governed AI work without mixing
            prompt operations into CRM, finance or other TailAdmin modules.
          </p>
        </div>
        <div className="ak-prompts-header-actions">
          <button type="button" onClick={exportTemplates}>Export JSON</button>
          <button type="button" onClick={() => openTest(visibleTemplates[0] ?? templates[0])}>
            <Sparkle size={15} weight="fill" /> Test Prompts
          </button>
        </div>
      </section>

      <section className="ak-prompts-status">
        <article>
          <span className="is-purple"><FileText size={20} weight="duotone" /></span>
          <div><small>Template library</small><strong>{templates.length} templates</strong></div>
        </article>
        <article>
          <span className="is-green"><CheckCircle size={20} weight="duotone" /></span>
          <div><small>AI permission</small><strong>{canExecute ? "Execution permission available" : "Preview only"}</strong></div>
        </article>
        <article>
          <span className="is-orange"><WarningCircle size={20} weight="duotone" /></span>
          <div><small>Persistence</small><strong>Session-only until backend phase</strong></div>
        </article>
      </section>

      <section className="ak-prompts-filters" aria-label="Filter prompt templates">
        <select value={category} onChange={(event) => setCategory(event.target.value as "All" | Category)}>
          <option value="All">All Categories</option>
          <option value="Text">Text</option>
          <option value="Image">Image</option>
          <option value="Video">Video</option>
          <option value="Voice">Voice</option>
        </select>

        <select value={industry} onChange={(event) => setIndustry(event.target.value as "All" | Industry)}>
          <option value="All">All Industries</option>
          <option value="Marketing">Marketing</option>
          <option value="Social Media">Social Media</option>
          <option value="Technology">Technology</option>
          <option value="Service">Service</option>
        </select>

        <label>
          <MagnifyingGlass size={16} />
          <input
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Search Templates"
            aria-label="Search prompt templates"
          />
        </label>

        <select value={sortMode} onChange={(event) => setSortMode(event.target.value as SortMode)}>
          <option value="Newest">Newest</option>
          <option value="Oldest">Oldest</option>
          <option value="Recently Created">Recently Created</option>
          <option value="Last Modified">Last Modified</option>
        </select>
      </section>

      {notice ? (
        <div className="ak-prompts-notice" role="status">
          <CheckCircle size={17} weight="fill" />
          <span>{notice}</span>
          <button type="button" onClick={() => setNotice(null)} aria-label="Dismiss notice"><X size={15} /></button>
        </div>
      ) : null}

      <section className="ak-prompts-grid">
        <button type="button" className="ak-prompt-create-card" onClick={openCreate}>
          <span><Plus size={24} /></span>
          <strong>Create New Template</strong>
          <small>Start from scratch</small>
          <em>Create New</em>
        </button>

        {visibleTemplates.map((template) => (
          <article key={template.id} className="ak-prompt-card">
            <div className="ak-prompt-card-top">
              <span>{template.category}</span>
              <Badge tone={difficultyTone(template.difficulty)}>{template.difficulty}</Badge>
            </div>

            <h2>{template.title}</h2>
            <p>{template.description}</p>

            <div className="ak-prompt-card-section">
              <strong>Variables</strong>
              <div>
                {template.variables.map((variable) => (
                  <span key={variable}>{variable}</span>
                ))}
              </div>
            </div>

            <div className="ak-prompt-card-meta">
              <span>Updated: {formatUpdated(template.updatedMinutes)}</span>
              <span>{template.industry}</span>
              <span>{template.access}</span>
            </div>

            <div className="ak-prompt-card-actions">
              <button type="button" onClick={() => openEdit(template)}>Edit</button>
              <button type="button" onClick={() => void copyTemplate(template)}>Copy</button>
              <button type="button" onClick={() => openTest(template)}>Test</button>
              <button type="button" onClick={() => removeTemplate(template)}>Delete</button>
            </div>
          </article>
        ))}
      </section>

      {!visibleTemplates.length ? (
        <section className="ak-prompts-empty">
          <MagnifyingGlass size={28} />
          <h2>No templates found</h2>
          <p>Change the search, category or industry filter.</p>
        </section>
      ) : null}

      <section className="ak-prompts-boundary">
        <WarningCircle size={20} weight="duotone" />
        <div>
          <h2>Current safety boundary</h2>
          <p>
            Create, edit and delete actions update this browser session only.
            Test mode renders the completed prompt but does not call an AI model.
            Permanent storage, version history, plan enforcement and live execution
            will be connected through backend APIs in their implementation phase.
          </p>
        </div>
      </section>

      {editor ? (
        <div className="ak-prompts-modal-backdrop">
          <section className="ak-prompts-modal" role="dialog" aria-modal="true">
            <header>
              <div>
                <Badge tone="brand">{editor === "create" ? "New template" : "Edit template"}</Badge>
                <h2>{editor === "create" ? "Create Prompt Template" : "Edit Prompt Template"}</h2>
              </div>
              <button type="button" onClick={() => setEditor(null)} aria-label="Close editor"><X size={18} /></button>
            </header>

            <main>
              <div className="ak-prompts-form-grid">
                <label className="is-wide">
                  <span>Template name</span>
                  <input value={draft.title} onChange={(event) => setDraft({ ...draft, title: event.target.value })} />
                </label>
                <label className="is-wide">
                  <span>Description</span>
                  <input value={draft.description} onChange={(event) => setDraft({ ...draft, description: event.target.value })} />
                </label>
                <label>
                  <span>Category</span>
                  <select value={draft.category} onChange={(event) => setDraft({ ...draft, category: event.target.value as Category })}>
                    <option>Text</option><option>Image</option><option>Video</option><option>Voice</option>
                  </select>
                </label>
                <label>
                  <span>Industry</span>
                  <select value={draft.industry} onChange={(event) => setDraft({ ...draft, industry: event.target.value as Industry })}>
                    <option>Marketing</option><option>Social Media</option><option>Technology</option><option>Service</option>
                  </select>
                </label>
                <label>
                  <span>Difficulty</span>
                  <select value={draft.difficulty} onChange={(event) => setDraft({ ...draft, difficulty: event.target.value as Difficulty })}>
                    <option>Beginner</option><option>Intermediate</option><option>Advanced</option>
                  </select>
                </label>
                <label>
                  <span>Plan access</span>
                  <select value={draft.access} onChange={(event) => setDraft({ ...draft, access: event.target.value as AccessTier })}>
                    <option>Plan 1+</option><option>Plan 2+</option><option>Plan 3+</option><option>Plan 4+</option><option>Complete OS</option>
                  </select>
                </label>
                <label className="is-wide">
                  <span>Variables, comma separated</span>
                  <input value={draft.variables} onChange={(event) => setDraft({ ...draft, variables: event.target.value })} placeholder="topic, audience, tone" />
                </label>
                <label className="is-wide">
                  <span>Prompt</span>
                  <textarea rows={6} value={draft.prompt} onChange={(event) => setDraft({ ...draft, prompt: event.target.value })} placeholder="Use variables like {{topic}}" />
                </label>
              </div>
            </main>

            <footer>
              <button type="button" onClick={() => setEditor(null)}>Cancel</button>
              <button type="button" onClick={saveDraft}>Save in Session</button>
            </footer>
          </section>
        </div>
      ) : null}

      {testTemplate ? (
        <div className="ak-prompts-modal-backdrop">
          <section className="ak-prompts-modal" role="dialog" aria-modal="true">
            <header>
              <div>
                <Badge tone="brand">Safe test mode</Badge>
                <h2>{testTemplate.title}</h2>
              </div>
              <button type="button" onClick={() => setTestTemplate(null)} aria-label="Close test"><X size={18} /></button>
            </header>

            <main>
              <div className="ak-prompts-test-grid">
                <div>
                  <h3>Variables</h3>
                  {testTemplate.variables.map((variable) => (
                    <label key={variable}>
                      <span>{variable}</span>
                      <input
                        value={testValues[variable] ?? ""}
                        onChange={(event) => setTestValues({ ...testValues, [variable]: event.target.value })}
                        placeholder={`Enter ${variable}`}
                      />
                    </label>
                  ))}
                </div>
                <div>
                  <h3>Rendered prompt</h3>
                  <pre>{renderPrompt(testTemplate.prompt, testValues)}</pre>
                </div>
              </div>
              <div className="ak-prompts-test-notice">
                <WarningCircle size={18} />
                <p>No AI provider is called from this test. It only previews variable replacement.</p>
              </div>
            </main>

            <footer>
              <button type="button" onClick={() => setTestTemplate(null)}>Close</button>
              <button
                type="button"
                disabled
                aria-disabled="true"
                title="Live AI execution will be connected in the backend generator phase."
              >
                Preview only — live execution not connected
              </button>
            </footer>
          </section>
        </div>
      ) : null}
    </div>
  );
}
