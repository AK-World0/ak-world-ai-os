"use client";

import Link from "next/link";
import { useParams, usePathname } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";
import { ArrowRight } from "@phosphor-icons/react/ArrowRight";
import { Bell } from "@phosphor-icons/react/Bell";
import { CaretDown } from "@phosphor-icons/react/CaretDown";
import { CheckCircle } from "@phosphor-icons/react/CheckCircle";
import { Command } from "@phosphor-icons/react/Command";
import { List } from "@phosphor-icons/react/List";
import { MagnifyingGlass } from "@phosphor-icons/react/MagnifyingGlass";
import { Moon } from "@phosphor-icons/react/Moon";
import { Pulse } from "@phosphor-icons/react/Pulse";
import { SignOut } from "@phosphor-icons/react/SignOut";
import { Sparkle } from "@phosphor-icons/react/Sparkle";
import { Sun } from "@phosphor-icons/react/Sun";
import { WarningCircle } from "@phosphor-icons/react/WarningCircle";
import { X } from "@phosphor-icons/react/X";
import { Avatar, Badge, Button, cn } from "@ak-world/ui";
import { useAuth } from "../auth/auth-provider";
import { apiFetch, formatRelativeTime } from "../../lib/api-client";
import type { ApprovalRead, JobRead } from "../../lib/api-types";
import { flattenedNavigation, getNavigationItemByPath, navigationGroups } from "../../lib/navigation";

type Drawer = "search" | "notifications" | "approvals" | "copilot" | "account" | null;
type Theme = "light" | "dark";

const THEME_STORAGE_KEY = "ak-world-ai-os-theme";

function getWorkspaceBase(workspace: string) {
  return `/app/${workspace}`;
}

