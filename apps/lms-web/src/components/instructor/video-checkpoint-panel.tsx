"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Plus, Trash2 } from "lucide-react";
import { apiFetch } from "@/lib/api-client";
import { formatDurationSeconds } from "@/lib/utils";
import type { VideoCheckpointItem } from "@/types/lms";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/input";

interface BankQuestionOptionItem {
  question_id: string;
  question_format: string;
  topic: string;
  stem: string;
}

interface VideoCheckpointPanelProps {
  courseId: string;
  videoId: string;
  lessonTitle: string;
  durationSeconds: number;
  onUpdated: () => void;
}

export function VideoCheckpointPanel({
  courseId,
  videoId,
  lessonTitle,
  durationSeconds,
  onUpdated,
}: VideoCheckpointPanelProps) {
  const [checkpoints, setCheckpoints] = useState<VideoCheckpointItem[]>([]);
  const [bankQuestions, setBankQuestions] = useState<BankQuestionOptionItem[]>([]);
  const [selectedQuestionId, setSelectedQuestionId] = useState<string>("");
  const [triggerSeconds, setTriggerSeconds] = useState<number>(30);
  const [isRequired, setIsRequired] = useState<boolean>(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    try {
      const [cps, bank] = await Promise.all([
        apiFetch<VideoCheckpointItem[]>(`/video-checkpoints/by-video/${encodeURIComponent(videoId)}`),
        apiFetch<{ total: number; items: BankQuestionOptionItem[] }>(
          `/question-bank?course_id=${encodeURIComponent(courseId)}&limit=100`
        ),
      ]);
      setCheckpoints(cps);
      setBankQuestions(bank.items);
      if (bank.items.length > 0 && !selectedQuestionId) {
        setSelectedQuestionId(bank.items[0].question_id);
      }
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không tải được mốc bài tập video");
    }
  }, [courseId, videoId, selectedQuestionId]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  async function handleAddCheckpoint(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedQuestionId) return;
    setSaving(true);
    setError(null);
    try {
      await apiFetch(`/video-checkpoints/by-video/${encodeURIComponent(videoId)}`, {
        method: "POST",
        body: JSON.stringify({
          question_id: selectedQuestionId,
          trigger_seconds: triggerSeconds,
          is_required: isRequired,
          retry_allowed: true,
          order_index: checkpoints.length + 1,
        }),
      });
      await loadData();
      onUpdated();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thêm được điểm dừng tương tác");
    } finally {
      setSaving(false);
    }
  }

  async function handleDelete(checkpointId: string) {
    await apiFetch(`/video-checkpoints/${encodeURIComponent(checkpointId)}`, {
      method: "DELETE",
    });
    await loadData();
    onUpdated();
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Bài tập Tương tác trong Video</CardTitle>
        <p className="font-mono-num text-xs text-[#64748B]">
          {videoId} · {lessonTitle} · Thời lượng {formatDurationSeconds(durationSeconds)}
        </p>
      </CardHeader>
      <CardContent className="space-y-4">
        {error ? (
          <div className="rounded-md border border-[#FECACA] bg-[#FEF2F2] px-3 py-2 text-xs text-[#B91C1C]">
            {error}
          </div>
        ) : null}

        <div className="space-y-2">
          {checkpoints.length === 0 ? (
            <p className="rounded-md border border-[#E2E8F0] bg-[#FAFAFA] p-3 text-xs text-[#64748B]">
              Chưa có mốc bài tập tương tác nào trên video này.
            </p>
          ) : (
            checkpoints.map((cp) => (
              <div
                key={cp.checkpoint_id}
                className="flex items-start justify-between gap-2 rounded-md border border-[#E2E8F0] bg-[#FAFAFA] p-3 text-xs"
              >
                <div className="min-w-0 flex-1 space-y-1">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <Badge variant="navy" className="font-mono-num">
                      {formatDurationSeconds(cp.trigger_seconds)}
                    </Badge>
                    <Badge variant={cp.is_required ? "warning" : "neutral"}>
                      {cp.is_required ? "Bắt buộc" : "Tự chọn"}
                    </Badge>
                    <span className="font-mono-num text-[11px] text-[#64748B]">{cp.question_id}</span>
                  </div>
                  <p className="line-clamp-2 text-[#0F172A]">{cp.question.stem}</p>
                </div>
                <button
                  type="button"
                  aria-label="Xóa điểm dừng"
                  onClick={() => handleDelete(cp.checkpoint_id)}
                  className="rounded-md border border-[#E2E8F0] bg-[#FFFFFF] p-1.5 text-[#B91C1C] hover:bg-[#FEF2F2]"
                >
                  <Trash2 className="h-3.5 w-3.5" strokeWidth={1.5} />
                </button>
              </div>
            ))
          )}
        </div>

        <form onSubmit={handleAddCheckpoint} className="space-y-3 border-t border-[#E2E8F0] pt-4">
          <p className="text-xs font-semibold text-[#0F172A]">Gắn điểm dừng mới</p>
          <div>
            <label className="mb-1 block text-xs text-[#475569]">Câu hỏi từ ngân hàng môn {courseId}</label>
            <Select
              value={selectedQuestionId}
              onChange={(e) => setSelectedQuestionId(e.target.value)}
            >
              {bankQuestions.length === 0 ? (
                <option value="">Chưa có câu hỏi ngân hàng cho môn này</option>
              ) : (
                bankQuestions.map((q) => (
                  <option key={q.question_id} value={q.question_id}>
                    [{q.question_format}] {q.stem.slice(0, 75)}
                  </option>
                ))
              )}
            </Select>
          </div>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs text-[#475569]">
                Mốc giây tạm dừng (1 – {Math.max(1, durationSeconds - 1)}s)
              </label>
              <Input
                type="number"
                min={1}
                max={Math.max(1, durationSeconds - 1)}
                value={triggerSeconds}
                onChange={(e) => setTriggerSeconds(Number(e.target.value))}
                className="font-mono-num"
              />
            </div>
            <label className="mt-1 flex items-center gap-2 text-xs text-[#0F172A] sm:mt-5">
              <input
                type="checkbox"
                checked={isRequired}
                onChange={(e) => setIsRequired(e.target.checked)}
                className="accent-[#1E3A8A]"
              />
              <span>Bắt buộc trả lời trước khi xem tiếp</span>
            </label>
          </div>
          <Button type="submit" size="sm" disabled={saving || !selectedQuestionId}>
            <Plus className="h-3.5 w-3.5" strokeWidth={1.5} aria-hidden="true" />
            <span>{saving ? "Đang lưu..." : "Thêm mốc bài tập"}</span>
          </Button>
        </form>
      </CardContent>
    </Card>
  );
}
