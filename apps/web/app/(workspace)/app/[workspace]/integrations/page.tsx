"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { useParams } from "next/navigation";
import { ArrowsClockwise } from "@phosphor-icons/react/ArrowsClockwise";
import { CheckCircle } from "@phosphor-icons/react/CheckCircle";
import { CloudCheck } from "@phosphor-icons/react/CloudCheck";
import { Database } from "@phosphor-icons/react/Database";
import { EnvelopeSimple } from "@phosphor-icons/react/EnvelopeSimple";
import { Key } from "@phosphor-icons/react/Key";
import { LinkSimple } from "@phosphor-icons/react/LinkSimple";
import { LockKey } from "@phosphor-icons/react/LockKey";
import { Plus } from "@phosphor-icons/react/Plus";
import { Pulse } from "@phosphor-icons/react/Pulse";
import { ShieldCheck } from "@phosphor-icons/react/ShieldCheck";
import { WebhooksLogo } from "@phosphor-icons/react/WebhooksLogo";
import { WarningCircle } from "@phosphor-icons/react/WarningCircle";
import { Badge, Button, Card, CardHeader, EmptyState, Input, Notice, PageHeader, Skeleton } from "@ak-world/ui";
import { useAuth } from "../../../../../components/auth/auth-provider";
import { apiFetch, formatRelativeTime, humanizeAction } from "../../../../../lib/api-client";
import type {
  GmailConnectionStatus,
  GmailSyncJobRead,
  IntegrationAttachmentMetadataRead,
  IntegrationConnectionRead,
  IntegrationHealthCheckRead,
  IntegrationOverview,
  IntegrationProviderRead,
  IntegrationSyncRunRead
} from "../../../../../lib/api-types";

type Tone = "neutral" | "brand" | "success" | "warning" | "danger" | "info";

interface OAuthStartResponse {
  session_id: string;
  state: string;
  code_verifier: string;
  code_challenge: string;
  authorization_url: string;
  expires_at: string;
  sandbox_only: boolean;
  live_readonly_available: boolean;
}

interface CalendarConnectionStatus {
  connection_id: string;
  live_readonly_enabled: boolean;
  connection_environment: string;
  connection_mode: string;
  approved_scope: boolean;
  oauth_token_configured: boolean;
  token_expires_at: string | null;
  token_rotation_count: number;
  sync_cursor: string | null;
  last_sync_at: string | null;
  calendar_writes: boolean;
  outbound_enabled: boolean;
}

const selectClass = "h-10 w-full rounded-[var(--radius-md)] border border-[var(--border-subtle)] bg-[var(--surface-card)] px-3 text-sm outline-none focus:border-[var(--ak-brand-500)]";

function toneForStatus(value: string): Tone {
  if (["connected", "healthy", "completed"].includes(value)) return "success";
  if (["degraded", "attention", "configured", "completed_with_errors"].includes(value)) return "warning";
  if (["failed", "disabled"].includes(value)) return "danger";
  if (["disconnected", "running"].includes(value)) return "info";
  return "neutral";
}

function providerIcon(provider: string) {
  if (provider === "gmail") return <EnvelopeSimple size={22} weight="duotone" />;
  if (provider === "generic_webhook") return <WebhooksLogo size={22} weight="duotone" />;
  return <LinkSimple size={22} weight="duotone" />;
}

