import { cn } from "../lib/cn";

export function Avatar({
  name,
  size = "md",
  className
}: {
  name: string;
  size?: "sm" | "md" | "lg";
  className?: string;
}) {
  const initials = name
    .split(" ")
    .map((part) => part[0])
    .join("")
    .slice(0, 2)
    .toUpperCase();

  const sizes = {
    sm: "h-8 w-8 text-[10px]",
    md: "h-10 w-10 text-xs",
    lg: "h-12 w-12 text-sm"
  };

  return (
    <span
      aria-label={name}
      className={cn(
        "inline-flex shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-[var(--ak-brand-500)] to-[var(--ak-accent-500)] font-bold text-white",
        sizes[size],
        className
      )}
    >
      {initials}
    </span>
  );
}
