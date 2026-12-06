"use client";

import React, { useState } from "react";
import { useRouter } from "next/navigation";
import { BarChart3 } from "lucide-react";
import { LMS_API_BASE } from "@/lib/analytics-api";
import { Button, Card, CardContent, CardHeader, CardTitle, Input } from "@/components/ui/primitives";

export default function AnalyticsLoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res = await fetch(`${LMS_API_BASE}/auth/login`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: email.trim(), password }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || "Đăng nhập thất bại");
      }
      const data = await res.json();
      window.localStorage.setItem("cla_analytics_token", data.access_token);
      window.localStorage.setItem("cla_analytics_email", email.trim());
      if (data.roles?.includes("data_ops") && !data.roles?.includes("analyst")) {
        router.push("/ops");
      } else {
        router.push("/overview");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể đăng nhập");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="flex min-h-dvh flex-col justify-between bg-[#FAFAFA] px-4 py-10">
      <div />
      <div className="mx-auto w-full max-w-[420px] space-y-5">
        <div className="flex items-start gap-3">
          <div className="mt-0.5 flex h-10 w-10 shrink-0 items-center justify-center rounded-md border border-[#BFDBFE] bg-[#EFF6FF]">
            <BarChart3 className="h-5 w-5 text-[#1E3A8A]" strokeWidth={1.5} aria-hidden="true" />
          </div>
          <div className="min-w-0">
            <h1 className="break-words text-lg font-bold leading-snug tracking-[-0.015em] text-[#0F172A]">
              Campus Learning Analytics
            </h1>
            <p className="mt-0.5 text-sm leading-relaxed text-[#475569]">
              Báo cáo đào tạo THPT GDPT 2018 &amp; Vận hành Pipeline
            </p>
          </div>
        </div>

        <Card>
          <CardHeader>
            <CardTitle>Đăng nhập hệ thống phân tích</CardTitle>
          </CardHeader>
          <CardContent>
            {error ? (
              <div role="alert" className="mb-4 rounded-md border border-[#FECACA] bg-[#FEF2F2] px-3 py-2.5 text-xs leading-relaxed text-[#B91C1C]">
                {error}
              </div>
            ) : null}
            <form onSubmit={handleSubmit} className="space-y-4">
              <div>
                <label htmlFor="an-email" className="mb-1.5 block text-xs font-medium text-[#0F172A]">
                  Email tài khoản
                </label>
                <Input
                  id="an-email"
                  type="email"
                  autoComplete="email"
                  className="w-full"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="analyst@thpt.edu.vn"
                  required
                />
              </div>
              <div>
                <label htmlFor="an-pw" className="mb-1.5 block text-xs font-medium text-[#0F172A]">
                  Mật khẩu
                </label>
                <Input
                  id="an-pw"
                  type="password"
                  autoComplete="current-password"
                  placeholder="Nhập mật khẩu"
                  className="w-full"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  required
                />
              </div>
              <Button type="submit" className="w-full" disabled={loading}>
                {loading ? "Đang xác thực…" : "Đăng nhập"}
              </Button>
            </form>
          </CardContent>
        </Card>
      </div>
      <footer className="mt-8 flex flex-wrap items-center justify-center gap-x-4 gap-y-1 text-center text-xs text-[#64748B]">
        <span>© 2026 Campus Learning Analytics</span>
        <span>Hệ thống Báo cáo &amp; Đối soát Dữ liệu THPT</span>
      </footer>
    </div>
  );
}
