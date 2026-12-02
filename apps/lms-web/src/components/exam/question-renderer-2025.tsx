"use client";

import React from "react";
import { CheckCircle2, XCircle } from "lucide-react";
import { cn } from "@/lib/utils";
import type { Question2025Item } from "@/types/lms";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";

export interface QuestionReviewState {
  is_correct: boolean;
  score?: number;
  max_score?: number;
  correct_answer?: unknown;
  explanation?: string;
}

const FORMAT_LABELS: Record<string, string> = {
  multiple_choice: "Phần I · Trắc nghiệm 4 chọn 1",
  true_false_4: "Phần II · Đúng/Sai 4 ý",
  short_answer: "Phần III · Trả lời ngắn",
};

const DIFF_LABELS: Record<string, string> = {
  recognition: "Nhận biết",
  comprehension: "Thông hiểu",
  application: "Vận dụng",
  high_application: "Vận dụng cao",
};

export function QuestionRenderer2025({
  question,
  questionNumber,
  value,
  onChange,
  disabled = false,
  review = null,
}: {
  question: Question2025Item;
  questionNumber?: number;
  value: unknown;
  onChange: (nextValue: unknown) => void;
  disabled?: boolean;
  review?: QuestionReviewState | null;
}) {
  const tfVal =
    typeof value === "object" && value !== null && !Array.isArray(value)
      ? (value as Record<string, boolean>)
      : {};
  const saText = typeof value === "string" ? value : "";
  const mcSelected = typeof value === "string" ? value : "";

  const expectedMap =
    review && typeof review.correct_answer === "object" && review.correct_answer !== null
      ? (review.correct_answer as Record<string, boolean>)
      : null;

  return (
    <div className="space-y-3 rounded-md border border-[#E2E8F0] bg-[#FFFFFF] p-4">
      {/* Header Metadata */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#E2E8F0] pb-2.5">
        <div className="flex flex-wrap items-center gap-2">
          {questionNumber !== undefined ? (
            <span className="font-mono-num text-xs font-semibold text-[#1E3A8A]">
              Câu {questionNumber}
            </span>
          ) : null}
          <Badge variant="navy">{FORMAT_LABELS[question.question_format] ?? question.question_format}</Badge>
          {question.difficulty ? (
            <Badge variant="neutral">{DIFF_LABELS[question.difficulty] ?? question.difficulty}</Badge>
          ) : null}
          {question.track_tag && question.track_tag !== "common" ? (
            <Badge variant="warning">
              {question.track_tag === "cs_track" ? "Phân ban KHMT" : "Phân ban Tin ứng dụng"}
            </Badge>
          ) : null}
        </div>
        {question.topic ? (
          <span className="text-xs text-[#64748B]">{question.topic}</span>
        ) : null}
      </div>

      {/* Stem */}
      <p className="text-sm font-medium leading-relaxed text-[#0F172A]">{question.stem}</p>

      {/* Format 1: 4-option multiple choice */}
      {question.question_format === "multiple_choice" ? (
        <div className="space-y-2">
          {(question.metadata.options ?? []).map((opt) => {
            const isChosen = mcSelected === opt.key;
            const isKeyCorrect = review && String(review.correct_answer ?? "").toUpperCase() === opt.key;
            const isWrongChosen = Boolean(review && isChosen && !isKeyCorrect);

            return (
              <button
                key={opt.key}
                type="button"
                disabled={disabled}
                onClick={() => onChange(opt.key)}
                className={cn(
                  "flex w-full items-center justify-between gap-3 rounded-md border px-3.5 py-2.5 text-left text-sm transition-colors",
                  isKeyCorrect
                    ? "border-[#047857] bg-[#ECFDF5] text-[#065F46]"
                    : isWrongChosen
                      ? "border-[#B91C1C] bg-[#FEF2F2] text-[#991B1B]"
                      : isChosen
                        ? "border-[#1E3A8A] bg-[#EFF6FF] text-[#0F172A]"
                        : "border-[#E2E8F0] bg-[#FFFFFF] text-[#0F172A] hover:bg-[#F8FAFC]",
                  disabled && "cursor-default"
                )}
              >
                <div className="flex items-start gap-2.5">
                  <span
                    className={cn(
                      "mt-0.5 inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-md border font-mono-num text-xs font-semibold",
                      isKeyCorrect
                        ? "border-[#047857] bg-[#047857] text-white"
                        : isChosen
                          ? "border-[#1E3A8A] bg-[#1E3A8A] text-white"
                          : "border-[#CBD5E1] bg-[#F8FAFC] text-[#475569]"
                    )}
                  >
                    {opt.key}
                  </span>
                  <span>{opt.text}</span>
                </div>
                {isKeyCorrect ? (
                  <CheckCircle2 className="h-4 w-4 shrink-0 text-[#047857]" strokeWidth={1.5} aria-hidden="true" />
                ) : isWrongChosen ? (
                  <XCircle className="h-4 w-4 shrink-0 text-[#B91C1C]" strokeWidth={1.5} aria-hidden="true" />
                ) : null}
              </button>
            );
          })}
        </div>
      ) : null}

      {/* Format 2: True/False 4 statements (a, b, c, d) */}
      {question.question_format === "true_false_4" ? (
        <div className="overflow-hidden rounded-md border border-[#E2E8F0]">
          <table className="w-full text-left text-xs sm:text-sm">
            <thead className="border-b border-[#E2E8F0] bg-[#F8FAFC] text-xs font-semibold text-[#475569]">
              <tr>
                <th className="px-3 py-2">Mệnh đề</th>
                <th className="w-20 px-2 py-2 text-center">Đúng</th>
                <th className="w-20 px-2 py-2 text-center">Sai</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#E2E8F0] bg-[#FFFFFF]">
              {(question.metadata.statements ?? []).map((stmt) => {
                const chosenBool = tfVal[stmt.key];
                const expectedBool = expectedMap ? expectedMap[stmt.key] : undefined;
                const rowOk =
                  expectedBool !== undefined && typeof chosenBool === "boolean" && chosenBool === expectedBool;
                const rowWrong =
                  expectedBool !== undefined && typeof chosenBool === "boolean" && chosenBool !== expectedBool;

                return (
                  <tr
                    key={stmt.key}
                    className={cn(
                      rowOk ? "bg-[#ECFDF5]" : rowWrong ? "bg-[#FEF2F2]" : "bg-[#FFFFFF]"
                    )}
                  >
                    <td className="px-3 py-2.5 text-[#0F172A]">
                      <span className="mr-1.5 font-mono-num font-semibold text-[#1E3A8A]">
                        {stmt.key})
                      </span>
                      <span>{stmt.text}</span>
                      {expectedBool !== undefined ? (
                        <span className="ml-2 font-mono-num text-[11px] font-semibold text-[#475569]">
                          [Đáp án: {expectedBool ? "Đúng" : "Sai"}]
                        </span>
                      ) : null}
                    </td>
                    <td className="px-2 py-2 text-center">
                      <button
                        type="button"
                        disabled={disabled}
                        onClick={() => onChange({ ...tfVal, [stmt.key]: true })}
                        className={cn(
                          "rounded-md border px-2.5 py-1 text-xs font-medium transition-colors",
                          chosenBool === true
                            ? "border-[#1E3A8A] bg-[#1E3A8A] text-white"
                            : "border-[#E2E8F0] bg-[#FFFFFF] text-[#475569] hover:bg-[#F8FAFC]"
                        )}
                      >
                        Đúng
                      </button>
                    </td>
                    <td className="px-2 py-2 text-center">
                      <button
                        type="button"
                        disabled={disabled}
                        onClick={() => onChange({ ...tfVal, [stmt.key]: false })}
                        className={cn(
                          "rounded-md border px-2.5 py-1 text-xs font-medium transition-colors",
                          chosenBool === false
                            ? "border-[#1E3A8A] bg-[#1E3A8A] text-white"
                            : "border-[#E2E8F0] bg-[#FFFFFF] text-[#475569] hover:bg-[#F8FAFC]"
                        )}
                      >
                        Sai
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      ) : null}

      {/* Format 3: Short answer (max 4 OMR characters) */}
      {question.question_format === "short_answer" ? (
        <div className="space-y-2 rounded-md border border-[#E2E8F0] bg-[#FAFAFA] p-3">
          <div className="flex flex-wrap items-center gap-3">
            <div className="w-44">
              <label className="mb-1 block text-xs font-medium text-[#475569]">
                Nhập đáp án (tối đa 4 ký tự)
              </label>
              <Input
                type="text"
                maxLength={4}
                disabled={disabled}
                value={saText}
                placeholder={question.metadata.placeholder ?? "VD: 12,5"}
                onChange={(e) => onChange(e.target.value.slice(0, 4))}
                className="font-mono-num text-sm font-semibold tracking-wider"
              />
            </div>
            {question.metadata.unit ? (
              <span className="mt-5 text-xs font-medium text-[#475569]">
                Đơn vị: {question.metadata.unit}
              </span>
            ) : null}
            {/* 4-cell OMR visual preview */}
            <div className="mt-5 flex items-center gap-1" aria-label="Ô tô phiếu trả lời ngắn 4 ký tự">
              {[0, 1, 2, 3].map((slot) => (
                <span
                  key={slot}
                  className="inline-flex h-8 w-7 items-center justify-center rounded-md border border-[#CBD5E1] bg-[#FFFFFF] font-mono-num text-xs font-semibold text-[#0F172A]"
                >
                  {saText[slot] ?? ""}
                </span>
              ))}
            </div>
          </div>
          <p className="text-[11px] text-[#64748B]">
            Chỉ dùng chữ số (0–9), dấu âm (-) và dấu phẩy (,) hoặc dấu chấm (.).
          </p>
        </div>
      ) : null}

      {/* Instant Review / Explanation Banner */}
      {review ? (
        <div
          className={cn(
            "rounded-md border p-3 text-xs",
            review.is_correct
              ? "border-[#A7F3D0] bg-[#ECFDF5] text-[#065F46]"
              : "border-[#FECACA] bg-[#FEF2F2] text-[#991B1B]"
          )}
        >
          <div className="flex flex-wrap items-center justify-between gap-2 font-semibold">
            <span>
              {review.is_correct ? "Chính xác" : "Chưa chính xác hoàn toàn"}
              {review.score !== undefined && review.max_score !== undefined
                ? ` · +${review.score.toFixed(2)} / ${review.max_score.toFixed(2)} điểm`
                : ""}
            </span>
            {review.correct_answer !== undefined && question.question_format !== "true_false_4" ? (
              <span className="font-mono-num">
                Đáp án đúng: {String(review.correct_answer)}
              </span>
            ) : null}
          </div>
          {review.explanation ? (
            <p className="mt-1.5 leading-relaxed text-[#0F172A]">
              <span className="font-semibold">Lời giải: </span>
              {review.explanation}
            </p>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}
