"use client";

import React, { useEffect, useState } from "react";
import { CheckCircle2, Plus } from "lucide-react";
import { apiFetch } from "@/lib/api-client";
import type { QuizTakeResponse } from "@/types/lms";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/input";

interface QuizAuthoringPanelProps {
  lessonId: string;
  lessonTitle: string;
  quizId: string | null;
  onQuizCreated: () => void;
}

export function QuizAuthoringPanel({
  lessonId,
  lessonTitle,
  quizId,
  onQuizCreated,
}: QuizAuthoringPanelProps) {
  const [quizData, setQuizData] = useState<QuizTakeResponse | null>(null);
  const [quizTitle, setQuizTitle] = useState(`Kiểm tra: ${lessonTitle}`);
  const [timeLimit, setTimeLimit] = useState(30);
  const [passPct, setPassPct] = useState(70);
  const [maxAttempts, setMaxAttempts] = useState(3);

  const [questionText, setQuestionText] = useState("");
  const [optA, setOptA] = useState("");
  const [optB, setOptB] = useState("");
  const [optC, setOptC] = useState("");
  const [optD, setOptD] = useState("");
  const [correctIndex, setCorrectIndex] = useState<number>(1);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setQuizTitle(`Kiểm tra: ${lessonTitle}`);
    if (!quizId) {
      setQuizData(null);
      return;
    }
    apiFetch<QuizTakeResponse>(`/portal/quizzes/${encodeURIComponent(quizId)}/take`)
      .then(setQuizData)
      .catch(() => setQuizData(null));
  }, [quizId, lessonTitle]);

  async function handleCreateQuiz(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    setError(null);
    const newId = `QZ-${lessonId}-${Date.now().toString(36).toUpperCase()}`;
    try {
      await apiFetch("/quizzes", {
        method: "POST",
        body: JSON.stringify({
          quiz_id: newId,
          lesson_id: lessonId,
          title: quizTitle.trim(),
          time_limit_minutes: Number(timeLimit),
          pass_percentage: Number(passPct),
          max_attempts: Number(maxAttempts),
        }),
      });
      onQuizCreated();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể tạo đề kiểm tra.");
    } finally {
      setSaving(false);
    }
  }

  async function handleAddQuestion(e: React.FormEvent) {
    e.preventDefault();
    if (!quizData) return;
    if (!questionText.trim() || !optA.trim() || !optB.trim() || !optC.trim() || !optD.trim()) {
      setError("Vui lòng nhập đầy đủ nội dung câu hỏi và 4 đáp án A, B, C, D.");
      return;
    }
    setSaving(true);
    setError(null);
    const nextOrder = quizData.questions.length + 1;
    const qId = `Q-${quizData.quiz_id}-${Date.now().toString(36).toUpperCase()}`;
    try {
      await apiFetch("/questions", {
        method: "POST",
        body: JSON.stringify({
          question_id: qId,
          quiz_id: quizData.quiz_id,
          content: questionText.trim(),
          question_type: "single_choice",
          order_index: nextOrder,
        }),
      });
      const opts = [optA, optB, optC, optD];
      for (let i = 0; i < opts.length; i++) {
        await apiFetch("/question-options", {
          method: "POST",
          body: JSON.stringify({
            option_id: `OPT-${qId}-${i + 1}`,
            question_id: qId,
            content: opts[i].trim(),
            is_correct: correctIndex === i + 1,
            order_index: i + 1,
          }),
        });
      }
      setQuestionText("");
      setOptA("");
      setOptB("");
      setOptC("");
      setOptD("");
      const updated = await apiFetch<QuizTakeResponse>(
        `/portal/quizzes/${encodeURIComponent(quizData.quiz_id)}/take`
      );
      setQuizData(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể thêm câu hỏi.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Soạn đề kiểm tra & Câu hỏi trắc nghiệm</CardTitle>
      </CardHeader>
      <CardContent className="space-y-4">
        {error ? (
          <div role="alert" className="rounded-md border border-[#FECACA] bg-[#FEF2F2] px-3 py-2 text-xs text-[#B91C1C]">
            {error}
          </div>
        ) : null}

        {!quizId ? (
          <form onSubmit={handleCreateQuiz} className="space-y-3">
            <div>
              <label className="mb-1 block text-xs font-medium text-[#0F172A]">Tiêu đề đề kiểm tra</label>
              <Input value={quizTitle} onChange={(e) => setQuizTitle(e.target.value)} required />
            </div>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              <div>
                <label className="mb-1 block text-xs font-medium text-[#0F172A]">Thời gian (phút)</label>
                <Input type="number" min={5} value={timeLimit} onChange={(e) => setTimeLimit(Number(e.target.value))} />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-[#0F172A]">Điểm đạt (%)</label>
                <Input type="number" min={0} max={100} value={passPct} onChange={(e) => setPassPct(Number(e.target.value))} />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-[#0F172A]">Lượt tối đa</label>
                <Input type="number" min={1} value={maxAttempts} onChange={(e) => setMaxAttempts(Number(e.target.value))} />
              </div>
            </div>
            <Button type="submit" size="sm" disabled={saving}>
              <Plus className="h-3.5 w-3.5" strokeWidth={1.5} aria-hidden="true" />
              <span>Khởi tạo đề kiểm tra</span>
            </Button>
          </form>
        ) : (
          <div className="space-y-5">
            {quizData ? (
              <div className="space-y-2">
                <div className="flex items-center justify-between text-xs">
                  <span className="font-semibold text-[#0F172A]">{quizData.title}</span>
                  <Badge variant="navy" className="font-mono-num">
                    {quizData.questions.length} câu hỏi
                  </Badge>
                </div>
                {quizData.questions.map((q, idx) => (
                  <div key={q.question_id} className="rounded-md border border-[#E2E8F0] bg-[#FAFAFA] p-3 text-xs">
                    <p className="font-semibold text-[#0F172A]">
                      <span className="font-mono-num text-[#1E3A8A]">Câu {idx + 1}:</span> {q.content}
                    </p>
                    <ul className="mt-1.5 space-y-1">
                      {q.options.map((o, oIdx) => (
                        <li key={o.option_id} className="flex items-center gap-1.5 text-[#475569]">
                          <span className="font-mono-num font-semibold">
                            {["A", "B", "C", "D"][oIdx] ?? oIdx + 1}.
                          </span>
                          <span>{o.content}</span>
                          {o.is_correct ? (
                            <CheckCircle2 className="h-3.5 w-3.5 text-[#047857]" strokeWidth={1.5} aria-hidden="true" />
                          ) : null}
                        </li>
                      ))}
                    </ul>
                  </div>
                ))}
              </div>
            ) : null}

            <form onSubmit={handleAddQuestion} className="space-y-3 border-t border-[#E2E8F0] pt-4">
              <p className="text-xs font-semibold text-[#0F172A]">Thêm câu hỏi trắc nghiệm mới</p>
              <div>
                <label className="mb-1 block text-xs text-[#475569]">Nội dung câu hỏi</label>
                <Input
                  placeholder="Nhập nội dung câu hỏi chuẩn GDPT 2018..."
                  value={questionText}
                  onChange={(e) => setQuestionText(e.target.value)}
                />
              </div>
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                <Input placeholder="Đáp án A" value={optA} onChange={(e) => setOptA(e.target.value)} />
                <Input placeholder="Đáp án B" value={optB} onChange={(e) => setOptB(e.target.value)} />
                <Input placeholder="Đáp án C" value={optC} onChange={(e) => setOptC(e.target.value)} />
                <Input placeholder="Đáp án D" value={optD} onChange={(e) => setOptD(e.target.value)} />
              </div>
              <div className="flex items-center justify-between gap-3">
                <div className="flex items-center gap-2 text-xs">
                  <label htmlFor="correct-option-select" className="text-[#475569]">Đáp án đúng:</label>
                  <Select
                    id="correct-option-select"
                    value={correctIndex}
                    onChange={(e) => setCorrectIndex(Number(e.target.value))}
                  >
                    <option value={1}>A</option>
                    <option value={2}>B</option>
                    <option value={3}>C</option>
                    <option value={4}>D</option>
                  </Select>
                </div>
                <Button type="submit" size="sm" disabled={saving}>
                  <Plus className="h-3.5 w-3.5" strokeWidth={1.5} aria-hidden="true" />
                  <span>Lưu câu hỏi</span>
                </Button>
              </div>
            </form>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
