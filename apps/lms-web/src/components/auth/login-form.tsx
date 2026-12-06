"use client";

import React, { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import {
  ArrowLeft,
  CheckCircle2,
  Eye,
  EyeOff,
  KeyRound,
  Lock,
  Mail,
  UserPlus,
  UserRound,
} from "lucide-react";
import { apiFetch } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-context";
import { NkBrandLogo } from "@/components/layout/nk-brand";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/input";

type AuthMode = "login" | "register" | "forgot";

export function LoginForm() {
  const router = useRouter();
  const { login, registerAccount } = useAuth();
  const [mode, setMode] = useState<AuthMode>("login");

  // Login state
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [rememberMe, setRememberMe] = useState(true);
  const [showPassword, setShowPassword] = useState(false);
  const [fieldErrors, setFieldErrors] = useState<{ email?: string; password?: string }>({});
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [successNotice, setSuccessNotice] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const errorBannerRef = useRef<HTMLDivElement>(null);

  // Registration state
  const [regRole, setRegRole] = useState<"student" | "instructor">("student");
  const [regName, setRegName] = useState("");
  const [regEmail, setRegEmail] = useState("");
  const [regGrade, setRegGrade] = useState<"10" | "11" | "12">("10");
  const [regClassName, setRegClassName] = useState("10A1");
  const [regMajor, setRegMajor] = useState("Tự nhiên");
  const [regFaculty, setRegFaculty] = useState("Toán học");
  const [regTitle, setRegTitle] = useState("Giáo viên");
  const [regPassword, setRegPassword] = useState("");
  const [regConfirm, setRegConfirm] = useState("");
  const [showRegPassword, setShowRegPassword] = useState(false);

  // Forgot / Reset Password state
  const [fgEmail, setFgEmail] = useState("");
  const [fgToken, setFgToken] = useState("");
  const [fgIssuedToken, setFgIssuedToken] = useState<string | null>(null);
  const [fgMessage, setFgMessage] = useState<string | null>(null);
  const [fgNewPassword, setFgNewPassword] = useState("");
  const [fgConfirmPassword, setFgConfirmPassword] = useState("");
  const [fgStep, setFgStep] = useState<"request" | "reset">("request");

  useEffect(() => {
    if (typeof window === "undefined") return;
    const savedEmail = window.localStorage.getItem("cla_remembered_email");
    const savedPref = window.localStorage.getItem("cla_remember_me");
    if (savedEmail) {
      setEmail(savedEmail);
      setRememberMe(true);
    } else if (savedPref === "0") {
      setRememberMe(false);
    }
  }, []);

  function switchMode(next: AuthMode) {
    setMode(next);
    setSubmitError(null);
    setFieldErrors({});
    if (next !== "login") {
      setSuccessNotice(null);
    }
    if (next === "forgot") {
      setFgEmail(email);
      setFgStep("request");
      setFgIssuedToken(null);
      setFgMessage(null);
    }
  }

  function validateField(field: "email" | "password", val: string): string | undefined {
    if (field === "email") {
      if (!val.trim()) return "Vui lòng nhập địa chỉ email tài khoản.";
      if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(val.trim())) return "Định dạng email không hợp lệ.";
    }
    if (field === "password") {
      if (!val) return "Vui lòng nhập mật khẩu.";
      if (val.length < 6) return "Mật khẩu phải có ít nhất 6 ký tự.";
    }
    return undefined;
  }

  function redirectByRole(roles: string[]) {
    if (roles.includes("instructor") || roles.includes("admin")) {
      router.push("/instructor/curriculum");
    } else {
      router.push("/student/courses");
    }
  }

  async function handleLoginSubmit(e: React.FormEvent) {
    e.preventDefault();
    setSubmitError(null);
    setSuccessNotice(null);
    const eErr = validateField("email", email);
    const pErr = validateField("password", password);
    if (eErr || pErr) {
      setFieldErrors({ email: eErr, password: pErr });
      setTimeout(() => errorBannerRef.current?.focus(), 0);
      return;
    }

    setSubmitting(true);
    try {
      const me = await login(email.trim(), password, rememberMe);
      redirectByRole(me.roles);
    } catch (err) {
      setSubmitError(err instanceof Error ? err.message : "Đăng nhập thất bại.");
      setTimeout(() => errorBannerRef.current?.focus(), 0);
    } finally {
      setSubmitting(false);
    }
  }

  async function handleRegisterSubmit(e: React.FormEvent) {
    e.preventDefault();
    setSubmitError(null);

    if (regName.trim().length < 2) {
      setSubmitError("Họ và tên phải có ít nhất 2 ký tự.");
      return;
    }
    const emailErr = validateField("email", regEmail);
    if (emailErr) {
      setSubmitError(emailErr);
      return;
    }
    if (regPassword.length < 8) {
      setSubmitError("Mật khẩu đăng ký phải có ít nhất 8 ký tự.");
      return;
    }
    if (regPassword !== regConfirm) {
      setSubmitError("Mật khẩu xác nhận chưa trùng khớp.");
      return;
    }

    setSubmitting(true);
    try {
      const me = await registerAccount({
        email: regEmail.trim(),
        password: regPassword,
        full_name: regName.trim(),
        role: regRole,
        grade_level: regGrade,
        class_name: regClassName.trim() || `${regGrade}A1`,
        major: regMajor,
        faculty: regFaculty.trim() || "Khoa học Tự nhiên",
        academic_title: regTitle.trim() || "Giáo viên",
      });
      redirectByRole(me.roles);
    } catch (err) {
      setSubmitError(err instanceof Error ? err.message : "Đăng ký tài khoản thất bại.");
      setTimeout(() => errorBannerRef.current?.focus(), 0);
    } finally {
      setSubmitting(false);
    }
  }

  async function handleForgotRequest(e: React.FormEvent) {
    e.preventDefault();
    setSubmitError(null);
    setFgMessage(null);
    const emailErr = validateField("email", fgEmail);
    if (emailErr) {
      setSubmitError(emailErr);
      return;
    }

    setSubmitting(true);
    try {
      const res = await apiFetch<{
        message: string;
        reset_token: string | null;
        expires_in_minutes: number;
      }>("/auth/forgot-password", {
        method: "POST",
        token: null,
        body: JSON.stringify({ email: fgEmail.trim() }),
      });
      setFgMessage(res.message);
      setFgIssuedToken(res.reset_token);
      if (res.reset_token) {
        setFgToken(res.reset_token);
      }
      setFgStep("reset");
    } catch (err) {
      setSubmitError(err instanceof Error ? err.message : "Không gửi được yêu cầu khôi phục mật khẩu.");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleResetSubmit(e: React.FormEvent) {
    e.preventDefault();
    setSubmitError(null);
    if (!fgToken.trim()) {
      setSubmitError("Vui lòng nhập mã khôi phục mật khẩu.");
      return;
    }
    if (fgNewPassword.length < 8) {
      setSubmitError("Mật khẩu mới phải có ít nhất 8 ký tự.");
      return;
    }
    if (fgNewPassword !== fgConfirmPassword) {
      setSubmitError("Mật khẩu xác nhận chưa trùng khớp.");
      return;
    }

    setSubmitting(true);
    try {
      const res = await apiFetch<{ message: string }>("/auth/reset-password", {
        method: "POST",
        token: null,
        body: JSON.stringify({
          reset_token: fgToken.trim(),
          new_password: fgNewPassword,
        }),
      });
      setEmail(fgEmail.trim());
      setPassword("");
      setFgNewPassword("");
      setFgConfirmPassword("");
      setFgToken("");
      setFgIssuedToken(null);
      setMode("login");
      setSuccessNotice(res.message || "Đặt lại mật khẩu thành công. Mời bạn đăng nhập.");
    } catch (err) {
      setSubmitError(err instanceof Error ? err.message : "Không thể đặt lại mật khẩu.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="flex min-h-dvh flex-col justify-between bg-[#FAFAFA] px-4 py-10">
      <div />
      <div className="mx-auto w-full max-w-[440px]">
        <div className="mb-6 flex items-center justify-between">
          <NkBrandLogo />
        </div>

        <Card>
          <CardHeader className="space-y-3 pb-3.5">
            {mode !== "forgot" ? (
              <div className="grid grid-cols-2 gap-1.5 rounded-md border border-[#E2E8F0] bg-[#F8FAFC] p-1">
                <button
                  type="button"
                  onClick={() => switchMode("login")}
                  className={`min-h-[34px] rounded-md px-3 py-1.5 text-xs font-medium transition-colors ${
                    mode === "login"
                      ? "bg-[#1E3A8A] text-white"
                      : "text-[#475569] hover:text-[#0F172A]"
                  }`}
                >
                  Đăng nhập
                </button>
                <button
                  type="button"
                  onClick={() => switchMode("register")}
                  className={`inline-flex min-h-[34px] items-center justify-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium transition-colors ${
                    mode === "register"
                      ? "bg-[#1E3A8A] text-white"
                      : "text-[#475569] hover:text-[#0F172A]"
                  }`}
                >
                  <UserPlus className="h-3.5 w-3.5" strokeWidth={1.5} aria-hidden="true" />
                  <span>Đăng ký tài khoản</span>
                </button>
              </div>
            ) : (
              <button
                type="button"
                onClick={() => switchMode("login")}
                className="inline-flex w-fit items-center gap-1.5 rounded-md text-xs font-medium text-[#1E3A8A] hover:underline"
              >
                <ArrowLeft className="h-3.5 w-3.5" strokeWidth={1.5} aria-hidden="true" />
                <span>Quay lại đăng nhập</span>
              </button>
            )}

            <div className="min-w-0">
              <h1 className="break-words text-lg font-bold leading-snug tracking-[-0.015em] text-[#0F172A]">
                {mode === "login"
                  ? "Đăng nhập tài khoản"
                  : mode === "register"
                    ? "Đăng ký tài khoản mới"
                    : "Khôi phục mật khẩu"}
              </h1>
              <p className="mt-0.5 text-xs leading-relaxed text-[#475569]">
                {mode === "login"
                  ? "Sử dụng tài khoản nhà trường để truy cập học liệu và bài thi THPT."
                  : mode === "register"
                    ? "Khởi tạo tài khoản học sinh hoặc giáo viên bộ môn theo chương trình GDPT 2018."
                    : "Xác thực email nhà trường để đặt lại mật khẩu an toàn."}
              </p>
            </div>
          </CardHeader>

          <CardContent>
            {successNotice ? (
              <div
                role="status"
                className="mb-4 flex items-start gap-2 rounded-md border border-[#A7F3D0] bg-[#ECFDF5] px-3 py-2.5 text-xs text-[#047857]"
              >
                <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" strokeWidth={1.5} aria-hidden="true" />
                <span>{successNotice}</span>
              </div>
            ) : null}

            {(submitError || fieldErrors.email || fieldErrors.password) ? (
              <div
                ref={errorBannerRef}
                role="alert"
                tabIndex={-1}
                className="mb-4 rounded-md border border-[#FECACA] bg-[#FEF2F2] px-3 py-2.5 text-xs text-[#B91C1C] focus:outline-none focus:ring-2 focus:ring-[#B91C1C]"
              >
                <p className="font-semibold">
                  {mode === "login"
                    ? "Không thể đăng nhập"
                    : mode === "register"
                      ? "Không thể đăng ký"
                      : "Không thể khôi phục mật khẩu"}
                </p>
                {submitError ? <p className="mt-1">{submitError}</p> : null}
                {fieldErrors.email ? (
                  <p className="mt-1">
                    <a href="#login-email" className="underline">{fieldErrors.email}</a>
                  </p>
                ) : null}
                {fieldErrors.password ? (
                  <p className="mt-1">
                    <a href="#login-password" className="underline">{fieldErrors.password}</a>
                  </p>
                ) : null}
              </div>
            ) : null}

            {mode === "login" ? (
              <>
                <form onSubmit={handleLoginSubmit} noValidate className="space-y-4">
                  <div>
                    <label htmlFor="login-email" className="mb-1.5 block text-xs font-medium text-[#0F172A]">
                      Email nhà trường
                    </label>
                    <div className="relative">
                      <Mail
                        className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#64748B]"
                        strokeWidth={1.5}
                        aria-hidden="true"
                      />
                      <Input
                        id="login-email"
                        type="email"
                        autoComplete="email"
                        placeholder="hs26-10a1-001@hs.thpt.edu.vn"
                        className="pl-9"
                        value={email}
                        onChange={(e) => setEmail(e.target.value)}
                        onBlur={() =>
                          setFieldErrors((prev) => ({ ...prev, email: validateField("email", email) }))
                        }
                      />
                    </div>
                    {fieldErrors.email ? (
                      <p className="mt-1 text-xs text-[#B91C1C]">{fieldErrors.email}</p>
                    ) : null}
                  </div>

                  <div>
                    <label htmlFor="login-password" className="mb-1.5 block text-xs font-medium text-[#0F172A]">
                      Mật khẩu
                    </label>
                    <div className="relative">
                      <Lock
                        className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#64748B]"
                        strokeWidth={1.5}
                        aria-hidden="true"
                      />
                      <Input
                        id="login-password"
                        type={showPassword ? "text" : "password"}
                        autoComplete="current-password"
                        placeholder="Nhập mật khẩu"
                        className="pl-9 pr-9"
                        value={password}
                        onChange={(e) => setPassword(e.target.value)}
                        onBlur={() =>
                          setFieldErrors((prev) => ({
                            ...prev,
                            password: validateField("password", password),
                          }))
                        }
                      />
                      <button
                        type="button"
                        aria-label={showPassword ? "Ẩn mật khẩu" : "Hiện mật khẩu"}
                        onClick={() => setShowPassword((v) => !v)}
                        className="absolute right-2.5 top-1/2 -translate-y-1/2 rounded-md p-1 text-[#64748B] hover:text-[#0F172A]"
                      >
                        {showPassword ? (
                          <EyeOff className="h-4 w-4" strokeWidth={1.5} />
                        ) : (
                          <Eye className="h-4 w-4" strokeWidth={1.5} />
                        )}
                      </button>
                    </div>
                    {fieldErrors.password ? (
                      <p className="mt-1 text-xs text-[#B91C1C]">{fieldErrors.password}</p>
                    ) : null}
                  </div>

                  <div className="flex items-center justify-between gap-2 text-xs">
                    <label
                      htmlFor="remember-me"
                      className="flex cursor-pointer items-center gap-2 text-[#475569]"
                    >
                      <input
                        id="remember-me"
                        type="checkbox"
                        checked={rememberMe}
                        onChange={(e) => setRememberMe(e.target.checked)}
                        className="h-4 w-4 rounded border-[#CBD5E1] accent-[#1E3A8A]"
                      />
                      <span>Ghi nhớ tài khoản</span>
                    </label>

                    <button
                      type="button"
                      onClick={() => switchMode("forgot")}
                      className="rounded-md font-medium text-[#1E3A8A] hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#1E3A8A]"
                    >
                      Quên mật khẩu?
                    </button>
                  </div>

                  <Button type="submit" className="w-full" disabled={submitting}>
                    {submitting ? "Đang xác thực…" : "Đăng nhập"}
                  </Button>
                </form>

                <div className="mt-5 border-t border-[#E2E8F0] pt-4">
                  <p className="mb-2 text-xs font-medium text-[#64748B]">Tài khoản mẫu (dữ liệu seed):</p>
                  <div className="grid grid-cols-2 gap-2">
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={() => {
                        setEmail("hs26-10a1-001@hs.thpt.edu.vn");
                        setPassword("HocSinh@2026");
                        setFieldErrors({});
                      }}
                    >
                      Học sinh 10A1
                    </Button>
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={() => {
                        setEmail("gv.toan01@thpt.edu.vn");
                        setPassword("GiaoVien@2026");
                        setFieldErrors({});
                      }}
                    >
                      Giáo viên Toán
                    </Button>
                  </div>
                </div>
              </>
            ) : mode === "register" ? (
              <form onSubmit={handleRegisterSubmit} noValidate className="space-y-3.5">
                <div>
                  <span className="mb-1.5 block text-xs font-medium text-[#0F172A]">Loại tài khoản</span>
                  <div className="grid grid-cols-2 gap-2">
                    <button
                      type="button"
                      aria-pressed={regRole === "student"}
                      onClick={() => setRegRole("student")}
                      className={`rounded-md border px-3 py-1.5 text-xs font-medium transition-colors ${
                        regRole === "student"
                          ? "border-[#1E3A8A] bg-[#EFF6FF] text-[#1E3A8A]"
                          : "border-[#E2E8F0] bg-[#FFFFFF] text-[#475569] hover:text-[#0F172A]"
                      }`}
                    >
                      Học sinh THPT
                    </button>
                    <button
                      type="button"
                      aria-pressed={regRole === "instructor"}
                      onClick={() => setRegRole("instructor")}
                      className={`rounded-md border px-3 py-1.5 text-xs font-medium transition-colors ${
                        regRole === "instructor"
                          ? "border-[#1E3A8A] bg-[#EFF6FF] text-[#1E3A8A]"
                          : "border-[#E2E8F0] bg-[#FFFFFF] text-[#475569] hover:text-[#0F172A]"
                      }`}
                    >
                      Giáo viên bộ môn
                    </button>
                  </div>
                </div>

                <div>
                  <label htmlFor="reg-fullname" className="mb-1 block text-xs font-medium text-[#0F172A]">
                    Họ và tên
                  </label>
                  <div className="relative">
                    <UserRound
                      className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#64748B]"
                      strokeWidth={1.5}
                      aria-hidden="true"
                    />
                    <Input
                      id="reg-fullname"
                      type="text"
                      value={regName}
                      onChange={(e) => setRegName(e.target.value)}
                      placeholder="Ví dụ: Nguyễn Văn Minh"
                      className="pl-9"
                    />
                  </div>
                </div>

                <div>
                  <label htmlFor="reg-email" className="mb-1 block text-xs font-medium text-[#0F172A]">
                    Email đăng ký
                  </label>
                  <div className="relative">
                    <Mail
                      className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#64748B]"
                      strokeWidth={1.5}
                      aria-hidden="true"
                    />
                    <Input
                      id="reg-email"
                      type="email"
                      autoComplete="email"
                      value={regEmail}
                      onChange={(e) => setRegEmail(e.target.value)}
                      placeholder="tenban@thpt.edu.vn"
                      className="pl-9"
                    />
                  </div>
                </div>

                {regRole === "student" ? (
                  <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
                    <div>
                      <label htmlFor="reg-grade" className="mb-1 block text-xs font-medium text-[#0F172A]">
                        Khối lớp
                      </label>
                      <Select
                        id="reg-grade"
                        value={regGrade}
                        onChange={(e) => {
                          const g = e.target.value as "10" | "11" | "12";
                          setRegGrade(g);
                          setRegClassName(`${g}A1`);
                        }}
                      >
                        <option value="10">Khối 10</option>
                        <option value="11">Khối 11</option>
                        <option value="12">Khối 12</option>
                      </Select>
                    </div>
                    <div>
                      <label htmlFor="reg-class" className="mb-1 block text-xs font-medium text-[#0F172A]">
                        Lớp
                      </label>
                      <Input
                        id="reg-class"
                        type="text"
                        value={regClassName}
                        onChange={(e) => setRegClassName(e.target.value)}
                        placeholder="10A1"
                      />
                    </div>
                    <div>
                      <label htmlFor="reg-major" className="mb-1 block text-xs font-medium text-[#0F172A]">
                        Ban học
                      </label>
                      <Select
                        id="reg-major"
                        value={regMajor}
                        onChange={(e) => setRegMajor(e.target.value)}
                      >
                        <option value="Tự nhiên">Tự nhiên</option>
                        <option value="Xã hội">Xã hội</option>
                        <option value="Cơ bản">Cơ bản</option>
                      </Select>
                    </div>
                  </div>
                ) : (
                  <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                    <div>
                      <label htmlFor="reg-faculty" className="mb-1 block text-xs font-medium text-[#0F172A]">
                        Tổ chuyên môn
                      </label>
                      <Input
                        id="reg-faculty"
                        type="text"
                        value={regFaculty}
                        onChange={(e) => setRegFaculty(e.target.value)}
                        placeholder="Toán học"
                      />
                    </div>
                    <div>
                      <label htmlFor="reg-title" className="mb-1 block text-xs font-medium text-[#0F172A]">
                        Chức danh
                      </label>
                      <Input
                        id="reg-title"
                        type="text"
                        value={regTitle}
                        onChange={(e) => setRegTitle(e.target.value)}
                        placeholder="Giáo viên"
                      />
                    </div>
                  </div>
                )}

                <div>
                  <label htmlFor="reg-password" className="mb-1 block text-xs font-medium text-[#0F172A]">
                    Mật khẩu (tối thiểu 8 ký tự)
                  </label>
                  <div className="relative">
                    <Lock
                      className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#64748B]"
                      strokeWidth={1.5}
                      aria-hidden="true"
                    />
                    <Input
                      id="reg-password"
                      type={showRegPassword ? "text" : "password"}
                      autoComplete="new-password"
                      value={regPassword}
                      onChange={(e) => setRegPassword(e.target.value)}
                      placeholder="Nhập mật khẩu"
                      className="pl-9 pr-9"
                    />
                    <button
                      type="button"
                      aria-label={showRegPassword ? "Ẩn mật khẩu đăng ký" : "Hiện mật khẩu đăng ký"}
                      onClick={() => setShowRegPassword((v) => !v)}
                      className="absolute right-2.5 top-1/2 -translate-y-1/2 rounded-md p-1 text-[#64748B] hover:text-[#0F172A]"
                    >
                      {showRegPassword ? (
                        <EyeOff className="h-4 w-4" strokeWidth={1.5} />
                      ) : (
                        <Eye className="h-4 w-4" strokeWidth={1.5} />
                      )}
                    </button>
                  </div>
                </div>

                <div>
                  <label htmlFor="reg-confirm" className="mb-1 block text-xs font-medium text-[#0F172A]">
                    Xác nhận mật khẩu
                  </label>
                  <Input
                    id="reg-confirm"
                    type={showRegPassword ? "text" : "password"}
                    autoComplete="new-password"
                    value={regConfirm}
                    onChange={(e) => setRegConfirm(e.target.value)}
                    placeholder="Nhập lại mật khẩu"
                  />
                </div>

                <Button type="submit" className="w-full" disabled={submitting}>
                  {submitting ? "Đang tạo tài khoản..." : "Hoàn tất đăng ký"}
                </Button>
              </form>
            ) : fgStep === "request" ? (
              <form onSubmit={handleForgotRequest} noValidate className="space-y-4">
                <p className="text-xs leading-relaxed text-[#475569]">
                  Nhập địa chỉ email tài khoản đã đăng ký để tạo mã khôi phục mật khẩu có hiệu lực trong 15 phút.
                </p>
                <div>
                  <label htmlFor="fg-email" className="mb-1.5 block text-xs font-medium text-[#0F172A]">
                    Email tài khoản
                  </label>
                  <div className="relative">
                    <Mail
                      className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#64748B]"
                      strokeWidth={1.5}
                      aria-hidden="true"
                    />
                    <Input
                      id="fg-email"
                      type="email"
                      value={fgEmail}
                      onChange={(e) => setFgEmail(e.target.value)}
                      placeholder="email@thpt.edu.vn"
                      className="pl-9"
                    />
                  </div>
                </div>
                <Button type="submit" className="w-full" disabled={submitting}>
                  {submitting ? "Đang khởi tạo mã..." : "Gửi mã khôi phục"}
                </Button>
              </form>
            ) : (
              <form onSubmit={handleResetSubmit} noValidate className="space-y-3.5">
                {fgMessage ? (
                  <div
                    role="status"
                    className="rounded-md border border-[#BFDBFE] bg-[#EFF6FF] px-3 py-2.5 text-xs text-[#1E3A8A]"
                  >
                    <p>{fgMessage}</p>
                    {fgIssuedToken ? (
                      <p className="mt-1.5 break-all rounded-md border border-[#BFDBFE] bg-[#FFFFFF] p-2 font-mono-num text-xs text-[#0F172A]">
                        Mã xác nhận: {fgIssuedToken}
                      </p>
                    ) : null}
                  </div>
                ) : null}

                <div>
                  <label htmlFor="fg-token" className="mb-1 block text-xs font-medium text-[#0F172A]">
                    Mã khôi phục mật khẩu
                  </label>
                  <div className="relative">
                    <KeyRound
                      className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#64748B]"
                      strokeWidth={1.5}
                      aria-hidden="true"
                    />
                    <Input
                      id="fg-token"
                      type="text"
                      value={fgToken}
                      onChange={(e) => setFgToken(e.target.value)}
                      placeholder="Dán mã khôi phục từ email"
                      className="pl-9 font-mono-num sm:text-xs"
                    />
                  </div>
                </div>

                <div>
                  <label htmlFor="fg-new-pw" className="mb-1 block text-xs font-medium text-[#0F172A]">
                    Mật khẩu mới (tối thiểu 8 ký tự)
                  </label>
                  <Input
                    id="fg-new-pw"
                    type="password"
                    autoComplete="new-password"
                    value={fgNewPassword}
                    onChange={(e) => setFgNewPassword(e.target.value)}
                    placeholder="Nhập mật khẩu mới"
                  />
                </div>

                <div>
                  <label htmlFor="fg-confirm-pw" className="mb-1 block text-xs font-medium text-[#0F172A]">
                    Xác nhận mật khẩu mới
                  </label>
                  <Input
                    id="fg-confirm-pw"
                    type="password"
                    autoComplete="new-password"
                    value={fgConfirmPassword}
                    onChange={(e) => setFgConfirmPassword(e.target.value)}
                    placeholder="Nhập lại mật khẩu mới"
                  />
                </div>

                <div className="flex gap-2">
                  <Button
                    type="button"
                    variant="outline"
                    className="flex-1"
                    onClick={() => setFgStep("request")}
                  >
                    Gửi lại mã
                  </Button>
                  <Button type="submit" className="flex-1" disabled={submitting}>
                    {submitting ? "Đang lưu..." : "Đặt lại mật khẩu"}
                  </Button>
                </div>
              </form>
            )}
          </CardContent>
        </Card>
      </div>
      <footer className="mt-8 flex flex-wrap items-center justify-center gap-x-4 gap-y-1 text-center text-xs text-[#64748B]">
        <span>© 2026 NK LEARNING</span>
        <span>Nền tảng Học tập &amp; Luyện thi THPT GDPT 2018</span>
        <span>Hỗ trợ: hotro@nklearning.edu.vn</span>
      </footer>
    </div>
  );
}
