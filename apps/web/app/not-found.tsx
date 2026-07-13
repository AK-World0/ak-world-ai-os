import Link from "next/link";
import { Card } from "@ak-world/ui";

export default function NotFoundPage() {
  return (
    <main className="grid min-h-screen place-items-center bg-[var(--surface-canvas)] p-5">
      <Card className="w-full max-w-xl p-8 text-center">
        <p className="text-xs font-bold uppercase tracking-[0.16em] text-[var(--text-tertiary)]">404</p>
        <h1 className="mt-3 text-2xl font-bold">Page not found</h1>
        <p className="mt-2 text-sm leading-6 text-[var(--text-secondary)]">The requested AK World AI Business OS page is not registered.</p>
        <Link href="/app/ak-world/home" className="mt-6 inline-flex h-10 items-center justify-center rounded-[var(--radius-md)] bg-[var(--ak-brand-600)] px-4 text-sm font-semibold text-white hover:bg-[var(--ak-brand-700)]">Open Command Center</Link>
      </Card>
    </main>
  );
}
