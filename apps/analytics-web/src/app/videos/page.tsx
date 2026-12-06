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

interface VideoLessonSummary {
  lesson_id: string;
  course_id: string;
  version_id: string;
  duration_seconds: number;
  viewer_count: number;
  avg_watch_seconds: number | null;
  avg_coverage_pct: number | null;
  max_coverage_pct: number | null;
}

interface SegmentHit {
  lesson_id: string;
  course_id: string;
  segment_index: number;
  start_sec: number;
  end_sec: number;
  segment_hits: number;
  distinct_students: number;
}

export default function VideoAnalyticsPage() {
  const [lessons, setLessons] = useState<VideoLessonSummary[]>([]);
  const [segments, setSegments] = useState<SegmentHit[]>([]);
  const [selectedLessonId, setSelectedLessonId] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setLoading(true);
    analyticsFetch<{ lessons: VideoLessonSummary[]; segments: SegmentHit[] }>("/videos/engagement")
      .then((res) => {
        setLessons(res.lessons);
        setSegments(res.segments);
        if (res.lessons.length > 0) {
          setSelectedLessonId(res.lessons[0].lesson_id);
        }
        setError(null);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Không tải được dữ liệu video"))
      .finally(() => setLoading(false));
  }, []);

  const activeSegments = useMemo(
    () =>
      segments
        .filter((s) => s.lesson_id === selectedLessonId)
        .map((s) => ({
          ...s,
          range_label: `${s.segment_index * 10}–${(s.segment_index + 1) * 10}%`,
        })),
    [segments, selectedLessonId]
  );

  const peakSegmentIdx = useMemo(() => {
    if (activeSegments.length === 0) return -1;
    return activeSegments.reduce(
      (best, cur) => (cur.segment_hits > best.segment_hits ? cur : best),
      activeSegments[0]
    ).segment_index;
  }, [activeSegments]);

  return (
    <AnalyticsShell title="Phân tích Video bài giảng">
      <div className="mx-auto max-w-7xl space-y-6">
        <PageHeader
          title="Phân tích Video bài giảng"
          description="So sánh Thời gian xem thực tế (Watch Time) và Độ phủ nội dung (Content Coverage tối đa 100.00%)."
        />

        {error ? (
          <div role="alert" className="rounded-md border border-[#FECACA] bg-[#FEF2F2] px-4 py-3 text-xs text-[#B91C1C]">
            {error}
          </div>
        ) : null}

        {loading ? (
          <div className="space-y-4">
            <Skeleton className="h-72 w-full" />
            <Skeleton className="h-64 w-full" />
          </div>
        ) : lessons.length === 0 ? (
          <EmptyState
            title="Chưa có dữ liệu xem video"
            description="Chưa phát sinh sự kiện video_progress hợp lệ trong tầng Silver."
          />
        ) : (
          <>
            {/* Watch Time vs Content Coverage Comparison Table */}
            <Card>
              <CardHeader>
                <CardTitle>Watch Time vs Content Coverage theo Bài giảng</CardTitle>
              </CardHeader>
              <div className="overflow-x-auto overscroll-x-contain">
                <table className="w-full border-collapse text-left text-sm">
                  <thead className="border-b border-[#E2E8F0] bg-[#F8FAFC] text-xs font-semibold text-[#475569]">
                    <tr>
                      <th scope="col" className="whitespace-nowrap px-4 py-2.5">Mã bài giảng</th>
                      <th scope="col" className="whitespace-nowrap px-4 py-2.5">Môn học</th>
                      <th scope="col" className="whitespace-nowrap px-4 py-2.5 text-right">Thời lượng (s)</th>
                      <th scope="col" className="whitespace-nowrap px-4 py-2.5 text-right">Học sinh xem</th>
                      <th scope="col" className="whitespace-nowrap px-4 py-2.5 text-right">Watch Time TB (s)</th>
                      <th scope="col" className="whitespace-nowrap px-4 py-2.5 text-right">Content Coverage TB (%)</th>
                      <th scope="col" className="whitespace-nowrap px-4 py-2.5 text-right">Coverage cao nhất (%)</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#E2E8F0]">
                    {lessons.map((row) => (
                      <tr key={row.lesson_id} className="transition-colors hover:bg-[#F8FAFC]">
                        <td className="px-4 py-2.5 font-mono-num text-xs font-semibold text-[#1E3A8A]">
                          {row.lesson_id}
                        </td>
                        <td className="px-4 py-2.5 font-mono-num text-xs">{row.course_id}</td>
                        <td className="px-4 py-2.5 text-right font-mono-num text-xs">
                          {formatNumber(row.duration_seconds)}
                        </td>
                        <td className="px-4 py-2.5 text-right font-mono-num text-xs">
                          {formatNumber(row.viewer_count)}
                        </td>
                        <td className="px-4 py-2.5 text-right font-mono-num text-xs font-semibold">
                          {row.avg_watch_seconds !== null ? row.avg_watch_seconds.toFixed(2) : "N/A"}
                        </td>
                        <td className="px-4 py-2.5 text-right font-mono-num text-xs font-semibold text-[#047857]">
                          {formatPct(row.avg_coverage_pct)}
                        </td>
                        <td className="px-4 py-2.5 text-right font-mono-num text-xs">
                          {formatPct(row.max_coverage_pct)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>

            {/* Timeline Segment Replay Distribution */}
            <Card>
              <CardHeader className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <CardTitle>Phân đoạn Timeline được xem lại nhiều nhất</CardTitle>
                  <p className="mt-0.5 text-xs text-[#64748B]">
                    Mỗi cột biểu thị số lượt phát qua phân đoạn 10% thời lượng của bài giảng.
                  </p>
                </div>
                <div className="flex w-full flex-wrap items-center gap-2 sm:w-auto">
                  {peakSegmentIdx >= 0 ? (
                    <Badge variant="navy" className="font-mono-num">
                      Đoạn xem nhiều nhất: {peakSegmentIdx * 10}–{(peakSegmentIdx + 1) * 10}%
                    </Badge>
                  ) : null}
                  <Select
                    aria-label="Chọn bài giảng video"
                    value={selectedLessonId}
                    onChange={(e) => setSelectedLessonId(e.target.value)}
                    className="w-full sm:w-auto"
                  >
                    {lessons.map((l) => (
                      <option key={l.lesson_id} value={l.lesson_id}>
                        {l.course_id} · {l.lesson_id}
                      </option>
                    ))}
                  </Select>
                </div>
              </CardHeader>
              <CardContent>
                {activeSegments.length === 0 ? (
                  <EmptyState
                    title="Chưa có dữ liệu phân đoạn"
                    description="Bài giảng này chưa có dữ liệu segment timeline."
                  />
                ) : (
                  <div className="h-72 w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={activeSegments} margin={{ top: 10, right: 16, left: 0, bottom: 0 }}>
                        <CartesianGrid stroke="#E2E8F0" strokeDasharray="4 4" vertical={false} />
                        <XAxis dataKey="range_label" tick={{ fontSize: 11, fill: "#64748B" }} />
                        <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: "#64748B" }} />
                        <Tooltip
                          contentStyle={{
                            backgroundColor: "#FFFFFF",
                            borderColor: "#E2E8F0",
                            borderRadius: "6px",
                            fontSize: "12px",
                          }}
                        />
                        <Bar dataKey="segment_hits" name="Lượt xem qua phân đoạn" radius={[4, 4, 0, 0]}>
                          {activeSegments.map((seg) => (
                            <Cell
                              key={seg.segment_index}
                              fill={seg.segment_index === peakSegmentIdx ? "#1E3A8A" : "#CBD5E1"}
                            />
                          ))}
                        </Bar>
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                )}
              </CardContent>
            </Card>
          </>
        )}
      </div>
    </AnalyticsShell>
  );
}
