"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { useParams, usePathname, useRouter } from "next/navigation";
import { WarningCircle } from "@phosphor-icons/react/WarningCircle";
import { Button, Card, Skeleton } from "@ak-world/ui";
import { apiFetch, ApiClientError } from "../../lib/api-client";
import { moduleKeyForWorkspacePath, moduleLabel } from "../../lib/entitlements";
import type { SessionResponse, UserSummary, WorkspaceContext, WorkspaceSummary } from "../../lib/api-types";

interface AuthContextValue {
  user: UserSummary;
  workspaces: WorkspaceSummary[];
  workspace: WorkspaceContext;
  hasPermission: (permission: string) => boolean;
  hasModule: (moduleKey: string | null) => boolean;
  logout: () => Promise<void>;
  refresh: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const params = useParams<{ workspace: string }>();
  const pathname = usePathname();
  const router = useRouter();
  const workspaceSlug = params.workspace ?? "ak-world";
  const [data, setData] = useState<{ session: SessionResponse; workspace: WorkspaceContext } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [session, workspace] = await Promise.all([
        apiFetch<SessionResponse>("/api/session/me"),
        apiFetch<WorkspaceContext>(`/api/backend/api/v1/workspaces/${encodeURIComponent(workspaceSlug)}/context`)
      ]);
      setData({ session, workspace });
    } catch (caught) {
      if (caught instanceof ApiClientError && caught.status === 401) {
        router.replace(`/login?next=${encodeURIComponent(pathname)}`);
        return;
      }
      if (caught instanceof ApiClientError && caught.status === 404) {
        setError("This workspace is unavailable or your account is not a member.");
      } else {
        setError(caught instanceof Error ? caught.message : "Unable to load the secure workspace session.");
      }
    } finally {
      setLoading(false);
    }
  }, [pathname, router, workspaceSlug]);

  useEffect(() => {
    void load();
  }, [load]);

  const value = useMemo<AuthContextValue | null>(() => {
    if (!data) return null;
    return {
      user: data.session.user,
      workspaces: data.session.workspaces,
      workspace: data.workspace,
      hasPermission: (permission) => data.workspace.permissions.includes(permission) || data.session.user.is_platform_admin,
      hasModule: (moduleKey) => !moduleKey || data.workspace.allowed_modules.includes(moduleKey),
      logout: async () => {
        await fetch("/api/session/logout", { method: "POST" });
        router.replace("/login");
        router.refresh();
      },
      refresh: load
    };
  }, [data, load, router]);

  if (loading) {
    return (
      <main className="grid min-h-screen place-items-center bg-[var(--surface-canvas)] p-5">
        <Card className="w-full max-w-lg p-6">
          <div className="flex items-center gap-3"><Skeleton className="h-11 w-11" /><div className="flex-1"><Skeleton className="h-4 w-56" /><Skeleton className="mt-2 h-3 w-36" /></div></div>
          <Skeleton className="mt-8 h-8 w-72" /><Skeleton className="mt-3 h-4 w-full" /><Skeleton className="mt-2 h-4 w-4/5" />
        </Card>
      </main>
    );
  }

  if (!value || error) {
    return (
      <main className="grid min-h-screen place-items-center bg-[var(--surface-canvas)] p-5">
        <Card className="w-full max-w-lg p-7 text-center">
          <WarningCircle size={38} weight="duotone" className="mx-auto text-[var(--danger-text)]" />
          <h1 className="mt-4 text-xl font-bold">Workspace connection failed</h1>
          <p className="mt-2 text-sm leading-6 text-[var(--text-secondary)]">{error ?? "The secure workspace session could not be loaded."}</p>
          <div className="mt-6 flex justify-center gap-2"><Button variant="secondary" onClick={() => void fetch("/api/session/logout", { method: "POST" }).then(() => router.replace("/login"))}>Sign out</Button><Button onClick={() => void load()}>Retry</Button></div>
        </Card>
      </main>
    );
  }

  const requiredModule = moduleKeyForWorkspacePath(pathname, workspaceSlug);
  if (requiredModule && !value.hasModule(requiredModule)) {
    return (
      <main className="grid min-h-screen place-items-center bg-[var(--surface-canvas)] p-5">
        <Card className="w-full max-w-xl p-7 text-center">
          <WarningCircle size={38} weight="duotone" className="mx-auto text-[var(--warning-text)]" />
          <h1 className="mt-4 text-xl font-bold">Plan access required</h1>
          <p className="mt-2 text-sm leading-6 text-[var(--text-secondary)]">
            {moduleLabel(requiredModule)} is not included in the current {value.workspace.plan_name ?? "workspace"} subscription.
          </p>
          <p className="mt-2 text-xs text-[var(--text-tertiary)]">
            Current status: {value.workspace.subscription_status}. Module access is enforced by the workspace subscription.
          </p>
          <div className="mt-6 flex justify-center gap-2">
            <Button variant="secondary" onClick={() => router.replace(`/app/${encodeURIComponent(workspaceSlug)}/home`)}>Back to Home</Button>
            <Button onClick={() => router.replace(`/app/${encodeURIComponent(workspaceSlug)}/billing`)}>View Plan</Button>
          </div>
        </Card>
      </main>
    );
  }

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used inside AuthProvider");
  return context;
}
