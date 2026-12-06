"use client";

import React, { Suspense, use, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import {
  CheckCircle2,
  ClipboardCheck,
  FileText,
  PlayCircle,
} from "lucide-react";
import { apiFetch } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-context";
import { cn, formatDurationSeconds } from "@/lib/utils";
import { trackLessonCompleted, trackLessonOpened } from "@/lib/telemetry-sdk";
import type { CourseVersionTreeResponse, LessonTreeItem } from "@/types/lms";
import { AppShell } from "@/components/layout/app-shell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, Skeleton } from "@/components/ui/skeleton";
import { VideoLessonPlayer } from "@/components/student/video-lesson-player";

export default function LearnCoursePage({
  params,
}: {
  params: Promise<{ courseVersionId: string }>;
}) {
  const { courseVersionId } = use(params);
  return (
    <Suspense
      fallback={
        <div className="min-h-screen bg-[#FAFAFA] p-6">
          <Skeleton className="mx-auto aspect-video max-w-5xl" />
        </div>
      }
    >
      <LearnCourseContent courseVersionId={courseVersionId} />
    </Suspense>
  );
}

function LearnCourseContent({ courseVersionId }: { courseVersionId: string }) {
  const searchParams = useSearchParams();
  const router = useRouter();
  const { user, loading: authLoading } = useAuth();

  const [tree, setTree] = useState<CourseVersionTreeResponse | null>(null);
  const [activeLessonId, setActiveLessonId] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const enrollmentIdParam = searchParams.get("enrollmentId");

  useEffect(() => {
    if (authLoading) return;
    if (!user) {
      router.replace("/student/login");
      return;
    }
    const qs = enrollmentIdParam ? `?enrollment_id=${encodeURIComponent(enrollmentIdParam)}` : "";
    setLoading(true);
    apiFetch<CourseVersionTreeResponse>(
      `/portal/course-versions/${encodeURIComponent(courseVersionId)}/tree${qs}`
    )
      .then((data) => {
        setTree(data);
        const firstLesson = data.modules[0]?.lessons[0]?.lesson_id ?? null;
        setActiveLessonId((prev) => prev ?? firstLesson);
        setError(null);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Không tải được đề cương môn học"))
      .finally(() => setLoading(false));
  }, [authLoading, user, courseVersionId, enrollmentIdParam, router]);

  const allLessons = useMemo(
    () => (tree ? tree.modules.flatMap((m) => m.lessons) : []),
    [tree]
  );

  const activeLesson: LessonTreeItem | null = useMemo(
    () => allLessons.find((l) => l.lesson_id === activeLessonId) ?? allLessons[0] ?? null,
    [allLessons, activeLessonId]
  );

  const enrollmentId = tree?.enrollment_id ?? enrollmentIdParam ?? "";
  const studentCode = user?.email.split("@")[0].toUpperCase() ?? "STUDENT";

  const activeLessonIdResolved = activeLesson?.lesson_id ?? null;
  const activeCourseId = tree?.course.course_id ?? "";
  const activeVersionId = tree?.version.course_version_id ?? "";

  // Emit `lesson_opened` only when switching lesson/course, not when progress updates
  useEffect(() => {
    if (!activeCourseId || !activeVersionId || !activeLessonIdResolved || !enrollmentId) return;
    void trackLessonOpened(
      {
        enrollmentId,
        studentId: studentCode,
        courseId: activeCourseId,
        versionId: activeVersionId,
        lessonId: activeLessonIdResolved,
      },
      "course_outline"
    );
  }, [activeCourseId, activeVersionId, activeLessonIdResolved, enrollmentId, studentCode]);

  function markLocalLessonCompleted(lessonId: string) {
    setTree((prev) => {
      if (!prev) return prev;
      return {
        ...prev,
        modules: prev.modules.map((m) => ({
          ...m,
          lessons: m.lessons.map((l) =>
            l.lesson_id === lessonId ? { ...l, progress_status: "completed" } : l
          ),
        })),
      };
    });
  }

  async function handleCompleteReading(lesson: LessonTreeItem) {
    if (!tree || !enrollmentId) return;
    await trackLessonCompleted(
      {
        enrollmentId,
        studentId: studentCode,
        courseId: tree.course.course_id,
        versionId: tree.version.course_version_id,
        lessonId: lesson.lesson_id,
      },
      "scroll_bottom"
    );
    markLocalLessonCompleted(lesson.lesson_id);
  }

  function renderLessonIcon(type: LessonTreeItem["lesson_type"], completed: boolean) {
    if (completed) {
      return <CheckCircle2 className="h-4 w-4 shrink-0 text-[#047857]" strokeWidth={1.5} aria-hidden="true" />;
    }
    if (type === "video") {
      return <PlayCircle className="h-4 w-4 shrink-0 text-[#1E3A8A]" strokeWidth={1.5} aria-hidden="true" />;
    }
    if (type === "quiz") {
      return <ClipboardCheck className="h-4 w-4 shrink-0 text-[#B45309]" strokeWidth={1.5} aria-hidden="true" />;
    }
    return <FileText className="h-4 w-4 shrink-0 text-[#475569]" strokeWidth={1.5} aria-hidden="true" />;
  }

  return (
    <AppShell
      portal="student"
      breadcrumbs={[
        { label: "Cổng Học sinh", href: "/student/courses" },
        { label: "Môn học của tôi", href: "/student/courses" },
        { label: tree ? tree.course.course_id : "Không gian học bài" },
      ]}
    >
      {loading ? (
        <div className="mx-auto grid max-w-7xl grid-cols-1 gap-6 lg:grid-cols-12">
          <div className="space-y-4 lg:col-span-8">
            <Skeleton className="aspect-video w-full" />
            <Skeleton className="h-24 w-full" />
          </div>
          <div className="lg:col-span-4">
            <Skeleton className="h-96 w-full" />
          </div>
        </div>
      ) : error || !tree ? (
        <EmptyState
          title="Không tải được không gian học bài"
          description={error ?? "Đề cương môn học không tồn tại."}
          action={
            <Link href="/student/courses">
              <Button variant="outline" size="sm">Quay lại danh sách môn</Button>
            </Link>
          }
        />
      ) : (
        <div className="mx-auto max-w-7xl space-y-6">
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-[#E2E8F0] bg-[#FFFFFF] px-4 py-3.5 shadow-[0_1px_2px_rgba(15,23,42,0.04)] sm:px-5">
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-mono-num text-xs font-semibold text-[#1E3A8A]">
                  {tree.course.course_id}
                </span>
                <span className="text-xs text-[#64748B]">{tree.version.version_label}</span>
              </div>
              <h1 className="mt-1 break-words text-lg font-bold leading-snug tracking-[-0.015em] text-[#0F172A]">
                {tree.course.course_name}
              </h1>
            </div>
            <Badge variant="neutral" className="shrink-0 font-mono-num">
              {allLessons.filter((l) => l.progress_status === "completed").length}/{allLessons.length} bài đã xong
            </Badge>
          </div>

          {/* 70/30 Split Workspace */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
            <div className="min-w-0 space-y-4 lg:col-span-8">
              {!activeLesson ? (
                <EmptyState
                  title="Chưa có bài học"
                  description="Phiên bản chương trình này chưa có bài học nào được xuất bản."
                />
              ) : (
                <>
                  <Card>
                    <CardHeader className="flex flex-wrap items-start justify-between gap-2">
                      <div className="min-w-0">
                        <CardTitle className="break-words">{activeLesson.title}</CardTitle>
                        <p className="mt-0.5 break-all font-mono-num text-xs text-[#64748B]">
                          {activeLesson.lesson_id} · {activeLesson.is_mandatory ? "Bài bắt buộc" : "Tự chọn"}
                        </p>
                      </div>
                      {activeLesson.progress_status === "completed" ? (
                        <Badge variant="success">Hoàn thành</Badge>
                      ) : activeLesson.progress_status === "in_progress" ? (
                        <Badge variant="warning">Đang học</Badge>
                      ) : (
                        <Badge variant="neutral">Chưa mở</Badge>
                      )}
                    </CardHeader>
                    <CardContent>
                      {activeLesson.lesson_type === "video" && activeLesson.video ? (
                        <VideoLessonPlayer
                          ctx={{
                            enrollmentId,
                            studentId: studentCode,
                            courseId: tree.course.course_id,
                            versionId: tree.version.course_version_id,
                            lessonId: activeLesson.lesson_id,
                          }}
                          videoId={activeLesson.video.video_id}
                          durationSeconds={activeLesson.video.duration_seconds}
                          streamUrl={activeLesson.video.stream_url}
                          initialWatchSeconds={activeLesson.watch_time_seconds}
                          isCompleted={activeLesson.progress_status === "completed"}
                          checkpoints={activeLesson.video.checkpoints ?? []}
                          onLessonCompleted={() => markLocalLessonCompleted(activeLesson.lesson_id)}
                        />
                      ) : activeLesson.lesson_type === "quiz" && activeLesson.quiz ? (
                        <div className="space-y-4 rounded-md border border-[#E2E8F0] bg-[#FAFAFA] p-5">
                          <div className="space-y-1">
                            <h3 className="text-sm font-semibold text-[#0F172A]">
                              {activeLesson.quiz.title}
                            </h3>
                            <p className="text-xs text-[#475569]">
                              Hệ thống chỉ ghi nhận sự kiện câu trả lời khi bạn nhấn nút Nộp bài.
                            </p>
                          </div>
                          <div className="grid grid-cols-1 gap-3 text-xs sm:grid-cols-3">
                            <div className="rounded-md border border-[#E2E8F0] bg-[#FFFFFF] p-3">
                              <p className="text-[#64748B]">Thời gian làm bài</p>
                              <p className="mt-1 font-mono-num font-semibold text-[#0F172A]">
                                {activeLesson.quiz.time_limit_minutes} phút
                              </p>
                            </div>
                            <div className="rounded-md border border-[#E2E8F0] bg-[#FFFFFF] p-3">
                              <p className="text-[#64748B]">Điểm đạt tối thiểu</p>
                              <p className="mt-1 font-mono-num font-semibold text-[#0F172A]">
                                {activeLesson.quiz.pass_percentage}%
                              </p>
                            </div>
                            <div className="rounded-md border border-[#E2E8F0] bg-[#FFFFFF] p-3">
                              <p className="text-[#64748B]">Số lượt tối đa</p>
                              <p className="mt-1 font-mono-num font-semibold text-[#0F172A]">
                                {activeLesson.quiz.max_attempts} lượt
                              </p>
                            </div>
                          </div>
                          <Link
                            href={`/student/quiz/${encodeURIComponent(activeLesson.quiz.quiz_id)}?enrollmentId=${encodeURIComponent(enrollmentId)}&versionId=${encodeURIComponent(tree.version.course_version_id)}`}
                            className="inline-flex min-h-[40px] items-center justify-center rounded-md bg-[#1E3A8A] px-4 text-xs font-medium text-white transition-[background-color,transform] duration-150 ease-out hover:bg-[#1E40AF] active:scale-[0.96] sm:min-h-[36px]"
                          >
                            Bắt đầu làm bài kiểm tra
                          </Link>
                        </div>
                      ) : (
                        <div className="space-y-4">
                          <div className="rounded-md border border-[#E2E8F0] bg-[#FAFAFA] p-5 text-sm leading-relaxed text-[#0F172A]">
                            <p className="font-semibold">Tài liệu đọc chuyên đề GDPT 2018</p>
                            <p className="mt-2 text-xs leading-6 text-[#475569]">
                              Nội dung tài liệu tóm tắt kiến thức trọng tâm, ví dụ vận dụng thực tiễn và các lưu ý chuẩn bị cho bài kiểm tra định kỳ theo chương trình {tree.version.version_label}.
                            </p>
                          </div>
                          {activeLesson.progress_status !== "completed" ? (
                            <Button type="button" onClick={() => handleCompleteReading(activeLesson)}>
                              <CheckCircle2 className="h-4 w-4" strokeWidth={1.5} aria-hidden="true" />
                              <span>Xác nhận đã đọc xong bài học</span>
                            </Button>
                          ) : null}
                        </div>
                      )}
                    </CardContent>
                  </Card>
                </>
              )}
            </div>

            {/* Right 30% Module / Lesson Tree */}
            <aside className="min-w-0 lg:col-span-4">
              <Card>
                <CardHeader>
                  <CardTitle>Chương & Bài học</CardTitle>
                </CardHeader>
                <CardContent className="divide-y divide-[#E2E8F0] p-0">
                  {tree.modules.map((mod) => (
                    <div key={mod.module_id} className="p-4">
                      <p className="mb-2 text-xs font-semibold text-[#0F172A]">
                        <span className="font-mono-num text-[#64748B]">#{mod.order_index}</span> {mod.title}
                      </p>
                      <ul className="space-y-1">
                        {mod.lessons.map((les) => {
                          const isSelected = activeLesson?.lesson_id === les.lesson_id;
                          const done = les.progress_status === "completed";
                          return (
                            <li key={les.lesson_id}>
                              <button
                                type="button"
                                onClick={() => setActiveLessonId(les.lesson_id)}
                                className={cn(
                                  "flex w-full items-start gap-2.5 rounded-md border px-3 py-2 text-left text-xs transition-colors",
                                  isSelected
                                    ? "border-[#BFDBFE] bg-[#EFF6FF] text-[#1E3A8A]"
                                    : "border-transparent text-[#0F172A] hover:bg-[#F8FAFC]"
                                )}
                              >
                                <span className="mt-0.5">{renderLessonIcon(les.lesson_type, done)}</span>
                                <span className="min-w-0 flex-1">
                                  <span className="block truncate font-medium">{les.title}</span>
                                  <span className="mt-0.5 flex items-center gap-2 font-mono-num text-[11px] text-[#64748B]">
                                    <span>{les.lesson_type.toUpperCase()}</span>
                                    {les.video ? (
                                      <span>{formatDurationSeconds(les.video.duration_seconds)}</span>
                                    ) : null}
                                    {les.is_mandatory ? <span>· Bắt buộc</span> : null}
                                  </span>
                                </span>
                              </button>
                            </li>
                          );
                        })}
                      </ul>
                    </div>
                  ))}
                </CardContent>
              </Card>
            </aside>
          </div>
        </div>
      )}
    </AppShell>
  );
}
