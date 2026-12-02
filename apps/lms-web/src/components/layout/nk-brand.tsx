import React from "react";
import { cn } from "@/lib/utils";

export function NkBrandLogo({
  compact = false,
  className,
}: {
  compact?: boolean;
  className?: string;
}) {
  return (
    <div className={cn("inline-flex items-center gap-2.5 select-none", className)}>
      {/* Stylized Geometric NK Monogram SVG */}
      <span
        className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-md border border-[#1E3A8A] bg-[#1E3A8A]"
        aria-hidden="true"
      >
        <svg
          width="24"
          height="24"
          viewBox="0 0 32 32"
          fill="none"
          xmlns="http://www.w3.org/2000/svg"
        >
          {/* Left N stroke */}
          <path
            d="M5.5 24V8H8.6L14.5 18.4V8H17.3V24H14.2L8.3 13.6V24H5.5Z"
            fill="#FFFFFF"
          />
          {/* Stylized geometric K stroke with sharp upward diagonal */}
          <path
            d="M19.4 8H22.2V14.7L27.2 8H30.5L24.8 15.6L30.8 24H27.3L22.2 16.8V24H19.4V8Z"
            fill="#93C5FD"
          />
          <rect x="5.5" y="25.8" width="25.3" height="1.6" rx="0.8" fill="#FFFFFF" />
        </svg>
      </span>
      <div className="leading-tight">
        <p className="font-sans text-sm font-bold tracking-[0.06em] text-[#0F172A]">
          NK LEARNING
        </p>
        {!compact ? (
          <p className="text-[11px] font-medium text-[#64748B]">
            THPT Quốc gia · GDPT 2018
          </p>
        ) : null}
      </div>
    </div>
  );
}
