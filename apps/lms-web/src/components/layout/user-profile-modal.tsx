"use client";

import React, { useEffect, useRef, useState } from "react";
import {
  BookOpen,
  CheckCircle2,
  Eye,
  EyeOff,
  KeyRound,
  Lock,
  Mail,
  ShieldCheck,
  UserRound,
  X,
} from "lucide-react";
import { apiFetch } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-context";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

const ROLE_LABELS: Record<string, string> = {
  student: "Học sinh",
  instructor: "Giáo viên",
  admin: "Quản trị viên",
  analyst: "Chuyên viên phân tích",
  data_ops: "Kỹ sư Dữ liệu",
};

export function UserProfileModal({
  open,
  onClose,
  portal,
}: {
  open: boolean;
  onClose: () => void;
  portal: "student" | "instructor";
}) {
  const { user, refreshMe } = useAuth();
  const [activeTab, setActiveTab] = useState<"info" | "password">("info");
  const [loadingProfile, setLoadingProfile] = useState(false);
  const refreshMeRef = useRef(refreshMe);
  refreshMeRef.current = refreshMe;
  const onCloseRef = useRef(onClose);
  onCloseRef.current = onClose;

  // Change password state
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showCurrent, setShowCurrent] = useState(false);
  const [showNew, setShowNew] = useState(false);
  const [savingPassword, setSavingPassword] = useState(false);
  const [pwError, setPwError] = useState<string | null>(null);
  const [pwSuccess, setPwSuccess] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return undefined;
    let cancelled = false;
    setActiveTab("info");
    setPwError(null);
    setPwSuccess(null);
    setLoadingProfile(true);
    refreshMeRef
      .current()
      .catch(() => undefined)
      .finally(() => {
        if (!cancelled) {
          setLoadingProfile(false);
        }
      });

    function handleKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape") onCloseRef.current();
    }
    window.addEventListener("keydown", handleKeyDown);
    return () => {
      cancelled = true;
      window.removeEventListener("keydown", handleKeyDown);
    };
  }, [open]);

  if (!open || !user) return null;

  async function handleChangePassword(e: React.FormEvent) {
    e.preventDefault();
    setPwError(null);
    setPwSuccess(null);

    if (currentPassword.length < 6) {
      setPwError("Vui lòng nhập mật khẩu hiện tại (tối thiểu 6 ký tự).");
      return;
    }
    if (newPassword.length < 8) {
      setPwError("Mật khẩu mới phải có ít nhất 8 ký tự.");
      return;
    }
    if (newPassword !== confirmPassword) {
      setPwError("Mật khẩu xác nhận chưa trùng khớp.");
      return;
    }

    setSavingPassword(true);
    try {
      const res = await apiFetch<{ message: string }>("/auth/change-password", {
        method: "POST",
        body: JSON.stringify({
          current_password: currentPassword,
          new_password: newPassword,
        }),
      });
      setPwSuccess(res.message || "Đổi mật khẩu thành công.");
      setCurrentPassword("");
      setNewPassword("");
      setConfirmPassword("");
    } catch (err: unknown) {
      setPwError(err instanceof Error ? err.message : "Không thể đổi mật khẩu.");
    } finally {
      setSavingPassword(false);
    }
  }

  const roleLabels = user.roles.map((r) => ROLE_LABELS[r] || r);
  const createdText = user.created_at
    ? new Date(user.created_at).toLocaleDateString("vi-VN")
    : "—";

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-[#0F172A]/40 p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="profile-modal-title"
      onClick={onClose}
    >
      <div
        className="max-h-[90dvh] w-full max-w-lg overflow-y-auto overscroll-contain rounded-md border border-[#E2E8F0] bg-[#FFFFFF] shadow-[0_1px_2px_rgba(15,23,42,0.04)]"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Modal Header */}
        <div className="flex items-start justify-between gap-3 border-b border-[#E2E8F0] px-5 py-4">
          <div className="flex min-w-0 items-center gap-3">
            <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-md border border-[#BFDBFE] bg-[#EFF6FF] text-[#1E3A8A]">
              <UserRound className="h-5 w-5" strokeWidth={1.5} aria-hidden="true" />
            </div>
            <div className="min-w-0">
              <h2
                id="profile-modal-title"
                className="truncate text-base font-bold leading-snug tracking-[-0.015em] text-[#0F172A]"
              >
                {user.full_name}
              </h2>
              <p className="truncate font-mono-num text-xs text-[#475569]">{user.email}</p>
            </div>
          </div>
          <button
            type="button"
            aria-label="Đóng thông tin tài khoản"
            onClick={onClose}
            className="rounded-md p-1.5 text-[#64748B] transition-colors hover:bg-[#F1F5F9] hover:text-[#0F172A] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#1E3A8A]"
          >
            <X className="h-4 w-4" strokeWidth={1.5} />
          </button>
        </div>

        {/* Section Tabs */}
        <div className="flex gap-2 border-b border-[#E2E8F0] bg-[#FAFAFA] px-5 py-2.5">
          <button
            type="button"
            onClick={() => setActiveTab("info")}
            className={`inline-flex items-center gap-1.5 rounded-md border px-3 py-1.5 text-xs font-medium transition-colors ${
              activeTab === "info"
                ? "border-[#1E3A8A] bg-[#1E3A8A] text-white"
                : "border-[#E2E8F0] bg-[#FFFFFF] text-[#475569] hover:text-[#0F172A]"
            }`}
          >
            <UserRound className="h-3.5 w-3.5" strokeWidth={1.5} aria-hidden="true" />
            <span>Thông tin tài khoản</span>
          </button>
          <button
            type="button"
            onClick={() => setActiveTab("password")}
            className={`inline-flex items-center gap-1.5 rounded-md border px-3 py-1.5 text-xs font-medium transition-colors ${
              activeTab === "password"
                ? "border-[#1E3A8A] bg-[#1E3A8A] text-white"
                : "border-[#E2E8F0] bg-[#FFFFFF] text-[#475569] hover:text-[#0F172A]"
            }`}
          >
            <KeyRound className="h-3.5 w-3.5" strokeWidth={1.5} aria-hidden="true" />
            <span>Đổi mật khẩu</span>
          </button>
        </div>

        {/* Body */}
        <div className="p-5">
          {activeTab === "info" ? (
            <div className="space-y-4 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-[#E2E8F0] bg-[#F8FAFC] px-3.5 py-2.5">
                <div className="flex items-center gap-2">
                  <ShieldCheck className="h-4 w-4 text-[#1E3A8A]" strokeWidth={1.5} aria-hidden="true" />
                  <span className="font-medium text-[#0F172A]">Vai trò &amp; Trạng thái</span>
                </div>
                <div className="flex flex-wrap items-center gap-1.5">
                  {roleLabels.map((rl) => (
                    <Badge key={rl} variant="navy">
                      {rl}
                    </Badge>
                  ))}
                  <Badge variant="success">Đang hoạt động</Badge>
                </div>
              </div>

              <dl className="divide-y divide-[#E2E8F0] rounded-md border border-[#E2E8F0] bg-[#FFFFFF]">
                <div className="flex flex-wrap items-center justify-between gap-2 px-3.5 py-2.5 sm:gap-4">
                  <dt className="text-[#64748B]">Họ và tên</dt>
                  <dd className="font-medium text-[#0F172A]">{user.full_name}</dd>
                </div>
                <div className="flex flex-wrap items-center justify-between gap-2 px-3.5 py-2.5 sm:gap-4">
                  <dt className="flex items-center gap-1.5 text-[#64748B]">
                    <Mail className="h-3.5 w-3.5" strokeWidth={1.5} aria-hidden="true" />
                    <span>Email tài khoản</span>
                  </dt>
                  <dd className="break-all font-mono-num text-[#0F172A]">{user.email}</dd>
                </div>

                {user.student_profile ? (
                  <>
                    <div className="flex items-center justify-between gap-4 px-3.5 py-2.5">
                      <dt className="text-[#64748B]">Mã học sinh</dt>
                      <dd className="font-mono-num font-semibold text-[#1E3A8A]">
                        {user.student_profile.student_code}
                      </dd>
                    </div>
                    <div className="flex items-center justify-between gap-4 px-3.5 py-2.5">
                      <dt className="text-[#64748B]">Lớp / Khóa</dt>
                      <dd className="font-mono-num text-[#0F172A]">
                        Lớp {user.student_profile.class_name} ({user.student_profile.cohort})
                      </dd>
                    </div>
                    <div className="flex items-center justify-between gap-4 px-3.5 py-2.5">
                      <dt className="text-[#64748B]">Ban / Định hướng</dt>
                      <dd className="text-[#0F172A]">{user.student_profile.major}</dd>
                    </div>
                  </>
                ) : null}

                {user.instructor_profile ? (
                  <>
                    <div className="flex items-center justify-between gap-4 px-3.5 py-2.5">
                      <dt className="text-[#64748B]">Tổ bộ môn</dt>
                      <dd className="font-medium text-[#0F172A]">{user.instructor_profile.faculty}</dd>
                    </div>
                    {user.instructor_profile.academic_title ? (
                      <div className="flex items-center justify-between gap-4 px-3.5 py-2.5">
                        <dt className="text-[#64748B]">Chức danh</dt>
                        <dd className="text-[#0F172A]">{user.instructor_profile.academic_title}</dd>
                      </div>
                    ) : null}
                  </>
                ) : null}

                <div className="flex items-start justify-between gap-4 px-3.5 py-2.5">
                  <dt className="flex items-center gap-1.5 text-[#64748B]">
                    <BookOpen className="h-3.5 w-3.5" strokeWidth={1.5} aria-hidden="true" />
                    <span>{portal === "instructor" ? "Môn phụ trách" : "Môn đang học"}</span>
                  </dt>
                  <dd className="max-w-[260px] text-right font-mono-num text-[#0F172A]">
                    {loadingProfile
                      ? "Đang tải..."
                      : user.assigned_courses && user.assigned_courses.length > 0
                        ? user.assigned_courses.join(", ")
                        : "Chưa gán môn học"}
                  </dd>
                </div>

                <div className="flex items-center justify-between gap-4 px-3.5 py-2.5">
                  <dt className="text-[#64748B]">Ngày tham gia</dt>
                  <dd className="font-mono-num text-[#475569]">{createdText}</dd>
                </div>
              </dl>

              <div className="flex justify-end gap-2 pt-1">
                <Button type="button" variant="outline" size="sm" onClick={() => setActiveTab("password")}>
                  <KeyRound className="h-3.5 w-3.5" strokeWidth={1.5} aria-hidden="true" />
                  <span>Đổi mật khẩu</span>
                </Button>
                <Button type="button" variant="primary" size="sm" onClick={onClose}>
                  Đóng
                </Button>
              </div>
            </div>
          ) : (
            <form onSubmit={handleChangePassword} noValidate className="space-y-4">
              {pwError ? (
                <div
                  role="alert"
                  className="rounded-md border border-[#FECACA] bg-[#FEF2F2] px-3 py-2 text-xs text-[#B91C1C]"
                >
                  {pwError}
                </div>
              ) : null}
              {pwSuccess ? (
                <div
                  role="status"
                  className="flex items-center gap-2 rounded-md border border-[#A7F3D0] bg-[#ECFDF5] px-3 py-2 text-xs text-[#047857]"
                >
                  <CheckCircle2 className="h-4 w-4 shrink-0" strokeWidth={1.5} aria-hidden="true" />
                  <span>{pwSuccess}</span>
                </div>
              ) : null}

              <div>
                <label htmlFor="cp-current" className="mb-1 block text-xs font-medium text-[#0F172A]">
                  Mật khẩu hiện tại
                </label>
                <div className="relative">
                  <Lock
                    className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#64748B]"
                    strokeWidth={1.5}
                    aria-hidden="true"
                  />
                  <Input
                    id="cp-current"
                    type={showCurrent ? "text" : "password"}
                    autoComplete="current-password"
                    value={currentPassword}
                    onChange={(e) => setCurrentPassword(e.target.value)}
                    placeholder="Nhập mật khẩu hiện tại"
                    className="pl-9 pr-9"
                  />
                  <button
                    type="button"
                    aria-label={showCurrent ? "Ẩn mật khẩu hiện tại" : "Hiện mật khẩu hiện tại"}
                    onClick={() => setShowCurrent((v) => !v)}
                    className="absolute right-2.5 top-1/2 -translate-y-1/2 rounded-md p-1 text-[#64748B] hover:text-[#0F172A]"
                  >
                    {showCurrent ? (
                      <EyeOff className="h-4 w-4" strokeWidth={1.5} />
                    ) : (
                      <Eye className="h-4 w-4" strokeWidth={1.5} />
                    )}
                  </button>
                </div>
              </div>

              <div>
                <label htmlFor="cp-new" className="mb-1 block text-xs font-medium text-[#0F172A]">
                  Mật khẩu mới (tối thiểu 8 ký tự)
                </label>
                <div className="relative">
                  <KeyRound
                    className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#64748B]"
                    strokeWidth={1.5}
                    aria-hidden="true"
                  />
                  <Input
                    id="cp-new"
                    type={showNew ? "text" : "password"}
                    autoComplete="new-password"
                    value={newPassword}
                    onChange={(e) => setNewPassword(e.target.value)}
                    placeholder="Nhập mật khẩu mới"
                    className="pl-9 pr-9"
                  />
                  <button
                    type="button"
                    aria-label={showNew ? "Ẩn mật khẩu mới" : "Hiện mật khẩu mới"}
                    onClick={() => setShowNew((v) => !v)}
                    className="absolute right-2.5 top-1/2 -translate-y-1/2 rounded-md p-1 text-[#64748B] hover:text-[#0F172A]"
                  >
                    {showNew ? (
                      <EyeOff className="h-4 w-4" strokeWidth={1.5} />
                    ) : (
                      <Eye className="h-4 w-4" strokeWidth={1.5} />
                    )}
                  </button>
                </div>
              </div>

              <div>
                <label htmlFor="cp-confirm" className="mb-1 block text-xs font-medium text-[#0F172A]">
                  Xác nhận mật khẩu mới
                </label>
                <Input
                  id="cp-confirm"
                  type={showNew ? "text" : "password"}
                  autoComplete="new-password"
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  placeholder="Nhập lại mật khẩu mới"
                />
              </div>

              <div className="flex justify-end gap-2 pt-1">
                <Button type="button" variant="outline" size="sm" onClick={onClose}>
                  Hủy
                </Button>
                <Button type="submit" size="sm" disabled={savingPassword}>
                  {savingPassword ? "Đang cập nhật..." : "Lưu mật khẩu mới"}
                </Button>
              </div>
            </form>
          )}
        </div>
      </div>
    </div>
  );
}
