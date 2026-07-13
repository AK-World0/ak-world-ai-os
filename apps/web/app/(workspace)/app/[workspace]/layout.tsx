import { AuthProvider } from "../../../../components/auth/auth-provider";
import { AppShell } from "../../../../components/shell/app-shell";

export const dynamic = "force-dynamic";

export default function WorkspaceLayout({ children }: { children: React.ReactNode }) {
  return <AuthProvider><AppShell>{children}</AppShell></AuthProvider>;
}