export default function IntegrationsPage() {
  const params = useParams<{ workspace: string }>();
  const workspace = params.workspace ?? "ak-world";
  const { hasPermission } = useAuth();
  const canManage = hasPermission("integrations.manage");
  const [overview, setOverview] = useState<IntegrationOverview | null>(null);
  const [providers, setProviders] = useState<IntegrationProviderRead[]>([]);
  const [connections, setConnections] = useState<IntegrationConnectionRead[]>([]);
  const [syncRuns, setSyncRuns] = useState<IntegrationSyncRunRead[]>([]);
  const [healthChecks, setHealthChecks] = useState<IntegrationHealthCheckRead[]>([]);
  const [gmailStatus, setGmailStatus] = useState<GmailConnectionStatus | null>(null);
  const [calendarStatus, setCalendarStatus] = useState<CalendarConnectionStatus | null>(null);
  const [liveReadonlyStatus, setLiveReadonlyStatus] = useState<Record<string, boolean>>({});
  const [attachments, setAttachments] = useState<IntegrationAttachmentMetadataRead[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [info, setInfo] = useState<string | null>(null);
  const [actingId, setActingId] = useState<string | null>(null);
  const [showForm, setShowForm] = useState(false);
  const [form, setForm] = useState({ provider_key: "gmail", connection_key: "gmail-sandbox", display_name: "AK World Gmail Sandbox", environment: "sandbox" });

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [o, p, c, s, h, live] = await Promise.all([
        apiFetch<IntegrationOverview>(`/api/backend/api/v1/workspaces/${workspace}/integrations/overview`),
        apiFetch<IntegrationProviderRead[]>(`/api/backend/api/v1/workspaces/${workspace}/integrations/providers`),
        apiFetch<IntegrationConnectionRead[]>(`/api/backend/api/v1/workspaces/${workspace}/integrations/connections`),
        apiFetch<IntegrationSyncRunRead[]>(`/api/backend/api/v1/workspaces/${workspace}/integrations/sync-runs`),
        apiFetch<IntegrationHealthCheckRead[]>(`/api/backend/api/v1/workspaces/${workspace}/integrations/health-checks`),
        apiFetch<Record<string, boolean>>(`/api/backend/api/v1/workspaces/${workspace}/integrations/live-readonly-status`)
      ]);
      setOverview(o);
      setProviders(p);
      setConnections(c);
      setSyncRuns(s);
      setHealthChecks(h);
      setLiveReadonlyStatus(live);
      setSelectedId((current) => current && c.some((item) => item.id === current) ? current : c[0]?.id ?? null);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to load integrations.");
    } finally {
      setLoading(false);
    }
  }, [workspace]);

  useEffect(() => { void load(); }, [load]);

  const selected = connections.find((item) => item.id === selectedId) ?? null;
  const selectedRuns = useMemo(() => syncRuns.filter((item) => item.connection_id === selectedId), [syncRuns, selectedId]);
  const selectedHealth = healthChecks.find((item) => item.connection_id === selectedId) ?? null;

  useEffect(() => {
    let active = true;
    async function loadProviderDetails() {
      if (!selected) {
        setGmailStatus(null);
        setCalendarStatus(null);
        setAttachments([]);
        return;
      }
      try {
        if (selected.provider_key === "gmail") {
          const [status, items] = await Promise.all([
            apiFetch<GmailConnectionStatus>(`/api/backend/api/v1/workspaces/${workspace}/integrations/connections/${selected.id}/gmail/status`),
            apiFetch<IntegrationAttachmentMetadataRead[]>(`/api/backend/api/v1/workspaces/${workspace}/integrations/connections/${selected.id}/attachments`)
          ]);
          if (active) {
            setGmailStatus(status);
            setCalendarStatus(null);
            setAttachments(items);
          }
          return;
        }
        if (selected.provider_key === "google_calendar") {
          const status = await apiFetch<CalendarConnectionStatus>(`/api/backend/api/v1/workspaces/${workspace}/integrations/connections/${selected.id}/calendar/status`);
          if (active) {
            setGmailStatus(null);
            setCalendarStatus(status);
            setAttachments([]);
          }
          return;
        }
        if (active) {
          setGmailStatus(null);
          setCalendarStatus(null);
          setAttachments([]);
        }
      } catch {
        if (active) {
          setGmailStatus(null);
          setCalendarStatus(null);
          setAttachments([]);
        }
      }
    }
    void loadProviderDetails();
    return () => { active = false; };
  }, [selected, workspace]);

  async function createConnection(event: React.FormEvent) {
    event.preventDefault();
    setActingId("create");
    setError(null);
    try {
      const created = await apiFetch<IntegrationConnectionRead>(`/api/backend/api/v1/workspaces/${workspace}/integrations/connections`, {
        method: "POST",
        body: JSON.stringify({ ...form, mode: "read_only", rate_limit_limit: 1000 })
      });
      setShowForm(false);
      setSelectedId(created.id);
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to create sandbox connection.");
    } finally {
      setActingId(null);
    }
  }

  async function healthCheck(connection: IntegrationConnectionRead) {
    setActingId(connection.id);
    setError(null);
    try {
      await apiFetch<IntegrationHealthCheckRead>(`/api/backend/api/v1/workspaces/${workspace}/integrations/connections/${connection.id}/health-check`, { method: "POST" });
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to run health check.");
    } finally {
      setActingId(null);
    }
  }

  async function runSandboxIngestion(connection: IntegrationConnectionRead) {
    setActingId(connection.id);
    setError(null);
    try {
      const stamp = Date.now().toString();
      await apiFetch<IntegrationSyncRunRead>(`/api/backend/api/v1/workspaces/${workspace}/integrations/connections/${connection.id}/sandbox-ingest`, {
        method: "POST",
        body: JSON.stringify({
          events: [{
            event_id: `demo-event-${stamp}`,
            message_id: `demo-message-${stamp}`,
            conversation_id: "ak-world-demo-thread",
            customer_id: "ak-world-demo-customer",
            customer_name: "Sandbox Customer",
            customer_email: "sandbox.customer@example.com",
            company_name: "Sandbox Company",
            subject: "Read-only connector validation",
            body: "This inbound message was imported through the governed sandbox connector. No external reply or action was executed.",
            priority: "P3",
            intent: "connector_test",
            sentiment: "neutral"
          }]
        })
      });
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to run sandbox ingestion.");
    } finally {
      setActingId(null);
    }
  }

  async function connectGoogleReadOnly(connection: IntegrationConnectionRead) {
    setActingId(connection.id);
    setError(null);
    setInfo(null);
    try {
      const isCalendar = connection.provider_key === "google_calendar";
      const providerLabel = isCalendar ? "Google Calendar" : "Gmail";
      const scope = isCalendar
        ? "https://www.googleapis.com/auth/calendar.readonly"
        : "https://www.googleapis.com/auth/gmail.readonly";
      const redirectUri = `${window.location.origin}/integrations/callback`;
      const started = await apiFetch<OAuthStartResponse>(`/api/backend/api/v1/workspaces/${workspace}/integrations/connections/${connection.id}/oauth/start`, {
        method: "POST",
        body: JSON.stringify({ redirect_uri: redirectUri, scopes: [scope] })
      });
      sessionStorage.setItem("ak-google-oauth", JSON.stringify({
        workspace,
        connectionId: connection.id,
        providerKey: connection.provider_key,
        providerLabel,
        state: started.state,
        codeVerifier: started.code_verifier,
        expiresAt: started.expires_at
      }));
      window.location.assign(started.authorization_url);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to start Google read-only authorization.");
      setActingId(null);
    }
  }

  async function queueGmailSync(connection: IntegrationConnectionRead) {
    setActingId(connection.id);
    setError(null);
    setInfo(null);
    try {
      const job = await apiFetch<GmailSyncJobRead>(`/api/backend/api/v1/workspaces/${workspace}/integrations/connections/${connection.id}/gmail/sync`, {
        method: "POST",
        body: JSON.stringify({ trigger_type: "manual", idempotency_key: `gmail-manual-${connection.id}-${Date.now()}` })
      });
      setInfo(`Read-only Gmail sync queued as job ${job.job_id.slice(0, 8)}. Track it in Job / Run Center.`);
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to queue Gmail sync.");
    } finally {
      setActingId(null);
    }
  }

  async function queueCalendarSync(connection: IntegrationConnectionRead) {
    setActingId(connection.id);
    setError(null);
    setInfo(null);
    try {
      const queued = await apiFetch<GmailSyncJobRead>(`/api/backend/api/v1/workspaces/${workspace}/integrations/connections/${connection.id}/calendar/sync`, {
        method: "POST",
        body: JSON.stringify({ trigger_type: "manual", idempotency_key: `calendar-ui-${connection.id}-${Date.now()}` })
      });
      setInfo(`Google Calendar read-only sync queued as ${queued.job_id.slice(0, 8)}.`);
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to queue Google Calendar sync.");
    } finally {
      setActingId(null);
    }
  }

  if (loading) return <div className="space-y-6"><Skeleton className="h-28" /><div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">{Array.from({ length: 4 }).map((_, index) => <Skeleton key={index} className="h-36" />)}</div><Skeleton className="h-[520px]" /></div>;




  return (
    <div className="ak-tail-integrations space-y-6">
      <PageHeader
        badges={<><Badge tone="brand">Module 23</Badge><Badge tone="success">Gmail + Calendar read-only</Badge><Badge>{overview?.live_readonly_available ? "Staging-ready" : "Sandbox-safe"}</Badge></>}
        title="Integrations & Developer Center"
        description="Provider-neutral integrations with a provider-specific Gmail + Calendar read-only, OAuth token rotation, incremental history sync, attachment metadata, rate-limit evidence and safe Unified Inbox ingestion. Outbound delivery remains disabled."
        actions={<div className="ak-tail-integrations-header-actions"><Button variant="secondary" onClick={() => void load()}><ArrowsClockwise size={16} /> Refresh</Button><Button onClick={() => setShowForm((value) => !value)} disabled={!canManage}><Plus size={16} /> Add connection</Button></div>}
      />

      {error ? <Notice tone="danger" icon={<WarningCircle size={19} />} title="Integration operation failed">{error}</Notice> : null}
      {info ? <Notice tone="success" icon={<CheckCircle size={19} />} title="Connector action queued">{info}</Notice> : null}
      {!canManage ? <Notice tone="warning" icon={<ShieldCheck size={19} />} title="Read-only permission">Your role can inspect providers, connections, health and sync history but cannot change connector state.</Notice> : null}
      <Notice tone="info" icon={<ShieldCheck size={19} />} title="External actions are disabled">Gmail and Google Calendar read-only live modes are separately configuration-gated. Email sending, Calendar writes, WhatsApp delivery, social publishing, attachment downloads and all other external writes remain disabled.</Notice>

      {showForm ? <Card className="ak-tail-integrations-form"><CardHeader title="Create governed sandbox connection" description="Create a sandbox connection, or a staging Gmail / Google Calendar read-only connection when its server-side OAuth gate is enabled." /><form onSubmit={createConnection} className="grid gap-4 p-5 md:grid-cols-4"><label className="text-xs font-semibold">Provider<select className={`${selectClass} mt-2`} value={form.provider_key} onChange={(event) => setForm((current) => ({ ...current, provider_key: event.target.value, environment: ["gmail", "google_calendar"].includes(event.target.value) ? current.environment : "sandbox" }))}>{providers.map((provider) => <option key={provider.provider_key} value={provider.provider_key}>{provider.display_name}</option>)}</select></label><label className="text-xs font-semibold">Environment<select className={`${selectClass} mt-2`} value={form.environment} onChange={(event) => setForm((current) => ({ ...current, environment: event.target.value }))}><option value="sandbox">Sandbox</option>{liveReadonlyStatus[form.provider_key] ? <option value="staging">Staging · live read-only</option> : null}</select></label><label className="text-xs font-semibold">Connection key<Input className="mt-2" value={form.connection_key} onChange={(event) => setForm((current) => ({ ...current, connection_key: event.target.value.toLowerCase().replace(/[^a-z0-9-]/g, "-") }))} required /></label><label className="text-xs font-semibold">Display name<Input className="mt-2" value={form.display_name} onChange={(event) => setForm((current) => ({ ...current, display_name: event.target.value }))} required /></label><div className="md:col-span-4 flex gap-2"><Button type="submit" disabled={actingId !== null}><LinkSimple size={16} /> Create governed connection</Button><Button type="button" variant="secondary" onClick={() => setShowForm(false)}>Cancel</Button></div></form></Card> : null}

      <div className="ak-tail-integrations-kpis">
        <article>
          <span><CloudCheck size={20} weight="duotone" /></span>
          <div><small>Connections</small><strong>{overview?.connections ?? 0}</strong><p>{overview?.connected ?? 0} currently connected</p></div>
        </article>
        <article>
          <span><LockKey size={20} weight="duotone" /></span>
          <div><small>Encrypted references</small><strong>{overview?.credentials ?? 0}</strong><p>Secrets are never returned</p></div>
        </article>
        <article>
          <span><Database size={20} weight="duotone" /></span>
          <div><small>Inbound imported · 24h</small><strong>{overview?.imported_24h ?? 0}</strong><p>{overview?.sync_runs_24h ?? 0} read-only sync runs</p></div>
        </article>
        <article>
          <span><ShieldCheck size={20} weight="duotone" /></span>
          <div><small>Outbound actions</small><strong>0</strong><p>Disabled by policy</p></div>
        </article>
      </div>

      <div className="ak-tail-integrations-main">
        <Card className="ak-tail-integrations-registry">
          <CardHeader title="Connector registry" description="Tenant-scoped, provider-neutral connections" action={<Badge tone="info">{connections.length} configured</Badge>} />
          <div className="space-y-3 p-5">{connections.length ? connections.map((connection) => <button type="button" key={connection.id} onClick={() => setSelectedId(connection.id)} className={`ak-tail-integration-card w-full rounded-[var(--radius-lg)] border p-4 text-left transition ${selectedId === connection.id ? "border-[var(--ak-brand-500)] bg-[var(--ak-brand-50)] dark:bg-[rgba(37,99,235,.12)]" : "border-[var(--border-subtle)] hover:bg-[var(--surface-muted)]"}`}><div className="flex items-start justify-between gap-3"><div className="flex items-center gap-3"><div className="flex h-10 w-10 items-center justify-center rounded-[var(--radius-md)] bg-[var(--surface-muted)]">{providerIcon(connection.provider_key)}</div><div><p className="text-sm font-bold">{connection.display_name}</p><p className="mt-1 text-xs text-[var(--text-secondary)]">{connection.provider_name} · {connection.environment} · {connection.mode}</p></div></div><Badge tone={toneForStatus(connection.status)}>{connection.status}</Badge></div><div className="mt-3 flex flex-wrap gap-2"><Badge>{connection.credential_count} credentials</Badge><Badge>{connection.webhook_count} webhooks</Badge><Badge>{connection.rate_limit_remaining}/{connection.rate_limit_limit} quota</Badge></div></button>) : <EmptyState icon={<LinkSimple size={28} />} title="No connections" description="Create a read-only sandbox connection to validate the connector foundation." />}</div>
        </Card>

        <Card className="ak-tail-integrations-details">
          <CardHeader title={selected ? selected.display_name : "Connection details"} description="Health, credentials, OAuth, webhooks, rate limits and inbound sync boundary" action={selected ? <Badge tone={toneForStatus(selected.status)}>{selected.status}</Badge> : undefined} />
          {selected ? <div className="space-y-5 p-5">
            <div className="ak-tail-integration-status-grid"><div className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4"><p className="text-xs text-[var(--text-tertiary)]">Auth</p><p className="mt-2 text-sm font-bold">{humanizeAction(selected.auth_type)}</p></div><div className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4"><p className="text-xs text-[var(--text-tertiary)]">Last sync</p><p className="mt-2 text-sm font-bold">{selected.last_sync_at ? formatRelativeTime(selected.last_sync_at) : "Never"}</p></div><div className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4"><p className="text-xs text-[var(--text-tertiary)]">Health</p><p className="mt-2 text-sm font-bold">{selectedHealth ? `${selectedHealth.status} · ${selectedHealth.latency_ms}ms` : "Not checked"}</p></div></div>
            <div className="ak-tail-integration-secret rounded-[var(--radius-md)] bg-[var(--surface-muted)] p-4"><div className="flex items-start gap-3"><Key size={20} className="mt-0.5 text-[var(--ak-brand-600)]" /><div><p className="text-sm font-bold">Secret handling</p><p className="mt-1 text-xs leading-5 text-[var(--text-secondary)]">Credential payloads are encrypted server-side. APIs return references and fingerprints only—never raw secrets or ciphertext.</p></div></div></div>
            <div><p className="text-xs font-semibold uppercase tracking-wide text-[var(--text-tertiary)]">Approved scopes</p><div className="mt-2 flex flex-wrap gap-2">{selected.scopes.length ? selected.scopes.map((scope) => <Badge key={scope}>{scope}</Badge>) : <Badge>No scopes</Badge>}</div></div>
            {selected.provider_key === "gmail" ? <div className="ak-tail-integration-runtime rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4"><div className="flex items-center justify-between gap-3"><div><p className="text-sm font-bold">Gmail read-only runtime</p><p className="mt-1 text-xs text-[var(--text-secondary)]">History cursor, encrypted OAuth token rotation and attachment metadata only.</p></div><Badge tone={gmailStatus?.live_readonly_enabled ? "success" : "warning"}>{gmailStatus?.live_readonly_enabled ? "enabled" : "config-gated"}</Badge></div><div className="mt-3 grid grid-cols-2 gap-3 text-xs sm:grid-cols-4"><div><p className="font-bold">{gmailStatus?.oauth_token_configured ? "Ready" : "Missing"}</p><p className="text-[var(--text-tertiary)]">OAuth token</p></div><div><p className="font-bold">{gmailStatus?.token_rotation_count ?? 0}</p><p className="text-[var(--text-tertiary)]">rotations</p></div><div><p className="font-bold">{gmailStatus?.sync_cursor?.slice(0, 10) ?? "—"}</p><p className="text-[var(--text-tertiary)]">history cursor</p></div><div><p className="font-bold">{gmailStatus?.attachment_metadata_count ?? 0}</p><p className="text-[var(--text-tertiary)]">attachments</p></div></div></div> : null}
            {selected.provider_key === "google_calendar" ? <div className="ak-tail-integration-runtime rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4"><div className="flex items-center justify-between gap-3"><div><p className="text-sm font-bold">Google Calendar read-only runtime</p><p className="mt-1 text-xs text-[var(--text-secondary)]">Event mirror, encrypted OAuth token rotation and incremental sync token only. Calendar writes remain blocked.</p></div><Badge tone={calendarStatus?.live_readonly_enabled ? "success" : "warning"}>{calendarStatus?.live_readonly_enabled ? "enabled" : "config-gated"}</Badge></div><div className="mt-3 grid grid-cols-2 gap-3 text-xs sm:grid-cols-3"><div><p className="font-bold">{calendarStatus?.oauth_token_configured ? "Ready" : "Missing"}</p><p className="text-[var(--text-tertiary)]">OAuth token</p></div><div><p className="font-bold">{calendarStatus?.sync_cursor?.slice(0, 10) ?? "—"}</p><p className="text-[var(--text-tertiary)]">sync token</p></div><div><p className="font-bold">Blocked</p><p className="text-[var(--text-tertiary)]">calendar writes</p></div></div></div> : null}
            <div className="ak-tail-integration-actions"><Button variant="secondary" onClick={() => void healthCheck(selected)} disabled={!canManage || actingId !== null}><Pulse size={16} /> Run local health check</Button>{selected.environment === "sandbox" ? <Button onClick={() => void runSandboxIngestion(selected)} disabled={!canManage || actingId !== null || selected.rate_limit_remaining < 1}><ArrowsClockwise size={16} /> Import safe demo message</Button> : null}{selected.provider_key === "gmail" && selected.environment === "staging" && !gmailStatus?.oauth_token_configured ? <Button onClick={() => void connectGoogleReadOnly(selected)} disabled={!canManage || actingId !== null}><LockKey size={16} /> Connect Gmail read-only</Button> : null}{selected.provider_key === "gmail" && selected.environment === "staging" && gmailStatus?.oauth_token_configured ? <Button onClick={() => void queueGmailSync(selected)} disabled={!canManage || actingId !== null}><ArrowsClockwise size={16} /> Queue Gmail sync</Button> : null}{selected.provider_key === "google_calendar" && selected.environment === "staging" && !calendarStatus?.oauth_token_configured ? <Button onClick={() => void connectGoogleReadOnly(selected)} disabled={!canManage || actingId !== null}><LockKey size={16} /> Connect Calendar read-only</Button> : null}{selected.provider_key === "google_calendar" && selected.environment === "staging" && calendarStatus?.oauth_token_configured ? <Button onClick={() => void queueCalendarSync(selected)} disabled={!canManage || actingId !== null}><ArrowsClockwise size={16} /> Queue Calendar sync</Button> : null}</div>
          </div> : <div className="p-5"><EmptyState icon={<CloudCheck size={30} />} title="Select a connection" description="Choose a connector to inspect its governance and runtime state." /></div>}
        </Card>
      </div>

      <div className="ak-tail-integrations-lower">
        <Card className="ak-tail-integrations-history"><CardHeader title="Read-only sync history" description="Cursor, imported, skipped and failed items with evidence" action={<Badge>{syncRuns.length} runs</Badge>} /><div className="space-y-3 p-5">{selectedRuns.length ? selectedRuns.slice(0, 8).map((run) => <div key={run.id} className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4"><div className="flex items-center justify-between gap-3"><div><p className="text-sm font-bold">{run.connection_name}</p><p className="mt-1 text-xs text-[var(--text-secondary)]">{formatRelativeTime(run.started_at)} · cursor {run.cursor_after?.slice(0, 10) ?? "—"}</p></div><Badge tone={toneForStatus(run.status)}>{run.status}</Badge></div><div className="mt-3 grid grid-cols-3 gap-2 text-center text-xs sm:grid-cols-6"><div><p className="font-bold">{run.items_read}</p><p className="text-[var(--text-tertiary)]">read</p></div><div><p className="font-bold">{run.items_imported}</p><p className="text-[var(--text-tertiary)]">imported</p></div><div><p className="font-bold">{run.items_skipped}</p><p className="text-[var(--text-tertiary)]">skipped</p></div><div><p className="font-bold">{run.items_failed}</p><p className="text-[var(--text-tertiary)]">failed</p></div><div><p className="font-bold">{run.provider_request_count}</p><p className="text-[var(--text-tertiary)]">requests</p></div><div><p className="font-bold">{run.attachment_count}</p><p className="text-[var(--text-tertiary)]">attachments</p></div></div></div>) : <EmptyState icon={<ArrowsClockwise size={28} />} title="No sync runs" description="A read-only sandbox ingestion will create traceable sync history." />}</div></Card>
        <Card className="ak-tail-integrations-security"><CardHeader title="Provider security controls" description="Foundation controls active before any live connector is enabled" action={<Badge tone="success">Fail-safe</Badge>} /><div className="space-y-3 p-5">{[
          ["Encrypted credential references", "Fernet envelope encryption with key rotation versioning", "success"],
          ["OAuth + token rotation", "PKCE authorization, encrypted refresh tokens and bounded access-token rotation", "success"],
          ["Signed webhooks", "HMAC SHA-256, replay window and event deduplication", "success"],
          ["Incremental Google sync", "Gmail history-ID and Calendar sync-token cursors with bounded fallback and request budgets", "success"],
          ["Outbound delivery", "Email, WhatsApp, social and external writes remain disabled", "warning"]
        ].map(([title, detail, tone]) => <div key={title} className="ak-tail-integration-security-row rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4"><div className="flex items-start justify-between gap-3"><div><p className="text-sm font-bold">{title}</p><p className="mt-1 text-xs leading-5 text-[var(--text-secondary)]">{detail}</p></div>{tone === "success" ? <CheckCircle size={19} className="text-[var(--status-success)]" /> : <WarningCircle size={19} className="text-[var(--status-warning)]" />}</div></div>)}</div></Card>
      </div>

      {selected?.provider_key === "gmail" ? <Card className="ak-tail-integrations-attachments"><CardHeader title="Gmail attachment metadata" description="Filename, MIME type and size are indexed; attachment bodies are not downloaded." action={<Badge>{attachments.length} metadata records</Badge>} /><div className="grid gap-3 p-5 md:grid-cols-2 xl:grid-cols-3">{attachments.length ? attachments.slice(0, 12).map((item) => <div key={item.id} className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4"><div className="flex items-start justify-between gap-3"><div><p className="text-sm font-bold break-all">{item.filename || "Unnamed attachment"}</p><p className="mt-1 text-xs text-[var(--text-secondary)]">{item.mime_type} · {Math.max(1, Math.round(item.size_bytes / 1024))} KB</p></div><Badge tone="info">{item.download_status}</Badge></div><p className="mt-3 text-xs text-[var(--text-tertiary)]">Provider message {item.provider_message_id.slice(0, 12)} · body not downloaded</p></div>) : <div className="md:col-span-2 xl:col-span-3"><EmptyState icon={<Database size={28} />} title="No attachment metadata" description="Read-only Gmail sync will index safe metadata without downloading attachment content." /></div>}</div></Card> : null}
    </div>
  );
}
