import { type ClassValue, clsx } from "clsx";
import { twMerge } from "tailwind-merge";
import { Bookmark } from "lucide-react";
import {
  forwardRef,
  type ButtonHTMLAttributes,
  type InputHTMLAttributes,
  type ReactNode,
  type SelectHTMLAttributes,
} from "react";

import { formatEligibilityLabel } from "@/utils/format";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function Card({
  className,
  children,
}: {
  className?: string;
  children: ReactNode;
}) {
  return (
    <div
      className={cn(
        "rounded-xl border border-border bg-surface shadow-[0_1px_2px_rgba(15,23,42,0.04)]",
        className
      )}
    >
      {children}
    </div>
  );
}

type ButtonVariant = "primary" | "secondary" | "ghost" | "outline" | "danger";

export function Button({
  variant = "primary",
  size = "md",
  className,
  children,
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: ButtonVariant;
  size?: "sm" | "md";
}) {
  const variants: Record<ButtonVariant, string> = {
    primary:
      "bg-blue-600 text-white hover:bg-blue-700 disabled:bg-blue-400 shadow-sm",
    secondary:
      "bg-slate-900 text-white hover:bg-slate-800 dark:bg-slate-100 dark:text-slate-900 dark:hover:bg-slate-200",
    outline:
      "border border-border bg-surface text-ink hover:bg-slate-50 dark:hover:bg-slate-800/60",
    ghost: "text-muted hover:text-ink hover:bg-slate-100 dark:hover:bg-slate-800",
    danger: "bg-red-600 text-white hover:bg-red-700",
  };
  const sizes = {
    sm: "h-8 px-3 text-xs",
    md: "h-9 px-4 text-sm",
  };
  return (
    <button
      className={cn(
        "inline-flex items-center justify-center gap-2 rounded-lg font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-600 focus-visible:ring-offset-1 dark:focus-visible:ring-offset-slate-950 disabled:cursor-not-allowed disabled:opacity-60",
        variants[variant],
        sizes[size],
        className
      )}
      {...props}
    >
      {children}
    </button>
  );
}

type BadgeVariant = "neutral" | "blue" | "green" | "amber" | "red";

export function Badge({
  variant = "neutral",
  className,
  children,
}: {
  variant?: BadgeVariant;
  className?: string;
  children: ReactNode;
}) {
  const styles: Record<BadgeVariant, string> = {
    neutral:
      "bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300 border-slate-200 dark:border-slate-700",
    blue: "bg-blue-50 text-blue-700 dark:bg-blue-950/60 dark:text-blue-300 border-blue-200 dark:border-blue-800",
    green:
      "bg-emerald-50 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300 border-emerald-200 dark:border-emerald-800",
    amber:
      "bg-amber-50 text-amber-800 dark:bg-amber-950/60 dark:text-amber-300 border-amber-200 dark:border-amber-800",
    red: "bg-red-50 text-red-700 dark:bg-red-950/60 dark:text-red-300 border-red-200 dark:border-red-800",
  };
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-xs font-medium",
        styles[variant],
        className
      )}
    >
      {children}
    </span>
  );
}

export function ScorePill({
  score,
  className,
}: {
  score: number | null | undefined;
  className?: string;
}) {
  if (score === null || score === undefined) {
    return (
      <span
        className={cn(
          "inline-flex items-center rounded-md border border-border bg-canvas px-2 py-0.5 text-xs font-medium text-muted tabular-nums",
          className
        )}
      >
        —
      </span>
    );
  }
  const rounded = Math.round(score);
  const tone =
    rounded >= 75
      ? "border-emerald-300 bg-emerald-50 text-emerald-800 dark:border-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300"
      : rounded >= 50
        ? "border-blue-300 bg-blue-50 text-blue-800 dark:border-blue-800 dark:bg-blue-950/60 dark:text-blue-300"
        : rounded >= 30
          ? "border-amber-300 bg-amber-50 text-amber-800 dark:border-amber-800 dark:bg-amber-950/60 dark:text-amber-300"
          : "border-slate-200 bg-slate-100 text-slate-600 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-400";

  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-xs font-semibold tabular-nums",
        tone,
        className
      )}
      title={`Puntaje de compatibilidad: ${rounded}/100`}
    >
      <span>{rounded}</span>
      <span className="text-[10px] font-normal opacity-70">/100</span>
    </span>
  );
}

