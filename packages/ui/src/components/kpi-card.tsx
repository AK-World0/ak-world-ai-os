import type { ReactNode } from "react";
import { Card } from "./card";
import { Badge } from "./badge";

export function KpiCard({
  label,
  value,
  change,
  icon
}: {
  label: string;
  value: string;
  change?: string;
  icon?: ReactNode;
}) {
  return (
    <Card className="p-5">
      <div className="flex items-start justify-between gap-4">
        <div>
          <p className="text-xs font-medium uppercase tracking-wide text-[var(--text-secondary)]">{label}</p>
          <p className="mt-2 text-2xl font-bold tracking-tight text-[var(--text-primary)]">{value}</p>
        </div>
        {icon ? (
          <div className="flex h-10 w-10 items-center justify-center rounded-[var(--radius-md)] bg-[var(--ak-brand-50)] text-[var(--ak-brand-600)]">
            {icon}
          </div>
        ) : null}
      </div>
      {change ? <Badge tone="success" className="mt-4">{change}</Badge> : null}
    </Card>
  );
}
