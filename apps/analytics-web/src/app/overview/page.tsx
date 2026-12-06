"use client";

import React, { useEffect, useState } from "react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { analyticsFetch, type WatermarkMetadata } from "@/lib/analytics-api";
import { formatNumber, formatPct } from "@/lib/utils";
import { AnalyticsShell } from "@/components/layout/analytics-shell";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  EmptyState,
  Input,
  PageHeader,
  Skeleton,
} from "@/components/ui/primitives";

interface OverviewResponse {
  watermark: WatermarkMetadata;
  kpis: {
    total_enrollments: number;
    completed_enrollments: number;
    completion_rate_pct: number | null;
    distinct_active_students: number;
    need_support_count: number;
  };
  dau_trend: { event_date: string; dau_count: number; total_events: number }[];
  breakdown: {
    grade_label: string;
    department: string;
    course_id: string;
    course_name: string;
    version_id: string;
    enrolled_count: number;
    completed_count: number;
    completion_rate_pct: number | null;
    total_events: number;
  }[];
}

export default function SchoolOverviewPage() {
  const [data, setData] = useState<OverviewResponse | null>(null);
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  function loadOverview(sDate: string, eDate: string) {
    const qs = new URLSearchParams();
    if (sDate) qs.set("start_date", sDate);
    if (eDate) qs.set("end_date", eDate);
    setLoading(true);
    analyticsFetch<OverviewResponse>(`/overview${qs.toString() ? `?${qs.toString()}` : ""}`)
      .then((res) => {
        setData(res);
        setError(null);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Không tải được báo cáo tổng quan"))
      .finally(() => setLoading(false));
  }

  useEffect(() => {
    loadOverview("", "");
  }, []);

  return (
    <AnalyticsShell title="Tổng quan toàn trường" watermarkOverride={data?.watermark}>
      <div className="mx-auto max-w-7xl space-y-6">
        <PageHeader
          title="Tổng quan Hoạt động Đào tạo Toàn trường"
          description="Chỉ số học sinh hoạt động (Distinct) tính trực tiếp trên toàn khoảng lọc; tuyệt đối không cộng dồn DAU theo ngày."
          actions={
            <div className="flex w-full flex-col gap-2 sm:w-auto sm:flex-row sm:flex-wrap sm:items-center">
              <Input
                type="date"
                aria-label="Từ ngày"
                className="w-full sm:w-auto"
                value={startDate}
                onChange={(e) => setStartDate(e.target.value)}
              />
              <Input
                type="date"
                aria-label="Đến ngày"
                className="w-full sm:w-auto"
                value={endDate}
                onChange={(e) => setEndDate(e.target.value)}
              />
              <Button type="button" className="w-full sm:w-auto" onClick={() => loadOverview(startDate, endDate)}>
                Áp dụng kỳ lọc
              </Button>
            </div>
          }
        />

        {error ? (
          <div role="alert" className="rounded-md border border-[#FECACA] bg-[#FEF2F2] px-4 py-3 text-xs text-[#B91C1C]">
            {error}
          </div>
        ) : null}

        {loading || !data ? (
          <div className="space-y-4">
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
              {Array.from({ length: 4 }).map((_, i) => (
                <Skeleton key={i} className="h-24 w-full" />
              ))}
            </div>
            <Skeleton className="h-72 w-full" />
          </div>
        ) : (
          <>
            {/* 4 Crisp KPI Cards */}
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <Card>
                <CardContent>
                  <p className="text-xs font-medium text-[#64748B]">Tổng lượt ghi danh</p>
                  <p className="mt-1.5 font-mono-num text-2xl font-semibold text-[#0F172A]">
                    {formatNumber(data.kpis.total_enrollments)}
                  </p>
                  <p className="mt-1 font-mono-num text-xs text-[#64748B]">
                    Hoàn thành: {formatNumber(data.kpis.completed_enrollments)} lượt
                  </p>
                </CardContent>
              </Card>

              <Card>
                <CardContent>
                  <p className="text-xs font-medium text-[#64748B]">Học sinh hoạt động (Distinct)</p>
                  <p className="mt-1.5 font-mono-num text-2xl font-semibold text-[#1E3A8A]">
                    {formatNumber(data.kpis.distinct_active_students)}
                  </p>
                  <p className="mt-1 text-xs text-[#64748B]">COUNT(DISTINCT student_id)</p>
                </CardContent>
              </Card>

              <Card>
                <CardContent>
                  <p className="text-xs font-medium text-[#64748B]">Tỷ lệ hoàn thành khóa @ T</p>
                  <p className="mt-1.5 font-mono-num text-2xl font-semibold text-[#0F172A]">
                    {formatPct(data.kpis.completion_rate_pct)}
                  </p>
                  <p className="mt-1 text-xs text-[#64748B]">Đủ bài bắt buộc theo version</p>
                </CardContent>
              </Card>

              <Card>
                <CardContent>
                  <p className="text-xs font-medium text-[#64748B]">Lượt cần xem xét hỗ trợ</p>
                  <p className="mt-1.5 font-mono-num text-2xl font-semibold text-[#B45309]">
                    {formatNumber(data.kpis.need_support_count)}
                  </p>
                  <p className="mt-1 text-xs text-[#64748B]">Gián đoạn &ge; 7 ngày</p>
                </CardContent>
              </Card>
            </div>

            {/* Daily DAU Line Chart */}
            <Card>
              <CardHeader className="flex flex-row items-center justify-between">
                <CardTitle>Xu hướng Học sinh hoạt động theo ngày (DAU · Asia/Ho_Chi_Minh)</CardTitle>
                <Badge variant="neutral" className="font-mono-num">
                  {data.dau_trend.length} ngày có dữ liệu
                </Badge>
              </CardHeader>
              <CardContent>
                {data.dau_trend.length === 0 ? (
                  <EmptyState
                    title="Chưa có dữ liệu xu hướng"
                    description="Không có sự kiện hợp lệ trong khoảng thời gian đã chọn."
                  />
                ) : (
                  <div className="h-72 w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <LineChart data={data.dau_trend} margin={{ top: 10, right: 16, left: 0, bottom: 0 }}>
                        <CartesianGrid stroke="#E2E8F0" strokeDasharray="4 4" vertical={false} />
                        <XAxis dataKey="event_date" tick={{ fontSize: 11, fill: "#64748B" }} />
                        <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: "#64748B" }} />
                        <Tooltip
                          contentStyle={{
                            backgroundColor: "#FFFFFF",
                            borderColor: "#E2E8F0",
                            borderRadius: "6px",
                            fontSize: "12px",
                          }}
                        />
                        <Line
                          type="monotone"
                          dataKey="dau_count"
                          name="Học sinh hoạt động (DAU)"
                          stroke="#1E3A8A"
                          strokeWidth={2}
                          dot={{ r: 3, fill: "#1E3A8A" }}
                          activeDot={{ r: 5 }}
                        />
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                )}
              </CardContent>
            </Card>

            {/* Summary Table by Grade / Department / Course */}
            <Card>
              <CardHeader>
                <CardTitle>Tổng hợp theo Khối / Tổ chuyên môn / Môn học</CardTitle>
              </CardHeader>
              <div className="overflow-x-auto overscroll-x-contain">
                <table className="w-full border-collapse text-left text-sm">
                  <thead className="border-b border-[#E2E8F0] bg-[#F8FAFC] text-xs font-semibold text-[#475569]">
                    <tr>
                      <th scope="col" className="whitespace-nowrap px-4 py-2.5">Khối</th>
                      <th scope="col" className="whitespace-nowrap px-4 py-2.5">Tổ chuyên môn</th>
                      <th scope="col" className="whitespace-nowrap px-4 py-2.5">Mã môn</th>
                      <th scope="col" className="whitespace-nowrap px-4 py-2.5">Tên môn học</th>
                      <th scope="col" className="whitespace-nowrap px-4 py-2.5">Bộ sách</th>
                      <th scope="col" className="whitespace-nowrap px-4 py-2.5 text-right">Ghi danh</th>
                      <th scope="col" className="whitespace-nowrap px-4 py-2.5 text-right">Hoàn thành</th>
                      <th scope="col" className="whitespace-nowrap px-4 py-2.5 text-right">Tỷ lệ (%)</th>
                      <th scope="col" className="whitespace-nowrap px-4 py-2.5 text-right">Sự kiện</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#E2E8F0]">
                    {data.breakdown.map((row) => (
                      <tr key={`${row.grade_label}-${row.course_id}-${row.version_id}`} className="transition-colors hover:bg-[#F8FAFC]">
                        <td className="px-4 py-2.5 text-xs font-medium text-[#0F172A]">{row.grade_label}</td>
                        <td className="px-4 py-2.5 text-xs text-[#475569]">{row.department}</td>
                        <td className="px-4 py-2.5 font-mono-num text-xs font-semibold text-[#1E3A8A]">{row.course_id}</td>
                        <td className="px-4 py-2.5 text-xs text-[#0F172A]">{row.course_name}</td>
                        <td className="px-4 py-2.5 font-mono-num text-xs text-[#64748B]">{row.version_id}</td>
                        <td className="px-4 py-2.5 text-right font-mono-num text-xs">{formatNumber(row.enrolled_count)}</td>
                        <td className="px-4 py-2.5 text-right font-mono-num text-xs">{formatNumber(row.completed_count)}</td>
                        <td className="px-4 py-2.5 text-right font-mono-num text-xs font-semibold">
                          {formatPct(row.completion_rate_pct)}
                        </td>
                        <td className="px-4 py-2.5 text-right font-mono-num text-xs text-[#475569]">
                          {formatNumber(row.total_events)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
          </>
        )}
      </div>
    </AnalyticsShell>
  );
}
