import * as React from "react";
import { cn } from "./button";

export interface LabelProps extends React.LabelHTMLAttributes<HTMLLabelElement> {}
function Label({ className, ...props }: LabelProps) {
  return <label className={cn("text-sm font-medium leading-none peer-disabled:cursor-not-allowed peer-disabled:opacity-70", className)} {...props} />;
}
Label.displayName = "Label";
export { Label };

export function Card({ className, children }: { className?: string; children: React.ReactNode }) {
  return <div className={cn("border border-border rounded-xl bg-card text-card-foreground shadow-sm", className)}>{children}</div>;
}
export function CardHeader({ className, children }: { className?: string; children: React.ReactNode }) {
  return <div className={cn("flex flex-col space-y-1.5 p-6", className)}>{children}</div>;
}
export function CardTitle({ className, children }: { className?: string; children: React.ReactNode }) {
  return <h3 className={cn("text-2xl font-semibold leading-none tracking-tight", className)}>{children}</h3>;
}
export function CardContent({ className, children }: { className?: string; children: React.ReactNode }) {
  return <div className={cn("p-6 pt-0", className)}>{children}</div>;
}
