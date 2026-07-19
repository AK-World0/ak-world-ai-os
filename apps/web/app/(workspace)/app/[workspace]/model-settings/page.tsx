"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { useParams } from "next/navigation";
import { Brain } from "@phosphor-icons/react/Brain";
import { CheckCircle } from "@phosphor-icons/react/CheckCircle";
import { Cpu } from "@phosphor-icons/react/Cpu";
import { ImageSquare } from "@phosphor-icons/react/ImageSquare";
import { ShieldCheck } from "@phosphor-icons/react/ShieldCheck";
import { WarningCircle } from "@phosphor-icons/react/WarningCircle";
import { Badge } from "@ak-world/ui";
import { useAuth } from "../../../../../components/auth/auth-provider";
import { apiFetch } from "../../../../../lib/api-client";
import type {
  AIGatewayStatus,
  AIProviderRead,
  AIRoutePolicyRead
} from "../../../../../lib/api-types";

interface AIModelRead {
  id: string;
  provider_id: string;
  provider_key: string;
  model_key: string;
  display_name: string;
  capability_class: string;
  status: string;
  context_window: number;
  max_output_tokens: number;
  input_cost_microusd_per_1k: number;
  output_cost_microusd_per_1k: number;
  supports_json: boolean;
  supports_tools: boolean;
  metadata: Record<string, unknown>;
}

