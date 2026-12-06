"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Award,
  BookOpen,
  ChevronDown,
  ChevronRight,
  ClipboardList,
  FileCheck2,
  Layers,
  LogOut,
  Menu,
  RefreshCw,
  ShieldCheck,
  Users,
  WifiOff,
  X,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { useAuth } from "@/lib/auth-context";
import { flushOfflineQueue, subscribeQueueStatus } from "@/lib/telemetry-sdk";
import { NkBrandLogo } from "@/components/layout/nk-brand";
import { UserProfileModal } from "@/components/layout/user-profile-modal";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";

export interface BreadcrumbItem {
  label: string;
  href?: string;
}

interface NavItem {
  label: string;
  href: string;
  icon: React.ComponentType<{ className?: string; strokeWidth?: number }>;
  activePrefixes?: string[];
}

const STUDENT_NAV: NavItem[] = [
  {
    label: "Học qua Video",
    href: "/student/courses",
    icon: BookOpen,
    activePrefixes: ["/student/courses", "/student/learn", "/student/quiz"],
  },
  {
    label: "Luyện tập",
    href: "/student/practice",
    icon: ClipboardList,
    activePrefixes: ["/student/practice"],
  },
  {
    label: "Luyện thi",
    href: "/student/mock-exams",
    icon: ShieldCheck,
    activePrefixes: ["/student/mock-exams"],
  },
];

const INSTRUCTOR_NAV: NavItem[] = [
  { label: "Chương trình", href: "/instructor/curriculum", icon: Layers },
  { label: "Ngân hàng & Kỳ thi", href: "/instructor/exams", icon: FileCheck2 },
  { label: "Bảng điểm", href: "/instructor/grades", icon: Award },
  { label: "Học sinh", href: "/instructor/students", icon: Users },
];

