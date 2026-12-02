import * as React from "react";
import { cn } from "@/lib/utils";

export const Input = React.forwardRef<HTMLInputElement, React.InputHTMLAttributes<HTMLInputElement>>(
  ({ className, ...props }, ref) => (
    <input
      ref={ref}
      className={cn(
        "flex h-9 w-full rounded-md border border-[#E2E8F0] bg-[#FFFFFF] px-3 py-1.5 text-sm text-[#0F172A] placeholder:text-[#94A3B8] focus-visible:border-[#1E3A8A] focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-[#1E3A8A] disabled:cursor-not-allowed disabled:bg-[#F8FAFC] disabled:opacity-60",
        className
      )}
      {...props}
    />
  )
);
Input.displayName = "Input";

export const Select = React.forwardRef<HTMLSelectElement, React.SelectHTMLAttributes<HTMLSelectElement>>(
  ({ className, children, ...props }, ref) => (
    <select
      ref={ref}
      className={cn(
        "flex h-9 rounded-md border border-[#E2E8F0] bg-[#FFFFFF] px-3 py-1.5 text-sm text-[#0F172A] focus-visible:border-[#1E3A8A] focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-[#1E3A8A] disabled:cursor-not-allowed disabled:bg-[#F8FAFC]",
        className
      )}
      {...props}
    >
      {children}
    </select>
  )
);
Select.displayName = "Select";
