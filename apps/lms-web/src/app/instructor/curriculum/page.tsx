"use client";

import React, { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { ArrowDown, ArrowUp, Flag, Plus } from "lucide-react";
import { apiFetch } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-context";
import type { CourseVersionTreeResponse, InstructorCourseItem, LessonTreeItem } from "@/types/lms";
import { AppShell } from "@/components/layout/app-shell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/input";
import { PageHeader } from "@/components/ui/page-header";
import { EmptyState, Skeleton } from "@/components/ui/skeleton";
import { QuizAuthoringPanel } from "@/components/instructor/quiz-authoring-panel";
import { VideoCheckpointPanel } from "@/components/instructor/video-checkpoint-panel";

export default function InstructorCurriculumPage() {
  const router = useRouter();
  const { user, loading: authLoading } = useAuth();

  const [courses, setCourses] = useState<InstructorCourseItem[]>([]);
  const [selectedCourseId, setSelectedCourseId] = useState<string>("");
  const [selectedVersionId, setSelectedVersionId] = useState<string>("");
  const [tree, setTree] = useState<CourseVersionTreeResponse | null>(null);
  const [selectedQuizLesson, setSelectedQuizLesson] = useState<LessonTreeItem | null>(null);
  const [selectedVideoLesson, setSelectedVideoLesson] = useState<LessonTreeItem | null>(null);

  const [newVersionLabel, setNewVersionLabel] = useState("Kết nối tri thức");
  const [newModuleTitle, setNewModuleTitle] = useState("");
  const [newLessonModuleId, setNewLessonModuleId] = useState("");
  const [newLessonTitle, setNewLessonTitle] = useState("");
  const [newLessonType, setNewLessonType] = useState<"video" | "reading" | "quiz">("video");
  const [newLessonMandatory, setNewLessonMandatory] = useState(true);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadCourses = useCallback(async () => {
    setLoading(true);
    try {
      const data = await apiFetch<InstructorCourseItem[]>("/portal/instructor/courses");
      setCourses(data);
      if (data.length > 0) {
        const firstCourse = data[0];
        setSelectedCourseId((prev) => prev || firstCourse.course_id);
        setSelectedVersionId((prev) => prev || firstCourse.versions[0]?.course_version_id || "");
      }
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không tải được danh sách môn học");
    } finally {
      setLoading(false);
    }
  }, []);

  const loadTree = useCallback(async (versionId: string) => {
    if (!versionId) {
      setTree(null);
      return;
    }
    const data = await apiFetch<CourseVersionTreeResponse>(
      `/portal/course-versions/${encodeURIComponent(versionId)}/tree`
    );
    setTree(data);
    if (data.modules.length > 0) {
      setNewLessonModuleId((prev) => prev || data.modules[0].module_id);
    }
  }, []);

  useEffect(() => {
    if (authLoading) return;
    if (!user) {
      router.replace("/student/login");
      return;
    }
    void loadCourses();
  }, [authLoading, user, router, loadCourses]);

  useEffect(() => {
    if (selectedVersionId) {
      void loadTree(selectedVersionId);
    }
  }, [selectedVersionId, loadTree]);

  const currentCourse = courses.find((c) => c.course_id === selectedCourseId);

  function handleCourseChange(cid: string) {
    setSelectedCourseId(cid);
    const c = courses.find((x) => x.course_id === cid);
    setSelectedVersionId(c?.versions[0]?.course_version_id ?? "");
    setSelectedQuizLesson(null);
    setSelectedVideoLesson(null);
  }

  async function handleCreateVersion(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedCourseId || !newVersionLabel.trim()) return;
    const suffix = Date.now().toString(36).slice(-4).toUpperCase();
    const cvId = `${selectedCourseId}-2026-${suffix}`;
    await apiFetch("/course-versions", {
      method: "POST",
      body: JSON.stringify({
        course_version_id: cvId,
        course_id: selectedCourseId,
        version_label: newVersionLabel.trim(),
        effective_from: "2026-09-05",
        is_active: true,
      }),
    });
    await loadCourses();
    setSelectedVersionId(cvId);
  }

  async function handleCreateModule(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedVersionId || !newModuleTitle.trim()) return;
    const nextIdx = (tree?.modules.length ?? 0) + 1;
    const modId = `MOD-${selectedVersionId}-${Date.now().toString(36).toUpperCase()}`;
    await apiFetch("/modules", {
      method: "POST",
      body: JSON.stringify({
        module_id: modId,
        course_version_id: selectedVersionId,
        title: newModuleTitle.trim(),
        order_index: nextIdx,
      }),
    });
    setNewModuleTitle("");
    await loadTree(selectedVersionId);
  }

  async function handleCreateLesson(e: React.FormEvent) {
    e.preventDefault();
    if (!newLessonModuleId || !newLessonTitle.trim()) return;
    const mod = tree?.modules.find((m) => m.module_id === newLessonModuleId);
    const nextIdx = (mod?.lessons.length ?? 0) + 1;
    const lid = `LES-${selectedVersionId}-${Date.now().toString(36).toUpperCase()}`;
    await apiFetch("/lessons", {
      method: "POST",
      body: JSON.stringify({
        lesson_id: lid,
        module_id: newLessonModuleId,
        title: newLessonTitle.trim(),
        lesson_type: newLessonType,
        order_index: nextIdx,
        is_mandatory: newLessonMandatory,
      }),
    });
    if (newLessonType === "video") {
      await apiFetch("/video-assets", {
        method: "POST",
        body: JSON.stringify({
          video_id: `VID-${lid}`,
          lesson_id: lid,
          duration_seconds: 600,
          stream_url: `https://cdn.thpt.edu.vn/streams/${lid}.m3u8`,
        }),
      });
    }
    setNewLessonTitle("");
    await loadTree(selectedVersionId);
  }

  async function handleToggleMandatory(lesson: LessonTreeItem) {
    await apiFetch(`/lessons/${encodeURIComponent(lesson.lesson_id)}`, {
      method: "PATCH",
      body: JSON.stringify({ is_mandatory: !lesson.is_mandatory }),
    });
    await loadTree(selectedVersionId);
  }

  async function handleSwapModuleOrder(idx: number, direction: -1 | 1) {
    if (!tree) return;
    const target = idx + direction;
    if (target < 0 || target >= tree.modules.length) return;
    const a = tree.modules[idx];
    const b = tree.modules[target];
    // Temporary offset avoids UNIQUE(course_version_id, order_index) collision
    await apiFetch(`/modules/${encodeURIComponent(a.module_id)}`, {
      method: "PATCH",
      body: JSON.stringify({ order_index: 9000 + a.order_index }),
    });
    await apiFetch(`/modules/${encodeURIComponent(b.module_id)}`, {
      method: "PATCH",
      body: JSON.stringify({ order_index: a.order_index }),
    });
    await apiFetch(`/modules/${encodeURIComponent(a.module_id)}`, {
      method: "PATCH",
      body: JSON.stringify({ order_index: b.order_index }),
    });
    await loadTree(selectedVersionId);
  }

  return (
    <AppShell
      portal="instructor"
      breadcrumbs={[{ label: "Cổng Giáo viên" }, { label: "Quản lý Chương trình & Bộ sách" }]}
    >
      <div className="mx-auto max-w-7xl space-y-6">
        <PageHeader
          title="Quản lý Chương trình & Bộ sách"
          description="Cấu hình phiên bản bộ sách, chương mục, bài học bắt buộc và ngân hàng câu hỏi GDPT 2018."
        />

        {error ? (
          <div role="alert" className="rounded-md border border-[#FECACA] bg-[#FEF2F2] px-4 py-3 text-xs text-[#B91C1C]">
            {error}
          </div>
        ) : null}

        {loading ? (
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
            <Skeleton className="h-72 lg:col-span-7" />
            <Skeleton className="h-72 lg:col-span-5" />
          </div>
        ) : courses.length === 0 ? (
          <EmptyState
            title="Chưa có môn học được phân công"
            description="Tài khoản giáo viên hiện chưa phụ trách môn học nào trong học kỳ."
          />
        ) : (
          <div className="space-y-6">
            {/* Course & Course Version Selector Bar */}
            <Card>
              <CardContent className="grid grid-cols-1 gap-4 md:grid-cols-3">
                <div>
                  <label htmlFor="inst-course-sel" className="mb-1 block text-xs font-medium text-[#0F172A]">
                    Môn học phụ trách
                  </label>
                  <Select
                    id="inst-course-sel"
                    className="w-full"
                    value={selectedCourseId}
                    onChange={(e) => handleCourseChange(e.target.value)}
                  >
                    {courses.map((c) => (
                      <option key={c.course_id} value={c.course_id}>
                        {c.course_id} — {c.course_name}
                      </option>
                    ))}
                  </Select>
                </div>

                <div>
                  <label htmlFor="inst-ver-sel" className="mb-1 block text-xs font-medium text-[#0F172A]">
                    Phiên bản bộ sách (course_versions)
                  </label>
                  <Select
                    id="inst-ver-sel"
                    className="w-full"
                    value={selectedVersionId}
                    onChange={(e) => {
                      setSelectedVersionId(e.target.value);
                      setSelectedQuizLesson(null);
                    }}
                  >
                    {(currentCourse?.versions ?? []).map((v) => (
                      <option key={v.course_version_id} value={v.course_version_id}>
                        {v.version_label} ({v.course_version_id})
                      </option>
                    ))}
                  </Select>
                </div>

                <form onSubmit={handleCreateVersion} className="flex flex-col gap-2 sm:flex-row sm:items-end">
                  <div className="flex-1">
                    <label htmlFor="new-ver-label" className="mb-1 block text-xs font-medium text-[#0F172A]">
                      Thêm bộ sách mới
                    </label>
                    <Select
                      id="new-ver-label"
                      className="w-full"
                      value={newVersionLabel}
                      onChange={(e) => setNewVersionLabel(e.target.value)}
                    >
                      <option value="Kết nối tri thức">Kết nối tri thức</option>
                      <option value="Chân trời sáng tạo">Chân trời sáng tạo</option>
                      <option value="Cánh Diều">Cánh Diều</option>
                    </Select>
                  </div>
                  <Button type="submit" size="md" variant="outline">
                    <Plus className="h-4 w-4" strokeWidth={1.5} aria-hidden="true" />
                    <span>Thêm</span>
                  </Button>
                </form>
              </CardContent>
            </Card>

            <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
              {/* Left: Modules & Lessons Manager */}
              <div className="min-w-0 space-y-4 lg:col-span-7">
                <Card>
                  <CardHeader>
                    <CardTitle>Cấu trúc Chương & Bài học</CardTitle>
                  </CardHeader>
                  <CardContent className="space-y-4">
                    <form onSubmit={handleCreateModule} className="flex flex-col gap-2 sm:flex-row">
                      <Input
                        placeholder="Tên chương mới (ví dụ: Chương 3: Nguyên hàm - Tích phân)"
                        value={newModuleTitle}
                        onChange={(e) => setNewModuleTitle(e.target.value)}
                      />
                      <Button type="submit" size="md">
                        <Plus className="h-4 w-4" strokeWidth={1.5} aria-hidden="true" />
                        <span>Thêm chương</span>
                      </Button>
                    </form>

                    {!tree || tree.modules.length === 0 ? (
                      <EmptyState
                        title="Chưa có chương nào"
                        description="Tạo chương đầu tiên cho phiên bản bộ sách đang chọn."
                      />
                    ) : (
                      <div className="space-y-3">
                        {tree.modules.map((mod, mIdx) => (
                          <div key={mod.module_id} className="rounded-md border border-[#E2E8F0] bg-[#FAFAFA] p-3">
                            <div className="mb-2 flex items-center justify-between gap-2">
                              <p className="text-xs font-semibold text-[#0F172A]">
                                <span className="font-mono-num text-[#1E3A8A]">#{mod.order_index}</span> {mod.title}
                              </p>
                              <div className="flex items-center gap-1">
                                  <button
                                    type="button"
                                    aria-label="Di chuyển chương lên"
                                    disabled={mIdx === 0}
                                    onClick={() => handleSwapModuleOrder(mIdx, -1)}
                                    className="rounded-md border border-[#E2E8F0] bg-[#FFFFFF] p-1.5 text-[#475569] transition-[background-color,transform] duration-150 ease-out hover:bg-[#F1F5F9] enabled:active:scale-[0.96] disabled:opacity-40"
                                  >
                                    <ArrowUp className="h-3.5 w-3.5" strokeWidth={1.5} aria-hidden="true" />
                                  </button>
                                  <button
                                    type="button"
                                    aria-label="Di chuyển chương xuống"
                                    disabled={mIdx === tree.modules.length - 1}
                                    onClick={() => handleSwapModuleOrder(mIdx, 1)}
                                    className="rounded-md border border-[#E2E8F0] bg-[#FFFFFF] p-1.5 text-[#475569] transition-[background-color,transform] duration-150 ease-out hover:bg-[#F1F5F9] enabled:active:scale-[0.96] disabled:opacity-40"
                                  >
                                    <ArrowDown className="h-3.5 w-3.5" strokeWidth={1.5} aria-hidden="true" />
                                  </button>
                              </div>
                            </div>

                            <ul className="space-y-1.5">
                              {mod.lessons.map((les) => (
                                <li
                                  key={les.lesson_id}
                                  className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-[#E2E8F0] bg-[#FFFFFF] px-3 py-2 text-xs"
                                >
                                  <div className="min-w-0 flex-1">
                                    <p className="truncate font-medium text-[#0F172A]">{les.title}</p>
                                    <p className="font-mono-num text-[11px] text-[#64748B]">
                                      {les.lesson_id} · {les.lesson_type.toUpperCase()}
                                    </p>
                                  </div>
                                  <div className="flex items-center gap-2">
                                      <button
                                        type="button"
                                        aria-pressed={les.is_mandatory}
                                        onClick={() => handleToggleMandatory(les)}
                                        className="inline-flex min-h-[28px] items-center gap-1 rounded-md border border-[#E2E8F0] px-2.5 py-1 text-xs transition-[background-color,transform] duration-150 ease-out hover:bg-[#F8FAFC] active:scale-[0.96]"
                                      >
                                      <Flag className="h-3 w-3" strokeWidth={1.5} aria-hidden="true" />
                                      <span>{les.is_mandatory ? "Bắt buộc" : "Tự chọn"}</span>
                                    </button>
                                    {les.lesson_type === "quiz" ? (
                                      <Button
                                        type="button"
                                        variant="outline"
                                        size="sm"
                                        onClick={() => {
                                          setSelectedVideoLesson(null);
                                          setSelectedQuizLesson(les);
                                        }}
                                      >
                                        Soạn câu hỏi
                                      </Button>
                                    ) : les.lesson_type === "video" && les.video ? (
                                      <Button
                                        type="button"
                                        variant="outline"
                                        size="sm"
                                        onClick={() => {
                                          setSelectedQuizLesson(null);
                                          setSelectedVideoLesson(les);
                                        }}
                                      >
                                        Mốc bài tập
                                      </Button>
                                    ) : null}
                                  </div>
                                </li>
                              ))}
                            </ul>
                          </div>
                        ))}
                      </div>
                    )}
                  </CardContent>
                </Card>

                {/* Add Lesson Form */}
                {tree && tree.modules.length > 0 ? (
                  <Card>
                    <CardHeader>
                      <CardTitle>Thêm Bài học mới</CardTitle>
                    </CardHeader>
                    <CardContent>
                      <form onSubmit={handleCreateLesson} className="space-y-3">
                        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                          <Select
                            aria-label="Chọn chương"
                            value={newLessonModuleId}
                            onChange={(e) => setNewLessonModuleId(e.target.value)}
                          >
                            {tree.modules.map((m) => (
                              <option key={m.module_id} value={m.module_id}>
                                #{m.order_index} {m.title}
                              </option>
                            ))}
                          </Select>
                          <Select
                            aria-label="Loại bài học"
                            value={newLessonType}
                            onChange={(e) => setNewLessonType(e.target.value as "video" | "reading" | "quiz")}
                          >
                            <option value="video">Video bài giảng</option>
                            <option value="reading">Tài liệu đọc</option>
                            <option value="quiz">Bài kiểm tra trắc nghiệm</option>
                          </Select>
                        </div>
                        <Input
                          placeholder="Tiêu đề bài học..."
                          value={newLessonTitle}
                          onChange={(e) => setNewLessonTitle(e.target.value)}
                        />
                        <div className="flex flex-wrap items-center justify-between gap-3">
                          <label className="flex items-center gap-2 text-xs text-[#0F172A]">
                            <input
                              type="checkbox"
                              checked={newLessonMandatory}
                              onChange={(e) => setNewLessonMandatory(e.target.checked)}
                              className="accent-[#1E3A8A]"
                            />
                            <span>Đánh dấu bài học bắt buộc (is_mandatory)</span>
                          </label>
                          <Button type="submit" size="sm">
                            <Plus className="h-3.5 w-3.5" strokeWidth={1.5} aria-hidden="true" />
                            <span>Thêm bài học</span>
                          </Button>
                        </div>
                      </form>
                    </CardContent>
                  </Card>
                ) : null}
              </div>

              {/* Right: Quiz & Video Interactive Authoring */}
              <div className="min-w-0 lg:col-span-5">
                {selectedVideoLesson && selectedVideoLesson.video ? (
                  <VideoCheckpointPanel
                    courseId={selectedCourseId}
                    videoId={selectedVideoLesson.video.video_id}
                    lessonTitle={selectedVideoLesson.title}
                    durationSeconds={selectedVideoLesson.video.duration_seconds}
                    onUpdated={() => void loadTree(selectedVersionId)}
                  />
                ) : selectedQuizLesson ? (
                  <QuizAuthoringPanel
                    lessonId={selectedQuizLesson.lesson_id}
                    lessonTitle={selectedQuizLesson.title}
                    quizId={selectedQuizLesson.quiz?.quiz_id ?? null}
                    onQuizCreated={() => void loadTree(selectedVersionId)}
                  />
                ) : (
                  <Card>
                    <CardHeader>
                      <CardTitle>Soạn đề kiểm tra & Mốc bài tập video</CardTitle>
                    </CardHeader>
                    <CardContent>
                      <p className="text-xs leading-relaxed text-[#64748B]">
                        Chọn <span className="font-semibold text-[#0F172A]">Soạn câu hỏi</span> tại bài <Badge variant="neutral">QUIZ</Badge> hoặc <span className="font-semibold text-[#0F172A]">Mốc bài tập</span> tại bài <Badge variant="neutral">VIDEO</Badge> bên trái để gắn câu hỏi tương tác theo giây.
                      </p>
                    </CardContent>
                  </Card>
                )}
              </div>
            </div>
          </div>
        )}
      </div>
    </AppShell>
  );
}
