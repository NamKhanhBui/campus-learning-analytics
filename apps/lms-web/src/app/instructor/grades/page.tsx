"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Award, CheckCircle2, ClipboardCheck, FileText, RefreshCw, Search, ShieldAlert } from "lucide-react";
import { AppShell } from "@/components/layout/app-shell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/input";
import { PageHeader } from "@/components/ui/page-header";
import { EmptyState, Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { apiFetch } from "@/lib/api-client";
import type {
  GradebookCategory,
  InstructorCourseItem,
  InstructorGradebookItem,
  InstructorGradebookResponse,
} from "@/types/lms";

function inferCourseGrade(courseId: string): string {
  if (courseId.includes("10")) return "10";
  if (courseId.includes("11")) return "11";
  return "12";
}

function renderStatusBadge(status: string) {
  switch (status) {
    case "completed":
      return <Badge variant="success">Hoàn thành</Badge>;
    case "submitted":
      return <Badge variant="success">Đã nộp bài</Badge>;
    case "passed":
      return <Badge variant="success">Đạt yêu cầu</Badge>;
    case "failed":
      return <Badge variant="danger">Chưa đạt</Badge>;
    case "auto_submitted_timeout":
      return <Badge variant="warning">Hết giờ tự động nộp</Badge>;
    case "auto_submitted_violation":
      return <Badge variant="danger">Nộp do vi phạm</Badge>;
    case "in_progress":
    default:
      return <Badge variant="navy">Đang làm bài</Badge>;
  }
}

function renderCategoryBadge(category: InstructorGradebookItem["category"], label: string) {
  if (category === "practice") return <Badge variant="navy">{label}</Badge>;
  if (category === "mock_exam") return <Badge variant="warning">{label}</Badge>;
  return <Badge variant="neutral">{label}</Badge>;
}

function scoreColorClass(score: number | null): string {
  if (score === null) return "text-[#64748B]";
  if (score >= 8) return "text-[#047857]";
  if (score >= 5) return "text-[#1E3A8A]";
  return "text-[#B91C1C]";
}

function formatTimestampVi(iso: string): string {
  const dt = new Date(iso);
  if (Number.isNaN(dt.getTime())) return iso;
  return dt.toLocaleString("vi-VN", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export default function InstructorGradesPage() {
  const [courses, setCourses] = useState<InstructorCourseItem[]>([]);
  const [gradeLevel, setGradeLevel] = useState<string>("all");
  const [selectedCourseId, setSelectedCourseId] = useState<string>("all");
  const [category, setCategory] = useState<GradebookCategory>("all");
  const [search, setSearch] = useState("");
  const [autoRefresh, setAutoRefresh] = useState(true);
  const [data, setData] = useState<InstructorGradebookResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [lastSyncedLabel, setLastSyncedLabel] = useState<string>("");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiFetch<InstructorCourseItem[]>("/portal/instructor/courses")
      .then((list) => setCourses(list))
      .catch((err: unknown) => setError(err instanceof Error ? err.message : "Không tải được danh sách môn học"));
  }, []);

  const loadGradebook = useCallback(
    async (silent = false) => {
      if (silent) setRefreshing(true);
      else setLoading(true);
      setError(null);
      try {
        const params = new URLSearchParams();
        if (selectedCourseId !== "all") params.set("course_id", selectedCourseId);
        if (gradeLevel !== "all") params.set("grade_level", gradeLevel);
        if (category !== "all") params.set("category", category);
        if (search.trim()) params.set("search", search.trim());
        const qs = params.toString();
        const res = await apiFetch<InstructorGradebookResponse>(
          `/portal/instructor/gradebook${qs ? `?${qs}` : ""}`,
        );
        setData(res);
        setLastSyncedLabel(
          new Date().toLocaleTimeString("vi-VN", {
            hour: "2-digit",
            minute: "2-digit",
            second: "2-digit",
          }),
        );
      } catch (err: unknown) {
        setError(err instanceof Error ? err.message : "Không tải được bảng điểm học sinh");
      } finally {
        setLoading(false);
        setRefreshing(false);
      }
    },
    [selectedCourseId, gradeLevel, category, search],
  );

  useEffect(() => {
    void loadGradebook(false);
  }, [loadGradebook]);

  useEffect(() => {
    if (!autoRefresh) return undefined;
    const timer = window.setInterval(() => {
      void loadGradebook(true);
    }, 15000);
    return () => window.clearInterval(timer);
  }, [autoRefresh, loadGradebook]);

  const filteredCourses =
    gradeLevel === "all"
      ? courses
      : courses.filter((c) => inferCourseGrade(c.course_id) === gradeLevel);

  const summary = data?.summary ?? {
    total_records: 0,
    practice_count: 0,
    exam_count: 0,
    avg_practice_score_10: null,
    avg_exam_score_10: null,
    violation_or_flagged_count: 0,
  };
  const items = data?.items ?? [];

  return (
    <AppShell
      portal="instructor"
      breadcrumbs={[
        { label: "Cổng Giáo viên", href: "/instructor/curriculum" },
        { label: "Bảng điểm Học sinh" },
      ]}
    >
      <div className="mx-auto max-w-7xl space-y-6">
        {/* Header & Live Refresh Controls */}
        <PageHeader
          title="Bảng điểm Luyện tập & Bài thi Học sinh"
          description="Theo dõi trực tiếp kết quả Luyện tập, Luyện thi THPT QG / Giữa kỳ / Cuối kỳ và Kiểm tra bài học ngay khi học sinh hoàn thành."
          actions={
            <>
              <label className="flex cursor-pointer items-center gap-2 rounded-md border border-[#E2E8F0] bg-[#FFFFFF] px-3 py-1.5 text-xs text-[#475569]">
                <input
                  type="checkbox"
                  checked={autoRefresh}
                  onChange={(e) => setAutoRefresh(e.target.checked)}
                  className="h-3.5 w-3.5 rounded border-[#CBD5E1] accent-[#1E3A8A]"
                />
                <span>Tự động cập nhật (15 giây)</span>
              </label>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => void loadGradebook(true)}
                disabled={refreshing}
              >
                <RefreshCw
                  className={`h-3.5 w-3.5 ${refreshing ? "animate-spin" : ""}`}
                  strokeWidth={1.5}
                />
                <span>Làm mới ngay</span>
              </Button>
            </>
          }
        />

        {/* Summary KPI Strip */}
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <Card>
            <CardContent className="flex items-center justify-between gap-3">
              <div className="min-w-0">
                <p className="text-xs font-medium text-[#64748B]">Tổng lượt làm bài</p>
                <p className="mt-1 font-mono-num text-2xl font-bold text-[#0F172A]">
                  {summary.total_records}
                </p>
                <p className="mt-0.5 text-xs text-[#64748B]">
                  {lastSyncedLabel ? `Đồng bộ lúc ${lastSyncedLabel}` : "Đang đồng bộ…"}
                </p>
              </div>
              <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-md border border-[#BFDBFE] bg-[#EFF6FF] text-[#1E3A8A]">
                <FileText className="h-5 w-5" strokeWidth={1.5} aria-hidden="true" />
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardContent className="flex items-center justify-between gap-3">
              <div className="min-w-0">
                <p className="text-xs font-medium text-[#64748B]">Điểm TB Luyện tập</p>
                <p className="mt-1 font-mono-num text-2xl font-bold text-[#1E3A8A]">
                  {summary.avg_practice_score_10 !== null
                    ? `${summary.avg_practice_score_10.toFixed(2)}/10`
                    : "—"}
                </p>
                <p className="mt-0.5 font-mono-num text-xs text-[#64748B]">
                  {summary.practice_count} phiên luyện tập
                </p>
              </div>
              <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-md border border-[#BFDBFE] bg-[#EFF6FF] text-[#1E3A8A]">
                <CheckCircle2 className="h-5 w-5" strokeWidth={1.5} aria-hidden="true" />
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardContent className="flex items-center justify-between gap-3">
              <div className="min-w-0">
                <p className="text-xs font-medium text-[#64748B]">Điểm TB Thi &amp; Kiểm tra</p>
                <p className="mt-1 font-mono-num text-2xl font-bold text-[#047857]">
                  {summary.avg_exam_score_10 !== null
                    ? `${summary.avg_exam_score_10.toFixed(2)}/10`
                    : "—"}
                </p>
                <p className="mt-0.5 font-mono-num text-xs text-[#64748B]">
                  {summary.exam_count} lượt thi / quiz
                </p>
              </div>
              <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-md border border-[#A7F3D0] bg-[#ECFDF5] text-[#047857]">
                <Award className="h-5 w-5" strokeWidth={1.5} aria-hidden="true" />
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardContent className="flex items-center justify-between gap-3">
              <div className="min-w-0">
                <p className="text-xs font-medium text-[#64748B]">Bài cần chú ý / Vi phạm</p>
                <p
                  className={`mt-1 font-mono-num text-2xl font-bold ${
                    summary.violation_or_flagged_count > 0 ? "text-[#B91C1C]" : "text-[#0F172A]"
                  }`}
                >
                  {summary.violation_or_flagged_count}
                </p>
                <p className="mt-0.5 text-xs text-[#64748B]">
                  Hết giờ hoặc cảnh báo quy chế
                </p>
              </div>
              <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-md border border-[#FECACA] bg-[#FEF2F2] text-[#B91C1C]">
                <ShieldAlert className="h-5 w-5" strokeWidth={1.5} aria-hidden="true" />
              </div>
            </CardContent>
          </Card>
        </div>

        {/* Filters */}
        <Card>
          <CardHeader className="pb-3">
            <CardTitle className="flex items-center gap-2 text-base">
              <ClipboardCheck className="h-4 w-4 text-[#1E3A8A]" strokeWidth={1.5} />
              <span>Bộ lọc Bảng điểm</span>
            </CardTitle>
          </CardHeader>
          <CardContent className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <div>
              <label className="mb-1 block text-xs font-medium text-[#475569]">Khối lớp</label>
              <Select
                aria-label="Lọc khối lớp"
                value={gradeLevel}
                onChange={(e) => {
                  const next = e.target.value;
                  setGradeLevel(next);
                  setSelectedCourseId("all");
                }}
              >
                <option value="all">Tất cả Khối (10, 11, 12)</option>
                <option value="10">Khối 10</option>
                <option value="11">Khối 11</option>
                <option value="12">Khối 12</option>
              </Select>
            </div>

            <div>
              <label className="mb-1 block text-xs font-medium text-[#475569]">Môn học phụ trách</label>
              <Select
                aria-label="Lọc môn học"
                value={selectedCourseId}
                onChange={(e) => setSelectedCourseId(e.target.value)}
              >
                <option value="all">Tất cả môn học</option>
                {filteredCourses.map((c) => (
                  <option key={c.course_id} value={c.course_id}>
                    {c.course_name}
                  </option>
                ))}
              </Select>
            </div>

            <div>
              <label className="mb-1 block text-xs font-medium text-[#475569]">Loại bài</label>
              <Select
                aria-label="Lọc loại bài"
                value={category}
                onChange={(e) => setCategory(e.target.value as GradebookCategory)}
              >
                <option value="all">Tất cả (Luyện tập &amp; Bài thi)</option>
                <option value="practice">Luyện tập</option>
                <option value="mock_exam">Luyện thi (Giữa kỳ / Cuối kỳ / THPT QG)</option>
                <option value="lesson_quiz">Kiểm tra bài học (Quiz)</option>
              </Select>
            </div>

            <div>
              <label className="mb-1 block text-xs font-medium text-[#475569]">Tìm học sinh / Đề bài</label>
              <div className="relative">
                <Search
                  className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#64748B]"
                  strokeWidth={1.5}
                  aria-hidden="true"
                />
                <Input
                  aria-label="Tìm kiếm trong bảng điểm"
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder="Tên HS, MSSV, lớp, đề thi…"
                  className="pl-9"
                />
              </div>
            </div>
          </CardContent>
        </Card>

        {error ? (
          <div role="alert" className="rounded-md border border-[#FECACA] bg-[#FEF2F2] px-4 py-3 text-sm text-[#B91C1C]">
            {error}
          </div>
        ) : null}

        {/* Gradebook Table */}
        <Card>
          <CardHeader className="flex flex-row items-center justify-between gap-2 pb-3">
            <CardTitle className="text-base">Danh sách Điểm chi tiết</CardTitle>
            <span className="font-mono-num text-xs text-[#64748B]">
              {items.length} kết quả
            </span>
          </CardHeader>
          <CardContent>
            {loading ? (
              <div className="space-y-3">
                <Skeleton className="h-10 w-full" />
                <Skeleton className="h-10 w-full" />
                <Skeleton className="h-10 w-full" />
              </div>
            ) : items.length === 0 ? (
              <EmptyState
                title="Chưa có dữ liệu điểm"
                description="Chưa có bài luyện tập, bài thi thử hoặc bài kiểm tra nào khớp bộ lọc hiện tại."
              />
            ) : (
              <div className="overflow-x-auto overscroll-x-contain rounded-md border border-[#E2E8F0]">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead className="whitespace-nowrap">Học sinh</TableHead>
                      <TableHead className="whitespace-nowrap">Khối / Môn</TableHead>
                      <TableHead className="whitespace-nowrap">Loại bài</TableHead>
                      <TableHead className="whitespace-nowrap">Nội dung / Đề bài</TableHead>
                      <TableHead className="whitespace-nowrap text-right">Điểm (Thang 10)</TableHead>
                      <TableHead className="whitespace-nowrap">Trạng thái</TableHead>
                      <TableHead className="whitespace-nowrap">Thời gian</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {items.map((row) => (
                      <TableRow key={`${row.category}-${row.record_id}`}>
                        <TableCell>
                          <div className="font-medium text-[#0F172A]">{row.full_name}</div>
                          <div className="mt-0.5 font-mono-num text-[11px] text-[#64748B]">
                            {row.student_code} · Lớp {row.class_name}
                          </div>
                        </TableCell>
                        <TableCell>
                          <div className="flex items-center gap-1.5">
                            <Badge variant="neutral">Khối {row.grade_level}</Badge>
                            <span className="text-xs font-medium text-[#0F172A]">
                              {row.course_name}
                            </span>
                          </div>
                        </TableCell>
                        <TableCell>{renderCategoryBadge(row.category, row.category_label)}</TableCell>
                        <TableCell className="max-w-xs">
                          <div className="truncate font-medium text-[#0F172A]" title={row.title}>
                            {row.title}
                          </div>
                          {row.total_questions !== null && row.total_questions > 0 ? (
                            <div className="mt-0.5 font-mono-num text-[11px] text-[#64748B]">
                              {row.correct_count !== null
                                ? `Đúng ${row.correct_count}/${row.total_questions} câu`
                                : `Đã trả lời ${row.answered_count ?? 0}/${row.total_questions} câu`}
                            </div>
                          ) : null}
                        </TableCell>
                        <TableCell className="text-right">
                          <span className={`font-mono-num text-sm font-bold ${scoreColorClass(row.score_10)}`}>
                            {row.score_10 !== null ? row.score_10.toFixed(2) : "—"}
                          </span>
                          <span className="ml-0.5 font-mono-num text-[11px] text-[#64748B]">
                            /{row.max_score}
                          </span>
                        </TableCell>
                        <TableCell>
                          <div className="flex flex-col items-start gap-1">
                            {renderStatusBadge(row.status)}
                            {row.violation_count > 0 ? (
                              <span className="font-mono-num text-[11px] font-medium text-[#B91C1C]">
                                Cảnh báo vi phạm: {row.violation_count}
                              </span>
                            ) : null}
                          </div>
                        </TableCell>
                        <TableCell className="whitespace-nowrap font-mono-num text-xs text-[#475569]">
                          {formatTimestampVi(row.timestamp)}
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}
