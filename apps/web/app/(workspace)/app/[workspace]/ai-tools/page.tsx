"use client";

import { useMemo, useState } from "react";
import { ArrowRight } from "@phosphor-icons/react/ArrowRight";
import { BracketsCurly } from "@phosphor-icons/react/BracketsCurly";
import { CheckCircle } from "@phosphor-icons/react/CheckCircle";
import { FileText } from "@phosphor-icons/react/FileText";
import { MagnifyingGlass } from "@phosphor-icons/react/MagnifyingGlass";
import { Robot } from "@phosphor-icons/react/Robot";
import { ShieldCheck } from "@phosphor-icons/react/ShieldCheck";
import { Sparkle } from "@phosphor-icons/react/Sparkle";
import { User } from "@phosphor-icons/react/User";
import { WarningCircle } from "@phosphor-icons/react/WarningCircle";
import { X } from "@phosphor-icons/react/X";
import { Badge } from "@ak-world/ui";
import { useAuth } from "../../../../../components/auth/auth-provider";

type Category = "All" | "Creative" | "Business" | "Governance" | "Career";
type Accent = "purple" | "green" | "blue" | "orange" | "cyan";

type Tool = {
  id: string;
  title: string;
  description: string;
  category: Exclude<Category, "All">;
  access: string;
  accent: Accent;
  icon: typeof FileText;
  prompt: string;
  outputs: string[];
};

const categories: Category[] = ["All", "Creative", "Business", "Governance", "Career"];

const tools: Tool[] = [
  {
    id: "flyer",
    title: "Flyer / Brochure",
    description: "Create structured flyer and brochure drafts from an approved business brief.",
    category: "Creative",
    access: "Plans 2–5",
    accent: "purple",
    icon: Sparkle,
    prompt: "Create a professional service flyer using the approved brand brief.",
    outputs: ["Flyer draft", "Brochure structure", "Campaign copy"]
  },
  {
    id: "powerpoint",
    title: "PowerPoint",
    description: "Turn approved source material into a polished presentation outline and slide plan.",
    category: "Business",
    access: "Plans 3–5",
    accent: "green",
    icon: BracketsCurly,
    prompt: "Build a concise company capability presentation with an executive narrative.",
    outputs: ["Slide outline", "Speaker notes", "Evidence checklist"]
  },
  {
    id: "proposal",
    title: "Proposal",
    description: "Prepare ready-to-review business proposals with scope, value and delivery structure.",
    category: "Business",
    access: "Plans 2–5",
    accent: "blue",
    icon: FileText,
    prompt: "Draft a client proposal from approved discovery notes and service scope.",
    outputs: ["Proposal draft", "Scope table", "Next-step summary"]
  },
  {
    id: "policy",
    title: "Policy Document",
    description: "Create governed policy drafts with review boundaries and approval requirements.",
    category: "Governance",
    access: "Plans 4–5",
    accent: "orange",
    icon: ShieldCheck,
    prompt: "Prepare a policy draft using company controls and review requirements.",
    outputs: ["Policy draft", "Control checklist", "Approval record"]
  },
  {
    id: "resume",
    title: "Resume / Cover Letter",
    description: "Build role-specific resume and cover-letter drafts from verified experience.",
    category: "Career",
    access: "Plans 1–5",
    accent: "cyan",
    icon: User,
    prompt: "Create a targeted resume and cover letter using verified experience only.",
    outputs: ["Resume draft", "Cover letter", "Keyword alignment"]
  }
];

