import { LockKey } from "@phosphor-icons/react/dist/ssr/LockKey";
import { Card } from "@ak-world/ui";
import { LoginForm } from "../../components/auth/login-form";

export default function LoginPage() {
  return (
    <main className="grid min-h-screen place-items-center bg-[var(--surface-canvas)] p-5">
      <Card className="w-full max-w-md p-6 sm:p-8">
        <div className="flex items-center gap-3">
          <span className="flex h-11 w-11 items-center justify-center rounded-[14px] bg-gradient-to-br from-[var(--ak-brand-600)] to-[var(--ak-accent-500)] font-black text-white">AK</span>
          <div><p className="font-bold">AK World AI Business OS</p><p className="text-xs text-[var(--text-secondary)]">Secure Tenant 001 access</p></div>
        </div>
        <div className="mt-8">
          <div className="flex h-10 w-10 items-center justify-center rounded-[var(--radius-md)] bg-[var(--ak-brand-50)] text-[var(--ak-brand-600)]"><LockKey size={20} weight="duotone" /></div>
          <h1 className="mt-4 text-2xl font-bold">Sign in to your workspace</h1>
          <p className="mt-2 text-sm leading-6 text-[var(--text-secondary)]">Credentials are verified by the FastAPI backend. The access token is stored in a server-managed, HTTP-only session cookie and is not exposed to browser JavaScript.</p>
        </div>
        <LoginForm />
      </Card>
    </main>
  );
}
