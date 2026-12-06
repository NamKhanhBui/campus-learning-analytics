"use client";

import React, { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { apiFetch } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-context";
import type { InstructorCourseItem, InstructorStudentRosterItem } from "@/types/lms";
import { AppShell } from "@/components/layout/app-shell";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent } from "@/components/ui/card";
import { Select } from "@/components/ui/input";
import { PageHeader } from "@/components/ui/page-header";
import { EmptyState, Skeleton } from "@/components/ui/skeleton";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";

const MAJORS = [
  "Tự nhiên (Lý-Hóa-Sinh-Tin)",
  "Tự nhiên - Công nghệ",
  "Xã hội (Sử-Địa-GDKT&PL)",
];

const ALL_CLASSES = [
  "10A1", "10A2", "10A3", "10A4", "10D1", "10D2", "10D3", "10D4",
  "11A1", "11A2", "11A3", "11A4", "11D1", "11D2", "11D3", "11D4",
  "12A1", "12A2", "12A3", "12A4", "12D1", "12D2", "12D3", "12D4",
];

export default function InstructorStudentsPage() {
  const router = useRouter();
  const { user, loading: authLoading } = useAuth();

  const [courses, setCourses] = useState<InstructorCourseItem[]>([]);
  const [grade, setGrade] = useState("");
  const [className, setClassName] = useState("");
  const [major, setMajor] = useState("");
  const [courseId, setCourseId] = useState("");

  const [items, setItems] = useState<InstructorStudentRosterItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const userId = user?.user_id ?? null;

  useEffect(() => {
    if (authLoading) return;
    if (!userId) {
      router.replace("/student/login");
      return;
    }
    apiFetch<InstructorCourseItem[]>("/portal/instructor/courses")
      .then(setCourses)
      .catch(() => setCourses([]));
  }, [authLoading, userId, router]);

  useEffect(() => {
    if (authLoading || !userId) return;
    const qs = new URLSearchParams();
    if (grade) qs.set("grade", grade);
    if (className) qs.set("class_name", className);
    if (major) qs.set("major", major);
    if (courseId) qs.set("course_id", courseId);

    setLoading(true);
    apiFetch<{ items: InstructorStudentRosterItem[] }>(
      `/portal/instructor/students?${qs.toString()}`
    )
      .then((data) => {
        setItems(data.items);
        setError(null);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Không tải được danh sách học sinh"))
      .finally(() => setLoading(false));
  }, [authLoading, userId, grade, className, major, courseId]);

  const classOptions = grade ? ALL_CLASSES.filter((c) => c.startsWith(grade)) : ALL_CLASSES;

  return (
    <AppShell
      portal="instructor"
      breadcrumbs={[{ label: "Cổng Giáo viên" }, { label: "Danh sách Học sinh theo Lớp" }]}
    >
      <div className="mx-auto max-w-7xl space-y-6">
        <PageHeader
          title="Danh sách Học sinh theo Lớp"
          description="Theo dõi tình hình hoàn thành bài học bắt buộc theo Khối, Lớp và Tổ hợp môn GDPT 2018."
          actions={
            <span className="font-mono-num text-xs text-[#64748B]">
              Hiển thị {items.length} lượt ghi danh
            </span>
          }
        />

        {/* Filter Bar */}
        <Card>
          <CardContent className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <div>
              <label htmlFor="flt-grade" className="mb-1 block text-xs font-medium text-[#0F172A]">
                Khối lớp
              </label>
              <Select
                id="flt-grade"
                className="w-full"
                value={grade}
                onChange={(e) => {
                  setGrade(e.target.value);
                  setClassName("");
                }}
              >
                <option value="">Tất cả khối (10, 11, 12)</option>
                <option value="10">Khối 10</option>
                <option value="11">Khối 11</option>
                <option value="12">Khối 12</option>
              </Select>
            </div>

            <div>
              <label htmlFor="flt-class" className="mb-1 block text-xs font-medium text-[#0F172A]">
                Lớp sinh hoạt
              </label>
              <Select
                id="flt-class"
                className="w-full"
                value={className}
                onChange={(e) => setClassName(e.target.value)}
              >
                <option value="">Tất cả lớp</option>
                {classOptions.map((c) => (
                  <option key={c} value={c}>{c}</option>
                ))}
              </Select>
            </div>

            <div>
              <label htmlFor="flt-major" className="mb-1 block text-xs font-medium text-[#0F172A]">
                Tổ hợp môn GDPT 2018
              </label>
              <Select
                id="flt-major"
                className="w-full"
                value={major}
                onChange={(e) => setMajor(e.target.value)}
              >
                <option value="">Tất cả tổ hợp</option>
                {MAJORS.map((m) => (
                  <option key={m} value={m}>{m}</option>
                ))}
              </Select>
            </div>

            <div>
              <label htmlFor="flt-course" className="mb-1 block text-xs font-medium text-[#0F172A]">
                Môn học
              </label>
              <Select
                id="flt-course"
                className="w-full"
                value={courseId}
                onChange={(e) => setCourseId(e.target.value)}
              >
                <option value="">Tất cả môn phụ trách</option>
                {courses.map((c) => (
                  <option key={c.course_id} value={c.course_id}>
                    {c.course_id} — {c.course_name}
                  </option>
                ))}
              </Select>
            </div>
          </CardContent>
        </Card>

        {error ? (
          <div role="alert" className="rounded-md border border-[#FECACA] bg-[#FEF2F2] px-4 py-3 text-xs text-[#B91C1C]">
            {error}
          </div>
        ) : null}

        {loading ? (
          <Card>
            <CardContent className="space-y-2 p-4">
              {Array.from({ length: 6 }).map((_, idx) => (
                <Skeleton key={idx} className="h-10 w-full" />
              ))}
            </CardContent>
          </Card>
        ) : items.length === 0 ? (
          <EmptyState
            title="Không có học sinh khớp bộ lọc"
            description="Thử thay đổi điều kiện Khối, Lớp hoặc Tổ hợp môn để xem danh sách."
          />
        ) : (
          <Card className="overflow-hidden">
            <div className="overflow-x-auto overscroll-x-contain">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead className="whitespace-nowrap">Mã học sinh</TableHead>
                    <TableHead className="whitespace-nowrap">Họ và tên</TableHead>
                    <TableHead className="whitespace-nowrap">Lớp</TableHead>
                    <TableHead className="whitespace-nowrap">Tổ hợp môn</TableHead>
                    <TableHead className="whitespace-nowrap">Môn học</TableHead>
                    <TableHead className="whitespace-nowrap text-right">Hoàn thành</TableHead>
                    <TableHead className="whitespace-nowrap text-right">Tỷ lệ (%)</TableHead>
                    <TableHead className="whitespace-nowrap">Trạng thái</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {items.map((row) => {
                    const isDone =
                      row.total_mandatory > 0 && row.completed_mandatory >= row.total_mandatory;
                    return (
                      <TableRow key={row.enrollment_id}>
                        <TableCell className="whitespace-nowrap font-mono-num text-xs font-semibold text-[#1E3A8A]">
                          {row.student_code}
                        </TableCell>
                        <TableCell className="whitespace-nowrap font-medium text-[#0F172A]">{row.full_name}</TableCell>
                        <TableCell className="whitespace-nowrap font-mono-num text-xs text-[#475569]">
                          {row.class_name}
                        </TableCell>
                        <TableCell className="text-xs text-[#475569]">{row.major}</TableCell>
                        <TableCell className="whitespace-nowrap">
                          <span className="font-mono-num text-xs font-semibold text-[#0F172A]">
                            {row.course_id}
                          </span>
                        </TableCell>
                        <TableCell className="whitespace-nowrap text-right font-mono-num text-xs font-semibold text-[#0F172A]">
                          {row.completed_mandatory}/{row.total_mandatory}
                        </TableCell>
                        <TableCell className="whitespace-nowrap text-right font-mono-num text-xs font-semibold text-[#0F172A]">
                          {row.progress_pct !== null ? `${row.progress_pct.toFixed(2)}%` : "N/A"}
                        </TableCell>
                        <TableCell className="whitespace-nowrap">
                          {isDone ? (
                            <Badge variant="success">Đạt</Badge>
                          ) : (
                            <Badge variant="warning">Đang học</Badge>
                          )}
                        </TableCell>
                      </TableRow>
                    );
                  })}
                </TableBody>
              </Table>
            </div>
          </Card>
        )}
      </div>
    </AppShell>
  );
}
