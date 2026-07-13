"use client";

import { WarningCircle } from "@phosphor-icons/react/WarningCircle";
import { Button, Card } from "@ak-world/ui";

export default function WorkspaceError({ reset }: { error: Error & { digest?: string }; reset: () => void }) {
  return (
    <Card className="mx-auto max-w-2xl p-8 text-center">
      <WarningCircle size={40} weight="duotone" className="mx-auto text-[var(--danger-text)]" />
      <h1 className="mt-4 text-xl font-bold">This workspace could not be loaded</h1>
      <p className="mt-2 text-sm leading-6 text-[var(--text-secondary)]">The frontend error boundary caught an unexpected page failure. No external action was executed.</p>
      <Button className="mt-6" onClick={reset}>Try again</Button>
    </Card>
  );
}
