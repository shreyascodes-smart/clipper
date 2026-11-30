import * as React from "react";
import { clsx } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: any[]) { return twMerge(clsx(inputs)); }

export function Card({ className, children, ...p }: React.HTMLAttributes<HTMLDivElement>) {
  return <div className={cn("surface", className)} {...p}>{children}</div>;
}
export function CardHeader({ className, children }: { className?: string; children: React.ReactNode }) {
  return <div className={cn("px-4 pt-4 pb-2 flex items-center justify-between", className)}>{children}</div>;
}
export function CardTitle({ className, children }: { className?: string; children: React.ReactNode }) {
  return <h3 className={cn("text-[13px] font-semibold tracking-tight", className)}>{children}</h3>;
}
export function CardBody({ className, children }: { className?: string; children: React.ReactNode }) {
  return <div className={cn("p-4", className)}>{children}</div>;
}

export function Badge({ tone = "neutral", className, children }: { tone?: "neutral" | "accent" | "success" | "warn" | "danger"; className?: string; children: React.ReactNode }) {
  const map = { neutral: "badge-neutral", accent: "badge-accent", success: "badge-success", warn: "badge-warn", danger: "badge-danger" } as const;
  return <span className={cn(map[tone], className)}>{children}</span>;
}

export function Progress({ value, className }: { value: number; className?: string }) {
  return (
    <div className={cn("h-1.5 w-full rounded-full bg-[hsl(var(--surface-3))] overflow-hidden", className)}>
      <div className="h-full rounded-full bg-[hsl(var(--primary))] transition-all" style={{ width: `${Math.max(0, Math.min(100, value))}%` }} />
    </div>
  );
}

export function Spinner({ className }: { className?: string }) {
  return <span className={cn("inline-block w-4 h-4 rounded-full border-2 border-[hsl(var(--surface-3))] border-t-[hsl(var(--primary))] animate-spin", className)} />;
}

export function Empty({ icon, title, hint, action }: { icon?: React.ReactNode; title: string; hint?: string; action?: React.ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center text-center py-14 px-6">
      {icon && <div className="mb-3 text-[hsl(var(--muted-foreground))]">{icon}</div>}
      <div className="text-[14px] font-medium">{title}</div>
      {hint && <div className="mt-1 text-[13px] subtle max-w-sm">{hint}</div>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function Field({ label, children, hint }: { label: string; children: React.ReactNode; hint?: string }) {
  return (
    <label className="block">
      <span className="stat-label">{label}</span>
      <div className="mt-1.5">{children}</div>
      {hint && <span className="mt-1 block text-[11px] subtle">{hint}</span>}
    </label>
  );
}

export function Meter({ label, value, sub }: { label: string; value: string; sub?: string }) {
  return (
    <div>
      <div className="stat-label">{label}</div>
      <div className="mt-0.5 flex items-baseline gap-2">
        <span className="stat-value">{value}</span>
        {sub && <span className="text-[12px] subtle">{sub}</span>}
      </div>
    </div>
  );
}

export function Button({ variant = "primary", size = "md", className, children, ...p }: {
  variant?: "primary" | "outline" | "ghost" | "danger"; size?: "sm" | "md"; className?: string; children: React.ReactNode;
} & React.ButtonHTMLAttributes<HTMLButtonElement>) {
  const cls = variant === "primary" ? "btn-primary" : variant === "outline" ? "btn-outline" : variant === "danger" ? "btn-danger" : "btn-ghost";
  return <button className={cn(cls, size === "sm" ? "h-8 px-2.5 text-[12px]" : "", className)} {...p}>{children}</button>;
}

export function Input({ className, ...p }: React.InputHTMLAttributes<HTMLInputElement>) {
  return <input className={cn("input", className)} {...p} />;
}

export function Label({ className, children, ...p }: { className?: string; children: React.ReactNode } & React.LabelHTMLAttributes<HTMLLabelElement>) {
  return <label className={cn("text-[13px] font-medium", className)} {...p}>{children}</label>;
}