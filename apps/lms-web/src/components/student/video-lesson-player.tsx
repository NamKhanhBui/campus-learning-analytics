"use client";

import React, { useEffect, useRef, useState } from "react";
import { CheckCircle2, HelpCircle, Pause, Play, RotateCcw } from "lucide-react";
import { apiFetch } from "@/lib/api-client";
import { cn, formatDurationSeconds } from "@/lib/utils";
import {
  generateUuidV4,
  trackLessonCompleted,
  trackVideoProgress,
  type TelemetryContext,
} from "@/lib/telemetry-sdk";
import type { VideoCheckpointItem } from "@/types/lms";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  QuestionRenderer2025,
  type QuestionReviewState,
} from "@/components/exam/question-renderer-2025";

interface VideoLessonPlayerProps {
  ctx: TelemetryContext;
  videoId: string;
  durationSeconds: number;
  streamUrl: string;
  initialWatchSeconds: number;
  isCompleted: boolean;
  checkpoints?: VideoCheckpointItem[];
  onLessonCompleted: () => void;
}

export function VideoLessonPlayer({
  ctx,
  videoId,
  durationSeconds,
  streamUrl,
  initialWatchSeconds,
  isCompleted,
  checkpoints = [],
  onLessonCompleted,
}: VideoLessonPlayerProps) {
  const storageKey = `cla_video_pos_${ctx.enrollmentId}_${ctx.lessonId}`;
  const sessionIdRef = useRef<string>(`sess-${generateUuidV4().slice(0, 8)}`);
  const [playing, setPlaying] = useState(false);
  const [position, setPosition] = useState<number>(() => {
    if (typeof window !== "undefined") {
      const saved = Number(window.localStorage.getItem(storageKey));
      if (!Number.isNaN(saved) && saved >= 0 && saved <= durationSeconds) {
        return saved;
      }
    }
    return Math.min(durationSeconds, initialWatchSeconds);
  });
  const [lastSyncedPos, setLastSyncedPos] = useState<number>(position);
  const [syncMessage, setSyncMessage] = useState<string>("");
  const lastReportRef = useRef<number>(position);

  // Prep-style interactive checkpoints state
  const [cpList, setCpList] = useState<VideoCheckpointItem[]>(checkpoints);
  const [activeCheckpointId, setActiveCheckpointId] = useState<string | null>(null);
  const [cpAnswer, setCpAnswer] = useState<unknown>(undefined);
  const [cpError, setCpError] = useState<string | null>(null);
  const [submittingCp, setSubmittingCp] = useState(false);
  const dismissedOptionalRef = useRef<Set<string>>(new Set());

  useEffect(() => {
    setCpList(checkpoints);
  }, [checkpoints]);

  useEffect(() => {
    lastReportRef.current = position;
    setLastSyncedPos(position);
    if (typeof window !== "undefined") {
      const saved = Number(window.localStorage.getItem(storageKey));
      const nextPos = !Number.isNaN(saved) && saved >= 0 && saved <= durationSeconds ? saved : 0;
      setPosition(nextPos);
      lastReportRef.current = nextPos;
      setLastSyncedPos(nextPos);
    }
    setPlaying(false);
    setSyncMessage("");
    setActiveCheckpointId(null);
    setCpAnswer(undefined);
    setCpError(null);
    dismissedOptionalRef.current.clear();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ctx.lessonId, storageKey, durationSeconds]);

  // Persist last watched position locally
  useEffect(() => {
    if (typeof window !== "undefined") {
      window.localStorage.setItem(storageKey, String(Math.floor(position)));
    }
  }, [position, storageKey]);

  // Simulate playback clock when playing (1s tick)
  useEffect(() => {
    if (!playing || activeCheckpointId) return;
    const tick = window.setInterval(() => {
      setPosition((prev) => {
        const next = Math.min(durationSeconds, prev + 1);
        if (next >= durationSeconds) {
          setPlaying(false);
        }
        return next;
      });
    }, 1000);

    return () => window.clearInterval(tick);
  }, [playing, durationSeconds, activeCheckpointId]);

  // Detect reaching an uncompleted interactive checkpoint during playback
  useEffect(() => {
    if (!playing || activeCheckpointId) return;
    const pendingCp = cpList.find(
      (cp) =>
        !cp.completed &&
        position >= cp.trigger_seconds &&
        !dismissedOptionalRef.current.has(cp.checkpoint_id)
    );
    if (pendingCp) {
      setPlaying(false);
      if (position > lastReportRef.current) {
        const fromPos = lastReportRef.current;
        const played = position - fromPos;
        lastReportRef.current = position;
        setLastSyncedPos(position);
        void sendProgress(fromPos, position, played);
      }
      setActiveCheckpointId(pendingCp.checkpoint_id);
      setCpAnswer(pendingCp.last_answer ?? undefined);
      setCpError(null);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [playing, position, cpList, activeCheckpointId]);

  useEffect(() => {
    if (!playing) return;
    const heartbeat = window.setInterval(() => {
      const fromPos = lastReportRef.current;
      const toPos = position;
      if (toPos > fromPos) {
        const played = toPos - fromPos;
        lastReportRef.current = toPos;
        setLastSyncedPos(toPos);
        void sendProgress(fromPos, toPos, played);
      }
    }, 5000);

    return () => window.clearInterval(heartbeat);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [playing, position]);

  async function sendProgress(fromSec: number, toSec: number, playedSec: number) {
    if (toSec <= fromSec || playedSec <= 0) return;
    try {
      const res = await trackVideoProgress(ctx, {
        videoId,
        sessionId: sessionIdRef.current,
        positionFromSeconds: fromSec,
        positionToSeconds: toSec,
        playedSeconds: playedSec,
      });
      setSyncMessage(
        res.synced
          ? `Đã ghi nhận tiến độ đến ${formatDurationSeconds(toSec)}`
          : `Đã lưu ngoại tuyến đến ${formatDurationSeconds(toSec)}`
      );
    } catch {
      setSyncMessage("Chưa thể ghi nhận tiến độ");
    }
  }

  function openCheckpoint(cp: VideoCheckpointItem) {
    setPlaying(false);
    setActiveCheckpointId(cp.checkpoint_id);
    setCpAnswer(cp.last_answer ?? undefined);
    setCpError(null);
  }

  function handleTogglePlay() {
    if (activeCheckpointId) return;
    if (playing) {
      setPlaying(false);
      if (position > lastReportRef.current) {
        const fromPos = lastReportRef.current;
        const played = position - fromPos;
        lastReportRef.current = position;
        setLastSyncedPos(position);
        void sendProgress(fromPos, position, played);
      }
    } else {
      const nextBlocked = cpList.find(
        (cp) => cp.is_required && !cp.completed && position >= cp.trigger_seconds
      );
      if (nextBlocked) {
        openCheckpoint(nextBlocked);
        setSyncMessage(`Cần hoàn thành bài tập tại ${formatDurationSeconds(nextBlocked.trigger_seconds)} để xem tiếp.`);
        return;
      }
      if (position >= durationSeconds) {
        setPosition(0);
        lastReportRef.current = 0;
      }
      setPlaying(true);
    }
  }

  function handleSeek(nextPos: number) {
    let clamped = Math.max(0, Math.min(durationSeconds, nextPos));
    if (clamped > position) {
      const blockingCp = cpList.find(
        (cp) =>
          cp.is_required &&
          !cp.completed &&
          cp.trigger_seconds <= clamped &&
          cp.trigger_seconds >= position
      );
      if (blockingCp) {
        clamped = blockingCp.trigger_seconds;
        setPosition(clamped);
        lastReportRef.current = clamped;
        setLastSyncedPos(clamped);
        openCheckpoint(blockingCp);
        setSyncMessage(`Tạm dừng tại mốc bắt buộc ${formatDurationSeconds(blockingCp.trigger_seconds)}`);
        return;
      }
    }
    setPosition(clamped);
    lastReportRef.current = clamped;
    setLastSyncedPos(clamped);
  }

  async function handleSubmitCheckpoint() {
    const activeCp = cpList.find((c) => c.checkpoint_id === activeCheckpointId);
    if (!activeCp) return;
    setSubmittingCp(true);
    setCpError(null);
    try {
      const res = await apiFetch<{
        checkpoint_id: string;
        is_correct: boolean;
        score_awarded: number;
        max_score: number;
        correct_answer: unknown;
        explanation: string;
        retry_allowed: boolean;
        attempts_count: number;
        can_resume: boolean;
      }>(`/video-checkpoints/${encodeURIComponent(activeCp.checkpoint_id)}/attempt`, {
        method: "POST",
        body: JSON.stringify({ answer: cpAnswer ?? null }),
      });

      setCpList((prev) =>
        prev.map((item) =>
          item.checkpoint_id === activeCp.checkpoint_id
            ? {
                ...item,
                completed: true,
                last_is_correct: res.is_correct,
                attempts_count: res.attempts_count,
                last_answer: cpAnswer,
                review: {
                  is_correct: res.is_correct,
                  score_awarded: res.score_awarded,
                  correct_answer: res.correct_answer,
                  explanation: res.explanation,
                },
              }
            : item
        )
      );
    } catch (err) {
      setCpError(err instanceof Error ? err.message : "Không thể nộp câu trả lời");
    } finally {
      setSubmittingCp(false);
    }
  }

  function handleResumeAfterCheckpoint() {
    setActiveCheckpointId(null);
    setCpError(null);
    setPlaying(true);
  }

  function handleSkipOptionalCheckpoint(checkpointId: string) {
    dismissedOptionalRef.current.add(checkpointId);
    setActiveCheckpointId(null);
    setPlaying(true);
  }

  async function handleCompleteVideo() {
    const uncompletedReq = cpList.find((cp) => cp.is_required && !cp.completed);
    if (uncompletedReq) {
      handleSeek(uncompletedReq.trigger_seconds);
      openCheckpoint(uncompletedReq);
      setSyncMessage("Vui lòng hoàn thành các mốc bài tập tương tác bắt buộc trước khi xác nhận hoàn thành.");
      return;
    }

    if (position > lastReportRef.current) {
      const fromPos = lastReportRef.current;
      await sendProgress(fromPos, position, position - fromPos);
      lastReportRef.current = position;
    }
    await trackLessonCompleted(ctx, "video_finished");
    onLessonCompleted();
  }

  const activeCp = cpList.find((c) => c.checkpoint_id === activeCheckpointId) ?? null;
  const activeReview: QuestionReviewState | null = activeCp?.review
    ? {
        is_correct: activeCp.review.is_correct,
        score: activeCp.review.score_awarded,
        max_score: 1.0,
        correct_answer: activeCp.review.correct_answer,
        explanation: activeCp.review.explanation,
      }
    : null;
  const completedCpCount = cpList.filter((c) => c.completed).length;

  return (
    <div className="space-y-4">
      {/* 16:9 Clean Video Viewport */}
      <div className="overflow-hidden rounded-md border border-[#E2E8F0] bg-[#0F172A]">
        <div className="relative flex aspect-video w-full flex-col items-center justify-center px-4 text-center text-white sm:px-6">
          <p className="max-w-full break-all font-mono-num text-[11px] text-[#94A3B8] sm:text-xs">
            {videoId} · {streamUrl}
          </p>
          <p className="mt-2 font-mono-num text-xl font-semibold tracking-tight sm:text-2xl">
            {formatDurationSeconds(position)} / {formatDurationSeconds(durationSeconds)}
          </p>
          <p className="mt-1 text-xs text-[#CBD5E1]">
            {activeCp
              ? `Đang tạm dừng cho Bài tập tương tác (${formatDurationSeconds(activeCp.trigger_seconds)})`
              : playing
                ? "Đang phát bài giảng · Heartbeat 5s tự động"
                : "Tạm dừng · Đã ghi nhớ vị trí xem"}
          </p>
        </div>

        {/* Scrubber & Controls Bar */}
        <div className="border-t border-[#E2E8F0] bg-[#FFFFFF] px-4 py-3 text-[#0F172A]">
          <div className="relative mb-3 pt-1">
            <input
              type="range"
              aria-label="Thanh tua thời gian video"
              min={0}
              max={durationSeconds}
              value={position}
              onChange={(e) => handleSeek(Number(e.target.value))}
              className="h-1.5 w-full cursor-pointer accent-[#1E3A8A]"
            />
            {/* Interactive Checkpoint Timeline Markers */}
            {cpList.length > 0 && durationSeconds > 0 ? (
              <div className="pointer-events-none relative -mt-2.5 h-3 w-full">
                {cpList.map((cp) => {
                  const pct = Math.max(1, Math.min(99, (cp.trigger_seconds / durationSeconds) * 100));
                  return (
                    <button
                      key={cp.checkpoint_id}
                      type="button"
                      aria-label={`Bài tập tương tác lúc ${formatDurationSeconds(cp.trigger_seconds)}`}
                      title={`Bài tập lúc ${formatDurationSeconds(cp.trigger_seconds)}`}
                      onClick={() => {
                        setPosition(cp.trigger_seconds);
                        openCheckpoint(cp);
                      }}
                      style={{ left: `${pct}%` }}
                      className={cn(
                        "pointer-events-auto absolute top-0 h-3 w-3 -translate-x-1/2 rounded-full border-2 border-[#FFFFFF]",
                        cp.completed ? "bg-[#047857]" : "bg-[#1E3A8A]"
                      )}
                    />
                  );
                })}
              </div>
            ) : null}
          </div>

          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-2">
              <Button type="button" size="sm" disabled={Boolean(activeCp)} onClick={handleTogglePlay}>
                {playing ? (
                  <>
                    <Pause className="h-3.5 w-3.5" strokeWidth={1.5} aria-hidden="true" />
                    <span>Tạm dừng</span>
                  </>
                ) : (
                  <>
                    <Play className="h-3.5 w-3.5" strokeWidth={1.5} aria-hidden="true" />
                    <span>Phát bài giảng</span>
                  </>
                )}
              </Button>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => handleSeek(Math.max(0, position - 15))}
              >
                <RotateCcw className="h-3.5 w-3.5" strokeWidth={1.5} aria-hidden="true" />
                <span className="font-mono-num">-15s</span>
              </Button>
              <span className="font-mono-num text-xs text-[#64748B]">
                Đã đồng bộ: {formatDurationSeconds(lastSyncedPos)}
              </span>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              {cpList.length > 0 ? (
                <Badge variant={completedCpCount === cpList.length ? "success" : "navy"} className="font-mono-num">
                  Điểm dừng: {completedCpCount}/{cpList.length}
                </Badge>
              ) : null}
              {syncMessage ? <span className="text-xs text-[#475569]">{syncMessage}</span> : null}
              {isCompleted ? (
                <Badge variant="success">
                  <CheckCircle2 className="h-3 w-3" strokeWidth={1.5} aria-hidden="true" />
                  <span>Đã hoàn thành</span>
                </Badge>
              ) : (
                <Button type="button" variant="outline" size="sm" onClick={handleCompleteVideo}>
                  <CheckCircle2 className="h-3.5 w-3.5" strokeWidth={1.5} aria-hidden="true" />
                  <span>Đánh dấu hoàn thành</span>
                </Button>
              )}
            </div>
          </div>

          {/* Checkpoint Pills Strip */}
          {cpList.length > 0 ? (
            <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-[#E2E8F0] pt-2.5 text-xs">
              <span className="font-medium text-[#475569]">Bài tập tương tác:</span>
              {cpList.map((cp, idx) => (
                <button
                  key={cp.checkpoint_id}
                  type="button"
                  onClick={() => {
                    setPosition(cp.trigger_seconds);
                    openCheckpoint(cp);
                  }}
                  className={cn(
                    "inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 font-mono-num text-xs transition-colors",
                    activeCheckpointId === cp.checkpoint_id
                      ? "border-[#1E3A8A] bg-[#EFF6FF] font-semibold text-[#1E3A8A]"
                      : cp.completed
                        ? "border-[#A7F3D0] bg-[#ECFDF5] text-[#047857]"
                        : "border-[#E2E8F0] bg-[#FAFAFA] text-[#475569] hover:bg-[#F1F5F9]"
                  )}
                >
                  <HelpCircle className="h-3 w-3" strokeWidth={1.5} aria-hidden="true" />
                  <span>
                    #{idx + 1} ({formatDurationSeconds(cp.trigger_seconds)})
                  </span>
                </button>
              ))}
            </div>
          ) : null}
        </div>
      </div>

      {/* Prep-Style Active Checkpoint Inline Workspace */}
      {activeCp ? (
        <div className="space-y-3 rounded-md border border-[#1E3A8A] bg-[#FFFFFF] p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-2">
              <Badge variant="navy" className="font-mono-num">
                Bài tập tương tác tại {formatDurationSeconds(activeCp.trigger_seconds)}
              </Badge>
              <Badge variant={activeCp.is_required ? "warning" : "neutral"}>
                {activeCp.is_required ? "Bắt buộc trả lời" : "Tự chọn"}
              </Badge>
            </div>
            {activeCp.attempts_count > 0 ? (
              <span className="font-mono-num text-xs text-[#64748B]">
                Số lần thử: {activeCp.attempts_count}
              </span>
            ) : null}
          </div>

          <QuestionRenderer2025
            question={activeCp.question}
            value={cpAnswer}
            onChange={setCpAnswer}
            disabled={submittingCp}
            review={activeReview}
          />

          {cpError ? (
            <p className="rounded-md border border-[#FECACA] bg-[#FEF2F2] px-3 py-2 text-xs text-[#B91C1C]">
              {cpError}
            </p>
          ) : null}

          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-2">
              {!activeCp.is_required && !activeCp.completed ? (
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  onClick={() => handleSkipOptionalCheckpoint(activeCp.checkpoint_id)}
                >
                  Bỏ qua mốc này
                </Button>
              ) : null}
            </div>
            <div className="flex flex-wrap items-center gap-2">
              {(!activeCp.completed || activeCp.retry_allowed) ? (
                <Button
                  type="button"
                  variant={activeCp.completed ? "outline" : "primary"}
                  size="sm"
                  disabled={submittingCp}
                  onClick={handleSubmitCheckpoint}
                >
                  {submittingCp
                    ? "Đang kiểm tra..."
                    : activeCp.completed
                      ? "Thử lại đáp án"
                      : "Kiểm tra đáp án"}
                </Button>
              ) : null}
              {activeCp.completed ? (
                <Button type="button" size="sm" onClick={handleResumeAfterCheckpoint}>
                  <Play className="h-3.5 w-3.5" strokeWidth={1.5} aria-hidden="true" />
                  <span>Tiếp tục xem video</span>
                </Button>
              ) : null}
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
