"use client";

import React, { Suspense, use, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { ArrowLeft, CheckCircle2, Clock, Send } from "lucide-react";
import { apiFetch } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-context";
import { cn, formatDurationSeconds } from "@/lib/utils";
import { submitQuizWithTelemetry } from "@/lib/telemetry-sdk";
import type { QuizTakeResponse } from "@/types/lms";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, Skeleton } from "@/components/ui/skeleton";

interface QuizResultState {
  synced: boolean;
  attempt_id?: string;
  attempt_number?: number;
  score?: number;
  max_score?: number;
  is_passed?: boolean;
  correct_count?: number;
  total_questions?: number;
}

const OPTION_LETTERS = ["A", "B", "C", "D", "E", "F"];

export default function StudentQuizPage({
  params,
}: {
  params: Promise<{ quizId: string }>;
}) {
  const { quizId } = use(params);
  return (
    <Suspense
      fallback={
        <div className="min-h-screen bg-[#FAFAFA] p-6">
          <Skeleton className="mx-auto h-64 max-w-5xl" />
        </div>
      }
    >
      <StudentQuizContent quizId={quizId} />
    </Suspense>
  );
}

function StudentQuizContent({ quizId }: { quizId: string }) {
  const searchParams = useSearchParams();
  const router = useRouter();
  const { user, loading: authLoading } = useAuth();

  const enrollmentId = searchParams.get("enrollmentId") ?? "";
  const versionId = searchParams.get("versionId") ?? "";
  const courseId = versionId.split("-")[0] || "COURSE";

  const [quiz, setQuiz] = useState<QuizTakeResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selected, setSelected] = useState<Record<string, { optionId: string; label: string }>>({});
  const [remainingSeconds, setRemainingSeconds] = useState<number>(1800);
  const [submitting, setSubmitting] = useState(false);
  const [result, setResult] = useState<QuizResultState | null>(null);
  const startedAtRef = useRef<string>(new Date().toISOString());

  useEffect(() => {
    if (authLoading) return;
    if (!user) {
      router.replace("/student/login");
      return;
    }
    const qs = enrollmentId ? `?enrollment_id=${encodeURIComponent(enrollmentId)}` : "";
    setLoading(true);
    apiFetch<QuizTakeResponse>(`/portal/quizzes/${encodeURIComponent(quizId)}/take${qs}`)
      .then((data) => {
        setQuiz(data);
        setRemainingSeconds(data.time_limit_minutes * 60);
        startedAtRef.current = new Date().toISOString();
        setError(null);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Không tải được đề kiểm tra"))
      .finally(() => setLoading(false));
  }, [authLoading, user, quizId, enrollmentId, router]);

  useEffect(() => {
    if (!quiz || result) return;
    const timer = window.setInterval(() => {
      setRemainingSeconds((prev) => (prev > 0 ? prev - 1 : 0));
    }, 1000);
    return () => window.clearInterval(timer);
  }, [quiz, result]);

  function handleSelectOption(questionId: string, optionId: string, label: string) {
    // Only update local React state; DO NOT fire question_answered yet to prevent ERR_EVENT_CONFLICT
    setSelected((prev) => ({
      ...prev,
      [questionId]: { optionId, label },
    }));
  }

  async function handleSubmitQuiz() {
    if (!quiz || !enrollmentId) return;
    const answers = quiz.questions
      .filter((q) => selected[q.question_id])
      .map((q) => ({
        question_id: q.question_id,
        selected_option_id: selected[q.question_id].optionId,
        selected_label: selected[q.question_id].label,
      }));

    if (answers.length === 0) {
      setError("Vui lòng chọn ít nhất một đáp án trước khi nộp bài.");
      return;
    }

    setSubmitting(true);
    setError(null);
    const studentCode = user?.email.split("@")[0].toUpperCase() ?? "STUDENT";
    try {
      const res = await submitQuizWithTelemetry<{
        attempt_id: string;
        attempt_number: number;
        score: number;
        max_score: number;
        is_passed: boolean;
        correct_count: number;
        total_questions: number;
      }>(
        {
          enrollmentId,
          studentId: studentCode,
          courseId,
          versionId: versionId || `${courseId}-2026`,
          lessonId: quiz.lesson_id,
        },
        quiz.quiz_id,
        startedAtRef.current,
        answers
      );
      setResult({
        synced: res.synced,
        ...(res.data ?? {}),
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Nộp bài thất bại.");
    } finally {
      setSubmitting(false);
    }
  }

  const answeredCount = quiz
    ? quiz.questions.filter((q) => Boolean(selected[q.question_id])).length
    : 0;

  return (
    <div className="min-h-dvh bg-[#FAFAFA] text-[#0F172A]">
      {/* Fixed Topbar with Monospace Countdown Timer */}
      <header className="sticky top-0 z-40 border-b border-[#E2E8F0] bg-[#FFFFFF] shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
        <div className="mx-auto flex min-h-14 max-w-7xl flex-wrap items-center justify-between gap-2 px-4 py-2 lg:px-6">
          <div className="flex min-w-0 flex-1 items-center gap-2.5 sm:gap-3">
            <Link
              href={
                versionId
                  ? `/student/learn/${encodeURIComponent(versionId)}?enrollmentId=${encodeURIComponent(enrollmentId)}`
                  : "/student/courses"
              }
              className="inline-flex min-h-[34px] shrink-0 items-center gap-1.5 rounded-md border border-[#E2E8F0] px-2.5 py-1.5 text-xs font-medium text-[#475569] transition-[background-color,color,transform] duration-150 ease-out hover:bg-[#F8FAFC] hover:text-[#0F172A] active:scale-[0.96]"
            >
              <ArrowLeft className="h-3.5 w-3.5" strokeWidth={1.5} aria-hidden="true" />
              <span className="hidden sm:inline">Quay lại</span>
            </Link>
            <div className="min-w-0">
              <h1 className="truncate text-base font-bold leading-snug tracking-[-0.015em] text-[#0F172A] sm:text-lg">
                {quiz ? quiz.title : "Đang tải đề kiểm tra…"}
              </h1>
              {quiz ? (
                <p className="font-mono-num text-xs text-[#64748B]">
                  {answeredCount}/{quiz.questions.length} câu đã chọn — Lượt {quiz.attempts_used + 1}/{quiz.max_attempts}
                </p>
              ) : null}
            </div>
          </div>

          <div className="flex shrink-0 items-center gap-2 sm:gap-3">
            <div
              className={cn(
                "flex items-center gap-1.5 rounded-md border px-3 py-1.5 font-mono-num text-sm font-semibold",
                remainingSeconds < 60
                  ? "border-[#FECACA] bg-[#FEF2F2] text-[#B91C1C]"
                  : remainingSeconds < 300
                    ? "border-[#FDE68A] bg-[#FFFBEB] text-[#B45309]"
                    : "border-[#E2E8F0] bg-[#FAFAFA] text-[#0F172A]"
              )}
            >
              <Clock className="h-4 w-4" strokeWidth={1.5} aria-hidden="true" />
              <span>{formatDurationSeconds(remainingSeconds)}</span>
            </div>
            {!result && quiz ? (
              <Button type="button" onClick={handleSubmitQuiz} disabled={submitting}>
                <Send className="h-3.5 w-3.5" strokeWidth={1.5} aria-hidden="true" />
                <span>{submitting ? "Đang nộp..." : "Nộp bài"}</span>
              </Button>
            ) : null}
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl p-4 lg:p-6">
        {loading ? (
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
            <div className="space-y-4 lg:col-span-8">
              <Skeleton className="h-40 w-full" />
              <Skeleton className="h-40 w-full" />
            </div>
            <div className="lg:col-span-4">
              <Skeleton className="h-64 w-full" />
            </div>
          </div>
        ) : !quiz ? (
          <EmptyState
            title="Không tải được đề kiểm tra"
            description={error ?? "Đề kiểm tra không tồn tại."}
          />
        ) : result ? (
          <Card className="mx-auto max-w-xl">
            <CardHeader>
              <CardTitle>Kết quả bài kiểm tra</CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              {!result.synced ? (
                <div className="rounded-md border border-[#FDE68A] bg-[#FFFBEB] p-3 text-xs text-[#B45309]">
                  Đang ngoại tuyến: bài làm và các sự kiện kiểm tra đã được lưu vào hàng đợi và sẽ tự động đồng bộ khi có mạng.
                </div>
              ) : (
                <div className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-[#E2E8F0] bg-[#FAFAFA] p-4">
                  <div>
                    <p className="text-xs text-[#64748B]">Điểm số đạt được</p>
                    <p className="mt-1 font-mono-num text-2xl font-semibold text-[#0F172A]">
                      {Number(result.score ?? 0).toFixed(2)} / {Number(result.max_score ?? 10).toFixed(2)}
                    </p>
                    <p className="mt-1 font-mono-num text-xs text-[#475569]">
                      Đúng {result.correct_count}/{result.total_questions} câu · Lượt #{result.attempt_number}
                    </p>
                  </div>
                  {result.is_passed ? (
                    <Badge variant="success">
                      <CheckCircle2 className="h-3.5 w-3.5" strokeWidth={1.5} aria-hidden="true" />
                      <span>Đạt yêu cầu</span>
                    </Badge>
                  ) : (
                    <Badge variant="danger">Chưa đạt</Badge>
                  )}
                </div>
              )}

              <Link
                href={
                  versionId
                    ? `/student/learn/${encodeURIComponent(versionId)}?enrollmentId=${encodeURIComponent(enrollmentId)}`
                    : "/student/courses"
                }
                className="inline-flex h-9 items-center justify-center rounded-md bg-[#1E3A8A] px-4 text-xs font-medium text-white hover:bg-[#1E40AF]"
              >
                Quay lại bài học
              </Link>
            </CardContent>
          </Card>
        ) : (
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
            {/* Left: Questions A/B/C/D */}
            <div className="space-y-4 lg:col-span-8">
              {error ? (
                <div
                  role="alert"
                  className="rounded-md border border-[#FECACA] bg-[#FEF2F2] px-4 py-3 text-xs text-[#B91C1C]"
                >
                  {error}
                </div>
              ) : null}

              {quiz.questions.map((q, qIdx) => {
                const currentChoice = selected[q.question_id]?.optionId;
                return (
                  <Card key={q.question_id} id={`q-${q.question_id}`}>
                    <CardHeader className="py-3">
                      <div className="flex items-center justify-between">
                        <span className="font-mono-num text-xs font-semibold text-[#1E3A8A]">
                          Câu {qIdx + 1}
                        </span>
                        <span className="font-mono-num text-[11px] text-[#64748B]">
                          {q.question_id}
                        </span>
                      </div>
                    </CardHeader>
                    <CardContent className="space-y-3">
                      <p className="text-sm font-medium leading-relaxed text-[#0F172A]">{q.content}</p>
                      <div className="space-y-2" role="radiogroup" aria-label={`Câu ${qIdx + 1}`}>
                        {q.options.map((opt, oIdx) => {
                          const letter = OPTION_LETTERS[oIdx] ?? String(oIdx + 1);
                          const isChecked = currentChoice === opt.option_id;
                          return (
                            <label
                              key={opt.option_id}
                              className={cn(
                                "flex cursor-pointer items-start gap-3 rounded-md border px-3.5 py-2.5 text-sm transition-colors",
                                isChecked
                                  ? "border-[#1E3A8A] bg-[#EFF6FF] text-[#0F172A]"
                                  : "border-[#E2E8F0] bg-[#FFFFFF] text-[#0F172A] hover:bg-[#FAFAFA]"
                              )}
                            >
                              <input
                                type="radio"
                                name={`question-${q.question_id}`}
                                checked={isChecked}
                                onChange={() =>
                                  handleSelectOption(q.question_id, opt.option_id, letter)
                                }
                                className="mt-0.5 accent-[#1E3A8A]"
                              />
                              <span className="font-mono-num font-semibold text-[#475569]">
                                {letter}.
                              </span>
                              <span className="flex-1 text-sm">{opt.content}</span>
                            </label>
                          );
                        })}
                      </div>
                    </CardContent>
                  </Card>
                );
              })}
            </div>

            {/* Right: Question Navigation Grid */}
            <aside className="lg:col-span-4">
              <div className="sticky top-20">
                <Card>
                  <CardHeader>
                    <CardTitle>Bảng điều hướng câu hỏi</CardTitle>
                  </CardHeader>
                  <CardContent className="space-y-4">
                    <div className="grid grid-cols-5 gap-2">
                      {quiz.questions.map((q, idx) => {
                        const isAnswered = Boolean(selected[q.question_id]);
                        return (
                          <a
                            key={q.question_id}
                            href={`#q-${q.question_id}`}
                            className={cn(
                              "flex h-9 items-center justify-center rounded-md border font-mono-num text-xs font-semibold transition-colors",
                              isAnswered
                                ? "border-[#1E3A8A] bg-[#1E3A8A] text-white"
                                : "border-[#E2E8F0] bg-[#FFFFFF] text-[#475569] hover:bg-[#F8FAFC]"
                            )}
                          >
                            {idx + 1}
                          </a>
                        );
                      })}
                    </div>

                    <div className="border-t border-[#E2E8F0] pt-3 text-xs text-[#64748B]">
                      <div className="flex items-center justify-between">
                        <span>Đã chọn đáp án</span>
                        <span className="font-mono-num font-semibold text-[#0F172A]">
                          {answeredCount}/{quiz.questions.length}
                        </span>
                      </div>
                    </div>
                  </CardContent>
                </Card>
              </div>
            </aside>
          </div>
        )}
      </main>
    </div>
  );
}
