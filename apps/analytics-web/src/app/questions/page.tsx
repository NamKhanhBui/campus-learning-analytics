"use client";

import React, { useEffect, useState } from "react";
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
  Skeleton,
} from "@/components/ui/primitives";

interface QuestionStatRow {
  question_id: string;
  quiz_id: string;
  lesson_id: string;
  course_id: string;
  version_id: string;
  total_attempts: number;
  distinct_students: number;
  wrong_answers: number;
  error_rate_pct: number | null;
  is_small_sample: boolean;
}

export default function QuestionsAnalyticsPage() {
  const [items, setItems] = useState<QuestionStatRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setLoading(true);
    analyticsFetch<{ items: QuestionStatRow[] }>("/questions/statistics")
      .then((res) => {
        setItems(res.items);
        setError(null);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Không tải được thống kê câu hỏi"))
      .finally(() => setLoading(false));
  }, []);

  return (
    <AnalyticsShell title="Đánh giá & Ngân hàng câu hỏi">
      <div className="mx-auto max-w-7xl space-y-6">
        <PageHeader
          title="Đánh giá & Ngân hàng câu hỏi"
          description="Xếp hạng câu hỏi theo tỷ lệ trả lời sai, luôn đi kèm tổng lượt trả lời và số học sinh trả lời để tránh kết luận sai khi cỡ mẫu nhỏ."
        />

        {error ? (
          <div role="alert" className="rounded-md border border-[#FECACA] bg-[#FEF2F2] px-4 py-3 text-xs text-[#B91C1C]">
            {error}
          </div>
        ) : null}

        {loading ? (
          <Card>
            <CardContent className="space-y-2">
              {Array.from({ length: 6 }).map((_, idx) => (
                <Skeleton key={idx} className="h-10 w-full" />
              ))}
            </CardContent>
          </Card>
        ) : items.length === 0 ? (
          <EmptyState title="Chưa có dữ liệu câu hỏi" description="Chưa có câu hỏi nào trong ngân hàng đề." />
        ) : (
          <Card>
            <CardHeader className="flex flex-row items-center justify-between">
              <CardTitle>Bảng xếp hạng Tỷ lệ trả lời sai theo Câu hỏi</CardTitle>
              <span className="font-mono-num text-xs text-[#64748B]">{items.length} câu hỏi</span>
            </CardHeader>
            <div className="overflow-x-auto overscroll-x-contain">
              <table className="w-full border-collapse text-left text-sm">
                <thead className="border-b border-[#E2E8F0] bg-[#F8FAFC] text-xs font-semibold text-[#475569]">
                  <tr>
                    <th scope="col" className="whitespace-nowrap px-4 py-2.5">Mã câu hỏi</th>
                    <th scope="col" className="whitespace-nowrap px-4 py-2.5">Môn học</th>
                    <th scope="col" className="whitespace-nowrap px-4 py-2.5">Bài kiểm tra</th>
                    <th scope="col" className="whitespace-nowrap px-4 py-2.5 text-right">Tổng lượt trả lời</th>
                    <th scope="col" className="whitespace-nowrap px-4 py-2.5 text-right">Số học sinh trả lời</th>
                    <th scope="col" className="whitespace-nowrap px-4 py-2.5 text-right">Lượt sai</th>
                    <th scope="col" className="whitespace-nowrap px-4 py-2.5 text-right">Tỷ lệ sai (%)</th>
                    <th scope="col" className="whitespace-nowrap px-4 py-2.5">Đánh giá mẫu</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#E2E8F0]">
                  {items.map((row) => (
                    <tr key={row.question_id} className="transition-colors hover:bg-[#F8FAFC]">
                      <td className="px-4 py-2.5 font-mono-num text-xs font-semibold text-[#1E3A8A]">
                        {row.question_id}
                      </td>
                      <td className="px-4 py-2.5 font-mono-num text-xs">{row.course_id}</td>
                      <td className="px-4 py-2.5 font-mono-num text-xs text-[#475569]">{row.quiz_id}</td>
                      <td className="px-4 py-2.5 text-right font-mono-num text-xs font-semibold text-[#0F172A]">
                        {formatNumber(row.total_attempts)}
                      </td>
                      <td className="px-4 py-2.5 text-right font-mono-num text-xs font-semibold text-[#0F172A]">
                        {formatNumber(row.distinct_students)}
                      </td>
                      <td className="px-4 py-2.5 text-right font-mono-num text-xs text-[#475569]">
                        {formatNumber(row.wrong_answers)}
                      </td>
                      <td className="px-4 py-2.5 text-right font-mono-num text-xs font-semibold text-[#B91C1C]">
                        {formatPct(row.error_rate_pct)}
                      </td>
                      <td className="px-4 py-2.5">
                        {row.is_small_sample ? (
                          <Badge variant="warning">Cỡ mẫu nhỏ</Badge>
                        ) : (
                          <Badge variant="success">Đủ tin cậy</Badge>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        )}
      </div>
    </AnalyticsShell>
  );
}