function resolveInitialTheme(): Theme {
  if (typeof window === "undefined") return "light";
  const saved = window.localStorage.getItem(THEME_STORAGE_KEY);
  if (saved === "light" || saved === "dark") return saved;
  return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

function roleLabel(role: string) {
  return role.replaceAll("_", " ").replace(/\b\w/g, (letter) => letter.toUpperCase());
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const params = useParams<{ workspace: string }>();
  const { user, workspace: workspaceContext, workspaces, logout } = useAuth();
  const workspace = params.workspace ?? workspaceContext.slug;
  const base = getWorkspaceBase(workspace);

  const [mobileOpen, setMobileOpen] = useState(false);
  const [drawer, setDrawer] = useState<Drawer>(null);
  const [theme, setTheme] = useState<Theme>("light");
  const [searchQuery, setSearchQuery] = useState("");
  const [approvalPreview, setApprovalPreview] = useState<ApprovalRead[]>([]);
  const [jobPreview, setJobPreview] = useState<JobRead[]>([]);
  const [controlLoading, setControlLoading] = useState(false);

  const currentItem = useMemo(() => getNavigationItemByPath(pathname, base), [base, pathname]);
  const currentLabel = currentItem?.label ?? "AK World OS";
  const pendingApprovals = approvalPreview.filter((item) => item.status === "pending");
  const runningJobs = jobPreview.filter((item) => item.status === "running");
  const attentionJobs = jobPreview.filter((item) => item.status === "failed");

  const searchResults = useMemo(() => {
    const query = searchQuery.trim().toLowerCase();
    if (!query) return flattenedNavigation.slice(0, 8);
    return flattenedNavigation
      .filter((item) => `${item.label} ${item.group} ${item.module ?? ""}`.toLowerCase().includes(query))
      .slice(0, 12);
  }, [searchQuery]);

  const loadControlData = useCallback(async () => {
    setControlLoading(true);
    try {
      const [approvals, jobs] = await Promise.all([
        apiFetch<ApprovalRead[]>(`/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/approvals`),
        apiFetch<JobRead[]>(`/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/jobs`)
      ]);
      setApprovalPreview(approvals);
      setJobPreview(jobs);
    } catch {
      setApprovalPreview([]);
      setJobPreview([]);
    } finally {
      setControlLoading(false);
    }
  }, [workspace]);

  useEffect(() => {
    const initial = resolveInitialTheme();
    document.documentElement.dataset.theme = initial;
    setTheme(initial);
  }, []);

  useEffect(() => {
    void loadControlData();
    const interval = window.setInterval(() => void loadControlData(), 60_000);
    return () => window.clearInterval(interval);
  }, [loadControlData]);

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setDrawer("search");
      }
      if (event.key === "Escape") {
        setDrawer(null);
        setMobileOpen(false);
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  useEffect(() => {
    const shouldLock = Boolean(drawer) || mobileOpen;
    if (!shouldLock) return;
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.body.style.overflow = previousOverflow;
    };
  }, [drawer, mobileOpen]);

  useEffect(() => {
    setMobileOpen(false);
    setDrawer(null);
    setSearchQuery("");
  }, [pathname]);

  function toggleTheme() {
    const next: Theme = theme === "light" ? "dark" : "light";
    document.documentElement.dataset.theme = next;
    window.localStorage.setItem(THEME_STORAGE_KEY, next);
    setTheme(next);
  }

  function openDrawer(next: Exclude<Drawer, null>) {
    setDrawer(next);
    if (next !== "search") setSearchQuery("");
    if (next === "approvals" || next === "notifications") void loadControlData();
  }

  return (
    <div className="min-h-screen bg-[var(--surface-canvas)] text-[var(--text-primary)]">
      <a href="#main-content" className="fixed left-4 top-3 z-[100] -translate-y-24 rounded-[var(--radius-md)] bg-[var(--ak-brand-600)] px-4 py-2 text-sm font-semibold text-white transition-transform focus:translate-y-0">Skip to main content</a>

      {mobileOpen ? <button type="button" aria-label="Close navigation overlay" className="fixed inset-0 z-40 bg-[var(--surface-overlay)] lg:hidden" onClick={() => setMobileOpen(false)} /> : null}

      <aside aria-label="Primary navigation" className={cn("fixed inset-y-0 left-0 z-50 flex w-[var(--sidebar-width)] flex-col border-r border-[var(--border-subtle)] bg-[var(--surface-sidebar)] transition-transform duration-200 lg:translate-x-0", mobileOpen ? "translate-x-0" : "-translate-x-full")}>
        <div className="flex h-[var(--header-height)] items-center justify-between border-b border-[var(--border-subtle)] px-5">
          <Link href={`${base}/home`} className="flex items-center gap-3" aria-label="AK World AI Business OS home">
            <span className="flex h-10 w-10 items-center justify-center rounded-[14px] bg-gradient-to-br from-[var(--ak-brand-600)] to-[var(--ak-accent-500)] text-sm font-black text-white">AK</span>
            <span><span className="block text-sm font-bold tracking-tight">AK WORLD</span><span className="block text-[10px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">AI Business OS</span></span>
          </Link>
          <button type="button" className="rounded-lg p-2 text-[var(--text-secondary)] lg:hidden" onClick={() => setMobileOpen(false)} aria-label="Close sidebar"><X size={20} /></button>
        </div>

        <div className="border-b border-[var(--border-subtle)] p-4">
          <div className="flex w-full items-center justify-between rounded-[var(--radius-md)] border border-[var(--border-subtle)] bg-[var(--surface-card)] px-3 py-2.5 text-left">
            <span className="flex min-w-0 items-center gap-3"><Avatar name={workspaceContext.name} size="sm" /><span className="min-w-0"><span className="block truncate text-xs font-semibold">{workspaceContext.name}</span><span className="block truncate text-[10px] text-[var(--text-tertiary)]">{workspaceContext.tenant_number} · {roleLabel(workspaceContext.role)}</span></span></span>
            <CaretDown size={14} className="text-[var(--text-tertiary)]" aria-hidden="true" />
          </div>
          {workspaces.length > 1 ? <p className="mt-2 px-1 text-[10px] text-[var(--text-tertiary)]">Workspace switching will be enabled in the next multi-tenant UI sprint.</p> : null}
        </div>

        <nav className="ak-scrollbar flex-1 overflow-y-auto px-3 py-4">
          {navigationGroups.map((group) => (
            <div key={group.label} className="mb-5">
              <p className="mb-2 px-3 text-[10px] font-bold uppercase tracking-[0.14em] text-[var(--text-tertiary)]">{group.label}</p>
              <div className="space-y-1">
                {group.items.map((item) => {
                  const href = `${base}${item.href}`;
                  const active = pathname === href;
                  const Icon = item.icon;
                  return (
                    <Link key={item.label} href={href} aria-current={active ? "page" : undefined} onClick={() => setMobileOpen(false)} className={cn("flex items-center gap-3 rounded-[var(--radius-md)] px-3 py-2.5 text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--ak-brand-500)]", active ? "bg-[var(--ak-brand-50)] text-[var(--ak-brand-700)]" : "text-[var(--text-secondary)] hover:bg-[var(--surface-muted)] hover:text-[var(--text-primary)]")}>
                      <Icon size={19} weight={active ? "duotone" : "regular"} /><span className="min-w-0 flex-1 truncate">{item.label}</span>{item.module ? <span className="text-[10px] text-[var(--text-tertiary)]">{String(item.module).padStart(2, "0")}</span> : null}
                    </Link>
                  );
                })}
              </div>
            </div>
          ))}
        </nav>

        <div className="border-t border-[var(--border-subtle)] p-4">
          <div className="rounded-[var(--radius-lg)] bg-gradient-to-br from-[var(--ak-brand-600)] to-[#15388f] p-4 text-white">
            <div className="flex items-center gap-2 text-xs font-semibold"><Sparkle size={16} weight="fill" /> Governed mode</div>
            <p className="mt-2 text-[11px] leading-5 text-white/75">Authentication, workspace access, approvals and job controls are connected to the backend. External AI execution remains disabled.</p>
          </div>
        </div>
      </aside>

      <div className="lg:pl-[var(--sidebar-width)]">
        <header className="sticky top-0 z-30 flex h-[var(--header-height)] items-center justify-between border-b border-[var(--border-subtle)] bg-[color:var(--surface-card)]/95 px-4 backdrop-blur md:px-6">
          <div className="flex min-w-0 items-center gap-3">
            <button type="button" className="rounded-lg p-2 text-[var(--text-secondary)] lg:hidden" onClick={() => setMobileOpen(true)} aria-label="Open sidebar"><List size={22} /></button>
            <div className="min-w-0"><p className="truncate text-sm font-semibold">{currentLabel}</p><p className="hidden text-[11px] text-[var(--text-tertiary)] sm:block">{workspaceContext.name} · {roleLabel(workspaceContext.role)}</p></div>
          </div>

          <div className="flex items-center gap-1 sm:gap-2">
            <button type="button" onClick={() => openDrawer("search")} className="hidden h-10 min-w-64 items-center gap-2 rounded-[var(--radius-md)] border border-[var(--border-subtle)] bg-[var(--surface-card)] px-3 text-sm text-[var(--text-tertiary)] md:flex" aria-label="Search modules or run a command"><MagnifyingGlass size={18} /><span className="flex-1 text-left">Search or run a command</span><span className="flex items-center gap-1 rounded-md border border-[var(--border-subtle)] px-1.5 py-0.5 text-[10px]"><Command size={11} /> K</span></button>
            <button type="button" onClick={() => openDrawer("search")} className="rounded-[var(--radius-md)] p-2.5 text-[var(--text-secondary)] hover:bg-[var(--surface-muted)] md:hidden" aria-label="Search modules"><MagnifyingGlass size={20} /></button>
            <button type="button" onClick={() => openDrawer("approvals")} className="relative rounded-[var(--radius-md)] p-2.5 text-[var(--text-secondary)] hover:bg-[var(--surface-muted)]" aria-label={`Open approvals, ${pendingApprovals.length} pending`}><CheckCircle size={20} />{pendingApprovals.length ? <span className="absolute right-0.5 top-0.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-[var(--ak-accent-500)] px-1 text-[9px] font-bold text-white">{pendingApprovals.length}</span> : null}</button>
            <button type="button" onClick={() => openDrawer("notifications")} className="relative rounded-[var(--radius-md)] p-2.5 text-[var(--text-secondary)] hover:bg-[var(--surface-muted)]" aria-label="Open job notifications"><Bell size={20} />{attentionJobs.length ? <span className="absolute right-1.5 top-1.5 h-2 w-2 rounded-full bg-red-500" /> : null}</button>
            <button type="button" onClick={toggleTheme} className="rounded-[var(--radius-md)] p-2.5 text-[var(--text-secondary)] hover:bg-[var(--surface-muted)]" aria-label={`Switch to ${theme === "light" ? "dark" : "light"} theme`}>{theme === "light" ? <Moon size={20} /> : <Sun size={20} />}</button>
            <button type="button" onClick={() => openDrawer("copilot")} className="hidden items-center gap-2 rounded-[var(--radius-md)] bg-[var(--ak-brand-600)] px-3 py-2.5 text-xs font-semibold text-white hover:bg-[var(--ak-brand-700)] sm:flex"><Sparkle size={16} weight="fill" /> Ask AI</button>
            <button type="button" onClick={() => openDrawer("account")} className="rounded-full focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--ak-brand-500)]" aria-label={`Open account menu for ${user.full_name}`}><Avatar name={user.full_name} size="sm" /></button>
          </div>
        </header>

        <main id="main-content" tabIndex={-1} className="mx-auto w-full max-w-[1800px] p-4 outline-none md:p-6 xl:p-8">{children}</main>
      </div>

      {drawer ? (
        <>
          <button type="button" aria-label="Close drawer overlay" className="fixed inset-0 z-[70] bg-[var(--surface-overlay)]" onClick={() => setDrawer(null)} />
          <aside role="dialog" aria-modal="true" aria-labelledby="global-drawer-title" className="fixed inset-y-0 right-0 z-[80] w-full max-w-md border-l border-[var(--border-subtle)] bg-[var(--surface-elevated)] shadow-[var(--shadow-popover)]">
            <div className="flex h-[var(--header-height)] items-center justify-between border-b border-[var(--border-subtle)] px-5"><div><p id="global-drawer-title" className="text-sm font-semibold capitalize">{drawer}</p><p className="text-[11px] text-[var(--text-tertiary)]">Live workspace surface</p></div><button type="button" className="rounded-lg p-2 text-[var(--text-secondary)] hover:bg-[var(--surface-muted)]" onClick={() => setDrawer(null)} aria-label="Close drawer"><X size={20} /></button></div>
            <div className="ak-scrollbar h-[calc(100vh-var(--header-height))] overflow-y-auto p-5">
              {drawer === "search" ? (
                <div>
                  <label htmlFor="global-command-search" className="sr-only">Search modules</label>
                  <div className="flex items-center gap-2 rounded-[var(--radius-md)] border border-[var(--border-subtle)] bg-[var(--surface-card)] px-3 focus-within:border-[var(--ak-brand-500)] focus-within:ring-2 focus-within:ring-[color:rgba(36,87,230,0.14)]"><MagnifyingGlass size={18} className="text-[var(--text-tertiary)]" /><input id="global-command-search" autoFocus value={searchQuery} onChange={(event) => setSearchQuery(event.target.value)} placeholder="Search modules..." className="h-11 flex-1 bg-transparent text-sm outline-none placeholder:text-[var(--text-tertiary)]" /><kbd className="rounded border border-[var(--border-subtle)] px-1.5 py-0.5 text-[10px] text-[var(--text-tertiary)]">Esc</kbd></div>
                  <div className="mt-4 space-y-1">{searchResults.length ? searchResults.map((item) => { const Icon = item.icon; return <Link key={`${item.group}-${item.label}`} href={`${base}${item.href}`} className="flex items-center gap-3 rounded-[var(--radius-md)] px-3 py-3 hover:bg-[var(--surface-muted)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--ak-brand-500)]"><span className="flex h-9 w-9 items-center justify-center rounded-[var(--radius-md)] bg-[var(--ak-brand-50)] text-[var(--ak-brand-700)]"><Icon size={18} weight="duotone" /></span><span className="min-w-0 flex-1"><span className="block truncate text-sm font-semibold">{item.label}</span><span className="block truncate text-[11px] text-[var(--text-tertiary)]">{item.group}{item.module ? ` · Module ${String(item.module).padStart(2, "0")}` : ""}</span></span><ArrowRight size={15} className="text-[var(--text-tertiary)]" /></Link>; }) : <div className="rounded-[var(--radius-md)] border border-dashed border-[var(--border-strong)] p-5 text-center text-sm text-[var(--text-secondary)]">No matching module found.</div>}</div>
                </div>
              ) : drawer === "copilot" ? (
                <div className="space-y-4"><Badge tone="brand">Global AI Copilot</Badge><h2 className="text-lg font-bold">Ask across the current business context</h2><p className="text-sm leading-6 text-[var(--text-secondary)]">The session and workspace are real. Model routing, Company Brain retrieval and tool execution remain disabled until the AI runtime phase.</p><label htmlFor="global-copilot-prompt" className="text-xs font-semibold text-[var(--text-secondary)]">Request</label><textarea id="global-copilot-prompt" className="min-h-36 w-full rounded-[var(--radius-md)] border border-[var(--border-subtle)] bg-[var(--surface-card)] p-3 text-sm outline-none focus:border-[var(--ak-brand-500)]" placeholder={`Ask about ${currentLabel.toLowerCase()}...`} /><Button className="w-full" disabled><Sparkle size={16} weight="fill" /> AI runtime not connected</Button></div>
              ) : drawer === "approvals" ? (
                <div className="space-y-4">
                  <div className="flex items-center justify-between gap-3"><Badge tone={pendingApprovals.some((item) => item.risk_level === "P1") ? "danger" : "warning"}>{pendingApprovals.length} pending</Badge><span className="text-[10px] font-semibold text-[var(--text-tertiary)]">{controlLoading ? "Refreshing..." : "Live API"}</span></div>
                  {pendingApprovals.slice(0, 4).map((item) => <div key={item.id} className="rounded-[var(--radius-lg)] border border-[var(--border-subtle)] p-4"><div className="flex items-start gap-3"><Badge tone={item.risk_level === "P1" ? "danger" : item.risk_level === "P2" ? "warning" : "info"}>{item.risk_level}</Badge><div className="min-w-0"><p className="text-xs font-bold leading-5">{item.title}</p><p className="mt-1 text-[10px] text-[var(--text-tertiary)]">Created {formatRelativeTime(item.created_at)}</p></div></div></div>)}
                  {!pendingApprovals.length ? <p className="rounded-[var(--radius-md)] bg-[var(--surface-muted)] p-4 text-sm text-[var(--text-secondary)]">No pending approvals.</p> : null}
                  <Link href={`${base}/approvals`} className="flex h-10 w-full items-center justify-center gap-2 rounded-[var(--radius-md)] bg-[var(--ak-brand-600)] px-4 text-sm font-semibold text-white hover:bg-[var(--ak-brand-700)]">Open Approval Center <ArrowRight size={16} /></Link>
                </div>
              ) : drawer === "notifications" ? (
                <div className="space-y-4">
                  {attentionJobs.slice(0, 3).map((job) => <div key={job.id} className="rounded-[var(--radius-lg)] border border-[var(--border-subtle)] p-4"><div className="flex items-start gap-3"><WarningCircle size={19} className="mt-0.5 shrink-0 text-[var(--warning-text)]" /><div><p className="text-xs font-bold">{job.name}</p><p className="mt-1 text-[11px] leading-5 text-[var(--text-secondary)]">{job.error_message ?? "Job requires attention."}</p></div></div></div>)}
                  <div className="rounded-[var(--radius-lg)] border border-[var(--border-subtle)] p-4"><div className="flex items-start gap-3"><Pulse size={19} className="mt-0.5 shrink-0 text-[var(--success-text)]" /><div><p className="text-xs font-bold">{runningJobs.length} jobs are running</p><p className="mt-1 text-[11px] leading-5 text-[var(--text-secondary)]">Live status from the governed job registry.</p></div></div></div>
                  <Link href={`${base}/jobs`} className="flex h-10 w-full items-center justify-center gap-2 rounded-[var(--radius-md)] border border-[var(--border-subtle)] bg-[var(--surface-card)] px-4 text-sm font-semibold hover:bg-[var(--surface-muted)]">Open Job / Run Center <ArrowRight size={16} /></Link>
                </div>
              ) : drawer === "account" ? (
                <div className="space-y-5">
                  <div className="flex items-center gap-3"><Avatar name={user.full_name} size="lg" /><div className="min-w-0"><p className="truncate text-sm font-bold">{user.full_name}</p><p className="truncate text-xs text-[var(--text-secondary)]">{user.email}</p></div></div>
                  <div className="rounded-[var(--radius-lg)] border border-[var(--border-subtle)] p-4"><p className="text-[10px] font-bold uppercase tracking-[0.08em] text-[var(--text-tertiary)]">Current workspace</p><p className="mt-2 text-sm font-semibold">{workspaceContext.name}</p><div className="mt-3 flex flex-wrap gap-2"><Badge tone="brand">{workspaceContext.tenant_number}</Badge><Badge>{roleLabel(workspaceContext.role)}</Badge>{user.is_platform_admin ? <Badge tone="warning">Platform admin</Badge> : null}</div><p className="mt-3 text-xs text-[var(--text-secondary)]">{workspaceContext.permissions.length} active permissions loaded from the backend.</p></div>
                  <Button variant="secondary" className="w-full" onClick={() => void logout()}><SignOut size={16} /> Sign out securely</Button>
                </div>
              ) : null}
            </div>
          </aside>
        </>
      ) : null}
    </div>
  );
}
