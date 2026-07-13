import { cn } from "../lib/cn";

export function Progress({ value, className, label }: { value: number; className?: string; label?: string }) {
  const safe = Math.min(100, Math.max(0, value));
  return (
    <div className={cn("w-full", className)}>
      {label ? (
        <div className="mb-1.5 flex items-center justify-between text-[11px] text-[var(--text-secondary)]">
          <span>{label}</span>
          <span className="font-semibold text-[var(--text-primary)]">{safe}%</span>
        </div>
      ) : null}
      <div className="h-2 overflow-hidden rounded-full bg-[var(--surface-muted)]">
        <div className="h-full rounded-full bg-[var(--ak-brand-600)] transition-[width] duration-300" style={{ width: `${safe}%` }} />
      </div>
    </div>
  );
}
