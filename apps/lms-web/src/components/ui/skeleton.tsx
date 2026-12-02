import { cn } from "@/lib/utils";
import { Inbox } from "lucide-react";

export function Skeleton({ className }: { className?: string }) {
  return <div className={cn("animate-pulse rounded-md bg-[#E2E8F0]/70", className)} />;
}

export function EmptyState({
  title,
  description,
  action,
}: {
  title: string;
  description: string;
  action?: React.ReactNode;
}) {
  return (
    <div
      role="status"
      className="flex flex-col items-center justify-center rounded-md border border-[#E2E8F0] bg-[#FFFFFF] px-6 py-12 text-center"
    >
      <Inbox className="h-8 w-8 text-[#64748B]" strokeWidth={1.5} aria-hidden="true" />
      <h3 className="mt-3 text-sm font-semibold text-[#0F172A]">{title}</h3>
      <p className="mt-1 max-w-md text-xs text-[#64748B]">{description}</p>
      {action ? <div className="mt-4">{action}</div> : null}
    </div>
  );
}
