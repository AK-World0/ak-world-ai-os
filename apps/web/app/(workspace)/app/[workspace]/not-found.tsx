import Link from "next/link";
import { ArrowLeft } from "@phosphor-icons/react/dist/ssr/ArrowLeft";
import { Card } from "@ak-world/ui";

export default function WorkspaceNotFound() {
  return (
    <Card className="mx-auto max-w-2xl p-8 text-center">
      <p className="text-xs font-bold uppercase tracking-[0.16em] text-[var(--text-tertiary)]">404 · Workspace route</p>
      <h1 className="mt-3 text-2xl font-bold">This module route does not exist</h1>
      <p className="mt-2 text-sm leading-6 text-[var(--text-secondary)]">Use the registered operating-system navigation to return to a valid module.</p>
      <Link href="/app/ak-world/home" className="mt-6 inline-flex h-10 items-center justify-center gap-2 rounded-[var(--radius-md)] bg-[var(--ak-brand-600)] px-4 text-sm font-semibold text-white hover:bg-[var(--ak-brand-700)]">
        <ArrowLeft size={16} /> Return to Command Center
      </Link>
    </Card>
  );
}
