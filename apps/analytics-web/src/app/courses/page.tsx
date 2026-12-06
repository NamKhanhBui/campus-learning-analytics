"use client";

import React, { useEffect, useMemo, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { analyticsFetch } from "@/lib/analytics-api";
import { formatNumber, formatPct } from "@/lib/utils";
import { AnalyticsShell } from "@/components/layout/analytics-shell";
import {
  Badge,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  EmptyState,
  PageHeader,
  Select,
  Skeleton,
} from "@/components/ui/primitives";

interface CourseFilterItem {
  course_id: string;
  course_name: string;
  department: string;
  versions: { version_id: string; version_label: string }[];
}

interface FunnelRow {
  lesson_id: string;
  order_index: number;
  content_type: string;
  is_mandatory: boolean;
  opened_count: number;
  completed_count: number;
  completion_rate_pct: number | null;
  drop_off_count: number;
}

interface AtRiskRow {
  enrollment_id: string;
  student_id: string;
  class_code: string;
  major: string;
  last_active_date: string | null;
  last_opened_lesson: string | null;
  days_inactive: number;
}

export default function CoursePerformancePage() {
  const [filters, setFilters] = useState<CourseFilterItem[]>([]);
  const [department, setDepartment] = useState("");
  const [courseId, setCourseId] = useState("");
  const [versionId, setVersionId] = useState("");

  const [completionRate, setCompletionRate] = useState<number | null>(null);
  const [funnel, setFunnel] = useState<FunnelRow[]>([]);
  const [atRisk, setAtRisk] = useState<AtRiskRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    analyticsFetch<CourseFilterItem[]>("/courses/filters")
      .then((data) => {
        setFilters(data);
        if (data.length > 0) {
          setCourseId(data[0].course_id);
          setVersionId(data[0].versions[0]?.version_id ?? "");
        }
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Không tải được danh mục môn học"));
  }, []);

  const departments = useMemo(
    () => Array.from(new Set(filters.map((f) => f.department))).sort(),
    [filters]
  );

  const visibleCourses = useMemo(
    () => (department ? filters.filter((f) => f.department === department) : filters),
    [filters, department]
  );

  const selectedCourse = filters.find((f) => f.course_id === courseId);

  useEffect(() => {
    if (!courseId) return;
    const qs = versionId ? `?version_id=${encodeURIComponent(versionId)}` : "";
    setLoading(true);
    Promise.all([
      analyticsFetch<{ completion_rate_pct: number | null }>(`/courses/${encodeURIComponent(courseId)}/overview${qs}`),
      analyticsFetch<{ items: FunnelRow[] }>(`/courses/${encodeURIComponent(courseId)}/funnel${qs}`),
      analyticsFetch<{ items: AtRiskRow[] }>(`/courses/${encodeURIComponent(courseId)}/at-risk${qs}`),
    ])
      .then(([ov, fn, ar]) => {
        setCompletionRate(ov.completion_rate_pct);
        setFunnel(fn.items);
        setAtRisk(ar.items);
        setError(null);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Không tải được dữ liệu môn học"))
      .finally(() => setLoading(false));
  }, [courseId, versionId]);

  const peakDropOffLesson = useMemo(() => {
    if (funnel.length === 0) return null;
    return funnel.reduce((best, cur) => (cur.drop_off_count > best.drop_off_count ? cur : best), funnel[0]);
  }, [funnel]);

  return (
    <AnalyticsShell title="Hiệu quả Môn học & Điểm dừng quan sát">
      <div className="mx-auto max-w-7xl space-y-6">
        <PageHeader
          title="Hiệu quả Môn học & Điểm dừng quan sát"
          description="Theo dõi tỷ lệ hoàn thành theo phiên bản bộ sách và danh sách học sinh gián đoạn học tập."
          actions={
            <Badge variant="navy" className="font-mono-num">
              Completion Rate @ T: {formatPct(completionRate)}
            </Badge>
          }
        />

        {/* Filter Bar */}
        <Card>
          <CardContent className="grid grid-cols-1 gap-3 md:grid-cols-3">
            <div>
              <label htmlFor="c-dept" className="mb-1 block text-xs font-medium text-[#0F172A]">
                Tổ chuyên môn
              </label>
              <Select
                id="c-dept"
                className="w-full"
                value={department}
                onChange={(e) => {
                  const nextDept = e.target.value;
                  setDepartment(nextDept);
                  const list = nextDept ? filters.filter((f) => f.department === nextDept) : filters;
                  if (list.length > 0) {
                    setCourseId(list[0].course_id);
                    setVersionId(list[0].versions[0]?.version_id ?? "");
                  }
                }}
              >
                <option value="">Tất cả tổ chuyên môn</option>
                {departments.map((d) => (
                  <option key={d} value={d}>{d}</option>
                ))}
              </Select>
            </div>

            <div>
              <label htmlFor="c-course" className="mb-1 block text-xs font-medium text-[#0F172A]">
                Môn học
              </label>
              <Select
                id="c-course"
                className="w-full"
                value={courseId}
                onChange={(e) => {
                  const cid = e.target.value;
                  setCourseId(cid);
                  const found = filters.find((f) => f.course_id === cid);
                  setVersionId(found?.versions[0]?.version_id ?? "");
                }}
              >
                {visibleCourses.map((c) => (
                  <option key={c.course_id} value={c.course_id}>
                    {c.course_id} — {c.course_name}
                  </option>
                ))}
              </Select>
            </div>

            <div>
              <label htmlFor="c-ver" className="mb-1 block text-xs font-medium text-[#0F172A]">
                Bộ sách (version_id)
              </label>
              <Select
                id="c-ver"
                className="w-full"
                value={versionId}
                onChange={(e) => setVersionId(e.target.value)}
              >
                {(selectedCourse?.versions ?? []).map((v) => (
                  <option key={v.version_id} value={v.version_id}>
                    {v.version_label} ({v.version_id})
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
          <div className="space-y-4">
            <Skeleton className="h-80 w-full" />
            <Skeleton className="h-64 w-full" />
          </div>
        ) : (
          <>
            {/* Horizontal Drop-off Funnel Chart */}
            <Card>
              <CardHeader className="flex flex-wrap items-center justify-between gap-2">
                <CardTitle>Phễu hoàn thành bài học & Điểm dừng quan sát</CardTitle>
                {peakDropOffLesson && peakDropOffLesson.drop_off_count > 0 ? (
                  <Badge variant="warning" className="font-mono-num">
                    Điểm dừng cao nhất: {peakDropOffLesson.lesson_id} ({peakDropOffLesson.drop_off_count} lượt)
                  </Badge>
                ) : null}
              </CardHeader>
              <CardContent className="space-y-3">
                <p className="rounded-md border border-[#E2E8F0] bg-[#FAFAFA] px-3 py-2 text-xs text-[#475569]">
                  Lưu ý phương pháp: &quot;Điểm dừng quan sát&quot; chỉ là tín hiệu gián đoạn học tập &ge; 7 ngày tại bài học cuối cùng đã mở; không dùng chỉ số này để kết luận học sinh đã bỏ học chính thức.
                </p>
                {funnel.length === 0 ? (
                  <EmptyState title="Chưa có dữ liệu bài học" description="Môn học chưa có bài học hoặc lượt tương tác." />
                ) : (
                  <div className="h-72 w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart
                        layout="vertical"
                        data={funnel.map((r) => ({ ...r, label: `#${r.order_index} ${r.lesson_id}` }))}
                        margin={{ top: 8, right: 24, left: 48, bottom: 8 }}
                      >
                        <CartesianGrid stroke="#E2E8F0" strokeDasharray="4 4" horizontal={false} />
                        <XAxis type="number" allowDecimals={false} tick={{ fontSize: 11, fill: "#64748B" }} />
                        <YAxis type="category" dataKey="label" width={140} tick={{ fontSize: 11, fill: "#0F172A" }} />
                        <Tooltip
                          contentStyle={{
                            backgroundColor: "#FFFFFF",
                            borderColor: "#E2E8F0",
                            borderRadius: "6px",
                            fontSize: "12px",
                          }}
                        />
                        <Bar dataKey="opened_count" name="Số lượt đã mở" fill="#94A3B8" radius={[0, 4, 4, 0]} />
                        <Bar dataKey="completed_count" name="Số lượt hoàn thành" fill="#1E3A8A" radius={[0, 4, 4, 0]} />
                        <Bar dataKey="drop_off_count" name="Điểm dừng quan sát" radius={[0, 4, 4, 0]}>
                          {funnel.map((entry) => (
                            <Cell
                              key={entry.lesson_id}
                              fill={
                                peakDropOffLesson && entry.lesson_id === peakDropOffLesson.lesson_id && entry.drop_off_count > 0
                                  ? "#B45309"
                                  : "#F59E0B"
                              }
                            />
                          ))}
                        </Bar>
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                )}
              </CardContent>
            </Card>

            {/* At-risk Support Table */}
            <Card>
              <CardHeader className="flex flex-row items-center justify-between">
                <CardTitle>Danh sách Học sinh cần xem xét hỗ trợ</CardTitle>
                <span className="font-mono-num text-xs text-[#64748B]">{atRisk.length} lượt ghi danh</span>
              </CardHeader>
              {atRisk.length === 0 ? (
                <CardContent>
                  <EmptyState
                    title="Không có học sinh gián đoạn >= 7 ngày"
                    description="Toàn bộ học sinh đăng ký đủ điều kiện đều có tương tác gần đây hoặc đã hoàn thành môn học."
                  />
                </CardContent>
              ) : (
                <div className="overflow-x-auto overscroll-x-contain">
                  <table className="w-full border-collapse text-left text-sm">
                    <thead className="border-b border-[#E2E8F0] bg-[#F8FAFC] text-xs font-semibold text-[#475569]">
                      <tr>
                        <th scope="col" className="whitespace-nowrap px-4 py-2.5">Mã học sinh (Ẩn danh)</th>
                        <th scope="col" className="whitespace-nowrap px-4 py-2.5">Lớp</th>
                        <th scope="col" className="whitespace-nowrap px-4 py-2.5">Tổ hợp</th>
                        <th scope="col" className="whitespace-nowrap px-4 py-2.5">Ngày hoạt động cuối</th>
                        <th scope="col" className="whitespace-nowrap px-4 py-2.5 text-right">Số ngày gián đoạn</th>
                        <th scope="col" className="whitespace-nowrap px-4 py-2.5">Bài học gần nhất</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#E2E8F0]">
                      {atRisk.map((row) => (
                        <tr key={row.enrollment_id} className="transition-colors hover:bg-[#F8FAFC]">
                          <td className="px-4 py-2.5 font-mono-num text-xs font-semibold text-[#1E3A8A]">
                            {row.student_id}
                          </td>
                          <td className="px-4 py-2.5 font-mono-num text-xs">{row.class_code}</td>
                          <td className="px-4 py-2.5 text-xs text-[#475569]">{row.major}</td>
                          <td className="px-4 py-2.5 font-mono-num text-xs text-[#475569]">
                            {row.last_active_date ?? "N/A"}
                          </td>
                          <td className="px-4 py-2.5 text-right font-mono-num text-xs font-semibold text-[#B45309]">
                            {formatNumber(row.days_inactive)} ngày
                          </td>
                          <td className="px-4 py-2.5 font-mono-num text-xs text-[#0F172A]">
                            {row.last_opened_lesson ?? "N/A"}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </Card>
          </>
        )}
      </div>
    </AnalyticsShell>
  );
}
