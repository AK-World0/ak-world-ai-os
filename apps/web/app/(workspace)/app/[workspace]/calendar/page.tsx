"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { useParams } from "next/navigation";
import {
  ArrowsClockwise,
  CalendarDots,
  CheckCircle,
  Clock,
  ShieldCheck,
  WarningCircle
} from "@phosphor-icons/react";
import { Badge, Button, Card, CardHeader, EmptyState, Notice, PageHeader, Skeleton } from "@ak-world/ui";
import { apiFetch, formatRelativeTime } from "../../../../../lib/api-client";
import type {
  CalendarEventRead,
  ConnectorMonitoringRead,
  GmailSyncJobRead,
  IntegrationConnectionRead,
  RoutingRuleRead
} from "../../../../../lib/api-types";

function sameDay(left: Date, right: Date): boolean {
  return left.getFullYear() === right.getFullYear()
    && left.getMonth() === right.getMonth()
    && left.getDate() === right.getDate();
}

function shortTime(value: string): string {
  return new Date(value).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

export default function CalendarMeetingsPage() {
  const params = useParams<{ workspace: string }>();
  const workspace = params.workspace ?? "ak-world";
  const [events, setEvents] = useState<CalendarEventRead[]>([]);
  const [connections, setConnections] = useState<IntegrationConnectionRead[]>([]);
  const [rules, setRules] = useState<RoutingRuleRead[]>([]);
  const [monitor, setMonitor] = useState<ConnectorMonitoringRead | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [info, setInfo] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [nextEvents, nextConnections, nextRules, nextMonitor] = await Promise.all([
        apiFetch<CalendarEventRead[]>(`/api/backend/api/v1/workspaces/${workspace}/integrations/calendar/events`),
        apiFetch<IntegrationConnectionRead[]>(`/api/backend/api/v1/workspaces/${workspace}/integrations/connections`),
        apiFetch<RoutingRuleRead[]>(`/api/backend/api/v1/workspaces/${workspace}/integrations/routing-rules`),
        apiFetch<ConnectorMonitoringRead>(`/api/backend/api/v1/workspaces/${workspace}/integrations/monitoring`)
      ]);
      setEvents(nextEvents);
      setConnections(nextConnections);
      setRules(nextRules);
      setMonitor(nextMonitor);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to load calendar data");
    } finally {
      setLoading(false);
    }
  }, [workspace]);

  useEffect(() => {
    void load();
  }, [load]);

  const calendar = useMemo(
    () => connections.find((item) => item.provider_key === "google_calendar") ?? null,
    [connections]
  );

  const now = new Date();
  const monthLabel = now.toLocaleDateString([], { month: "long", year: "numeric" });
  const monthStart = new Date(now.getFullYear(), now.getMonth(), 1);
  const leadingDays = monthStart.getDay();
  const calendarDays = Array.from({ length: 42 }, (_, index) => {
    const date = new Date(now.getFullYear(), now.getMonth(), index - leadingDays + 1);
    const dayEvents = events.filter((event) => sameDay(new Date(event.start_at), date));
    return { date, dayEvents, inMonth: date.getMonth() === now.getMonth() };
  });
  const upcomingEvents = [...events]
    .filter((event) => new Date(event.end_at).getTime() >= now.getTime())
    .sort((left, right) => new Date(left.start_at).getTime() - new Date(right.start_at).getTime())
    .slice(0, 8);

  async function sync() {
    if (!calendar) return;
    setError(null);
    setInfo(null);
    try {
      const job = await apiFetch<GmailSyncJobRead>(
        `/api/backend/api/v1/workspaces/${workspace}/integrations/connections/${calendar.id}/calendar/sync`,
        {
          method: "POST",
          body: JSON.stringify({
            trigger_type: "manual",
            idempotency_key: `calendar-${Date.now()}`
          })
        }
      );
      setInfo(`Read-only calendar sync queued as ${job.job_id.slice(0, 8)}. Run it from Job / Run Center.`);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to queue sync");
    }
  }

  if (loading) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-28" />
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {Array.from({ length: 4 }).map((_, index) => <Skeleton key={index} className="h-28" />)}
        </div>
        <Skeleton className="h-[660px]" />
      </div>
    );
  }

  return (
    <div className="ak-tail-calendar space-y-6">
      <PageHeader
        badges={<><Badge tone="brand">Module 20</Badge><Badge tone="success">Google Calendar read-only</Badge><Badge>Outbound disabled</Badge></>}
        title="Calendar & Meetings"
        description="Live internal calendar mirror, connector monitoring and governed routing rules. This sprint reads and mirrors events only; it cannot create, edit, delete or RSVP to calendar events."
        actions={<div className="flex gap-2"><Button variant="secondary" onClick={() => void load()}><ArrowsClockwise size={16} />Refresh</Button><Button onClick={() => void sync()} disabled={!calendar}><CalendarDots size={16} />Queue read-only sync</Button></div>}
      />

      {error ? <Notice tone="danger" icon={<WarningCircle size={19} />} title="Calendar operation failed">{error}</Notice> : null}
      {info ? <Notice tone="success" icon={<CheckCircle size={19} />} title="Sync queued">{info}</Notice> : null}
      <Notice tone="info" icon={<ShieldCheck size={19} />} title="Safety boundary">No calendar writes, attendee changes, invitations, RSVP updates or external messages are enabled.</Notice>

      <section className="ak-tail-calendar-metrics" aria-label="Calendar overview">
        <article><span><CalendarDots size={20} weight="duotone" /></span><div><small>Upcoming Events</small><strong>{monitor?.calendar_events_upcoming ?? 0}</strong><p>Read-only mirrored events</p></div></article>
        <article><span><CheckCircle size={20} weight="duotone" /></span><div><small>Healthy Connectors</small><strong>{monitor?.healthy_connections ?? 0}</strong><p>{monitor?.stale_connections ?? 0} stale</p></div></article>
        <article><span><Clock size={20} weight="duotone" /></span><div><small>Sync Runs · 24h</small><strong>{monitor?.sync_runs_24h ?? 0}</strong><p>{monitor?.failed_sync_runs_24h ?? 0} failed</p></div></article>
        <article><span><ShieldCheck size={20} weight="duotone" /></span><div><small>Routing Rules</small><strong>{rules.length}</strong><p>Suggestion-only by default</p></div></article>
      </section>

      <section className="ak-tail-calendar-dashboard">
        <article className="ak-tail-calendar-panel ak-tail-calendar-month">
          <header>
            <div><small>READ-ONLY MONTH VIEW</small><h2>{monthLabel}</h2><p>Mirrored Google Calendar events grouped by local browser date.</p></div>
            <Badge tone="success">Current month</Badge>
          </header>
          <div className="ak-tail-calendar-weekdays">
            {["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"].map((day) => <span key={day}>{day}</span>)}
          </div>
          <div className="ak-tail-calendar-grid">
            {calendarDays.map(({ date, dayEvents, inMonth }) => (
              <div key={date.toISOString()} className={`${inMonth ? "" : "is-muted"} ${sameDay(date, now) ? "is-today" : ""}`}>
                <span>{date.getDate()}</span>
                <div>
                  {dayEvents.slice(0, 2).map((event) => <p key={event.id}><strong>{shortTime(event.start_at)}</strong>{event.title}</p>)}
                  {dayEvents.length > 2 ? <small>+{dayEvents.length - 2} more</small> : null}
                </div>
              </div>
            ))}
          </div>
        </article>

        <aside className="ak-tail-calendar-panel ak-tail-calendar-agenda">
          <header><div><small>LIVE MIRROR</small><h2>Upcoming Schedule</h2><p>Provider records only. No event write actions are exposed.</p></div><Badge>{upcomingEvents.length}</Badge></header>
          <div className="ak-tail-calendar-agenda-list">
            {upcomingEvents.length ? upcomingEvents.map((event) => (
              <div key={event.id}>
                <span><strong>{new Date(event.start_at).getDate()}</strong><small>{new Date(event.start_at).toLocaleDateString([], { month: "short" })}</small></span>
                <div><strong>{event.title}</strong><p>{shortTime(event.start_at)} · {event.organizer_email ?? "No organizer"}</p><small>{event.attendees.length} attendee(s) · {event.provider_status}</small></div>
              </div>
            )) : <p>No upcoming mirrored events.</p>}
          </div>
        </aside>
      </section>

      <section className="ak-tail-calendar-lower-grid">
        <Card className="ak-tail-calendar-support-card">
          <CardHeader title="Upcoming mirrored events" description="Provider event IDs, organizers and attendee metadata are preserved for traceability." />
          {events.length === 0 ? <EmptyState icon={<CalendarDots size={24} />} title="No calendar events yet" description="Create a Google Calendar sandbox connection in Integrations and queue a read-only sync." /> : <div className="divide-y divide-[var(--border-subtle)]">{events.map((event) => <div key={event.id} className="grid gap-3 p-5 md:grid-cols-[160px_1fr_auto]"><div><p className="font-bold">{new Date(event.start_at).toLocaleString()}</p><p className="text-xs text-[var(--text-tertiary)]">{formatRelativeTime(event.start_at)}</p></div><div><p className="font-semibold">{event.title}</p><p className="mt-1 text-xs text-[var(--text-secondary)]">{event.organizer_email ?? "No organizer"} · {event.attendees.length} attendee(s)</p></div><Badge tone="success">{event.provider_status}</Badge></div>)}</div>}
        </Card>

        <Card className="ak-tail-calendar-support-card">
          <CardHeader title="Routing rules" description="Inbound email/calendar signals can be classified for CRM, support, tasks or meetings without external action." />
          <div className="space-y-3 p-5">
            {rules.length === 0 ? <p className="text-sm text-[var(--text-secondary)]">No rules yet. Create them from Integrations API or admin tooling.</p> : rules.map((rule) => <div key={rule.id} className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4"><div className="flex items-start justify-between gap-3"><p className="text-sm font-semibold">{rule.name}</p><Badge tone={rule.requires_human_review ? "warning" : "info"}>{rule.destination}</Badge></div><p className="mt-2 text-xs text-[var(--text-secondary)]">{rule.source_type} · priority {rule.priority} · {rule.action_mode.replaceAll("_", " ")}</p></div>)}
          </div>
        </Card>
      </section>
    </div>
  );
}
