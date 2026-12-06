"use client";

import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  Maximize2,
  Send,
  ShieldAlert,
} from "lucide-react";
import { apiFetch } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-context";
import { useExamProctoring } from "@/lib/use-exam-proctoring";
import { cn, formatDurationSeconds } from "@/lib/utils";
import type { ExamType2025, GradeLevel, Question2025Item } from "@/types/lms";
import { AppShell } from "@/components/layout/app-shell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, Skeleton } from "@/components/ui/skeleton";
import {
  QuestionRenderer2025,
  type QuestionReviewState,
} from "@/components/exam/question-renderer-2025";

interface SessionQuestionReview {
  question_id: string;
  part_number: number;
  submitted_answer: unknown;
  score: number;
  max_score: number;
  is_correct: boolean;
  hits: number;
  correct_answer: unknown;
  explanation: string;
}

interface SessionViolationRow {
  violation_id: number;
  violation_type: string;
  occurred_at: string;
}

interface MockExamSessionDetail {
  session_id: string;
  exam_id: string;
  exam_title: string;
  course_id: string;
  grade_level: GradeLevel;
  exam_type: ExamType2025;
  subject_code: string;
  duration_minutes: number;
  requires_track_selection: boolean;
  selected_track: "cs_track" | "applied_track" | null;
  status: "in_progress" | "submitted" | "auto_submitted_timeout" | "auto_submitted_violation";
  violation_count: number;
  max_violations: number;
  remaining_seconds: number;
  draft_answers: Record<string, unknown>;
  questions: (Question2025Item & { part_number: number; points_weight: number })[];
  submitted_at?: string | null;
  total_score?: number;
  score_breakdown?: {
    max_score: number;
    part_scores: Record<string, number>;
    per_question: SessionQuestionReview[];
  };
  violations?: SessionViolationRow[];
}

function isAnsweredValue(val: unknown): boolean {
  if (val === null || val === undefined) return false;
  if (typeof val === "string") return val.trim().length > 0;
  if (typeof val === "object") return Object.keys(val as Record<string, unknown>).length > 0;
  return false;
}

const STATUS_BANNER: Record<string, { label: string; variant: "success" | "warning" | "danger" }> = {
  submitted: { label: "Đã nộp bài chủ động", variant: "success" },
  auto_submitted_timeout: { label: "Hết giờ làm bài · Tự thu theo bản nháp", variant: "warning" },
  auto_submitted_violation: { label: "Thu bài tự động do vượt ngưỡng vi phạm", variant: "danger" },
};