export function AppShell({
  portal,
  breadcrumbs,
  children,
}: {
  portal: "student" | "instructor";
  breadcrumbs: BreadcrumbItem[];
  children: React.ReactNode;
}) {
  const pathname = usePathname();
  const router = useRouter();
  const { user, logout } = useAuth();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);
  const closeProfile = useCallback(() => setProfileOpen(false), []);
  const [pendingEvents, setPendingEvents] = useState(0);
  const [isOnline, setIsOnline] = useState(true);
  const [syncing, setSyncing] = useState(false);

  useEffect(() => {
    return subscribeQueueStatus((count, online) => {
      setPendingEvents(count);
      setIsOnline(online);
    });
  }, []);

  useEffect(() => {
    if (!mobileOpen) return undefined;
    function handleKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape") setMobileOpen(false);
    }
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [mobileOpen]);

  const navItems = portal === "instructor" ? INSTRUCTOR_NAV : STUDENT_NAV;
  const homeHref = portal === "instructor" ? "/instructor/curriculum" : "/student/courses";

  function isNavActive(item: NavItem): boolean {
    const prefixes = item.activePrefixes ?? [item.href];
    return prefixes.some((prefix) => pathname === prefix || pathname.startsWith(`${prefix}/`));
  }

  async function handleManualSync() {
    setSyncing(true);
    try {
      await flushOfflineQueue();
    } finally {
      setSyncing(false);
    }
  }

  function handleLogout() {
    logout();
    router.push("/student/login");
  }

  return (
    <div className="flex min-h-dvh flex-col bg-[#FAFAFA] text-[#0F172A]">
      {/* Modern Horizontal Top Navigation Bar */}
      <header className="sticky top-0 z-40 border-b border-[#E2E8F0] bg-[#FFFFFF]/95 shadow-[0_1px_2px_rgba(15,23,42,0.04)] backdrop-blur-sm">
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between gap-4 px-4 lg:px-6">
          {/* Brand Logo (Stylized NK + NK LEARNING) & Primary Horizontal Menu */}
          <div className="flex min-w-0 flex-1 items-center gap-4 xl:gap-6">
            <Link
              href={homeHref}
              className="shrink-0 rounded-md focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#1E3A8A]"
            >
              <NkBrandLogo />
            </Link>

            <nav aria-label="Điều hướng chính" className="hidden min-w-0 items-center gap-1 xl:gap-1.5 lg:flex">
              {navItems.map((item) => {
                const Icon = item.icon;
                const active = isNavActive(item);
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    aria-current={active ? "page" : undefined}
                    className={cn(
                      "inline-flex shrink-0 cursor-pointer items-center gap-1.5 rounded-md border px-2.5 py-1.5 text-xs font-medium whitespace-nowrap transition-[background-color,border-color,color,transform] duration-150 ease-out active:scale-[0.96] xl:gap-2 xl:px-3.5 xl:py-2",
                      active
                        ? "border-[#1E3A8A] bg-[#1E3A8A] text-white"
                        : "border-transparent text-[#475569] hover:border-[#E2E8F0] hover:bg-[#F8FAFC] hover:text-[#0F172A]"
                    )}
                  >
                    <Icon className="h-4 w-4 shrink-0" strokeWidth={1.5} aria-hidden="true" />
                    <span>{item.label}</span>
                  </Link>
                );
              })}
            </nav>
          </div>

          {/* Right Utilities, User & Logout */}
          <div className="flex shrink-0 items-center gap-2">
            {!isOnline ? (
              <Badge variant="warning" className="shrink-0 whitespace-nowrap">
                <WifiOff className="h-3 w-3" strokeWidth={1.5} aria-hidden="true" />
                <span>Ngoại tuyến</span>
              </Badge>
            ) : null}

            {pendingEvents > 0 ? (
              <Button
                variant="outline"
                size="sm"
                className="shrink-0 whitespace-nowrap"
                onClick={handleManualSync}
                disabled={syncing || !isOnline}
              >
                <RefreshCw
                  className={cn("h-3.5 w-3.5", syncing && "animate-spin")}
                  strokeWidth={1.5}
                  aria-hidden="true"
                />
                <span className="font-mono-num">Đồng bộ ({pendingEvents})</span>
              </Button>
            ) : null}

            {user ? (
              <button
                type="button"
                onClick={() => setProfileOpen(true)}
                aria-haspopup="dialog"
                aria-expanded={profileOpen}
                aria-label="Xem thông tin tài khoản"
                className="hidden shrink-0 cursor-pointer items-center gap-2 rounded-md border border-[#E2E8F0] bg-[#F8FAFC] px-3 py-1.5 text-right transition-[background-color,border-color,transform] duration-150 ease-out hover:border-[#1E3A8A] hover:bg-[#EFF6FF] active:scale-[0.96] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#1E3A8A] sm:flex"
              >
                <div className="min-w-0">
                  <p className="max-w-[150px] truncate text-xs font-semibold text-[#0F172A]">
                    {user.full_name}
                  </p>
                  <p className="max-w-[150px] truncate font-mono-num text-[11px] text-[#64748B]">
                    {portal === "instructor" ? "Giáo viên" : "Học sinh"}
                  </p>
                </div>
                <ChevronDown className="h-3.5 w-3.5 shrink-0 text-[#64748B]" strokeWidth={1.5} aria-hidden="true" />
              </button>
            ) : null}

            <Button
              variant="outline"
              size="sm"
              className="hidden shrink-0 whitespace-nowrap text-[#475569] sm:inline-flex"
              onClick={handleLogout}
            >
              <LogOut className="h-3.5 w-3.5 shrink-0" strokeWidth={1.5} aria-hidden="true" />
              <span>Đăng xuất</span>
            </Button>

            <button
              type="button"
              aria-label="Mở menu điều hướng"
              aria-expanded={mobileOpen}
              onClick={() => setMobileOpen(true)}
              className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-md border border-[#E2E8F0] text-[#475569] transition-[background-color,border-color,transform] duration-150 ease-out hover:bg-[#F8FAFC] active:scale-[0.96] lg:hidden"
            >
              <Menu className="h-4 w-4" strokeWidth={1.5} />
            </button>
          </div>
        </div>

        {/* Clean Breadcrumb Strip */}
        <div className="border-t border-[#E2E8F0] bg-[#FAFAFA]">
          <div className="mx-auto flex max-w-7xl items-center justify-between px-4 py-2 lg:px-6">
            <nav aria-label="Breadcrumb" className="flex min-w-0 items-center gap-1.5 text-xs">
              {breadcrumbs.map((bc, idx) => {
                const isLast = idx === breadcrumbs.length - 1;
                return (
                  <React.Fragment key={`${bc.label}-${idx}`}>
                    {idx > 0 ? (
                      <ChevronRight
                        className="h-3.5 w-3.5 shrink-0 text-[#94A3B8]"
                        strokeWidth={1.5}
                        aria-hidden="true"
                      />
                    ) : null}
                    {bc.href && !isLast ? (
                      <Link href={bc.href} className="truncate text-[#64748B] hover:text-[#0F172A]">
                        {bc.label}
                      </Link>
                    ) : (
                      <span
                        className={cn(
                          "truncate",
                          isLast ? "font-semibold text-[#0F172A]" : "text-[#64748B]"
                        )}
                      >
                        {bc.label}
                      </span>
                    )}
                  </React.Fragment>
                );
              })}
            </nav>
            <span className="hidden font-mono-num text-xs text-[#64748B] sm:inline">
              {portal === "instructor" ? "NK LEARNING — Quản trị Giảng dạy" : "NK LEARNING — Khối 10, 11, 12"}
            </span>
          </div>
        </div>
      </header>

      {/* Mobile Navigation Drawer */}
      {mobileOpen ? (
        <div className="fixed inset-0 z-50 flex lg:hidden" role="dialog" aria-modal="true" aria-label="Menu điều hướng">
          <div className="fixed inset-0 bg-[#0F172A]/30" onClick={() => setMobileOpen(false)} />
          <div className="relative z-10 flex w-[min(280px,85vw)] flex-col overflow-y-auto overscroll-contain border-r border-[#E2E8F0] bg-[#FFFFFF] p-4">
            <div className="flex items-center justify-between border-b border-[#E2E8F0] pb-3">
              <NkBrandLogo compact />
              <button
                type="button"
                aria-label="Đóng menu"
                onClick={() => setMobileOpen(false)}
                className="rounded-md p-1 text-[#475569] hover:bg-[#F1F5F9]"
              >
                <X className="h-4 w-4" strokeWidth={1.5} />
              </button>
            </div>
            <nav className="mt-4 flex-1 space-y-1.5" aria-label="Menu di động">
              {navItems.map((item) => {
                const Icon = item.icon;
                const active = isNavActive(item);
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    aria-current={active ? "page" : undefined}
                    onClick={() => setMobileOpen(false)}
                    className={cn(
                      "flex items-center gap-2.5 rounded-md border px-3 py-2 text-sm font-medium transition-colors",
                      active
                        ? "border-[#1E3A8A] bg-[#1E3A8A] text-white"
                        : "border-transparent text-[#475569] hover:bg-[#F8FAFC] hover:text-[#0F172A]"
                    )}
                  >
                    <Icon className="h-4 w-4 shrink-0" strokeWidth={1.5} aria-hidden="true" />
                    <span>{item.label}</span>
                  </Link>
                );
              })}
            </nav>
            <div className="space-y-2 border-t border-[#E2E8F0] pt-3">
              {user ? (
                <button
                  type="button"
                  onClick={() => {
                    setMobileOpen(false);
                    setProfileOpen(true);
                  }}
                  className="flex w-full items-center justify-between rounded-md border border-[#E2E8F0] bg-[#F8FAFC] px-3 py-2 text-left text-xs hover:border-[#1E3A8A]"
                >
                  <div className="min-w-0">
                    <p className="truncate font-semibold text-[#0F172A]">{user.full_name}</p>
                    <p className="font-mono-num text-xs text-[#64748B]">
                      {portal === "instructor" ? "Giáo viên — Xem hồ sơ" : "Học sinh — Xem hồ sơ"}
                    </p>
                  </div>
                  <ChevronRight className="h-3.5 w-3.5 shrink-0 text-[#64748B]" strokeWidth={1.5} aria-hidden="true" />
                </button>
              ) : null}
              <Button variant="outline" size="sm" className="w-full justify-start" onClick={handleLogout}>
                <LogOut className="h-3.5 w-3.5" strokeWidth={1.5} aria-hidden="true" />
                <span>Đăng xuất</span>
              </Button>
            </div>
          </div>
        </div>
      ) : null}

      {/* Main Workspace */}
      <main className="mx-auto w-full min-w-0 max-w-7xl flex-1 px-4 py-6 lg:px-6">{children}</main>

      {/* Modern Informative Site Footer */}
      <footer className="mt-auto border-t border-[#E2E8F0] bg-[#FFFFFF] text-xs text-[#475569]">
        <div className="mx-auto max-w-7xl px-4 py-8 lg:px-6">
          <div className="grid grid-cols-1 gap-8 md:grid-cols-3">
            <div className="space-y-2.5">
              <NkBrandLogo />
              <p className="max-w-sm leading-relaxed text-[#64748B]">
                Nền tảng học tập trực tuyến dành cho học sinh THPT Khối 10, 11 và 12: học qua video tương tác, luyện tập theo từng bài học và phòng thi thử chuẩn Bộ GD&amp;ĐT.
              </p>
            </div>

            <div className="space-y-2">
              <p className="font-semibold text-[#0F172A]">Chức năng Nền tảng</p>
              {portal === "instructor" ? (
                <ul className="space-y-1.5 text-[#475569]">
                  <li>
                    <Link href="/instructor/curriculum" className="hover:text-[#1E3A8A]">
                      Quản lý Chương trình &amp; Bộ sách
                    </Link>
                  </li>
                  <li>
                    <Link href="/instructor/exams" className="hover:text-[#1E3A8A]">
                      Ngân hàng Câu hỏi, Đề Word/PDF &amp; Kỳ thi
                    </Link>
                  </li>
                  <li>
                    <Link href="/instructor/grades" className="hover:text-[#1E3A8A]">
                      Bảng điểm Luyện tập &amp; Bài thi Học sinh
                    </Link>
                  </li>
                  <li>
                    <Link href="/instructor/students" className="hover:text-[#1E3A8A]">
                      Danh sách &amp; Tiến độ Học sinh
                    </Link>
                  </li>
                </ul>
              ) : (
                <ul className="space-y-1.5 text-[#475569]">
                  <li>
                    <Link href="/student/courses" className="hover:text-[#1E3A8A]">
                      Học qua Video &amp; Bài tập tương tác
                    </Link>
                  </li>
                  <li>
                    <Link href="/student/practice" className="hover:text-[#1E3A8A]">
                      Luyện tập theo Chương, Bài học &amp; 4 Mức độ
                    </Link>
                  </li>
                  <li>
                    <Link href="/student/mock-exams" className="hover:text-[#1E3A8A]">
                      Luyện thi Giữa kỳ, Học kỳ &amp; THPT Quốc gia 2025
                    </Link>
                  </li>
                </ul>
              )}
            </div>

            <div className="space-y-2">
              <p className="font-semibold text-[#0F172A]">Thông tin Trang web</p>
              <dl className="space-y-1.5 text-[#475569]">
                <div className="flex justify-between gap-2">
                  <dt className="text-[#64748B]">Hệ thống:</dt>
                  <dd className="font-medium text-[#0F172A]">NK LEARNING THPT</dd>
                </div>
                <div className="flex justify-between gap-2">
                  <dt className="text-[#64748B]">Chương trình:</dt>
                  <dd className="font-mono-num text-[#0F172A]">GDPT 2018 · QĐ 764/QĐ-BGDĐT</dd>
                </div>
                <div className="flex justify-between gap-2">
                  <dt className="text-[#64748B]">Email hỗ trợ:</dt>
                  <dd className="font-mono-num text-[#1E3A8A]">hotro@nklearning.edu.vn</dd>
                </div>
                <div className="flex justify-between gap-2">
                  <dt className="text-[#64748B]">Tổng đài học vụ:</dt>
                  <dd className="font-mono-num text-[#0F172A]">1900 2018 (07:30 – 21:30)</dd>
                </div>
              </dl>
            </div>
          </div>

          <div className="mt-6 flex flex-wrap items-center justify-between gap-2 border-t border-[#E2E8F0] pt-4 text-[11px] text-[#64748B]">
            <p>© 2026 NK LEARNING. Bảo lưu mọi quyền.</p>
            <p className="font-mono-num">Khối 10 · Khối 11 · Khối 12 · Phiên bản Học thuật Trực tuyến</p>
          </div>
        </div>
      </footer>
      <UserProfileModal open={profileOpen} onClose={closeProfile} portal={portal} />
    </div>
  );
}
