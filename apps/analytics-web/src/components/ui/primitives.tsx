import * as React from "react";
import { Inbox } from "lucide-react";
import { cn } from "@/lib/utils";

export function PageHeader({
  title,
  description,
  actions,
  className,
}: {
  title: string;
  description?: string;
  actions?: React.ReactNode;
  className?: string;
}) {
  return (
    <div
      className={cn(
        "flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between",
        className
      )}
    >
      <div className="min-w-0">
        <h1 className="text-xl font-bold tracking-[-0.02em] text-[#0F172A]">{title}</h1>
        {description ? (
          <p className="mt-1 text-sm leading-relaxed text-[#475569]">{description}</p>
        ) : null}
      </div>
      {actions ? <div className="flex shrink-0 flex-wrap items-center gap-2.5">{actions}</div> : null}
    </div>
  );
}

export function Card({ className, ...props }: React.HTMLAttributes<HTMLDivElement>) {
  return (
    <div
      className={cn(
        "rounded-md border border-[#E2E8F0] bg-[#FFFFFF] shadow-[0_1px_2px_rgba(15,23,42,0.04)]",
        className
      )}
      {...props}
    />
  );
}

export function CardHeader({ className, ...props }: React.HTMLAttributes<HTMLDivElement>) {
  return <div className={cn("border-b border-[#E2E8F0] px-4 py-3.5 sm:px-5", className)} {...props} />;
}

export function CardTitle({ className, ...props }: React.HTMLAttributes<HTMLHeadingElement>) {
  return <h2 className={cn("text-sm font-semibold tracking-[-0.01em] text-[#0F172A]", className)} {...props} />;
}

export function CardContent({ className, ...props }: React.HTMLAttributes<HTMLDivElement>) {
  return <div className={cn("p-4 sm:p-5", className)} {...props} />;
}

export function Badge({
  variant = "neutral",
  className,
  ...props
}: React.HTMLAttributes<HTMLSpanElement> & {
  variant?: "neutral" | "navy" | "success" | "warning" | "danger";
}) {
  const styles: Record<string, string> = {
    neutral: "border-[#E2E8F0] bg-[#F8FAFC] text-[#475569]",
    navy: "border-[#BFDBFE] bg-[#EFF6FF] text-[#1E3A8A]",
    success: "border-[#A7F3D0] bg-[#ECFDF5] text-[#047857]",
    warning: "border-[#FDE68A] bg-[#FFFBEB] text-[#B45309]",
    danger: "border-[#FECACA] bg-[#FEF2F2] text-[#B91C1C]",
  };
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-xs font-medium",
        styles[variant],
        className
      )}
      {...props}
    />
  );
}

export function Button({
  variant = "primary",
  size = "md",
  className,
  ...props
}: React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "outline";
  size?: "sm" | "md";
}) {
  return (
    <button
      className={cn(
        "inline-flex cursor-pointer items-center justify-center gap-1.5 whitespace-nowrap rounded-md text-xs font-medium transition-[background-color,border-color,color,transform] duration-150 ease-out enabled:active:scale-[0.96] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#1E3A8A] disabled:pointer-events-none disabled:cursor-not-allowed disabled:opacity-50",
        variant === "primary"
          ? "bg-[#1E3A8A] text-white hover:bg-[#1E40AF]"
          : "border border-[#E2E8F0] bg-[#FFFFFF] text-[#0F172A] hover:bg-[#F8FAFC]",
        size === "sm" ? "min-h-[34px] px-3" : "min-h-[40px] px-4 sm:min-h-[36px]",
        className
      )}
      {...props}
    />
  );
}

export function Input({ className, ...props }: React.InputHTMLAttributes<HTMLInputElement>) {
  return (
    <input
      className={cn(
        "h-10 w-full rounded-md border border-[#E2E8F0] bg-[#FFFFFF] px-3 py-1.5 text-base text-[#0F172A] placeholder:text-[#94A3B8] transition-colors duration-150 focus-visible:border-[#1E3A8A] focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-[#1E3A8A] disabled:cursor-not-allowed disabled:bg-[#F8FAFC] disabled:opacity-60 sm:h-9 sm:text-sm",
        className
      )}
      {...props}
    />
  );
}

export function Select({ className, children, ...props }: React.SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <select
      className={cn(
        "h-10 w-full rounded-md border border-[#E2E8F0] bg-[#FFFFFF] px-3 py-1.5 text-base text-[#0F172A] transition-colors duration-150 focus-visible:border-[#1E3A8A] focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-[#1E3A8A] disabled:cursor-not-allowed disabled:bg-[#F8FAFC] disabled:opacity-60 sm:h-9 sm:text-sm",
        className
      )}
      {...props}
    >
      {children}
    </select>
  );
}

export function Skeleton({ className }: { className?: string }) {
  return <div className={cn("animate-pulse rounded-md bg-[#E2E8F0]/70", className)} />;
}

export function EmptyState({ title, description }: { title: string; description: string }) {
  return (
    <div
      role="status"
      className="flex flex-col items-center justify-center rounded-md border border-[#E2E8F0] bg-[#FFFFFF] px-6 py-12 text-center"
    >
      <Inbox className="h-8 w-8 text-[#64748B]" strokeWidth={1.5} aria-hidden="true" />
      <h3 className="mt-3 text-sm font-semibold text-[#0F172A]">{title}</h3>
      <p className="mt-1 max-w-md text-xs text-[#64748B]">{description}</p>
    </div>
  );
}
