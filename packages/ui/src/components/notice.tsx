import type { ReactNode } from "react";
import { cn } from "../lib/cn";

type NoticeTone = "neutral" | "info" | "success" | "warning" | "danger";

const toneClasses: Record<NoticeTone, string> = {
  neutral: "border-[var(--border-subtle)] bg-[var(--surface-card)] text-[var(--text-secondary)]",
  info: "border-[var(--info-text)]/20 bg-[var(--info-bg)] text-[var(--info-text)]",
  success: "border-[var(--success-text)]/20 bg-[var(--success-bg)] text-[var(--success-text)]",
  warning: "border-[var(--warning-text)]/20 bg-[var(--warning-bg)] text-[var(--warning-text)]",
  danger: "border-[var(--danger-text)]/20 bg-[var(--danger-bg)] text-[var(--danger-text)]"
};

export function Notice({
  tone = "neutral",
  icon,
  title,
  children,
  className
}: {
  tone?: NoticeTone;
  icon?: ReactNode;
  title?: string;
  children: ReactNode;
  className?: string;
}) {
  return (
    <div className={cn("rounded-[var(--radius-md)] border p-4", toneClasses[tone], className)}>
      <div className="flex items-start gap-3">
        {icon ? <div className="mt-0.5 shrink-0">{icon}</div> : null}
        <div className="min-w-0">
          {title ? <p className="text-sm font-semibold text-[var(--text-primary)]">{title}</p> : null}
          <div className={cn("text-sm leading-6", title && "mt-1")}>{children}</div>
        </div>
      </div>
    </div>
  );
}
