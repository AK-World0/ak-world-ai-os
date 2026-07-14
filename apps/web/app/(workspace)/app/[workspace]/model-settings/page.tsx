"use client";

import { useMemo, useState } from "react";
import { Brain } from "@phosphor-icons/react/Brain";
import { CheckCircle } from "@phosphor-icons/react/CheckCircle";
import { Cpu } from "@phosphor-icons/react/Cpu";
import { ImageSquare } from "@phosphor-icons/react/ImageSquare";
import { ShieldCheck } from "@phosphor-icons/react/ShieldCheck";
import { Sparkle } from "@phosphor-icons/react/Sparkle";
import { WarningCircle } from "@phosphor-icons/react/WarningCircle";
import { X } from "@phosphor-icons/react/X";
import { Badge } from "@ak-world/ui";
import { useAuth } from "../../../../../components/auth/auth-provider";

type ModelSettings = {
  textModel: string;
  imageModel: string;
  embeddingModel: string;
  creativity: number;
  maxTokens: string;
  systemPrompt: string;
  safetyMode: "Strict" | "Balanced" | "Flexible";
};

const defaultSettings: ModelSettings = {
  textModel: "OpenAI-compatible default",
  imageModel: "Image provider default",
  embeddingModel: "Embedding provider default",
  creativity: 0.4,
  maxTokens: "4000",
  systemPrompt:
    "You are an AK World AI assistant. Give clear, accurate and relevant responses. Use approved company knowledge, avoid unsupported claims and respect permission boundaries.",
  safetyMode: "Strict"
};

const providerProfiles = [
  {
    name: "Text generation",
    detail: "OpenAI-compatible, Anthropic-compatible, Google-compatible or private gateway",
    icon: Brain
  },
  {
    name: "Image generation",
    detail: "Approved image provider configured through the backend connection layer",
    icon: ImageSquare
  },
  {
    name: "Embeddings",
    detail: "Knowledge search and vector indexing provider selected by workspace policy",
    icon: Cpu
  }
];

