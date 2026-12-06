"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowRight, BookOpen, CheckCircle2, Search } from "lucide-react";
import { apiFetch } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-context";
import type { StudentCourseItem } from "@/types/lms";
import { AppShell } from "@/components/layout/app-shell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { PageHeader } from "@/components/ui/page-header";
import { EmptyState, Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";

const CATEGORIES = ["Tất cả", "Môn bắt buộc", "Môn lựa chọn", "Chuyên đề học tập"] as const;

export default function StudentCoursesPage() {
  const router = useRouter();
  const { user, loading: authLoading } = useAuth();
  const [courses, setCourses] = useState<StudentCourseItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [category, setCategory] = useState<string>("Tất cả");
  const [query, setQuery] = useState("");

  useEffect(() => {
    if (authLoading) return;
    if (!user) {
      router.replace("/student/login");
      return;
    }
    setLoading(true);
    apiFetch<StudentCourseItem[]>("/portal/student/courses")
      .then((data) => {
        setCourses(data);
        setError(null);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Không tải được danh sách môn học"))
      .finally(() => setLoading(false));
  }, [authLoading, user, router]);

  const filtered = courses.filter((c) => {
    const matchCat = category === "Tất cả" || c.category === category;
    const q = query.trim().toLowerCase();
    const matchQ =
      !q ||
      c.course_id.toLowerCase().includes(q) ||
      c.course_name.toLowerCase().includes(q) ||
      c.version_label.toLowerCase().includes(q);
    return matchCat && matchQ;
  });

  return (
    <AppShell
      portal="student"
      breadcrumbs={[{ label: "Cổng Học sinh" }, { label: "Môn học của tôi" }]}
    >
      <div className="mx-auto max-w-7xl space-y-6">
        <PageHeader
          title="Môn học của tôi"
          description="Theo dõi tiến độ các bài học bắt buộc theo phiên bản bộ sách GDPT 2018."
          actions={
            <div className="relative w-full sm:w-64">
              <Search
                className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#64748B]"
                strokeWidth={1.5}
                aria-hidden="true"
              />
              <Input
                aria-label="Tìm kiếm môn học"
                placeholder="Tìm mã môn hoặc tên môn…"
                className="pl-9"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
              />
            </div>
          }
        />

        <Tabs value={category} defaultValue="Tất cả" onValueChange={setCategory}>
          <TabsList className="flex-wrap">
            {CATEGORIES.map((cat) => (
              <TabsTrigger key={cat} value={cat}>
                {cat}
              </TabsTrigger>
            ))}
          </TabsList>
        </Tabs>

        {error ? (
          <div
            role="alert"
            className="rounded-md border border-[#FECACA] bg-[#FEF2F2] px-4 py-3 text-xs text-[#B91C1C]"
          >
            {error}
          </div>
        ) : null}

        {loading ? (
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
            {Array.from({ length: 6 }).map((_, idx) => (
              <Card key={idx}>
                <CardContent className="space-y-3 p-5">
                  <div className="flex items-center justify-between">
                    <Skeleton className="h-5 w-20" />
                    <Skeleton className="h-5 w-24" />
                  </div>
                  <Skeleton className="h-5 w-3/4" />
                  <Skeleton className="h-4 w-1/2" />
                  <Skeleton className="h-2 w-full" />
                  <Skeleton className="h-9 w-full" />
                </CardContent>
              </Card>
            ))}
          </div>
        ) : filtered.length === 0 ? (
          <EmptyState
            title="Chưa có môn học phù hợp"
            description="Không tìm thấy môn học nào khớp với bộ lọc hiện tại hoặc bạn chưa được ghi danh lớp học."
            action={
              category !== "Tất cả" || query ? (
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => {
                    setCategory("Tất cả");
                    setQuery("");
                  }}
                >
                  Xóa bộ lọc
                </Button>
              ) : undefined
            }
          />
        ) : (
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
            {filtered.map((course) => {
              const pct =
                course.total_mandatory > 0
                  ? Math.min(100, Math.round((course.completed_mandatory / course.total_mandatory) * 100))
                  : 0;
              const isCompleted =
                course.total_mandatory > 0 && course.completed_mandatory >= course.total_mandatory;
              const year = course.effective_from.slice(0, 4);

              return (
                <Card key={course.enrollment_id} className="flex flex-col justify-between">
                  <CardContent className="flex h-full flex-col justify-between gap-4 p-5">
                    <div className="space-y-3">
                      <div className="flex items-center justify-between gap-2">
                        <span className="rounded-md border border-[#E2E8F0] bg-[#F8FAFC] px-2 py-0.5 font-mono-num text-xs font-semibold text-[#0F172A]">
                          {course.course_id}
                        </span>
                        {isCompleted ? (
                          <Badge variant="success">
                            <CheckCircle2 className="h-3 w-3" strokeWidth={1.5} aria-hidden="true" />
                            <span>Hoàn thành</span>
                          </Badge>
                        ) : (
                          <Badge variant="warning">Đang học</Badge>
                        )}
                      </div>

                      <div>
                        <h2 className="line-clamp-2 text-sm font-semibold text-[#0F172A]">
                          {course.course_name}
                        </h2>
                        <p className="mt-1 text-xs text-[#64748B]">
                          {course.department} · {course.category}
                        </p>
                      </div>

                      <div className="flex items-center gap-1.5 rounded-md border border-[#E2E8F0] bg-[#FAFAFA] px-2.5 py-1.5 text-xs text-[#475569]">
                        <BookOpen className="h-3.5 w-3.5 shrink-0 text-[#1E3A8A]" strokeWidth={1.5} aria-hidden="true" />
                        <span className="truncate">
                          {course.version_label} · <span className="font-mono-num">{year}</span>
                        </span>
                      </div>
                    </div>

                    <div className="space-y-3 pt-1">
                      <div>
                        <div className="mb-1.5 flex items-center justify-between text-xs">
                          <span className="text-[#475569]">Bài học bắt buộc</span>
                          <span className="font-mono-num font-semibold text-[#0F172A]">
                            {course.completed_mandatory}/{course.total_mandatory} ({pct}%)
                          </span>
                        </div>
                        <div
                          role="progressbar"
                          aria-valuenow={pct}
                          aria-valuemin={0}
                          aria-valuemax={100}
                          aria-label={`Tiến độ hoàn thành ${course.course_name}`}
                          className="h-1.5 w-full overflow-hidden rounded-full bg-[#E2E8F0]"
                        >
                          <div
                            className="h-full bg-[#1E3A8A] transition-[width] duration-200 ease-out"
                            style={{ width: `${pct}%` }}
                          />
                        </div>
                      </div>

                      <Link
                        href={`/student/learn/${encodeURIComponent(course.course_version_id)}?enrollmentId=${encodeURIComponent(course.enrollment_id)}`}
                        className="inline-flex min-h-[40px] w-full items-center justify-center gap-2 rounded-md bg-[#1E3A8A] px-4 text-xs font-medium text-white transition-[background-color,transform] duration-150 ease-out hover:bg-[#1E40AF] active:scale-[0.96] sm:min-h-[36px]"
                      >
                        <span>Vào học</span>
                        <ArrowRight className="h-3.5 w-3.5" strokeWidth={1.5} aria-hidden="true" />
                      </Link>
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
