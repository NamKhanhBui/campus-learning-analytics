"use client";

import React, { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { CheckCircle2, ChevronLeft, ChevronRight, ClipboardList, RotateCcw } from "lucide-react";
import { apiFetch } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-context";
import type {
  GradeLevel,
  PracticeCheckResponse,
  PracticeFiltersResponse,
  Question2025Item,
} from "@/types/lms";
import { AppShell } from "@/components/layout/app-shell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Select } from "@/components/ui/input";
import { PageHeader } from "@/components/ui/page-header";
import { EmptyState, Skeleton } from "@/components/ui/skeleton";
import {
  QuestionRenderer2025,
  type QuestionReviewState,
} from "@/components/exam/question-renderer-2025";

interface PracticeSummaryReport {
  session_id: string;
  total_questions: number;
  answered_count: number;
  correct_count: number;
  accuracy_pct: number;
  by_format: Record<string, { total: number; correct: number }>;
  by_topic: Record<string, { total: number; correct: number }>;
}

export default function StudentPracticePage() {
  const router = useRouter();
  const { user, loading: authLoading } = useAuth();

  const [filters, setFilters] = useState<PracticeFiltersResponse | null>(null);
  const [gradeLevel, setGradeLevel] = useState<string>("");
  const [courseId, setCourseId] = useState<string>("");
  const [moduleId, setModuleId] = useState<string>("");
  const [lessonId, setLessonId] = useState<string>("");
  const [topic, setTopic] = useState<string>("");
  const [questionFormat, setQuestionFormat] = useState<string>("");
  const [difficulty, setDifficulty] = useState<string>("");
  const [mode, setMode] = useState<"standard" | "wrong_retry">("standard");
  const [limit, setLimit] = useState<number>(10);

  const [sessionId, setSessionId] = useState<string | null>(null);
  const [questions, setQuestions] = useState<Question2025Item[]>([]);
  const [currentIdx, setCurrentIdx] = useState(0);
  const [answers, setAnswers] = useState<Record<string, unknown>>({});
  const [reviews, setReviews] = useState<Record<string, QuestionReviewState>>({});
  const [correctCount, setCorrectCount] = useState(0);
  const [answeredCount, setAnsweredCount] = useState(0);
  const [summary, setSummary] = useState<PracticeSummaryReport | null>(null);

  const [loadingFilters, setLoadingFilters] = useState(true);
  const [starting, setStarting] = useState(false);
  const [checking, setChecking] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadFilters = useCallback(async (g: string, cid: string) => {
    setLoadingFilters(true);
    try {
      const qs = new URLSearchParams();
      if (g) qs.set("grade_level", g);
      if (cid) qs.set("course_id", cid);
      const data = await apiFetch<PracticeFiltersResponse>(`/practice/filters?${qs.toString()}`);
      setFilters(data);
      setGradeLevel((prev) => prev || data.suggested_grade || "");
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không tải được bộ lọc luyện tập");
    } finally {
      setLoadingFilters(false);
    }
  }, []);

  useEffect(() => {
    if (authLoading) return;
    if (!user) {
      router.replace("/student/login");
      return;
    }
    void loadFilters(gradeLevel, courseId);
  }, [authLoading, user, router, gradeLevel, courseId, loadFilters]);

  async function handleStartSession() {
    setStarting(true);
    setSummary(null);
    setError(null);
    try {
      const data = await apiFetch<{
        session_id: string;
        total_questions: number;
        questions: Question2025Item[];
      }>("/practice/sessions", {
        method: "POST",
        body: JSON.stringify({
          grade_level: (gradeLevel || null) as GradeLevel | null,
          course_id: courseId || null,
          module_id: moduleId || null,
          lesson_id: lessonId || null,
          topic: topic || null,
          difficulty: difficulty || null,
          question_format: questionFormat || null,
          mode,
          limit,
        }),
      });
      setSessionId(data.session_id);
      setQuestions(data.questions);
      setCurrentIdx(0);
      setAnswers({});
      setReviews({});
      setCorrectCount(0);
      setAnsweredCount(0);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không khởi tạo được phiên luyện tập");
    } finally {
      setStarting(false);
    }
  }

  async function submitPracticeCheck(q: Question2025Item, answerVal: unknown) {
    if (!sessionId) return;
    setChecking(true);
    setError(null);
    try {
      const res = await apiFetch<PracticeCheckResponse>(`/practice/sessions/${sessionId}/check`, {
        method: "POST",
        body: JSON.stringify({
          question_id: q.question_id,
          answer: answerVal ?? null,
        }),
      });
      setReviews((prev) => ({
        ...prev,
        [q.question_id]: {
          is_correct: res.is_correct,
          score: res.partial_score,
          max_score: res.max_score,
          correct_answer: res.correct_answer,
          explanation: res.explanation,
        },
      }));
      setCorrectCount(res.correct_count);
      setAnsweredCount(res.answered_count);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Lỗi kiểm tra đáp án");
    } finally {
      setChecking(false);
    }
  }

  async function handleCheckCurrent() {
    const q = questions[currentIdx];
    if (!q) return;
    await submitPracticeCheck(q, answers[q.question_id]);
  }

  function handleAnswerChangeAndInstantCheck(q: Question2025Item, nextVal: unknown) {
    setAnswers((prev) => ({ ...prev, [q.question_id]: nextVal }));
    if (q.question_format === "multiple_choice" && typeof nextVal === "string" && nextVal.length > 0) {
      void submitPracticeCheck(q, nextVal);
    } else if (
      q.question_format === "true_false_4" &&
      typeof nextVal === "object" &&
      nextVal !== null &&
      ["a", "b", "c", "d"].every((k) => typeof (nextVal as Record<string, unknown>)[k] === "boolean")
    ) {
      void submitPracticeCheck(q, nextVal);
    }
  }

  async function handleFinishSession() {
    if (!sessionId) return;
    const rep = await apiFetch<PracticeSummaryReport>(`/practice/sessions/${sessionId}/finish`, {
      method: "POST",
    });
    setSummary(rep);
    void loadFilters(gradeLevel, courseId);
  }

  const currentQuestion = questions[currentIdx];

  return (
    <AppShell
      portal="student"
      breadcrumbs={[
        { label: "Học qua Video", href: "/student/courses" },
        { label: "Luyện tập" },
      ]}
    >
      <div className="mx-auto max-w-7xl space-y-6">
        <PageHeader
          title="Luyện tập theo Bài học & 4 Mức độ"
          description="Chọn bài học và mức độ (Nhận biết, Thông hiểu, Vận dụng, Vận dụng cao); hệ thống hiển thị đáp án và lời giải ngay sau từng câu."
          actions={
            <Badge variant={filters && filters.total_wrong_questions > 0 ? "warning" : "neutral"} className="font-mono-num">
              Câu sai cần ôn: {filters?.total_wrong_questions ?? 0}
            </Badge>
          }
        />

        {/* Top Filter Panel */}
        <Card>
          <CardHeader>
            <CardTitle>Thiết lập phiên luyện tập</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            {/* Grade pills */}
            <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Lọc theo khối lớp">
              <span className="text-xs font-medium text-[#475569]">Khối lớp:</span>
              {[
                { id: "", label: "Tất cả khối" },
                { id: "10", label: "Lớp 10" },
                { id: "11", label: "Lớp 11" },
                { id: "12", label: "Lớp 12" },
              ].map((g) => (
                <button
                  key={g.id || "all"}
                  type="button"
                  aria-pressed={gradeLevel === g.id}
                  onClick={() => {
                    setGradeLevel(g.id);
                    setCourseId("");
                    setModuleId("");
                    setLessonId("");
                    setTopic("");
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

            {loadingFilters && !filters ? (
              <Skeleton className="h-14 w-full" />
            ) : (
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-5">
                <div>
                  <label htmlFor="prac-course" className="mb-1 block text-xs font-medium text-[#475569]">Môn học</label>
                  <Select
                    id="prac-course"
                    value={courseId}
                    onChange={(e) => {
                      setCourseId(e.target.value);
                      setModuleId("");
                      setLessonId("");
                      setTopic("");
                    }}
                  >
                    <option value="">Tất cả môn phù hợp</option>
                    {(filters?.courses ?? []).map((c) => (
                      <option key={c.course_id} value={c.course_id}>
                        {c.course_id} — {c.course_name} ({c.question_count})
                      </option>
                    ))}
                  </Select>
                </div>

                <div>
                  <label className="mb-1 block text-xs font-medium text-[#475569]">Theo Chương / Bài học</label>
                  {(filters?.lessons?.length ?? 0) > 0 ? (
                    <Select
                      value={lessonId ? `L:${lessonId}` : moduleId ? `M:${moduleId}` : ""}
                      onChange={(e) => {
                        const val = e.target.value;
                        if (val.startsWith("L:")) {
                          setLessonId(val.slice(2));
                          setModuleId("");
                        } else if (val.startsWith("M:")) {
                          setModuleId(val.slice(2));
                          setLessonId("");
                        } else {
                          setModuleId("");
                          setLessonId("");
                        }
                        setTopic("");
                      }}
                    >
                      <option value="">Tất cả chương & bài học</option>
                      {(filters?.modules ?? []).map((m) => (
                        <option key={m.module_id} value={`M:${m.module_id}`}>
                          [Chương] {m.course_id} · {m.title} ({m.question_count})
                        </option>
                      ))}
                      {(filters?.lessons ?? []).map((l) => (
                        <option key={l.lesson_id} value={`L:${l.lesson_id}`}>
                          [Bài học] {l.course_id} · {l.title} ({l.question_count})
                        </option>
                      ))}
                    </Select>
                  ) : (filters?.modules?.length ?? 0) > 0 ? (
                    <Select
                      value={moduleId}
                      onChange={(e) => {
                        setModuleId(e.target.value);
                        setLessonId("");
                        setTopic("");
                      }}
                    >
                      <option value="">Tất cả các bài học</option>
                      {(filters?.modules ?? []).map((m) => (
                        <option key={m.module_id} value={m.module_id}>
                          {m.course_id} · {m.title} ({m.question_count})
                        </option>
                      ))}
                    </Select>
                  ) : (
                    <Select value={topic} onChange={(e) => setTopic(e.target.value)}>
                      <option value="">Mọi bài học / chuyên đề</option>
                      {(filters?.topics ?? []).map((t) => (
                        <option key={t} value={t}>
                          {t}
                        </option>
                      ))}
                    </Select>
                  )}
                </div>

                <div>
                  <label className="mb-1 block text-xs font-medium text-[#475569]">Dạng câu hỏi 2025</label>
                  <Select value={questionFormat} onChange={(e) => setQuestionFormat(e.target.value)}>
                    <option value="">Cả 3 dạng thức</option>
                    <option value="multiple_choice">Phần I · Trắc nghiệm 4 chọn 1</option>
                    <option value="true_false_4">Phần II · Đúng/Sai 4 ý</option>
                    <option value="short_answer">Phần III · Trả lời ngắn</option>
                  </Select>
                </div>

                <div>
                  <label className="mb-1 block text-xs font-medium text-[#475569]">Chế độ & Mức độ</label>
                  <Select
                    value={mode}
                    onChange={(e) => setMode(e.target.value as "standard" | "wrong_retry")}
                  >
                    <option value="standard">Luyện tập theo bộ lọc</option>
                    <option value="wrong_retry">Ôn câu từng làm sai</option>
                  </Select>
                </div>

                <div className="flex items-end gap-2">
                  <div className="w-24 shrink-0 sm:w-20">
                    <label className="mb-1 block text-xs font-medium text-[#475569]">Số câu</label>
                    <Select value={String(limit)} onChange={(e) => setLimit(Number(e.target.value))}>
                      <option value="5">5</option>
                      <option value="10">10</option>
                      <option value="20">20</option>
                      <option value="30">30</option>
                    </Select>
                  </div>
                  <Button
                    type="button"
                    className="flex-1"
                    disabled={starting}
                    onClick={handleStartSession}
                  >
                    <ClipboardList className="h-4 w-4" strokeWidth={1.5} aria-hidden="true" />
                    <span>{starting ? "Đang tạo..." : "Bắt đầu luyện"}</span>
                  </Button>
                </div>
              </div>
            )}

            <div className="flex flex-wrap items-center gap-2 text-xs text-[#64748B]">
              <span>Độ khó:</span>
              {[
                { id: "", label: "Tất cả" },
                { id: "recognition", label: "Nhận biết" },
                { id: "comprehension", label: "Thông hiểu" },
                { id: "application", label: "Vận dụng" },
                { id: "high_application", label: "Vận dụng cao" },
              ].map((d) => (
                <button
                  key={d.id || "all-diff"}
                  type="button"
                  onClick={() => setDifficulty(d.id)}
                  className={
                    difficulty === d.id
                      ? "rounded-md border border-[#1E3A8A] bg-[#EFF6FF] px-2.5 py-1 font-medium text-[#1E3A8A]"
                      : "rounded-md border border-[#E2E8F0] bg-[#FFFFFF] px-2.5 py-1 text-[#475569] hover:bg-[#F8FAFC]"
                  }
                >
                  {d.label}
                </button>
              ))}
            </div>

            {error ? (
              <div className="rounded-md border border-[#FECACA] bg-[#FEF2F2] px-3 py-2 text-xs text-[#B91C1C]">
                {error}
              </div>
            ) : null}
          </CardContent>
        </Card>

        {/* Summary View if finished */}
        {summary ? (
          <Card>
            <CardHeader>
              <CardTitle>Kết quả Phiên luyện tập ({summary.session_id})</CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="grid grid-cols-1 gap-3 text-center sm:grid-cols-3">
                <div className="rounded-md border border-[#E2E8F0] bg-[#FAFAFA] p-3">
                  <p className="text-xs text-[#64748B]">Đã trả lời</p>
                  <p className="mt-1 font-mono-num text-lg font-semibold text-[#0F172A]">
                    {summary.answered_count}/{summary.total_questions}
                  </p>
                </div>
                <div className="rounded-md border border-[#E2E8F0] bg-[#FAFAFA] p-3">
                  <p className="text-xs text-[#64748B]">Số câu đúng tuyệt đối</p>
                  <p className="mt-1 font-mono-num text-lg font-semibold text-[#047857]">
                    {summary.correct_count}
                  </p>
                </div>
                <div className="rounded-md border border-[#E2E8F0] bg-[#FAFAFA] p-3">
                  <p className="text-xs text-[#64748B]">Tỷ lệ chính xác</p>
                  <p className="mt-1 font-mono-num text-lg font-semibold text-[#1E3A8A]">
                    {summary.accuracy_pct}%
                  </p>
                </div>
              </div>
              <Button type="button" variant="outline" onClick={handleStartSession}>
                <RotateCcw className="h-4 w-4" strokeWidth={1.5} aria-hidden="true" />
                <span>Tạo bộ câu luyện tập mới</span>
              </Button>
            </CardContent>
          </Card>
        ) : null}

        {/* Active Practice Question Workspace */}
        {sessionId && !summary ? (
          questions.length === 0 ? (
            <EmptyState
              title="Không có câu hỏi khớp bộ lọc"
              description={
                mode === "wrong_retry"
                  ? "Bạn hiện chưa có câu làm sai nào trong phạm vi đã chọn."
                  : "Hãy thử mở rộng khối lớp hoặc chọn môn học khác."
              }
            />
          ) : currentQuestion ? (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-[#E2E8F0] bg-[#FFFFFF] px-4 py-3">
                <div className="flex flex-wrap items-center gap-1.5">
                  {questions.map((q, idx) => {
                    const rev = reviews[q.question_id];
                    const active = idx === currentIdx;
                    return (
                      <button
                        key={q.question_id}
                        type="button"
                        onClick={() => setCurrentIdx(idx)}
                        className={
                          active
                            ? "h-8 w-8 rounded-md border border-[#1E3A8A] bg-[#1E3A8A] font-mono-num text-xs font-semibold text-white"
                            : rev
                              ? rev.is_correct
                                ? "h-8 w-8 rounded-md border border-[#A7F3D0] bg-[#ECFDF5] font-mono-num text-xs font-semibold text-[#047857]"
                                : "h-8 w-8 rounded-md border border-[#FECACA] bg-[#FEF2F2] font-mono-num text-xs font-semibold text-[#B91C1C]"
                              : "h-8 w-8 rounded-md border border-[#E2E8F0] bg-[#FAFAFA] font-mono-num text-xs font-medium text-[#475569]"
                        }
                      >
                        {idx + 1}
                      </button>
                    );
                  })}
                </div>
                <div className="flex items-center gap-3 text-xs">
                  <span className="font-mono-num text-[#475569]">
                    Đúng: <strong className="text-[#047857]">{correctCount}</strong>/{answeredCount}
                  </span>
                  <Button type="button" variant="outline" size="sm" onClick={handleFinishSession}>
                    <CheckCircle2 className="h-3.5 w-3.5" strokeWidth={1.5} aria-hidden="true" />
                    <span>Tổng kết phiên</span>
                  </Button>
                </div>
              </div>

              <QuestionRenderer2025
                question={currentQuestion}
                questionNumber={currentIdx + 1}
                value={answers[currentQuestion.question_id]}
                onChange={(nextVal) => handleAnswerChangeAndInstantCheck(currentQuestion, nextVal)}
                review={reviews[currentQuestion.question_id] ?? null}
              />

              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-2">
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    disabled={currentIdx === 0}
                    onClick={() => setCurrentIdx((i) => Math.max(0, i - 1))}
                  >
                    <ChevronLeft className="h-4 w-4" strokeWidth={1.5} aria-hidden="true" />
                    <span>Câu trước</span>
                  </Button>
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    disabled={currentIdx >= questions.length - 1}
                    onClick={() => setCurrentIdx((i) => Math.min(questions.length - 1, i + 1))}
                  >
                    <span>Câu tiếp theo</span>
                    <ChevronRight className="h-4 w-4" strokeWidth={1.5} aria-hidden="true" />
                  </Button>
                </div>

                <Button type="button" disabled={checking} onClick={handleCheckCurrent}>
                  <CheckCircle2 className="h-4 w-4" strokeWidth={1.5} aria-hidden="true" />
                  <span>{checking ? "Đang chấm..." : "Kiểm tra đáp án"}</span>
                </Button>
              </div>
            </div>
          ) : null
        ) : null}
      </div>
    </AppShell>
  );
}