export default function ModelSettingsPage() {
  const { hasPermission } = useAuth();
  const canExecute = hasPermission("ai.execute");
  const canViewUsage = hasPermission("ai.usage.view");

  const [settings, setSettings] = useState<ModelSettings>(defaultSettings);
  const [savedSettings, setSavedSettings] = useState<ModelSettings>(defaultSettings);
  const [notice, setNotice] = useState<string | null>(null);

  const isDirty = useMemo(
    () => JSON.stringify(settings) !== JSON.stringify(savedSettings),
    [savedSettings, settings]
  );

  function savePreview() {
    setSavedSettings(settings);
    setNotice("Model settings saved for this browser session only.");
  }

  function discardChanges() {
    setSettings(savedSettings);
    setNotice("Unsaved changes discarded.");
  }

  function restoreDefaults() {
    setSettings(defaultSettings);
    setNotice("Recommended preview defaults restored. Save to keep them in this session.");
  }

  return (
    <div className="ak-model-settings-page">
      <div className="ak-model-settings-breadcrumb">
        <span>Home</span><span>/</span><span>AI Studio</span><span>/</span><strong>Model Settings</strong>
      </div>

      <section className="ak-model-settings-hero">
        <div>
          <Badge tone="brand">Dreams AI Suite</Badge>
          <h1>Model Settings</h1>
          <p>
            Choose workspace model profiles and response controls without exposing
            API keys or mixing AI configuration into TailAdmin business modules.
          </p>
        </div>
        <article>
          <span><ShieldCheck size={22} weight="duotone" /></span>
          <div>
            <small>Current mode</small>
            <strong>Safe configuration preview</strong>
            <p>No provider connection or API-key action is performed here.</p>
          </div>
        </article>
      </section>

      <section className="ak-model-settings-status">
        <article>
          <span className="is-purple"><Cpu size={20} weight="duotone" /></span>
          <div><small>Providers</small><strong>Not connected</strong></div>
        </article>
        <article>
          <span className="is-green"><CheckCircle size={20} weight="duotone" /></span>
          <div><small>AI permission</small><strong>{canExecute ? "Execution permission available" : "Preview only"}</strong></div>
        </article>
        <article>
          <span className="is-blue"><Brain size={20} weight="duotone" /></span>
          <div><small>Usage visibility</small><strong>{canViewUsage ? "Usage access available" : "Restricted"}</strong></div>
        </article>
      </section>

      {notice ? (
        <div className="ak-model-settings-notice" role="status">
          <CheckCircle size={17} weight="fill" />
          <span>{notice}</span>
          <button type="button" onClick={() => setNotice(null)} aria-label="Dismiss notice"><X size={15} /></button>
        </div>
      ) : null}

      <div className="ak-model-settings-layout">
        <section className="ak-model-settings-card">
          <header>
            <div>
              <span><Cpu size={19} weight="duotone" /></span>
              <div>
                <h2>Default Models</h2>
                <p>Workspace-level provider profiles used when backend connections are enabled.</p>
              </div>
            </div>
            <Badge>{isDirty ? "Unsaved changes" : "Session saved"}</Badge>
          </header>

          <main>
            <div className="ak-model-settings-grid">
              <label>
                <span>Text generation</span>
                <select
                  value={settings.textModel}
                  onChange={(event) => setSettings({ ...settings, textModel: event.target.value })}
                >
                  <option>OpenAI-compatible default</option>
                  <option>Anthropic-compatible default</option>
                  <option>Google-compatible default</option>
                  <option>Private model gateway</option>
                </select>
                <small>Used for chat, writing and reasoning tasks.</small>
              </label>

              <label>
                <span>Image generation</span>
                <select
                  value={settings.imageModel}
                  onChange={(event) => setSettings({ ...settings, imageModel: event.target.value })}
                >
                  <option>Image provider default</option>
                  <option>Brand-safe image profile</option>
                  <option>Private creative gateway</option>
                </select>
                <small>Provider access will be controlled by subscription and workspace policy.</small>
              </label>

              <label>
                <span>Embeddings</span>
                <select
                  value={settings.embeddingModel}
                  onChange={(event) => setSettings({ ...settings, embeddingModel: event.target.value })}
                >
                  <option>Embedding provider default</option>
                  <option>High-accuracy retrieval profile</option>
                  <option>Private vector gateway</option>
                </select>
                <small>Used for knowledge-base search and retrieval.</small>
              </label>
            </div>
          </main>
        </section>

        <section className="ak-model-settings-card">
          <header>
            <div>
              <span><Sparkle size={19} weight="duotone" /></span>
              <div>
                <h2>Model Parameters</h2>
                <p>Control response style and output boundaries for this workspace.</p>
              </div>
            </div>
          </header>

          <main>
            <label className="ak-model-settings-range">
              <div>
                <span>Creativity level</span>
                <strong>{settings.creativity.toFixed(1)}</strong>
              </div>
              <input
                type="range"
                min="0"
                max="1"
                step="0.1"
                value={settings.creativity}
                onChange={(event) =>
                  setSettings({ ...settings, creativity: Number(event.target.value) })
                }
              />
              <small>Lower values are more consistent; higher values allow more variation.</small>
            </label>

            <div className="ak-model-settings-grid is-two">
              <label>
                <span>Maximum output tokens</span>
                <select
                  value={settings.maxTokens}
                  onChange={(event) => setSettings({ ...settings, maxTokens: event.target.value })}
                >
                  <option value="2000">2,000</option>
                  <option value="4000">4,000</option>
                  <option value="8000">8,000</option>
                  <option value="16000">16,000</option>
                </select>
                <small>Actual provider limits will be enforced by the backend.</small>
              </label>

              <label>
                <span>Safety mode</span>
                <select
                  value={settings.safetyMode}
                  onChange={(event) =>
                    setSettings({
                      ...settings,
                      safetyMode: event.target.value as ModelSettings["safetyMode"]
                    })
                  }
                >
                  <option>Strict</option>
                  <option>Balanced</option>
                  <option>Flexible</option>
                </select>
                <small>Strict is recommended for company-wide default behavior.</small>
              </label>
            </div>

            <label className="ak-model-settings-prompt">
              <span>Default system prompt</span>
              <textarea
                rows={6}
                value={settings.systemPrompt}
                onChange={(event) => setSettings({ ...settings, systemPrompt: event.target.value })}
              />
              <small>Defines the default behavior, evidence standard and permission boundaries.</small>
            </label>
          </main>
        </section>

        <section className="ak-model-settings-card">
          <header>
            <div>
              <span><ShieldCheck size={19} weight="duotone" /></span>
              <div>
                <h2>Provider Connection Boundary</h2>
                <p>Connection state is displayed clearly so preview controls are not mistaken for live setup.</p>
              </div>
            </div>
          </header>

          <main className="ak-model-provider-list">
            {providerProfiles.map((provider) => {
              const Icon = provider.icon;
              return (
                <article key={provider.name}>
                  <span><Icon size={20} weight="duotone" /></span>
                  <div>
                    <strong>{provider.name}</strong>
                    <p>{provider.detail}</p>
                  </div>
                  <Badge>Not connected</Badge>
                </article>
              );
            })}

            <button type="button" disabled aria-disabled="true">
              Provider connection opens in the backend integrations phase
            </button>
          </main>
        </section>

        <section className="ak-model-settings-actions">
          <div>
            <WarningCircle size={19} weight="duotone" />
            <p>
              Save Preview stores settings only in this browser session. No secret,
              provider, billing or external service is changed.
            </p>
          </div>
          <div>
            <button type="button" onClick={restoreDefaults}>Restore Defaults</button>
            <button type="button" onClick={discardChanges} disabled={!isDirty}>Discard</button>
            <button type="button" onClick={savePreview} disabled={!isDirty}>Save Preview</button>
          </div>
        </section>
      </div>
    </div>
  );
}