export default function AiToolsPage() {
  const { hasPermission } = useAuth();
  const canUseAi = hasPermission("ai.execute");
  const [query, setQuery] = useState("");
  const [category, setCategory] = useState<Category>("All");
  const [selected, setSelected] = useState<Tool | null>(null);

  const visibleTools = useMemo(() => {
    const q = query.trim().toLowerCase();
    return tools.filter((tool) => {
      const categoryMatch = category === "All" || tool.category === category;
      const queryMatch =
        !q ||
        `${tool.title} ${tool.description} ${tool.category} ${tool.outputs.join(" ")}`
          .toLowerCase()
          .includes(q);
      return categoryMatch && queryMatch;
    });
  }, [category, query]);

  return (
    <div className="ak-ai-tools-page">
      <div className="ak-ai-tools-breadcrumb">
        <span>Home</span><span>/</span><strong>AI Tools</strong>
      </div>

      <section className="ak-ai-tools-hero">
        <div>
          <Badge tone="brand">Dreams AI Suite</Badge>
          <h1>Advanced <span>AI Generators</span></h1>
          <p>
            Focused AI assistants for creative, business, governance and career
            documents—kept separate from the main AI Workspace and TailAdmin
            business modules.
          </p>
        </div>
        <article className="ak-ai-tools-access-card">
          <span><ShieldCheck size={21} weight="duotone" /></span>
          <div>
            <small>Subscription architecture</small>
            <strong>5-tier access ready</strong>
            <p>Billing and entitlement enforcement connect in the subscription phase.</p>
          </div>
        </article>
      </section>

      <section className="ak-ai-tools-controls">
        <label>
          <MagnifyingGlass size={17} />
          <input
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Search AI generators..."
            aria-label="Search AI generators"
          />
        </label>
        <div>
          {categories.map((item) => (
            <button
              type="button"
              key={item}
              className={category === item ? "is-active" : ""}
              onClick={() => setCategory(item)}
            >
              {item}
            </button>
          ))}
        </div>
      </section>

      <section className="ak-ai-tools-status">
        <article>
          <span className="is-purple"><Robot size={20} weight="duotone" /></span>
          <div><small>Catalog</small><strong>{tools.length} focused tools</strong></div>
        </article>
        <article>
          <span className="is-green"><CheckCircle size={20} weight="duotone" /></span>
          <div><small>Permission</small><strong>{canUseAi ? "AI access granted" : "Preview only"}</strong></div>
        </article>
        <article>
          <span className="is-orange"><WarningCircle size={20} weight="duotone" /></span>
          <div><small>Runtime</small><strong>Generators not connected</strong></div>
        </article>
      </section>

      {visibleTools.length ? (
        <section className="ak-ai-tools-grid">
          {visibleTools.map((tool) => {
            const Icon = tool.icon;
            return (
              <article key={tool.id} className={`ak-ai-tool-card is-${tool.accent}`}>
                <span className="ak-ai-tool-icon"><Icon size={30} weight="duotone" /></span>
                <div className="ak-ai-tool-meta">
                  <Badge>{tool.category}</Badge><span>{tool.access}</span>
                </div>
                <h2>{tool.title}</h2>
                <p>{tool.description}</p>
                <button type="button" onClick={() => setSelected(tool)}>
                  {canUseAi ? "Launch Preview" : "View Tool"} <ArrowRight size={15} />
                </button>
              </article>
            );
          })}
        </section>
      ) : (
        <section className="ak-ai-tools-empty">
          <MagnifyingGlass size={28} />
          <h2>No tools found</h2>
          <p>Try another search phrase or category.</p>
        </section>
      )}

      <section className="ak-ai-tools-separation">
        <div>
          <span><Sparkle size={19} weight="fill" /></span>
          <div>
            <h2>Clear module separation</h2>
            <p>
              AI Tools remain in the Dreams AI suite. CRM, finance, projects,
              workforce and other company operations remain in separate
              TailAdmin-based business modules.
            </p>
          </div>
        </div>
        <div>
          {["Plan 1", "Plan 2", "Plan 3", "Plan 4", "Complete OS"].map((plan, index) => (
            <span key={plan} className={index === 4 ? "is-complete" : ""}>{plan}</span>
          ))}
        </div>
      </section>

      {selected ? (
        <div
          className="ak-ai-tool-modal-backdrop"
          onMouseDown={(event) => {
            if (event.currentTarget === event.target) setSelected(null);
          }}
        >
          <section className="ak-ai-tool-modal" role="dialog" aria-modal="true">
            <header>
              <div>
                <Badge tone="brand">{selected.category}</Badge>
                <h2>{selected.title}</h2>
                <p>{selected.access}</p>
              </div>
              <button type="button" onClick={() => setSelected(null)} aria-label="Close tool preview">
                <X size={18} />
              </button>
            </header>
            <main>
              <div className="ak-ai-tool-notice">
                <WarningCircle size={20} weight="duotone" />
                <div>
                  <strong>Safe preview mode</strong>
                  <p>No document, image or external action will be created from this screen.</p>
                </div>
              </div>
              <label>
                <span>Example prompt</span>
                <textarea rows={5} defaultValue={selected.prompt} />
              </label>
              <div className="ak-ai-tool-outputs">
                <span>Planned outputs</span>
                {selected.outputs.map((output) => (
                  <div key={output}><CheckCircle size={15} weight="fill" />{output}</div>
                ))}
              </div>
            </main>
            <footer>
              <button type="button" onClick={() => setSelected(null)}>Close</button>
              <button type="button" disabled>Runtime coming in generator phase</button>
            </footer>
          </section>
        </div>
      ) : null}
    </div>
  );
}
