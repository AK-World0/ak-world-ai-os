import { AuthProvider } from "../../../../components/auth/auth-provider";
import { AppShell } from "../../../../components/shell/app-shell";

export const dynamic = "force-dynamic";

export default function WorkspaceLayout({ children }: { children: React.ReactNode }) {
  return (
    <>
      <link
        rel="stylesheet"
        href="/ui-original/dreams/assets/libs/@phosphor-icons/web/duotone/style.css"
      />
      <link
        rel="stylesheet"
        href="/ui-original/dreams/assets/libs/@phosphor-icons/web/regular/style.css"
      />
      <link
        rel="stylesheet"
        href="/ui-original/dreams/assets/libs/@phosphor-icons/web/fill/style.css"
      />
      <link rel="stylesheet" href="/ui-original/dreams/assets/style-BXICD660.css" />
      <AuthProvider>
        <AppShell>{children}</AppShell>
      </AuthProvider>
    </>
  );
}
