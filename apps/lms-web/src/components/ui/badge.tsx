import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

const badgeVariants = cva(
  "inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-xs font-medium",
  {
    variants: {
      variant: {
        neutral: "border-[#E2E8F0] bg-[#F8FAFC] text-[#475569]",
        navy: "border-[#BFDBFE] bg-[#EFF6FF] text-[#1E3A8A]",
        success: "border-[#A7F3D0] bg-[#ECFDF5] text-[#047857]",
        warning: "border-[#FDE68A] bg-[#FFFBEB] text-[#B45309]",
        danger: "border-[#FECACA] bg-[#FEF2F2] text-[#B91C1C]",
      },
    },
    defaultVariants: {
      variant: "neutral",
    },
  }
);

export interface BadgeProps
  extends React.HTMLAttributes<HTMLSpanElement>,
    VariantProps<typeof badgeVariants> {}

export function Badge({ className, variant, ...props }: BadgeProps) {
  return <span className={cn(badgeVariants({ variant }), className)} {...props} />;
}
