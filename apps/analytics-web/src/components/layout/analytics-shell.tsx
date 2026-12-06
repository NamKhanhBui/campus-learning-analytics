"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Activity,
  AlertTriangle,
  BarChart3,
  BookOpenCheck,
  ChevronRight,
  Clock,
  HelpCircle,
  LogOut,
  Menu,
  PlaySquare,
  ShieldCheck,
  X,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { analyticsFetch, type WatermarkMetadata } from "@/lib/analytics-api";
import { Badge, Button } from "@/components/ui/primitives";

const NAV_ITEMS = [
  { label: "Tổng quan toàn trường", href: "/overview", icon: BarChart3 },
  { label: "Hiệu quả Môn học", href: "/courses", icon: BookOpenCheck },
  { label: "Phân tích Video", href: "/videos", icon: PlaySquare },
  { label: "Đánh giá & Câu hỏi", href: "/questions", icon: HelpCircle },
  { label: "Vận hành Dữ liệu", href: "/ops", icon: Activity },
];

export function AnalyticsShell({
  title,
  watermarkOverride,
  children,
}: {
  title: string;
  watermarkOverride?: WatermarkMetadata | null;
  children: React.ReactNode;
}) {
  const pathname = usePathname();
  const router = useRouter();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [watermark, setWatermark] = useState<WatermarkMetadata | null>(watermarkOverride ?? null);
  const [userEmail, setUserEmail] = useState<string>("");

  useEffect(() => {
    if (watermarkOverride) {
      setWatermark(watermarkOverride);
    }
  }, [watermarkOverride]);

  useEffect(() => {
    if (typeof window !== "undefined") {
      setUserEmail(window.localStorage.getItem("cla_analytics_email") ?? "");
      const token = window.localStorage.getItem("cla_analytics_token");
      if (!token) {
        router.replace("/login");
        return;
      }
    }
    if (!watermarkOverride) {
      const endpoint = pathname.startsWith("/ops") ? "/ops/watermark" : "/watermark";
      analyticsFetch<WatermarkMetadata>(endpoint)
        .then(setWatermark)
        .catch(() => {
          // Handled per page if 403
        });
    }
  }, [pathname, router, watermarkOverride]);

  function handleLogout() {
    if (typeof window !== "undefined") {
      window.localStorage.removeItem("cla_analytics_token");
      window.localStorage.removeItem("cla_analytics_email");
    }
    router.push("/login");
  }

  const sidebar = (
    <div className="flex h-full flex-col bg-[#FFFFFF]">
      <div className="flex h-14 items-center gap-2.5 border-b border-[#E2E8F0] px-5">
        <BarChart3 className="h-5 w-5 text-[#1E3A8A]" strokeWidth={1.5} aria-hidden="true" />
        <div className="min-w-0">
          <p className="truncate text-sm font-semibold text-[#0F172A]">Learning Analytics</p>
          <p className="truncate text-[11px] text-[#64748B]">THPT GDPT 2018 · OLAP</p>
        </div>
      </div>

      <nav className="flex-1 space-y-1 p-3" aria-label="Điều hướng phân tích">
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          const active = pathname === item.href || pathname.startsWith(`${item.href}/`);
          return (
            <Link
              key={item.href}
              href={item.href}
              aria-current={active ? "page" : undefined}
              onClick={() => setMobileOpen(false)}
              className={cn(
                "flex items-center gap-2.5 rounded-md border px-3 py-2 text-sm font-medium transition-colors duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#1E3A8A]",
                active
                  ? "border-[#BFDBFE] bg-[#EFF6FF] text-[#1E3A8A]"
                  : "border-transparent text-[#475569] hover:bg-[#F8FAFC] hover:text-[#0F172A]"
              )}
            >
              <Icon className="h-4 w-4 shrink-0" strokeWidth={1.5} aria-hidden="true" />
              <span className="truncate">{item.label}</span>
            </Link>
          );
        })}
      </nav>

      <div className="border-t border-[#E2E8F0] p-3">
        {userEmail ? (
          <p className="mb-2 truncate px-2 font-mono-num text-[11px] text-[#64748B]">{userEmail}</p>
        ) : null}
        <Button variant="outline" size="sm" className="w-full justify-start" onClick={handleLogout}>
          <LogOut className="h-3.5 w-3.5" strokeWidth={1.5} aria-hidden="true" />
          <span>Đăng xuất</span>
        </Button>
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen bg-[#FAFAFA] text-[#0F172A]">
      <aside className="hidden w-[240px] shrink-0 border-r border-[#E2E8F0] bg-[#FFFFFF] lg:block">
        <div className="sticky top-0 h-screen">{sidebar}</div>
      </aside>

      {mobileOpen ? (
        <div className="fixed inset-0 z-50 flex lg:hidden" role="dialog" aria-modal="true" aria-label="Menu điều hướng phân tích">
          <div className="fixed inset-0 bg-[#0F172A]/30" onClick={() => setMobileOpen(false)} />
          <div className="relative z-10 w-[min(260px,85vw)] overflow-y-auto overscroll-contain border-r border-[#E2E8F0] bg-[#FFFFFF]">
            <button
              type="button"
              aria-label="Đóng menu"
              onClick={() => setMobileOpen(false)}
              className="absolute right-3 top-3 flex h-9 w-9 items-center justify-center rounded-md text-[#475569] hover:bg-[#F1F5F9]"
            >
              <X className="h-4 w-4" strokeWidth={1.5} />
            </button>
            {sidebar}
          </div>
        </div>
      ) : null}

      <div className="flex min-w-0 flex-1 flex-col">
        {/* Global Top Bar + Mandatory Data Watermark */}
        <header className="sticky top-0 z-30 border-b border-[#E2E8F0] bg-[#FFFFFF] px-4 py-2.5 lg:px-6">
          <div className="flex flex-wrap items-center justify-between gap-2.5 sm:gap-3">
            <div className="flex min-w-0 items-center gap-2 text-xs">
              <button
                type="button"
                aria-label="Mở menu"
                onClick={() => setMobileOpen(true)}
                className="flex h-9 w-9 shrink-0 items-center justify-center rounded-md border border-[#E2E8F0] text-[#475569] hover:bg-[#F8FAFC] lg:hidden"
              >
                <Menu className="h-4 w-4" strokeWidth={1.5} />
              </button>
              <span className="shrink-0 text-[#64748B]">Analytics</span>
              <ChevronRight className="h-3.5 w-3.5 shrink-0 text-[#94A3B8]" strokeWidth={1.5} aria-hidden="true" />
              <span className="truncate font-semibold text-[#0F172A]">{title}</span>
            </div>

            {/* Data Watermark Status Strip */}
            <div className="flex flex-wrap items-center gap-2" aria-label="Trạng thái Data Watermark">
              <Badge variant="success" className="font-mono-num">
                <ShieldCheck className="h-3.5 w-3.5" strokeWidth={1.5} aria-hidden="true" />
                <span>
                  Chốt an toàn: {watermark?.watermark_safe_date ?? "N/A"} (UTC+7)
                </span>
              </Badge>
              <Badge variant="warning" className="font-mono-num">
                <Clock className="h-3.5 w-3.5" strokeWidth={1.5} aria-hidden="true" />
                <span>
                  Cửa sổ đối soát 7 ngày:{" "}
                  {watermark?.reconciliation_window?.start_date ?? "N/A"} →{" "}
                  {watermark?.reconciliation_window?.end_date ?? "N/A"}
                </span>
              </Badge>
              {(watermark?.pending_backfill_events ?? 0) > 0 ? (
                <Link href="/ops" title="Xem danh sách sự kiện trễ quá 7 ngày chờ phê duyệt">
                  <Badge variant="danger" className="font-mono-num">
                    <AlertTriangle className="h-3.5 w-3.5" strokeWidth={1.5} aria-hidden="true" />
                    <span>Chờ backfill (&gt;7 ngày): {watermark?.pending_backfill_events} sự kiện</span>
                  </Badge>
                </Link>
              ) : null}
            </div>
          </div>
        </header>

        <main className="flex-1 p-4 lg:p-6">{children}</main>
      </div>
    </div>
  );
}