export default function MockExamRoomPage() {
  const params = useParams<{ sessionId: string }>();
  const sessionId = params?.sessionId ?? "";
  const router = useRouter();
  const { user, loading: authLoading } = useAuth();

  const [sessionData, setSessionData] = useState<MockExamSessionDetail | null>(null);
  const [answers, setAnswers] = useState<Record<string, unknown>>({});
  const [selectedTrack, setSelectedTrack] = useState<"cs_track" | "applied_track">("cs_track");
  const [remainingSec, setRemainingSec] = useState<number>(0);
  const [confirmSubmit, setConfirmSubmit] = useState(false);

  const [loading, setLoading] = useState(true);
  const [savingDraft, setSavingDraft] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const answersRef = useRef<Record<string, unknown>>({});
  const trackRef = useRef<"cs_track" | "applied_track">("cs_track");
  answersRef.current = answers;
  trackRef.current = selectedTrack;

  const loadSession = useCallback(async () => {
    if (!sessionId) return;
    setLoading(true);
    try {
      const data = await apiFetch<MockExamSessionDetail>(
        `/mock-exams/sessions/${encodeURIComponent(sessionId)}`
      );
      setSessionData(data);
      setAnswers(data.draft_answers ?? {});
      if (data.selected_track) {
        setSelectedTrack(data.selected_track);
      }
      setRemainingSec(data.remaining_seconds);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không tải được phiên thi");
    } finally {
      setLoading(false);
    }
  }, [sessionId]);

  useEffect(() => {
    if (authLoading) return;
    if (!user) {
      router.replace("/student/login");
      return;
    }
    void loadSession();
  }, [authLoading, user, router, loadSession]);

  const inProgress = sessionData?.status === "in_progress";

  const { violationCount, isFullscreen, lastWarning, requestFullscreen } = useExamProctoring({
    sessionId,
    enabled: Boolean(inProgress),
    initialViolations: sessionData?.violation_count ?? 0,
    maxViolations: sessionData?.max_violations ?? 3,
    onAutoSubmitted: () => {
      void loadSession();
    },
  });

  const saveDraftToServer = useCallback(
    async (nextAnswers: Record<string, unknown>, trackVal?: "cs_track" | "applied_track") => {
      if (!sessionId || sessionData?.status !== "in_progress") return;
      setSavingDraft(true);
      try {
        await apiFetch(`/mock-exams/sessions/${encodeURIComponent(sessionId)}/draft`, {
          method: "PUT",
          body: JSON.stringify({
            selected_track: sessionData.requires_track_selection ? (trackVal ?? trackRef.current) : null,
            answers: nextAnswers,
          }),
        });
      } catch {
        // Ignore if session already expired/locked; server check will update status
      } finally {
        setSavingDraft(false);
      }
    },
    [sessionId, sessionData?.status, sessionData?.requires_track_selection]
  );

  // Periodic 15-second auto-save while exam is active
  useEffect(() => {
    if (!inProgress) return;
    const timer = window.setInterval(() => {
      void saveDraftToServer(answersRef.current, trackRef.current);
    }, 15000);
    return () => window.clearInterval(timer);
  }, [inProgress, saveDraftToServer]);

  // Countdown ticker every second
  useEffect(() => {
    if (!inProgress) return;
    const tick = window.setInterval(() => {
      setRemainingSec((prev) => {
        if (prev <= 1) {
          void handleSubmitExam();
          return 0;
        }
        return prev - 1;
      });
    }, 1000);
    return () => window.clearInterval(tick);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [inProgress]);

  async function handleSubmitExam() {
    if (!sessionData || submitting) return;
    setSubmitting(true);
    setError(null);
    try {
      const updated = await apiFetch<MockExamSessionDetail>(
        `/mock-exams/sessions/${encodeURIComponent(sessionId)}/submit`,
        {
          method: "POST",
          body: JSON.stringify({
            selected_track: sessionData.requires_track_selection ? selectedTrack : null,
            answers: answersRef.current,
          }),
        }
      );
      setSessionData(updated);
      setConfirmSubmit(false);
      if (typeof document !== "undefined" && document.fullscreenElement && document.exitFullscreen) {
        try {
          await document.exitFullscreen();
        } catch {
          // Ignore exitFullscreen refusal
        }
      }
      if (typeof window !== "undefined") {
        window.scrollTo({ top: 0, behavior: "smooth" });
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Nộp bài thất bại");
    } finally {
      setSubmitting(false);
    }
  }

  function handleAnswerChange(qid: string, val: unknown) {
    const next = { ...answers, [qid]: val };
    setAnswers(next);
    void saveDraftToServer({ [qid]: val });
  }

  const visibleQuestions = useMemo(() => {
    if (!sessionData) return [];
    if (!sessionData.requires_track_selection) return sessionData.questions;
    return sessionData.questions.filter(
      (q) => !q.track_tag || q.track_tag === "common" || q.track_tag === selectedTrack
    );
  }, [sessionData, selectedTrack]);

  const reviewByQid = useMemo(() => {
    const map: Record<string, QuestionReviewState> = {};
    for (const r of sessionData?.score_breakdown?.per_question ?? []) {
      map[r.question_id] = {
        is_correct: r.is_correct,
        score: r.score,
        max_score: r.max_score,
        correct_answer: r.correct_answer,
        explanation: r.explanation,
      };
    }
    return map;
  }, [sessionData]);

  const answeredVisibleCount = visibleQuestions.filter((q) =>
    isAnsweredValue(answers[q.question_id])
  ).length;

  return (
    <AppShell
      portal="student"
      breadcrumbs={[
        { label: "Học qua Video", href: "/student/courses" },
        { label: "Luyện thi", href: "/student/mock-exams" },
        { label: sessionData ? sessionData.exam_title : "Bài thi" },
      ]}
    >
      <div className="mx-auto max-w-7xl space-y-6">
        {loading ? (
          <Skeleton className="h-96 w-full" />
        ) : error && !sessionData ? (
          <EmptyState
            title="Không tải được phòng thi"
            description={error}
            action={
              <Link href="/student/mock-exams">
                <Button variant="outline" size="sm">Quay lại sảnh thi</Button>
              </Link>
            }
          />
        ) : sessionData ? (
          <>
            {/* Top Guard / Result Header */}
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-[#E2E8F0] bg-[#FFFFFF] px-4 py-3.5 shadow-[0_1px_2px_rgba(15,23,42,0.04)] sm:px-5">
              <div className="min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <Badge variant="neutral" className="font-mono-num">
                    Lớp {sessionData.grade_level} — {sessionData.course_id}
                  </Badge>
                  <span className="font-mono-num text-xs text-[#64748B]">{sessionData.session_id}</span>
                </div>
                <h1 className="mt-1 break-words text-lg font-bold leading-snug tracking-[-0.015em] text-[#0F172A]">
                  {sessionData.exam_title}
                </h1>
              </div>

              {inProgress ? (
                <div className="flex flex-wrap items-center gap-2">
                  <Badge variant={violationCount > 0 ? "danger" : "neutral"} className="font-mono-num">
                    Vi phạm: {violationCount}/{sessionData.max_violations}
                  </Badge>
                  {!isFullscreen ? (
                    <Button type="button" variant="outline" size="sm" onClick={() => void requestFullscreen()}>
                      <Maximize2 className="h-3.5 w-3.5" strokeWidth={1.5} aria-hidden="true" />
                      <span>Bật toàn màn hình</span>
                    </Button>
                  ) : (
                    <Badge variant="success">Đang toàn màn hình</Badge>
                  )}
                </div>
              ) : (
                <Badge variant={STATUS_BANNER[sessionData.status]?.variant ?? "neutral"}>
                  {STATUS_BANNER[sessionData.status]?.label ?? sessionData.status}
                </Badge>
              )}
            </div>

            {inProgress && lastWarning ? (
              <div role="alert" className="flex items-center gap-2 rounded-md border border-[#FECACA] bg-[#FEF2F2] px-4 py-2.5 text-xs font-medium text-[#B91C1C]">
                <AlertTriangle className="h-4 w-4 shrink-0" strokeWidth={1.5} aria-hidden="true" />
                <span>
                  Cảnh báo giám sát ({violationCount}/{sessionData.max_violations}): {lastWarning}.
                </span>
              </div>
            ) : null}

            {error ? (
              <div role="alert" className="rounded-md border border-[#FECACA] bg-[#FEF2F2] px-4 py-2.5 text-xs text-[#B91C1C]">
                {error}
              </div>
            ) : null}

            {/* Graded Summary Card when finished */}
            {!inProgress && sessionData.score_breakdown ? (
              <Card>
                <CardHeader className="flex flex-wrap items-center justify-between gap-2">
                  <CardTitle className="flex items-center gap-2">
                    <CheckCircle2 className="h-4 w-4 text-[#047857]" strokeWidth={1.5} aria-hidden="true" />
                    <span>Kết quả Chấm điểm Chính thức</span>
                  </CardTitle>
                  <Link href="/student/mock-exams">
                    <Button variant="outline" size="sm">Về danh sách đề thi</Button>
                  </Link>
                </CardHeader>
                <CardContent className="space-y-4">
                  <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                    <div className="rounded-md border border-[#E2E8F0] bg-[#FAFAFA] p-3">
                      <p className="text-xs text-[#64748B]">Tổng điểm</p>
                      <p className="mt-1 font-mono-num text-xl font-bold text-[#1E3A8A]">
                        {(sessionData.total_score ?? 0).toFixed(2)} / {sessionData.score_breakdown.max_score.toFixed(2)}
                      </p>
                    </div>
                    <div className="rounded-md border border-[#E2E8F0] bg-[#FAFAFA] p-3">
                      <p className="text-xs text-[#64748B]">Phần I (4 chọn 1)</p>
                      <p className="mt-1 font-mono-num text-base font-semibold text-[#0F172A]">
                        {(sessionData.score_breakdown.part_scores["1"] ?? 0).toFixed(2)} đ
                      </p>
                    </div>
                    <div className="rounded-md border border-[#E2E8F0] bg-[#FAFAFA] p-3">
                      <p className="text-xs text-[#64748B]">Phần II (Đúng/Sai)</p>
                      <p className="mt-1 font-mono-num text-base font-semibold text-[#0F172A]">
                        {(sessionData.score_breakdown.part_scores["2"] ?? 0).toFixed(2)} đ
                      </p>
                    </div>
                    <div className="rounded-md border border-[#E2E8F0] bg-[#FAFAFA] p-3">
                      <p className="text-xs text-[#64748B]">Phần III (Trả lời ngắn)</p>
                      <p className="mt-1 font-mono-num text-base font-semibold text-[#0F172A]">
                        {(sessionData.score_breakdown.part_scores["3"] ?? 0).toFixed(2)} đ
                      </p>
                    </div>
                  </div>

                  {sessionData.violations && sessionData.violations.length > 0 ? (
                    <div className="rounded-md border border-[#FDE68A] bg-[#FFFBEB] p-3 text-xs text-[#B45309]">
                      <p className="flex items-center gap-1.5 font-semibold">
                        <ShieldAlert className="h-4 w-4" strokeWidth={1.5} />
                        <span>Nhật ký vi phạm giám sát ({sessionData.violations.length} lần)</span>
                      </p>
                      <ul className="mt-1.5 list-disc space-y-0.5 pl-5 font-mono-num">
                        {sessionData.violations.map((v) => (
                          <li key={v.violation_id}>
                            {v.violation_type} — {new Date(v.occurred_at).toLocaleString("vi-VN")}
                          </li>
                        ))}
                      </ul>
                    </div>
                  ) : null}
                </CardContent>
              </Card>
            ) : null}

            {/* 2-Column Exam Room Layout (Left 70% Questions + Right 30% Clock & OMR) */}
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
              <div className="min-w-0 space-y-4 lg:col-span-8">
                {/* Optional Informatics Track Selector */}
                {sessionData.requires_track_selection ? (
                  <Card>
                    <CardContent className="flex flex-wrap items-center justify-between gap-3 pt-4 text-xs">
                      <div>
                        <p className="font-semibold text-[#0F172A]">Chọn phân ban Tin học Phần II (chọn 2/4 câu)</p>
                        <p className="text-[#64748B]">
                          Điểm sẽ tính trên 2 câu chung và 2 câu thuộc phân ban bạn chọn.
                        </p>
                      </div>
                      <div className="flex flex-wrap items-center gap-2">
                        {[
                          { id: "cs_track" as const, label: "Khoa học Máy tính (KHMT)" },
                          { id: "applied_track" as const, label: "Tin học Ứng dụng (THUD)" },
                        ].map((tr) => (
                          <button
                            key={tr.id}
                            type="button"
                            disabled={!inProgress}
                            onClick={() => {
                              setSelectedTrack(tr.id);
                              void saveDraftToServer(answersRef.current, tr.id);
                            }}
                            className={
                              selectedTrack === tr.id
                                ? "rounded-md border border-[#1E3A8A] bg-[#1E3A8A] px-3 py-1.5 font-medium text-white"
                                : "rounded-md border border-[#E2E8F0] bg-[#FFFFFF] px-3 py-1.5 text-[#475569]"
                            }
                          >
                            {tr.label}
                          </button>
                        ))}
                      </div>
                    </CardContent>
                  </Card>
                ) : null}

                {visibleQuestions.map((q, idx) => (
                  <div key={q.question_id} id={`exam-q-${q.question_id}`}>
                    <QuestionRenderer2025
                      question={q}
                      questionNumber={idx + 1}
                      value={answers[q.question_id]}
                      onChange={(val) => handleAnswerChange(q.question_id, val)}
                      disabled={!inProgress}
                      review={!inProgress ? reviewByQid[q.question_id] ?? null : null}
                    />
                  </div>
                ))}
              </div>

              {/* Right Sticky OMR & Server Timer Sidebar */}
              <div className="min-w-0 lg:col-span-4">
                <div className="space-y-4 lg:sticky lg:top-20">
                  <Card>
                    <CardHeader className="pb-2">
                      <CardTitle className="flex items-center justify-between text-sm">
                        <span className="flex items-center gap-1.5">
                          <Clock className="h-4 w-4 text-[#1E3A8A]" strokeWidth={1.5} />
                          <span>Thời gian còn lại</span>
                        </span>
                        {savingDraft ? (
                          <span className="text-[11px] font-normal text-[#64748B]">Đang lưu nháp...</span>
                        ) : null}
                      </CardTitle>
                    </CardHeader>
                    <CardContent className="space-y-4">
                      <div
                        className={cn(
                          "rounded-md border py-3 text-center font-mono-num text-3xl font-bold tracking-wider",
                          !inProgress
                            ? "border-[#E2E8F0] bg-[#FAFAFA] text-[#64748B]"
                            : remainingSec < 300
                              ? "border-[#FECACA] bg-[#FEF2F2] text-[#B91C1C]"
                              : "border-[#BFDBFE] bg-[#EFF6FF] text-[#1E3A8A]"
                        )}
                      >
                        {formatDurationSeconds(remainingSec)}
                      </div>

                      <div>
                        <div className="mb-2 flex items-center justify-between text-xs text-[#475569]">
                          <span className="font-semibold text-[#0F172A]">Phiếu tô OMR</span>
                          <span className="font-mono-num">
                            {answeredVisibleCount}/{visibleQuestions.length} câu
                          </span>
                        </div>

                        {[1, 2, 3].map((pNum) => {
                          const bucket = visibleQuestions.filter((q) => q.part_number === pNum);
                          if (bucket.length === 0) return null;
                          return (
                            <div key={pNum} className="mb-3 space-y-1.5">
                              <p className="text-[11px] font-semibold text-[#64748B]">
                                Phần {pNum === 1 ? "I" : pNum === 2 ? "II" : "III"}
                              </p>
                              <div className="grid grid-cols-6 gap-1.5">
                                {bucket.map((q) => {
                                  const qIndex = visibleQuestions.findIndex(
                                    (x) => x.question_id === q.question_id
                                  );
                                  const isDone = isAnsweredValue(answers[q.question_id]);
                                  const rev = !inProgress ? reviewByQid[q.question_id] : undefined;
                                  return (
                                    <button
                                      key={q.question_id}
                                      type="button"
                                      onClick={() => {
                                        document
                                          .getElementById(`exam-q-${q.question_id}`)
                                          ?.scrollIntoView({ behavior: "smooth", block: "center" });
                                      }}
                                      className={cn(
                                        "h-8 rounded-md border font-mono-num text-xs font-semibold transition-colors",
                                        rev
                                          ? rev.is_correct
                                            ? "border-[#A7F3D0] bg-[#ECFDF5] text-[#047857]"
                                            : "border-[#FECACA] bg-[#FEF2F2] text-[#B91C1C]"
                                          : isDone
                                            ? "border-[#1E3A8A] bg-[#1E3A8A] text-white"
                                            : "border-[#E2E8F0] bg-[#FFFFFF] text-[#475569] hover:bg-[#F8FAFC]"
                                      )}
                                    >
                                      {qIndex + 1}
                                    </button>
                                  );
                                })}
                              </div>
                            </div>
                          );
                        })}
                      </div>

                      {inProgress ? (
                        <Button
                          type="button"
                          className="w-full"
                          onClick={() => setConfirmSubmit(true)}
                        >
                          <Send className="h-4 w-4" strokeWidth={1.5} aria-hidden="true" />
                          <span>Nộp bài ngay</span>
                        </Button>
                      ) : null}
                    </CardContent>
                  </Card>
                </div>
              </div>
            </div>

            {/* Confirmation Modal Popup on Exam Submit -> Transitions to Score Screen */}
            {inProgress && confirmSubmit ? (
              <div
                className="fixed inset-0 z-50 flex items-center justify-center bg-[#0F172A]/40 p-4"
                role="dialog"
                aria-modal="true"
                aria-labelledby="submit-exam-modal-title"
              >
                <div className="max-h-[90dvh] w-full max-w-md overflow-y-auto overscroll-contain rounded-md border border-[#E2E8F0] bg-[#FFFFFF] p-5">
                  <h2 id="submit-exam-modal-title" className="text-base font-semibold text-[#0F172A]">
                    Xác nhận nộp bài thi
                  </h2>
                  <p className="mt-2 text-xs leading-relaxed text-[#475569]">
                    Bạn đã hoàn thành{" "}
                    <strong className="font-mono-num text-[#1E3A8A]">
                      {answeredVisibleCount}/{visibleQuestions.length}
                    </strong>{" "}
                    câu hỏi (còn{" "}
                    <strong className="font-mono-num text-[#B45309]">
                      {Math.max(0, visibleQuestions.length - answeredVisibleCount)}
                    </strong>{" "}
                    câu chưa trả lời). Thời gian còn lại:{" "}
                    <strong className="font-mono-num text-[#0F172A]">
                      {formatDurationSeconds(remainingSec)}
                    </strong>
                    .
                  </p>
                  <p className="mt-2 text-xs text-[#64748B]">
                    Sau khi xác nhận nộp bài, hệ thống sẽ chốt bài làm và chuyển sang màn hình hiển thị điểm số chính thức.
                  </p>
                  <div className="mt-5 flex flex-wrap items-center justify-end gap-2">
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      disabled={submitting}
                      onClick={() => setConfirmSubmit(false)}
                    >
                      Quay lại làm tiếp
                    </Button>
                    <Button
                      type="button"
                      size="sm"
                      disabled={submitting}
                      onClick={handleSubmitExam}
                    >
                      <Send className="h-3.5 w-3.5" strokeWidth={1.5} aria-hidden="true" />
                      <span>{submitting ? "Đang chấm điểm..." : "Xác nhận nộp bài"}</span>
                    </Button>
                  </div>
                </div>
              </div>
            ) : null}
          </>
        ) : null}
      </div>
    </AppShell>
  );
}
