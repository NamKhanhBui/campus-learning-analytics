"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Award, Clock, Play, ShieldAlert, ShieldCheck } from "lucide-react";
import { apiFetch } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-context";
import type { ExamType2025, GradeLevel } from "@/types/lms";
import { AppShell } from "@/components/layout/app-shell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { PageHeader } from "@/components/ui/page-header";
import { EmptyState, Skeleton } from "@/components/ui/skeleton";

interface MockExamListItem {
  exam_id: string;
  course_id: string;
  course_name: string;
  grade_level: GradeLevel;
  exam_type: ExamType2025;
  semester_term: string | null;
  title: string;
  subject_code: string;
  duration_minutes: number;
  part1_count: number;
  part2_count: number;
  part3_count: number;
  max_violations: number;
  attempts_count: number;
  best_score: number | null;
  in_progress_session_id: string | null;
  latest_session_id: string | null;
}

const EXAM_TYPE_META: Record<ExamType2025, { label: string; variant: "navy" | "warning" | "success" }> = {
  midterm: { label: "Giữa kỳ", variant: "warning" },
  semester: { label: "Học kỳ", variant: "success" },
  thpt_qg_2025: { label: "Thi thử THPT QG 2025", variant: "navy" },
};

export default function StudentMockExamsLobbyPage() {
  const router = useRouter();
  const { user, loading: authLoading } = useAuth();

  const [exams, setExams] = useState<MockExamListItem[]>([]);
  const [gradeLevel, setGradeLevel] = useState<string>("");
  const [examType, setExamType] = useState<string>("");
  const [pendingExam, setPendingExam] = useState<MockExamListItem | null>(null);
  const [agreedRules, setAgreedRules] = useState(false);

  const [loading, setLoading] = useState(true);
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadExams = useCallback(async (g: string, et: string) => {
    setLoading(true);
    try {
      const qs = new URLSearchParams();
      if (g) qs.set("grade_level", g);
      if (et) qs.set("exam_type", et);
      const data = await apiFetch<{ suggested_grade: string | null; items: MockExamListItem[] }>(
        `/mock-exams?${qs.toString()}`
      );
      setExams(data.items);
      if (!g && data.suggested_grade) {
        setGradeLevel(data.suggested_grade);
      }
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không tải được danh sách kỳ thi");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (authLoading) return;
    if (!user) {
      router.replace("/student/login");
      return;
    }
    void loadExams(gradeLevel, examType);
  }, [authLoading, user, router, gradeLevel, examType, loadExams]);

  async function handleConfirmStartExam() {
    if (!pendingExam || !agreedRules) return;
    setStarting(true);
    setError(null);
    try {
      if (typeof document !== "undefined" && document.documentElement.requestFullscreen) {
        try {
          await document.documentElement.requestFullscreen();
        } catch {
          // Browsers in headless/restricted contexts may decline fullscreen
        }
      }
      const res = await apiFetch<{ session_id: string }>(
        `/mock-exams/${encodeURIComponent(pendingExam.exam_id)}/start`,
        { method: "POST", body: JSON.stringify({}) }
      );
      router.push(`/student/mock-exams/${encodeURIComponent(res.session_id)}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể khởi tạo phiên thi");
      setStarting(false);
    }
  }

  return (
    <AppShell
      portal="student"
      breadcrumbs={[
        { label: "Học qua Video", href: "/student/courses" },
        { label: "Luyện thi" },
      ]}
    >
      <div className="mx-auto max-w-7xl space-y-6">
        <PageHeader
          title="Luyện thi Trực tuyến THPT"
          description="Kiểm tra Giữa kỳ, Học kỳ cho Khối 10, 11, 12 và Đề thi thử THPT Quốc gia 2025 chuẩn Quyết định 764/QĐ-BGDĐT."
          actions={
            <Badge variant="navy">
              <ShieldCheck className="h-3.5 w-3.5" strokeWidth={1.5} aria-hidden="true" />
              <span>Giám sát Toàn màn hình</span>
            </Badge>
          }
        />

        <Card>
          <CardHeader>
            <CardTitle>Bộ lọc kỳ thi</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            {/* Filter pills */}
            <div className="flex flex-wrap items-center gap-4">
              <div className="flex flex-wrap items-center gap-1.5" role="group" aria-label="Lọc theo khối lớp">
                <span className="text-xs font-medium text-[#475569]">Khối lớp:</span>
                {[
                  { id: "", label: "Tất cả" },
                  { id: "10", label: "Lớp 10" },
                  { id: "11", label: "Lớp 11" },
                  { id: "12", label: "Lớp 12" },
                ].map((g) => (
                  <button
                    key={g.id || "all-g"}
                    type="button"
                    aria-pressed={gradeLevel === g.id}
                    onClick={() => {
                      setGradeLevel(g.id);
                      if (g.id !== "12" && g.id !== "" && examType === "thpt_qg_2025") {
                        setExamType("");
                      }
                    }}
                    className={
                      gradeLevel === g.id
                        ? "min-h-[34px] rounded-md border border-[#1E3A8A] bg-[#1E3A8A] px-3 py-1.5 text-xs font-medium text-white transition-[background-color,border-color,color,transform] duration-150 ease-out active:scale-[0.96]"
                        : "min-h-[34px] rounded-md border border-[#E2E8F0] bg-[#FFFFFF] px-3 py-1.5 text-xs font-medium text-[#475569] transition-[background-color,border-color,color,transform] duration-150 ease-out hover:bg-[#F8FAFC] active:scale-[0.96]"
                    }
                  >
                    {g.label}
                  </button>
                ))}
              </div>

              <div className="flex flex-wrap items-center gap-1.5" role="group" aria-label="Lọc theo loại kỳ thi">
                <span className="text-xs font-medium text-[#475569]">Kỳ thi:</span>
                {[
                  { id: "", label: "Tất cả" },
                  { id: "midterm", label: "Giữa kỳ" },
                  { id: "semester", label: "Học kỳ" },
                  { id: "thpt_qg_2025", label: "Thi thử THPT QG 2025 (Lớp 12)" },
                ].map((et) => (
                  <button
                    key={et.id || "all-t"}
                    type="button"
                    aria-pressed={examType === et.id}
                    onClick={() => {
                      setExamType(et.id);
                      if (et.id === "thpt_qg_2025") setGradeLevel("12");
                    }}
                    className={
                      examType === et.id
                        ? "min-h-[34px] rounded-md border border-[#1E3A8A] bg-[#EFF6FF] px-3 py-1.5 text-xs font-medium text-[#1E3A8A] transition-[background-color,border-color,color,transform] duration-150 ease-out active:scale-[0.96]"
                        : "min-h-[34px] rounded-md border border-[#E2E8F0] bg-[#FFFFFF] px-3 py-1.5 text-xs font-medium text-[#475569] transition-[background-color,border-color,color,transform] duration-150 ease-out hover:bg-[#F8FAFC] active:scale-[0.96]"
                    }
                  >
                    {et.label}
                  </button>
                ))}
              </div>
            </div>

            {error ? (
              <div role="alert" className="rounded-md border border-[#FECACA] bg-[#FEF2F2] px-3 py-2 text-xs text-[#B91C1C]">
                {error}
              </div>
            ) : null}
          </CardContent>
        </Card>

        {/* Pre-Exam Proctoring Rules Confirmation Card */}
        {pendingExam ? (
          <Card className="border-[#1E3A8A]">
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-[#1E3A8A]">
                <ShieldAlert className="h-4 w-4" strokeWidth={1.5} aria-hidden="true" />
                <span>Xác nhận Quy chế Phòng thi — {pendingExam.title}</span>
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-4 text-xs text-[#0F172A]">
              <ul className="list-disc space-y-1.5 pl-5 text-[#475569]">
                <li>
                  Thời gian làm bài: <strong className="font-mono-num text-[#0F172A]">{pendingExam.duration_minutes} phút</strong> tính theo đồng hồ máy chủ (hết giờ hệ thống tự thu bài theo bản nháp đã lưu).
                </li>
                <li>
                  Phòng thi bật <strong className="text-[#0F172A]">chế độ toàn màn hình (Fullscreen)</strong> và khóa sao chép, dán, chuột phải, phím tắt DevTools.
                </li>
                <li>
                  Chuyển tab, thu nhỏ cửa sổ hoặc thoát toàn màn hình sẽ ghi nhật ký vi phạm; đạt ngưỡng{" "}
                  <strong className="font-mono-num text-[#B91C1C]">{pendingExam.max_violations} lần vi phạm</strong> hệ thống sẽ khóa phiên thi và chấm điểm ngay lập tức.
                </li>
              </ul>

              <label className="flex items-center gap-2 font-medium text-[#0F172A]">
                <input
                  type="checkbox"
                  checked={agreedRules}
                  onChange={(e) => setAgreedRules(e.target.checked)}
                  className="accent-[#1E3A8A]"
                />
                <span>Tôi đã đọc quy chế và đồng ý bật giám sát chống gian lận khi vào phòng thi.</span>
              </label>

              <div className="flex flex-wrap items-center gap-2">
                <Button
                  type="button"
                  disabled={!agreedRules || starting}
                  onClick={handleConfirmStartExam}
                >
                  <Play className="h-3.5 w-3.5" strokeWidth={1.5} aria-hidden="true" />
                  <span>{starting ? "Đang vào phòng thi..." : "Bắt đầu làm bài ngay"}</span>
                </Button>
                <Button
                  type="button"
                  variant="outline"
                  onClick={() => {
                    setPendingExam(null);
                    setAgreedRules(false);
                  }}
                >
                  Hủy
                </Button>
              </div>
            </CardContent>
          </Card>
        ) : null}

        {/* Exam Grid */}
        {loading ? (
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
            {[1, 2, 3].map((i) => (
              <Skeleton key={i} className="h-48 w-full" />
            ))}
          </div>
        ) : exams.length === 0 ? (
          <EmptyState
            title="Chưa có đề thi phù hợp"
            description="Thử bỏ bớt bộ lọc khối lớp hoặc chọn kỳ thi khác."
          />
        ) : (
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
            {exams.map((ex) => {
              const typeMeta = EXAM_TYPE_META[ex.exam_type];
              return (
                <Card key={ex.exam_id} className="flex flex-col justify-between">
                  <CardContent className="space-y-3">
                    <div className="flex flex-wrap items-center justify-between gap-1.5">
                      <Badge variant="neutral" className="font-mono-num">
                        Lớp {ex.grade_level} · {ex.course_id}
                      </Badge>
                      <Badge variant={typeMeta.variant}>{typeMeta.label}</Badge>
                    </div>

                    <h2 className="text-sm font-semibold leading-snug text-[#0F172A]">{ex.title}</h2>

                    <div className="grid grid-cols-1 gap-2 rounded-md border border-[#E2E8F0] bg-[#FAFAFA] p-2.5 text-xs sm:grid-cols-2">
                      <div className="flex items-center gap-1.5 text-[#475569]">
                        <Clock className="h-3.5 w-3.5 shrink-0 text-[#1E3A8A]" strokeWidth={1.5} aria-hidden="true" />
                        <span className="font-mono-num">{ex.duration_minutes} phút</span>
                      </div>
                      <div className="flex items-center gap-1.5 text-[#475569]">
                        <Award className="h-3.5 w-3.5 shrink-0 text-[#047857]" strokeWidth={1.5} aria-hidden="true" />
                        <span className="font-mono-num">
                          {ex.best_score !== null ? `Cao nhất: ${ex.best_score.toFixed(2)}` : "Chưa thi"}
                        </span>
                      </div>
                      <div className="font-mono-num text-[11px] text-[#64748B] sm:col-span-2">
                        Cấu trúc: P.I ({ex.part1_count}) · P.II ({ex.part2_count}) · P.III ({ex.part3_count}) · Ngưỡng vi phạm: {ex.max_violations}
                      </div>
                    </div>

                    <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                      {ex.in_progress_session_id ? (
                        <Link
                          href={`/student/mock-exams/${encodeURIComponent(ex.in_progress_session_id)}`}
                          className="inline-flex h-8 w-full items-center justify-center rounded-md bg-[#1E3A8A] px-3 text-xs font-medium text-white hover:bg-[#1E40AF]"
                        >
                          Tiếp tục phiên thi đang làm
                        </Link>
                      ) : (
                        <>
                          <Button
                            type="button"
                            size="sm"
                            className="flex-1"
                            onClick={() => {
                              setPendingExam(ex);
                              setAgreedRules(false);
                            }}
                          >
                            Vào phòng thi
                          </Button>
                          {ex.latest_session_id ? (
                            <Link
                              href={`/student/mock-exams/${encodeURIComponent(ex.latest_session_id)}`}
                              className="inline-flex h-8 items-center justify-center rounded-md border border-[#E2E8F0] bg-[#FFFFFF] px-2.5 text-xs font-medium text-[#0F172A] hover:bg-[#F8FAFC]"
                            >
                              Xem bài cũ
                            </Link>
                          ) : null}
                        </>
                      )}
                    </div>
                  </CardContent>
                </Card>
              );
            })}
          </div>
        )}
      </div>
    </AppShell>
  );
}