export function CapitalStatusBadge({
  status,
  className,
}: {
  status: "verde" | "amarillo" | "rojo" | string | null | undefined;
  className?: string;
}) {
  if (!status) {
    return <Badge variant="neutral" className={className}>Sin evaluar</Badge>;
  }
  if (status === "verde") {
    return (
      <Badge variant="green" className={cn("tabular-nums", className)}>
        <span className="h-1.5 w-1.5 rounded-full bg-emerald-600 dark:bg-emerald-400" />
        Capital $0
      </Badge>
    );
  }
  if (status === "rojo") {
    return (
      <Badge variant="red" className={className}>
        <span className="h-1.5 w-1.5 rounded-full bg-red-600 dark:bg-red-400" />
        Requiere capital
      </Badge>
    );
  }
  return (
    <Badge variant="amber" className={className}>
      <span className="h-1.5 w-1.5 rounded-full bg-amber-600 dark:bg-amber-400" />
      Por verificar
    </Badge>
  );
}

export function EligibilityBadge({
  status,
  className,
}: {
  status: string | null | undefined;
  className?: string;
}) {
  const { label, tone } = formatEligibilityLabel(status);
  return (
    <Badge variant={tone} className={className}>
      {label}
    </Badge>
  );
}

export function FavoriteButton({
  isFavorite,
  onToggle,
  disabled,
  size = "sm",
  showLabel = false,
}: {
  isFavorite?: boolean;
  onToggle: () => void;
  disabled?: boolean;
  size?: "sm" | "md";
  showLabel?: boolean;
}) {
  return (
    <button
      type="button"
      onClick={(e) => {
        e.preventDefault();
        e.stopPropagation();
        onToggle();
      }}
      disabled={disabled}
      aria-pressed={Boolean(isFavorite)}
      aria-label={isFavorite ? "Quitar de favoritos" : "Guardar en favoritos"}
      title={isFavorite ? "Quitar de favoritos" : "Guardar en favoritos"}
      className={cn(
        "inline-flex items-center justify-center gap-1.5 rounded-lg border font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-600 disabled:opacity-50",
        size === "sm" ? "h-8 px-2 text-xs" : "h-9 px-3 text-xs",
        isFavorite
          ? "border-amber-300 bg-amber-50 text-amber-800 hover:bg-amber-100 dark:border-amber-800 dark:bg-amber-950/50 dark:text-amber-300"
          : "border-border bg-surface text-muted hover:text-ink hover:bg-slate-50 dark:hover:bg-slate-800"
      )}
    >
      <Bookmark
        className={cn(
          "h-3.5 w-3.5",
          isFavorite ? "fill-amber-500 text-amber-600 dark:fill-amber-400 dark:text-amber-400" : ""
        )}
      />
      {showLabel ? <span>{isFavorite ? "Guardada" : "Favorito"}</span> : null}
    </button>
  );
}

export const Input = forwardRef<
  HTMLInputElement,
  InputHTMLAttributes<HTMLInputElement>
>(function Input({ className, ...props }, ref) {
  return (
    <input
      ref={ref}
      className={cn(
        "h-9 w-full rounded-lg border border-border bg-surface px-3 text-sm text-ink placeholder:text-muted focus:border-blue-500 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500/30",
        className
      )}
      {...props}
    />
  );
});

export const Select = forwardRef<
  HTMLSelectElement,
  SelectHTMLAttributes<HTMLSelectElement>
>(function Select({ className, children, ...props }, ref) {
  return (
    <select
      ref={ref}
      className={cn(
        "h-9 w-full rounded-lg border border-border bg-surface px-3 text-sm text-ink focus:border-blue-500 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500/30",
        className
      )}
      {...props}
    >
      {children}
    </select>
  );
});

export function Skeleton({ className }: { className?: string }) {
  return (
    <div
      className={cn(
        "animate-pulse rounded-md bg-slate-200/80 dark:bg-slate-800",
        className
      )}
    />
  );
}

export function EmptyState({
  icon,
  title,
  description,
  action,
}: {
  icon: ReactNode;
  title: string;
  description: string;
  action?: ReactNode;
}) {
  return (
    <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-border bg-surface/60 px-6 py-12 text-center">
      <div className="mb-3 flex h-11 w-11 items-center justify-center rounded-full bg-slate-100 text-muted dark:bg-slate-800">
        {icon}
      </div>
      <h3 className="text-sm font-semibold text-ink">{title}</h3>
      <p className="mt-1 max-w-md text-sm text-muted">{description}</p>
      {action ? <div className="mt-4">{action}</div> : null}
    </div>
  );
}