export default function ModelSettingsPage() {
  const params = useParams<{ workspace: string }>();
  const workspace = params.workspace ?? "ak-world";
  const { hasPermission } = useAuth();
  const canExecute = hasPermission("ai.execute");
  const canViewUsage = hasPermission("ai.usage.view");

  const [gateway, setGateway] = useState<AIGatewayStatus | null>(null);
  const [providers, setProviders] = useState<AIProviderRead[]>([]);
  const [models, setModels] = useState<AIModelRead[]>([]);
  const [routes, setRoutes] = useState<AIRoutePolicyRead[]>([]);
  const [loading, setLoading] = useState(canViewUsage);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (!canViewUsage) {
      setLoading(false);
      return;
    }

    setLoading(true);
    setError(null);

    try {
      const base = `/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/ai`;
      const [gatewayData, providerData, modelData, routeData] = await Promise.all([
        apiFetch<AIGatewayStatus>(`${base}/status`),
        apiFetch<AIProviderRead[]>(`${base}/providers`),
        apiFetch<AIModelRead[]>(`${base}/models`),
        apiFetch<AIRoutePolicyRead[]>(`${base}/routes`)
      ]);

      setGateway(gatewayData);
      setProviders(providerData);
      setModels(modelData);
      setRoutes(routeData);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to load live AI configuration evidence.");
    } finally {
      setLoading(false);
    }
  }, [canViewUsage, workspace]);

  useEffect(() => {
    void load();
  }, [load]);

  const activeModel = useMemo(
    () => models.find((model) => model.status === "active") ?? null,
    [models]
  );

  const activeRoute = useMemo(
    () => routes.find((route) => route.enabled) ?? null,
    [routes]
  );

  const externalProviderReady = Boolean(gateway?.external_provider_execution_enabled);
  const productionQualityModel = activeModel?.metadata?.production_quality_model === true;

  const textModelLabel = activeModel
    ? `${activeModel.display_name} (${activeModel.model_key})`
    : loading
      ? "Loading live model evidence..."
      : "No active text model";

  const modelStatusLabel = activeModel
    ? productionQualityModel
      ? "Production-quality model"
      : "Internal safe model · non-production"
    : "No active model";

  const routeLabel = activeRoute
    ? `${activeRoute.task_type} → ${activeRoute.primary_model_key}`
    : "No enabled route";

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
            Live, read-only evidence from the governed AI gateway. External providers are configuration-gated and activate only through secure server-side environment settings.
          </p>
        </div>
        <article>
          <span><ShieldCheck size={22} weight="duotone" /></span>
          <div>
            <small>Current mode</small>
            <strong>{externalProviderReady ? "External provider execution enabled" : "Safe internal runtime only"}</strong>
            <p>No API key, billing or provider configuration can be changed from this screen.</p>
          </div>
        </article>
      </section>

      <section className="ak-model-settings-status">
        <article>
          <span className="is-purple"><Cpu size={20} weight="duotone" /></span>
          <div>
            <small>Provider catalog</small>
            <strong>
              {loading
                ? "Loading..."
                : gateway
                  ? `${gateway.active_provider_count}/${gateway.provider_count} active`
                  : canViewUsage
                    ? "Unavailable"
                    : "Restricted"}
            </strong>
          </div>
        </article>
        <article>
          <span className="is-green"><CheckCircle size={20} weight="duotone" /></span>
          <div>
            <small>External AI execution</small>
            <strong>{externalProviderReady ? "Enabled" : "Disabled"}</strong>
          </div>
        </article>
        <article>
          <span className="is-blue"><Brain size={20} weight="duotone" /></span>
          <div>
            <small>Workspace access</small>
            <strong>
              {canViewUsage
                ? canExecute
                  ? "View + execute permissions"
                  : "Read-only AI evidence"
                : "AI usage evidence restricted"}
            </strong>
          </div>
        </article>
      </section>

      {error ? (
        <div className="ak-model-settings-notice" role="alert">
          <WarningCircle size={17} weight="fill" />
          <span>{error}</span>
        </div>
      ) : null}

      <div className="ak-model-settings-layout">
        <section className="ak-model-settings-card">
          <header>
            <div>
              <span><Cpu size={19} weight="duotone" /></span>
              <div>
                <h2>Live Model Evidence</h2>
                <p>Current backend catalog state. These values are not editable from the browser.</p>
              </div>
            </div>
            <Badge>{loading ? "Loading" : "Read only"}</Badge>
          </header>

          <main>
            <div className="ak-model-settings-grid">
              <label>
                <span>Text generation</span>
                <select disabled aria-disabled="true">
                  <option>{textModelLabel}</option>
                </select>
                <small>{modelStatusLabel}</small>
              </label>

              <label>
                <span>Image generation</span>
                <select disabled aria-disabled="true">
                  <option>Not connected in current runtime</option>
                </select>
                <small>No live image-provider model is exposed by the governed AI catalog.</small>
              </label>

              <label>
                <span>Embeddings</span>
                <select disabled aria-disabled="true">
                  <option>Not connected in current runtime</option>
                </select>
                <small>No live embedding-provider model is exposed by the governed AI catalog.</small>
              </label>
            </div>
          </main>
        </section>

        <section className="ak-model-settings-card">
          <header>
            <div>
              <span><ShieldCheck size={19} weight="duotone" /></span>
              <div>
                <h2>Active Runtime Boundaries</h2>
                <p>Evidence from the current model catalog and workspace routing policy.</p>
              </div>
            </div>
          </header>

          <main>
            <div className="ak-model-settings-grid is-two">
              <label>
                <span>Active route</span>
                <select disabled aria-disabled="true">
                  <option>{routeLabel}</option>
                </select>
                <small>
                  {activeRoute
                    ? `Capability: ${activeRoute.capability_class}`
                    : "No enabled route is currently available."}
                </small>
              </label>

              <label>
                <span>Maximum output tokens</span>
                <select disabled aria-disabled="true">
                  <option>{activeRoute?.max_output_tokens ?? activeModel?.max_output_tokens ?? 0}</option>
                </select>
                <small>Enforced by the live backend route/model boundary.</small>
              </label>

              <label>
                <span>Context window</span>
                <select disabled aria-disabled="true">
                  <option>{activeModel?.context_window ? activeModel.context_window : "Not configured"}</option>
                </select>
                <small>Shown only when the exact selected model context window is explicitly configured server-side.</small>
              </label>

              <label>
                <span>Tool execution</span>
                <select disabled aria-disabled="true">
                  <option>{activeModel?.supports_tools ? "Supported" : "Disabled"}</option>
                </select>
                <small>External tools and business actions remain protected.</small>
              </label>
            </div>

            <label className="ak-model-settings-prompt">
              <span>Configuration boundary</span>
              <textarea
                rows={5}
                readOnly
                value={
                  gateway?.safety_rules?.join("\n") ||
                  "No editable workspace system prompt or provider configuration is persisted by this screen. Runtime instructions, routing and safety controls are enforced by the backend."
                }
              />
              <small>Displayed from live gateway policy where access is available.</small>
            </label>
          </main>
        </section>

        <section className="ak-model-settings-card">
          <header>
            <div>
              <span><ImageSquare size={19} weight="duotone" /></span>
              <div>
                <h2>Provider Connection Boundary</h2>
                <p>Live provider catalog evidence with external-execution capability shown explicitly.</p>
              </div>
            </div>
          </header>

          <main className="ak-model-provider-list">
            {providers.length ? providers.map((provider) => (
              <article key={provider.id}>
                <span><Brain size={20} weight="duotone" /></span>
                <div>
                  <strong>{provider.display_name}</strong>
                  <p>
                    {provider.adapter_type} · {provider.external_execution
                      ? "external execution capable"
                      : "internal/non-external execution"}
                  </p>
                </div>
                <Badge>
                  {provider.external_execution
                    ? provider.status
                    : provider.status === "active"
                      ? "Internal active"
                      : provider.status}
                </Badge>
              </article>
            )) : (
              <article>
                <span><WarningCircle size={20} weight="duotone" /></span>
                <div>
                  <strong>{loading ? "Loading provider catalog" : "No provider evidence available"}</strong>
                  <p>
                    {canViewUsage
                      ? "The live backend did not return provider catalog entries."
                      : "The current user does not have permission to view AI usage evidence."}
                  </p>
                </div>
                <Badge>{loading ? "Loading" : "Read only"}</Badge>
              </article>
            )}

            <article>
              <span><ShieldCheck size={20} weight="duotone" /></span>
              <div>
                <strong>External provider execution</strong>
                <p>
                  {externalProviderReady
                    ? "The backend currently reports external provider execution as enabled."
                    : "No external provider network execution is enabled in the current runtime."}
                </p>
              </div>
              <Badge>{externalProviderReady ? "Enabled" : "Not connected"}</Badge>
            </article>

            <button type="button" disabled aria-disabled="true">
              External provider setup is available through secure server-side configuration
            </button>
          </main>
        </section>

        <section className="ak-model-settings-actions">
          <div>
            <WarningCircle size={19} weight="duotone" />
            <p>
              This screen is read-only live evidence. API keys and provider routing are intentionally configured on the server, never exposed or edited in the browser.
            </p>
          </div>
          <div>
            <button type="button" disabled aria-disabled="true">
              Configuration changes unavailable
            </button>
          </div>
        </section>
      </div>
    </div>
  );
}
