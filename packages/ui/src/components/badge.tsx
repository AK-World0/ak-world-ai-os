import type { HTMLAttributes, PropsWithChildren } from "react";
import { cn } from "../lib/cn";

type BadgeTone = "neutral" | "brand" | "success" | "warning" | "danger" | "info";

const toneClasses: Record<BadgeTone, string> = {
  neutral: "bg-[var(--surface-muted)] text-[var(--text-secondary)]",
  brand: "bg-[var(--ak-brand-50)] text-[var(--ak-brand-700)]",
  success: "bg-[var(--success-bg)] text-[var(--success-text)]",
  warning: "bg-[var(--warning-bg)] text-[var(--warning-text)]",
  danger: "bg-[var(--danger-bg)] text-[var(--danger-text)]",
  info: "bg-[var(--info-bg)] text-[var(--info-text)]"
};

export function Badge({
  tone = "neutral",
  className,
  children,
  ...props
}: PropsWithChildren<HTMLAttributes<HTMLSpanElement>> & { tone?: BadgeTone }) {
  return (
    <span
      className={cn(
        "inline-flex items-center rounded-[var(--radius-pill)] px-2.5 py-1 text-xs font-semibold",
        toneClasses[tone],
        className
      )}
      {...props}
    >
      {children}
    </span>
  );
}
