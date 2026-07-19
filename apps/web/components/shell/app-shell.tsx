"use client";

import Link from "next/link";
import { useParams, usePathname, useRouter } from "next/navigation";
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
import { LockKey } from "@phosphor-icons/react/LockKey";
import { Sparkle } from "@phosphor-icons/react/Sparkle";
import { Sun } from "@phosphor-icons/react/Sun";
import { WarningCircle } from "@phosphor-icons/react/WarningCircle";
import { X } from "@phosphor-icons/react/X";
import { Avatar, Badge, Button, cn } from "@ak-world/ui";
import { useAuth } from "../auth/auth-provider";
import { apiFetch, formatRelativeTime } from "../../lib/api-client";
import { moduleKeyForHref } from "../../lib/entitlements";
import type { AIExecutionRead, ApprovalRead, JobRead } from "../../lib/api-types";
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

const railItems = [
  { label: "Dashboard", href: "/home", icon: "ph-squares-four" },
  { label: "Analytics", href: "/intelligence/revenue", icon: "ph-chart-line-up" },
  { label: "AI Workspace", href: "/ai", icon: "ph-cube" },
  { label: "Agents", href: "/workforce/agents", icon: "ph-users-three" },
  { label: "Projects", href: "/projects", icon: "ph-kanban" },
  { label: "Company Brain", href: "/brain", icon: "ph-brain" },
  { label: "Settings", href: "/governance", icon: "ph-gear" }
] as const;

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const params = useParams<{ workspace: string }>();
  const router = useRouter();
  const { user, workspace: workspaceContext, workspaces, logout, hasModule, hasPermission } = useAuth();
  const workspace = params.workspace ?? workspaceContext.slug;
  const base = getWorkspaceBase(workspace);

  const [mobileOpen, setMobileOpen] = useState(false);
  const [drawer, setDrawer] = useState<Drawer>(null);
  const [theme, setTheme] = useState<Theme>("light");
  const [searchQuery, setSearchQuery] = useState("");
  const [approvalPreview, setApprovalPreview] = useState<ApprovalRead[]>([]);
  const [jobPreview, setJobPreview] = useState<JobRead[]>([]);
  const [controlLoading, setControlLoading] = useState(false);
  const [copilotPrompt, setCopilotPrompt] = useState("");
  const [copilotResult, setCopilotResult] = useState<AIExecutionRead | null>(null);
  const [copilotLoading, setCopilotLoading] = useState(false);
  const [copilotError, setCopilotError] = useState<string | null>(null);

  const currentItem = useMemo(() => getNavigationItemByPath(pathname, base), [base, pathname]);
  const currentLabel = currentItem?.label ?? "AI Dashboard";
  const pendingApprovals = approvalPreview.filter((item) => item.status === "pending");
  const runningJobs = jobPreview.filter((item) => item.status === "running");
  const attentionJobs = jobPreview.filter((item) => item.status === "failed");
  const accessibleNavigation = useMemo(
    () => flattenedNavigation.filter((item) => hasModule(moduleKeyForHref(item.href))),
    [hasModule]
  );

  const searchResults = useMemo(() => {
    const query = searchQuery.trim().toLowerCase();
    if (!query) return accessibleNavigation.slice(0, 8);
    return accessibleNavigation
      .filter((item) => `${item.label} ${item.group} ${item.module ?? ""}`.toLowerCase().includes(query))
      .slice(0, 12);
  }, [accessibleNavigation, searchQuery]);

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

  async function runGlobalCopilot() {
    const prompt = copilotPrompt.trim();
    if (!prompt || copilotLoading) return;
    setCopilotLoading(true);
    setCopilotError(null);
    setCopilotResult(null);
    try {
      const execution = await apiFetch<AIExecutionRead>(
        `/api/backend/api/v1/workspaces/${encodeURIComponent(workspace)}/ai/execute`,
        {
          method: "POST",
          body: JSON.stringify({
            task_type: "text.safe_analysis",
            input_text: prompt,
            instruction: `Act as the AK World Global AI Copilot for the ${currentLabel} workspace. Analyze the request using the current business context label only. Do not claim access to data that was not provided and do not perform external actions.`,
            idempotency_key: `global-copilot-${Date.now()}`,
            max_output_tokens: 700,
            metadata: {
              surface: "global_copilot",
              workspace_label: currentLabel,
              external_actions_requested: false
            }
          })
        }
      );
      setCopilotResult(execution);
    } catch (caught) {
      setCopilotError(caught instanceof Error ? caught.message : "Global AI Copilot execution failed.");
    } finally {
      setCopilotLoading(false);
    }
  }

  const copilotAvailable = hasModule("ai_workspace") && hasPermission("ai.execute");

  return (
    <div className="dreams-live-shell min-h-screen text-[var(--text-primary)]">
      <a
        href="#main-content"
        className="fixed left-4 top-3 z-[100] -translate-y-24 rounded-lg bg-[#7a13f0] px-4 py-2 text-sm font-semibold text-white transition-transform focus:translate-y-0"
      >
        Skip to main content
      </a>

      {mobileOpen ? (
        <button
          type="button"
          aria-label="Close navigation overlay"
          className="fixed inset-0 z-40 bg-black/45 lg:hidden"
          onClick={() => setMobileOpen(false)}
        />
      ) : null}

      <aside
        aria-label="Primary navigation"
        className={cn(
          "dreams-live-sidebar fixed inset-y-0 left-0 z-50 transition-transform duration-200 lg:translate-x-0",
          mobileOpen ? "translate-x-0" : "-translate-x-full"
        )}
      >
        <div className="dreams-live-rail">
          <Link href={`${base}/home`} className="dreams-live-rail__logo" aria-label="AK World AI home">
            <img
              src="/ui-original/dreams/assets/favicon-C-ZYXPLn.png"
              alt=""
              width={40}
              height={40}
            />
          </Link>

          <nav className="dreams-live-rail__items" aria-label="Quick navigation">
            {railItems.filter((item) => hasModule(moduleKeyForHref(item.href))).map((item) => {
              const href = `${base}${item.href}`;
              const active = pathname === href || (item.href !== "/home" && pathname.startsWith(href));
              return (
                <Link
                  key={item.label}
                  href={href}
                  title={item.label}
                  aria-label={item.label}
                  aria-current={active ? "page" : undefined}
                  className={cn("dreams-live-rail__item", active && "is-active")}
                >
                  <i className={`ph-duotone ${item.icon}`} aria-hidden="true" />
                </Link>
              );
            })}
          </nav>

          <button
            type="button"
            onClick={() => openDrawer("account")}
            className="dreams-live-rail__avatar"
            aria-label={`Open account menu for ${user.full_name}`}
          >
            <img
              src="/ui-original/dreams/assets/avatar-01-C0dz1640.jpg"
              alt=""
              width={38}
              height={38}
            />
          </button>
        </div>

        <div className="dreams-live-menu">
          <div className="dreams-live-menu__brand">
            <Link href={`${base}/home`} className="flex min-w-0 items-center gap-3">
              <img
                src="/ui-original/dreams/assets/favicon-C-ZYXPLn.png"
                alt=""
                width={38}
                height={38}
                className="h-9 w-9 shrink-0"
              />
              <span className="min-w-0">
                <span className="block truncate text-[17px] font-bold tracking-[-0.02em] text-[#15111e] dark:text-white">
                  AK WORLD <span className="dreams-gradient-text">AI</span>
                </span>
                <span className="block truncate text-[10px] font-medium uppercase tracking-[0.14em] text-[#7b7286]">
                  Business Operating System
                </span>
              </span>
            </Link>
            <button
              type="button"
              className="rounded-lg p-2 text-[#7b7286] lg:hidden"
              onClick={() => setMobileOpen(false)}
              aria-label="Close sidebar"
            >
              <X size={19} />
            </button>
          </div>

          <div className="dreams-live-menu__workspace">
            <div className="flex min-w-0 items-center gap-3">
              <Avatar name={workspaceContext.name} size="sm" />
              <span className="min-w-0">
                <span className="block truncate text-xs font-semibold text-[#20192b] dark:text-white">
                  {workspaceContext.name}
                </span>
                <span className="block truncate text-[10px] text-[#8b8494]">
                  {workspaceContext.tenant_number} · {roleLabel(workspaceContext.role)}
                </span>
              </span>
            </div>
            <CaretDown size={14} className="text-[#8b8494]" aria-hidden="true" />
          </div>

          {workspaces.length > 1 ? (
            <div className="px-4 pb-3">
              <label htmlFor="workspace-switcher" className="sr-only">Switch workspace</label>
              <select
                id="workspace-switcher"
                value={workspaceContext.slug}
                onChange={(event) => router.push(`/app/${encodeURIComponent(event.target.value)}/home`)}
                className="h-9 w-full rounded-lg border border-[#ded8e4] bg-white px-2 text-[11px] font-semibold text-[#2f1d44] outline-none dark:border-[#3a3244] dark:bg-[#211b29] dark:text-white"
              >
                {workspaces.map((item) => (
                  <option key={item.id} value={item.slug}>
                    {item.name} · {item.plan_name ?? "Unconfigured"}
                  </option>
                ))}
              </select>
            </div>
          ) : null}

          <nav className="dreams-live-menu__nav ak-scrollbar">
            {navigationGroups.map((group) => ({ ...group, items: group.items.filter((item) => hasModule(moduleKeyForHref(item.href))) })).filter((group) => group.items.length > 0).map((group) => (
              <div key={group.label} className="dreams-live-menu__group">
                <p className="dreams-live-menu__title">{group.label}</p>
                <div className="space-y-1">
                  {group.items.map((item) => {
                    const href = `${base}${item.href}`;
                    const active = pathname === href;
                    const Icon = item.icon;
                    return (
                      <Link
                        key={item.label}
                        href={href}
                        aria-current={active ? "page" : undefined}
                        onClick={() => setMobileOpen(false)}
                        className={cn("dreams-live-menu__link", active && "is-active")}
                      >
                        <Icon size={17} weight={active ? "duotone" : "regular"} />
                        <span className="min-w-0 flex-1 truncate">{item.label}</span>
                        {item.module ? (
                          <span className="text-[9px] text-[#a19aa9]">
                            {String(item.module).padStart(2, "0")}
                          </span>
                        ) : null}
                      </Link>
                    );
                  })}
                </div>
              </div>
            ))}
          </nav>

          <div className="dreams-live-plan">
            <div className="flex items-center justify-between gap-3">
              <div>
                <p className="text-[11px] text-[#7c7188]">Current plan</p>
                <p className="mt-0.5 text-xs font-semibold text-[#2f1d44] dark:text-white">{workspaceContext.plan_name ?? "Unconfigured"}</p>
              </div>
              <Sparkle size={18} weight="fill" className="text-[#7a13f0]" />
            </div>
            <div className="mt-4 flex gap-1">
              {Array.from({ length: 12 }).map((_, index) => (
                <span key={index} className={cn("h-6 w-1.5 rounded-full", index < 9 ? "bg-[#7a13f0]" : "bg-[#e9d7fe]")} />
              ))}
            </div>
            <p className="mt-3 text-[10px] leading-4 text-[#7c7188]">
              {workspaceContext.subscription_status} subscription · {workspaceContext.allowed_modules.filter((item) => !item.endsWith("_api")).length} module surfaces enabled.
            </p>
          </div>
        </div>
      </aside>

      <div className="dreams-live-stage">
        <header className="dreams-live-topbar">
          <div className="flex min-w-0 items-center gap-3">
            <button
              type="button"
              className="dreams-live-circle-button lg:hidden"
              onClick={() => setMobileOpen(true)}
              aria-label="Open sidebar"
            >
              <List size={21} />
            </button>

            <button
              type="button"
              onClick={() => openDrawer("search")}
              className="dreams-live-search hidden lg:flex"
              aria-label="Search agents or tools"
            >
              <MagnifyingGlass size={17} />
              <span className="flex-1 text-left">Search Agents or Tools...</span>
              <span className="dreams-live-kbd"><Command size={11} /> K</span>
            </button>

            {hasModule("creative") ? (
              <Link href={`${base}/creative`} className="dreams-live-toplink hidden xl:inline-flex">
                AI Studio <CaretDown size={12} />
              </Link>
            ) : null}
            {hasModule("ai_tools") ? (
              <Link href={`${base}/ai-tools`} className="dreams-live-toplink hidden xl:inline-flex">
                AI Tools <CaretDown size={12} />
              </Link>
            ) : null}
          </div>

          <div className="flex items-center gap-1.5 sm:gap-2">
            {user.is_platform_admin ? (
              <Link href={`${base}/platform-admin`} className="dreams-live-toplink hidden xl:inline-flex">
                Platform Admin
              </Link>
            ) : null}
            <Link href={`${base}/billing`} className="dreams-live-upgrade hidden sm:inline-flex">
              <i className="ph-duotone ph-crown" aria-hidden="true" /> Upgrade
            </Link>
            <button
              type="button"
              onClick={() => openDrawer("search")}
              className="dreams-live-circle-button lg:hidden"
              aria-label="Search"
            >
              <MagnifyingGlass size={18} />
            </button>
            <button
              type="button"
              onClick={() => openDrawer("approvals")}
              className="dreams-live-circle-button relative"
              aria-label={`Open approvals, ${pendingApprovals.length} pending`}
            >
              <CheckCircle size={18} />
              {pendingApprovals.length ? <span className="dreams-live-alert-count">{pendingApprovals.length}</span> : null}
            </button>
            <button
              type="button"
              onClick={toggleTheme}
              className="dreams-live-circle-button"
              aria-label={`Switch to ${theme === "light" ? "dark" : "light"} theme`}
            >
              {theme === "light" ? <Moon size={18} /> : <Sun size={18} />}
            </button>
            <button
              type="button"
              onClick={() => openDrawer("notifications")}
              className="dreams-live-circle-button relative"
              aria-label="Open notifications"
            >
              <Bell size={18} />
              {attentionJobs.length ? <span className="dreams-live-alert-dot" /> : null}
            </button>
            <button
              type="button"
              onClick={() => openDrawer("copilot")}
              className="dreams-live-circle-button hidden sm:flex"
              aria-label="Open AI Copilot"
            >
              <Sparkle size={18} weight="fill" />
            </button>
            <button
              type="button"
              onClick={() => openDrawer("account")}
              className="dreams-live-profile"
              aria-label={`Open account menu for ${user.full_name}`}
            >
              <img
                src="/ui-original/dreams/assets/avatar-01-C0dz1640.jpg"
                alt=""
                width={38}
                height={38}
              />
            </button>
          </div>
        </header>

        <main id="main-content" tabIndex={-1} className="dreams-live-main outline-none">
          {children}
        </main>
      </div>

      {drawer ? (
        <>
          <button
            type="button"
            aria-label="Close drawer overlay"
            className="fixed inset-0 z-[70] bg-black/45"
            onClick={() => setDrawer(null)}
          />
          <aside
            role="dialog"
            aria-modal="true"
            aria-labelledby="global-drawer-title"
            className="dreams-live-drawer"
          >
            <div className="dreams-live-drawer__header">
              <div>
                <p id="global-drawer-title" className="text-sm font-semibold capitalize">{drawer}</p>
                <p className="mt-1 text-[11px] text-[#8b8494]">Live workspace surface</p>
              </div>
              <button
                type="button"
                className="dreams-live-circle-button"
                onClick={() => setDrawer(null)}
                aria-label="Close drawer"
              >
                <X size={19} />
              </button>
            </div>

            <div className="ak-scrollbar h-[calc(100vh-72px)] overflow-y-auto p-5">
              {drawer === "search" ? (
                <div>
                  <label htmlFor="global-command-search" className="sr-only">Search modules</label>
                  <div className="dreams-live-drawer-search">
                    <MagnifyingGlass size={18} className="text-[#8b8494]" />
                    <input
                      id="global-command-search"
                      autoFocus
                      value={searchQuery}
                      onChange={(event) => setSearchQuery(event.target.value)}
                      placeholder="Search modules..."
                      className="h-11 flex-1 bg-transparent text-sm outline-none"
                    />
                    <kbd className="dreams-live-kbd">Esc</kbd>
                  </div>
                  <div className="mt-4 space-y-1">
                    {searchResults.length ? searchResults.map((item) => {
                      const Icon = item.icon;
                      return (
                        <Link
                          key={`${item.group}-${item.label}`}
                          href={`${base}${item.href}`}
                          className="dreams-live-search-result"
                        >
                          <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-[#f4ebff] text-[#7a13f0]">
                            <Icon size={18} weight="duotone" />
                          </span>
                          <span className="min-w-0 flex-1">
                            <span className="block truncate text-sm font-semibold">{item.label}</span>
                            <span className="block truncate text-[11px] text-[#8b8494]">
                              {item.group}{item.module ? ` · Module ${String(item.module).padStart(2, "0")}` : ""}
                            </span>
                          </span>
                          <ArrowRight size={15} className="text-[#8b8494]" />
                        </Link>
                      );
                    }) : (
                      <div className="rounded-lg border border-dashed border-[#d8d1df] p-5 text-center text-sm text-[#7c7188]">
                        No matching module found.
                      </div>
                    )}
                  </div>
                </div>
              ) : drawer === "copilot" ? (
                <div className="space-y-4">
                  <div className="flex flex-wrap items-center gap-2"><Badge tone="brand">Global AI Copilot</Badge><Badge tone={copilotAvailable ? "success" : "warning"}>{copilotAvailable ? "Governed runtime ready" : "Plan or permission required"}</Badge></div>
                  <h2 className="text-lg font-bold">Ask across the current business context</h2>
                  <p className="text-sm leading-6 text-[#716a7a] dark:text-[#bbb4c4]">
                    Runs through the same governed AI Gateway as AI Workspace. External tools and business actions remain blocked; provider routing automatically uses the approved internal or configured external text provider.
                  </p>
                  <label htmlFor="global-copilot-prompt" className="text-xs font-semibold">Request</label>
                  <textarea
                    id="global-copilot-prompt"
                    className="min-h-36 w-full rounded-lg border border-[#ded8e4] bg-white p-3 text-sm outline-none dark:border-[#3a3244] dark:bg-[#211b29]"
                    placeholder={`Ask about ${currentLabel.toLowerCase()}...`}
                    value={copilotPrompt}
                    onChange={(event) => setCopilotPrompt(event.target.value)}
                  />
                  <Button className="w-full" disabled={!copilotAvailable || !copilotPrompt.trim() || copilotLoading} onClick={() => void runGlobalCopilot()}><Sparkle size={16} weight="fill" /> {copilotLoading ? "Analyzing..." : "Run governed analysis"}</Button>
                  {copilotError ? <div className="rounded-lg border border-[#f1b7b7] bg-[#fff3f3] p-3 text-xs leading-5 text-[#9f2d2d]">{copilotError}</div> : null}
                  {copilotResult?.output_text ? (
                    <div className="rounded-xl border border-[#ded8e4] bg-white p-4 dark:border-[#3a3244] dark:bg-[#211b29]">
                      <div className="flex flex-wrap items-center justify-between gap-2"><p className="text-xs font-bold">Copilot result</p><Badge>{copilotResult.provider_name ?? "Governed provider"}</Badge></div>
                      <p className="mt-3 whitespace-pre-wrap text-xs leading-6 text-[#625a6b] dark:text-[#c8c1cf]">{copilotResult.output_text}</p>
                      <p className="mt-3 text-[10px] text-[#8b8494]">{copilotResult.total_tokens} tokens · External actions {copilotResult.external_actions_allowed ? "allowed" : "blocked"}</p>
                    </div>
                  ) : null}
                </div>
              ) : drawer === "approvals" ? (
                <div className="space-y-4">
                  <div className="flex items-center justify-between gap-3">
                    <Badge tone={pendingApprovals.some((item) => item.risk_level === "P1") ? "danger" : "warning"}>
                      {pendingApprovals.length} pending
                    </Badge>
                    <span className="text-[10px] font-semibold text-[#8b8494]">
                      {controlLoading ? "Refreshing..." : "Live API"}
                    </span>
                  </div>
                  {pendingApprovals.slice(0, 4).map((item) => (
                    <div key={item.id} className="rounded-xl border border-[#ded8e4] p-4 dark:border-[#3a3244]">
                      <div className="flex items-start gap-3">
                        <Badge tone={item.risk_level === "P1" ? "danger" : item.risk_level === "P2" ? "warning" : "info"}>
                          {item.risk_level}
                        </Badge>
                        <div className="min-w-0">
                          <p className="text-xs font-bold leading-5">{item.title}</p>
                          <p className="mt-1 text-[10px] text-[#8b8494]">Created {formatRelativeTime(item.created_at)}</p>
                        </div>
                      </div>
                    </div>
                  ))}
                  {!pendingApprovals.length ? (
                    <p className="rounded-lg bg-[#f7f4fa] p-4 text-sm text-[#716a7a] dark:bg-[#211b29] dark:text-[#bbb4c4]">
                      No pending approvals.
                    </p>
                  ) : null}
                  <Link href={`${base}/approvals`} className="dreams-live-primary-link">
                    Open Approval Center <ArrowRight size={16} />
                  </Link>
                </div>
              ) : drawer === "notifications" ? (
                <div className="space-y-4">
                  {attentionJobs.slice(0, 3).map((job) => (
                    <div key={job.id} className="rounded-xl border border-[#ded8e4] p-4 dark:border-[#3a3244]">
                      <div className="flex items-start gap-3">
                        <WarningCircle size={19} className="mt-0.5 shrink-0 text-amber-600" />
                        <div>
                          <p className="text-xs font-bold">{job.name}</p>
                          <p className="mt-1 text-[11px] leading-5 text-[#716a7a] dark:text-[#bbb4c4]">
                            {job.error_message ?? "Job requires attention."}
                          </p>
                        </div>
                      </div>
                    </div>
                  ))}
                  <div className="rounded-xl border border-[#ded8e4] p-4 dark:border-[#3a3244]">
                    <div className="flex items-start gap-3">
                      <Pulse size={19} className="mt-0.5 shrink-0 text-emerald-600" />
                      <div>
                        <p className="text-xs font-bold">{runningJobs.length} jobs are running</p>
                        <p className="mt-1 text-[11px] leading-5 text-[#716a7a] dark:text-[#bbb4c4]">
                          Live status from the governed job registry.
                        </p>
                      </div>
                    </div>
                  </div>
                  <Link href={`${base}/jobs`} className="dreams-live-secondary-link">
                    Open Job / Run Center <ArrowRight size={16} />
                  </Link>
                </div>
              ) : drawer === "account" ? (
                <div className="space-y-5">
                  <div className="flex items-center gap-3">
                    <Avatar name={user.full_name} size="lg" />
                    <div className="min-w-0">
                      <p className="truncate text-sm font-bold">{user.full_name}</p>
                      <p className="truncate text-xs text-[#716a7a] dark:text-[#bbb4c4]">{user.email}</p>
                    </div>
                  </div>
                  <div className="rounded-xl border border-[#ded8e4] p-4 dark:border-[#3a3244]">
                    <p className="text-[10px] font-bold uppercase tracking-[0.08em] text-[#8b8494]">Current workspace</p>
                    <p className="mt-2 text-sm font-semibold">{workspaceContext.name}</p>
                    <div className="mt-3 flex flex-wrap gap-2">
                      <Badge tone="brand">{workspaceContext.tenant_number}</Badge>
                      <Badge>{roleLabel(workspaceContext.role)}</Badge>
                      <Badge tone="info">{workspaceContext.plan_name ?? "Unconfigured plan"}</Badge>
                      {user.is_platform_admin ? <Badge tone="warning">Platform admin</Badge> : null}
                    </div>
                    <p className="mt-3 text-xs text-[#716a7a] dark:text-[#bbb4c4]">
                      {workspaceContext.permissions.length} active permissions loaded from the backend.
                    </p>
                  </div>
                  <Link href={`${base}/account-security`} className="dreams-live-secondary-link" onClick={() => setDrawer(null)}>
                    <LockKey size={16} /> Account security
                  </Link>
                  <Button variant="secondary" className="w-full" onClick={() => void logout()}>
                    <SignOut size={16} /> Sign out securely
                  </Button>
                </div>
              ) : null}
            </div>
          </aside>
        </>
      ) : null}
    </div>
  );
}
