import { Cube } from "@phosphor-icons/react/dist/ssr/Cube";
import { Badge } from "./badge";
import { Card } from "./card";

export function ModulePlaceholder({
  title,
  moduleNumber,
  description,
  source
}: {
  title: string;
  moduleNumber: number;
  description: string;
  source: string;
}) {
  return (
    <div className="space-y-5">
      <div>
        <div className="flex flex-wrap items-center gap-2">
          <Badge tone="brand">Module {moduleNumber}</Badge>
          <Badge>Route foundation ready</Badge>
        </div>
        <h1 className="mt-3 text-2xl font-bold tracking-tight text-[var(--text-primary)]">{title}</h1>
        <p className="mt-2 max-w-3xl text-sm leading-6 text-[var(--text-secondary)]">{description}</p>
      </div>
      <Card className="flex min-h-80 items-center justify-center p-8 text-center">
        <div>
          <Cube size={36} weight="duotone" className="mx-auto text-[var(--ak-brand-600)]" />
          <h2 className="mt-4 text-base font-semibold text-[var(--text-primary)]">Feature workspace reserved</h2>
          <p className="mt-2 max-w-xl text-sm leading-6 text-[var(--text-secondary)]">
            This route is registered in the unified shell. Detailed UI will be built module-by-module after approval.
          </p>
          <p className="mt-4 text-xs font-medium text-[var(--text-tertiary)]">Primary visual source: {source}</p>
        </div>
      </Card>
    </div>
  );
}
