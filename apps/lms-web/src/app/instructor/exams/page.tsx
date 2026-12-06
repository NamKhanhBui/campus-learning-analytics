"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { FileCheck2, FileUp, PenLine, Plus, ShieldAlert, Trash2 } from "lucide-react";
import { apiFetch } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-context";
import type {
  CourseVersionTreeResponse,
  ExamType2025,
  GradeLevel,
  InstructorCourseItem,
  ModuleTreeItem,
  QuestionFormat2025,
} from "@/types/lms";
import { AppShell } from "@/components/layout/app-shell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/input";
import { PageHeader } from "@/components/ui/page-header";
import { EmptyState, Skeleton } from "@/components/ui/skeleton";

interface BankQuestionItem {
  question_id: string;
  course_id: string;
  grade_level: GradeLevel;
  module_id: string | null;
  lesson_id: string | null;
  topic: string;
  difficulty: string;
  question_format: QuestionFormat2025;
  stem: string;
  explanation: string;
}

interface ParsedQuestionPreview {
  topic: string;
  difficulty: string;
  question_format: QuestionFormat2025;
  track_tag: "common" | "cs_track" | "applied_track";
  stem: string;
  metadata_json: Record<string, unknown>;
  answer_key_json: Record<string, unknown>;
  explanation: string;
}

interface ManagedExamSummary {
  exam_id: string;
  course_id: string;
  course_name: string;
  grade_level: GradeLevel;
  exam_type: ExamType2025;
  title: string;
  duration_minutes: number;
  max_violations: number;
  sessions_count: number;
}

interface ProctorSessionRow {
  session_id: string;
  student_code: string;
  full_name: string;
  class_name: string;
  status: string;
  violation_count: number;
  total_score: number | null;
  started_at: string;
  submitted_at: string | null;
  violations: { violation_id: number; violation_type: string; occurred_at: string }[];
}

export default function InstructorExamsPage() {
  const router = useRouter();
  const { user, loading: authLoading } = useAuth();

  const [tab, setTab] = useState<"practice" | "exams" | "proctor">("practice");
  const [courses, setCourses] = useState<InstructorCourseItem[]>([]);
  const [selectedCourseId, setSelectedCourseId] = useState<string>("");
  const [selectedVersionId, setSelectedVersionId] = useState<string>("");
  const [modules, setModules] = useState<ModuleTreeItem[]>([]);
  const [selectedModuleId, setSelectedModuleId] = useState<string>("");
  const [selectedLessonId, setSelectedLessonId] = useState<string>("");

  const [bankItems, setBankItems] = useState<BankQuestionItem[]>([]);
  const [managedExams, setManagedExams] = useState<ManagedExamSummary[]>([]);
  const [selectedExamId, setSelectedExamId] = useState<string>("");
  const [proctorRows, setProctorRows] = useState<ProctorSessionRow[]>([]);

  // Dual-mode authoring switches ("manual" vs "document")
  const [practiceInputMode, setPracticeInputMode] = useState<"manual" | "document">("manual");
  const [examInputMode, setExamInputMode] = useState<"manual" | "document">("manual");

  // Manual question form
  const [gradeLevel, setGradeLevel] = useState<GradeLevel>("12");
  const [qFormat, setQFormat] = useState<QuestionFormat2025>("multiple_choice");
  const [topic, setTopic] = useState("Chuyên đề trọng tâm");
  const [difficulty, setDifficulty] = useState("recognition");
  const [stem, setStem] = useState("");
  const [explanation, setExplanation] = useState("");
  const [optA, setOptA] = useState("");
  const [optB, setOptB] = useState("");
  const [optC, setOptC] = useState("");
  const [optD, setOptD] = useState("");
  const [mcCorrect, setMcCorrect] = useState("A");
  const [tfTexts, setTfTexts] = useState<Record<string, string>>({ a: "", b: "", c: "", d: "" });
  const [tfKeys, setTfKeys] = useState<Record<string, boolean>>({ a: true, b: false, c: true, d: false });
  const [saAnswer, setSaAnswer] = useState("");

  // Word / PDF Practice upload state
  const [practiceFile, setPracticeFile] = useState<File | null>(null);
  const [parsedPreview, setParsedPreview] = useState<ParsedQuestionPreview[]>([]);
  const [parseWarnings, setParseWarnings] = useState<string[]>([]);

  // Mock Exam authoring state
  const [examTitle, setExamTitle] = useState("");
  const [examType, setExamType] = useState<ExamType2025>("midterm");
  const [durationMin, setDurationMin] = useState(45);
  const [maxViolations, setMaxViolations] = useState(3);
  const [selectedQuestionIds, setSelectedQuestionIds] = useState<string[]>([]);
  const [examFile, setExamFile] = useState<File | null>(null);

  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadBase = useCallback(async () => {
    setLoading(true);
    try {
      const [cData, eData] = await Promise.all([
        apiFetch<InstructorCourseItem[]>("/portal/instructor/courses"),
        apiFetch<ManagedExamSummary[]>("/mock-exams/instructor/managed"),
      ]);
      setCourses(cData);
      setManagedExams(eData);
      if (cData.length > 0 && !selectedCourseId) {
        setSelectedCourseId(cData[0].course_id);
        setSelectedVersionId(cData[0].versions[0]?.course_version_id ?? "");
      }
      if (eData.length > 0 && !selectedExamId) {
        setSelectedExamId(eData[0].exam_id);
      }
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không tải được dữ liệu giảng viên");
    } finally {
      setLoading(false);
    }
  }, [selectedCourseId, selectedExamId]);

  const loadTree = useCallback(async (versionId: string) => {
    if (!versionId) {
      setModules([]);
      return;
    }
    try {
      const data = await apiFetch<CourseVersionTreeResponse>(
        `/portal/course-versions/${encodeURIComponent(versionId)}/tree`
      );
      setModules(data.modules);
    } catch {
      setModules([]);
    }
  }, []);

  const loadBank = useCallback(async (cid: string, mid: string, lid: string) => {
    if (!cid) return;
    const qs = new URLSearchParams({ course_id: cid, limit: "100" });
    if (mid) qs.set("module_id", mid);
    if (lid) qs.set("lesson_id", lid);
    const data = await apiFetch<{ total: number; items: BankQuestionItem[] }>(`/question-bank?${qs.toString()}`);
    setBankItems(data.items);
  }, []);

  const loadProctor = useCallback(async (eid: string) => {
    if (!eid) {
      setProctorRows([]);
      return;
    }
    const data = await apiFetch<{ sessions: ProctorSessionRow[] }>(
      `/mock-exams/${encodeURIComponent(eid)}/sessions`
    );
    setProctorRows(data.sessions);
  }, []);

  useEffect(() => {
    if (authLoading) return;
    if (!user) {
      router.replace("/login");
      return;
    }
    void loadBase();
  }, [authLoading, user, router, loadBase]);

  useEffect(() => {
    if (selectedVersionId) {
      void loadTree(selectedVersionId);
    } else {
      setModules([]);
    }
  }, [selectedVersionId, loadTree]);

  useEffect(() => {
    if (selectedCourseId) {
      void loadBank(selectedCourseId, selectedModuleId, selectedLessonId);
    }
  }, [selectedCourseId, selectedModuleId, selectedLessonId, loadBank]);

  useEffect(() => {
    if (tab === "proctor" && selectedExamId) {
      void loadProctor(selectedExamId);
    }
  }, [tab, selectedExamId, loadProctor]);

  const currentCourse = courses.find((c) => c.course_id === selectedCourseId);
  const availableLessons = useMemo(() => {
    const mod = modules.find((m) => m.module_id === selectedModuleId);
    if (mod) return mod.lessons;
    return modules.flatMap((m) => m.lessons);
  }, [modules, selectedModuleId]);

  function handleCourseSelect(cid: string) {
    setSelectedCourseId(cid);
    const found = courses.find((c) => c.course_id === cid);
    setSelectedVersionId(found?.versions[0]?.course_version_id ?? "");
    setSelectedModuleId("");
    setSelectedLessonId("");
    setSelectedQuestionIds([]);
    if (cid.endsWith("10")) setGradeLevel("10");
    else if (cid.endsWith("11")) setGradeLevel("11");
    else if (cid.endsWith("12")) setGradeLevel("12");
  }

  async function handleCreateManualQuestion(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedCourseId || !stem.trim() || !explanation.trim()) return;
    setSaving(true);
    setMessage(null);
    setError(null);

    let metadata_json: Record<string, unknown> = {};
    let answer_key_json: Record<string, unknown> = {};
    if (qFormat === "multiple_choice") {
      metadata_json = {
        options: [
          { key: "A", text: optA },
          { key: "B", text: optB },
          { key: "C", text: optC },
          { key: "D", text: optD },
        ],
      };
      answer_key_json = { correct_key: mcCorrect };
    } else if (qFormat === "true_false_4") {
      metadata_json = {
        statements: ["a", "b", "c", "d"].map((k) => ({ key: k, text: tfTexts[k] || `Ý ${k}` })),
      };
      answer_key_json = { statements: tfKeys };
    } else {
      metadata_json = { unit: "", max_length: 4 };
      answer_key_json = {
        accepted_values: [saAnswer.trim(), saAnswer.trim().replace(",", ".")],
        numeric_tolerance: 0.0,
      };
    }

    try {
      await apiFetch("/question-bank", {
        method: "POST",
        body: JSON.stringify({
          course_id: selectedCourseId,
          grade_level: gradeLevel,
          module_id: selectedModuleId || null,
          lesson_id: selectedLessonId || null,
          topic,
          difficulty,
          question_format: qFormat,
          track_tag: "common",
          stem,
          metadata_json,
          answer_key_json,
          explanation,
        }),
      });
      setStem("");
      setExplanation("");
      setOptA("");
      setOptB("");
      setOptC("");
      setOptD("");
      setSaAnswer("");
      setMessage("Đã lưu câu hỏi gõ tay vào bài luyện tập.");
      await loadBank(selectedCourseId, selectedModuleId, selectedLessonId);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể lưu câu hỏi");
    } finally {
      setSaving(false);
    }
  }

  async function handleParsePracticeFile() {
    if (!selectedCourseId || !practiceFile) return;
    setSaving(true);
    setMessage(null);
    setError(null);
    try {
      const fd = new FormData();
      fd.append("course_id", selectedCourseId);
      fd.append("grade_level", gradeLevel);
      fd.append("topic", topic || "Chuyên đề GDPT 2018");
      fd.append("file", practiceFile);

      const res = await apiFetch<{
        total_parsed: number;
        questions: ParsedQuestionPreview[];
        warnings: string[];
      }>("/question-bank/import/parse-document", {
        method: "POST",
        body: fd,
      });
      setParsedPreview(res.questions);
      setParseWarnings(res.warnings);
      setMessage(`Đã đọc được ${res.total_parsed} câu hỏi từ tệp ${practiceFile.name}.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không đọc được tệp Word/PDF");
    } finally {
      setSaving(false);
    }
  }

  async function handleSaveParsedPractice() {
    if (!selectedCourseId || parsedPreview.length === 0) return;
    setSaving(true);
    setMessage(null);
    setError(null);
    try {
      const res = await apiFetch<{ created_count: number }>("/question-bank/bulk", {
        method: "POST",
        body: JSON.stringify({
          course_id: selectedCourseId,
          grade_level: gradeLevel,
          module_id: selectedModuleId || null,
          lesson_id: selectedLessonId || null,
          questions: parsedPreview,
        }),
      });
      setParsedPreview([]);
      setParseWarnings([]);
      setPracticeFile(null);
      setMessage(`Đã thêm ${res.created_count} câu hỏi vào Chương/Bài học đã chọn.`);
      await loadBank(selectedCourseId, selectedModuleId, selectedLessonId);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không lưu được danh sách câu hỏi");
    } finally {
      setSaving(false);
    }
  }

  async function handleDeleteBankQuestion(qid: string) {
    await apiFetch(`/question-bank/${encodeURIComponent(qid)}`, { method: "DELETE" });
    await loadBank(selectedCourseId, selectedModuleId, selectedLessonId);
  }

  async function handleCreateManualExam(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedCourseId || !examTitle.trim()) return;
    setSaving(true);
    setMessage(null);
    setError(null);
    try {
      await apiFetch("/mock-exams", {
        method: "POST",
        body: JSON.stringify({
          course_id: selectedCourseId,
          grade_level: gradeLevel,
          exam_type: examType,
          title: examTitle,
          duration_minutes: durationMin,
          max_violations: maxViolations,
          question_ids: selectedQuestionIds.length > 0 ? selectedQuestionIds : null,
        }),
      });
      setExamTitle("");
      setSelectedQuestionIds([]);
      setMessage("Đã tạo & phát hành đề thi mới cho phần Luyện thi học sinh.");
      await loadBase();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể tạo đề thi mới");
    } finally {
      setSaving(false);
    }
  }

  async function handleUploadExamDocument(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedCourseId || !examTitle.trim() || !examFile) return;
    setSaving(true);
    setMessage(null);
    setError(null);
    try {
      const fd = new FormData();
      fd.append("course_id", selectedCourseId);
      fd.append("grade_level", gradeLevel);
      fd.append("exam_type", examType);
      fd.append("title", examTitle);
      fd.append("duration_minutes", String(durationMin));
      fd.append("max_violations", String(maxViolations));
      if (selectedModuleId) fd.append("module_id", selectedModuleId);
      if (selectedLessonId) fd.append("lesson_id", selectedLessonId);
      fd.append("topic", topic || "Đề thi tải lên từ tệp");
      fd.append("file", examFile);

      const res = await apiFetch<{ title: string; total_questions: number; warnings: string[] }>(
        "/mock-exams/import-document",
        { method: "POST", body: fd }
      );
      setExamTitle("");
      setExamFile(null);
      setMessage(`Đã tạo đề "${res.title}" (${res.total_questions} câu) từ tệp tải lên.`);
      await loadBase();
      await loadBank(selectedCourseId, selectedModuleId, selectedLessonId);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể tạo đề thi từ tệp Word/PDF");
    } finally {
      setSaving(false);
    }
  }

  function toggleQuestionForExam(qid: string) {
    setSelectedQuestionIds((prev) =>
      prev.includes(qid) ? prev.filter((id) => id !== qid) : [...prev, qid]
    );
  }

  return (
    <AppShell
      portal="instructor"
      breadcrumbs={[
        { label: "Cổng Giáo viên", href: "/instructor/curriculum" },
        { label: "Ngân hàng & Kỳ thi" },
      ]}
    >
      <div className="mx-auto max-w-7xl space-y-6">
        <PageHeader
          title="Ngân hàng Câu hỏi & Kỳ thi"
          description="Soạn bài luyện tập theo Chương/Bài và tạo đề luyện thi bằng cách gõ tay trực tiếp hoặc tải lên từ tệp Word (.docx) / PDF (.pdf) cho Khối 10, 11, 12."
          actions={
            <div className="flex w-full flex-col gap-2 sm:w-auto sm:flex-row sm:flex-wrap sm:items-center">
              <Select
                aria-label="Chọn môn phụ trách"
                value={selectedCourseId}
                onChange={(e) => handleCourseSelect(e.target.value)}
                className="w-full sm:w-56"
              >
                {courses.map((c) => (
                  <option key={c.course_id} value={c.course_id}>
                    {c.course_id} — {c.course_name}
                  </option>
                ))}
              </Select>
              {currentCourse && currentCourse.versions.length > 0 ? (
                <Select
                  aria-label="Chọn bộ sách"
                  value={selectedVersionId}
                  onChange={(e) => {
                    setSelectedVersionId(e.target.value);
                    setSelectedModuleId("");
                    setSelectedLessonId("");
                  }}
                  className="w-full sm:w-44"
                >
                  {currentCourse.versions.map((v) => (
                    <option key={v.course_version_id} value={v.course_version_id}>
                      {v.version_label}
                    </option>
                  ))}
                </Select>
              ) : null}
            </div>
          }
        />

        <Card>
          <CardHeader>
            <CardTitle>Phạm vi Chương / Bài học & Chế độ Soạn đề</CardTitle>
          </CardHeader>

          <CardContent className="space-y-4">
            {/* Chapter & Lesson Scope Selectors */}
            <div className="grid grid-cols-1 gap-3 rounded-md border border-[#E2E8F0] bg-[#FAFAFA] p-3 text-xs sm:grid-cols-3">
              <div>
                <label className="mb-1 block font-medium text-[#475569]">Khối lớp</label>
                <Select
                  value={gradeLevel}
                  onChange={(e) => {
                    const nextG = e.target.value as GradeLevel;
                    setGradeLevel(nextG);
                    if (nextG !== "12" && examType === "thpt_qg_2025") {
                      setExamType("semester");
                    }
                  }}
                >
                  <option value="10">Lớp 10</option>
                  <option value="11">Lớp 11</option>
                  <option value="12">Lớp 12</option>
                </Select>
              </div>
              <div>
                <label className="mb-1 block font-medium text-[#475569]">Gắn vào Chương (tùy chọn)</label>
                <Select
                  aria-label="Chọn chương học"
                  value={selectedModuleId}
                  onChange={(e) => {
                    setSelectedModuleId(e.target.value);
                    setSelectedLessonId("");
                  }}
                >
                  <option value="">Toàn môn học</option>
                  {modules.map((m) => (
                    <option key={m.module_id} value={m.module_id}>
                      {m.title}
                    </option>
                  ))}
                </Select>
              </div>
              <div>
                <label className="mb-1 block font-medium text-[#475569]">Gắn vào Bài học (tùy chọn)</label>
                <Select
                  aria-label="Chọn bài học"
                  value={selectedLessonId}
                  onChange={(e) => setSelectedLessonId(e.target.value)}
                >
                  <option value="">Tất cả bài học trong phạm vi</option>
                  {availableLessons.map((l) => (
                    <option key={l.lesson_id} value={l.lesson_id}>
                      {l.title}
                    </option>
                  ))}
                </Select>
              </div>
            </div>

            {/* Primary Tabs */}
            <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Chức năng soạn đề và giám sát">
              {[
                { id: "practice" as const, label: "1. Thêm Bài luyện tập (Chương / Bài học)" },
                { id: "exams" as const, label: "2. Tạo Đề thi (Phần Luyện thi)" },
                { id: "proctor" as const, label: "3. Giám sát Phòng thi" },
              ].map((t) => (
                <button
                  key={t.id}
                  type="button"
                  aria-pressed={tab === t.id}
                  onClick={() => setTab(t.id)}
                  className={
                    tab === t.id
                      ? "min-h-[36px] rounded-md border border-[#1E3A8A] bg-[#1E3A8A] px-3 py-1.5 text-xs font-medium text-white transition-[background-color,border-color,color,transform] duration-150 ease-out active:scale-[0.96]"
                      : "min-h-[36px] rounded-md border border-[#E2E8F0] bg-[#FFFFFF] px-3 py-1.5 text-xs font-medium text-[#475569] transition-[background-color,border-color,color,transform] duration-150 ease-out hover:bg-[#F8FAFC] active:scale-[0.96]"
                  }
                >
                  {t.label}
                </button>
              ))}
            </div>

            {message ? (
              <div role="status" className="rounded-md border border-[#A7F3D0] bg-[#ECFDF5] px-3 py-2 text-xs text-[#047857]">
                {message}
              </div>
            ) : null}
            {error ? (
              <div role="alert" className="rounded-md border border-[#FECACA] bg-[#FEF2F2] px-3 py-2 text-xs text-[#B91C1C]">
                {error}
              </div>
            ) : null}
          </CardContent>
        </Card>

        {loading ? (
          <Skeleton className="h-64 w-full" />
        ) : tab === "practice" ? (
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
            {/* Left: Dual-Mode Question Input (Gõ tay OR Word/PDF) */}
            <Card className="lg:col-span-6">
              <CardHeader className="space-y-3">
                <CardTitle>Thêm Câu hỏi Luyện tập</CardTitle>
                <div className="flex flex-wrap items-center gap-2 text-xs">
                  <button
                    type="button"
                    aria-pressed={practiceInputMode === "manual"}
                    onClick={() => setPracticeInputMode("manual")}
                    className={
                      practiceInputMode === "manual"
                        ? "inline-flex min-h-[34px] items-center gap-1.5 rounded-md border border-[#1E3A8A] bg-[#EFF6FF] px-3 py-1.5 font-medium text-[#1E3A8A] transition-[background-color,border-color,color,transform] duration-150 ease-out active:scale-[0.96]"
                        : "inline-flex min-h-[34px] items-center gap-1.5 rounded-md border border-[#E2E8F0] bg-[#FFFFFF] px-3 py-1.5 text-[#475569] transition-[background-color,border-color,color,transform] duration-150 ease-out hover:bg-[#F8FAFC] active:scale-[0.96]"
                    }
                  >
                    <PenLine className="h-3.5 w-3.5" strokeWidth={1.5} aria-hidden="true" />
                    <span>Cách 1: Gõ tay từng câu</span>
                  </button>
                  <button
                    type="button"
                    aria-pressed={practiceInputMode === "document"}
                    onClick={() => setPracticeInputMode("document")}
                    className={
                      practiceInputMode === "document"
                        ? "inline-flex min-h-[34px] items-center gap-1.5 rounded-md border border-[#1E3A8A] bg-[#EFF6FF] px-3 py-1.5 font-medium text-[#1E3A8A] transition-[background-color,border-color,color,transform] duration-150 ease-out active:scale-[0.96]"
                        : "inline-flex min-h-[34px] items-center gap-1.5 rounded-md border border-[#E2E8F0] bg-[#FFFFFF] px-3 py-1.5 text-[#475569] transition-[background-color,border-color,color,transform] duration-150 ease-out hover:bg-[#F8FAFC] active:scale-[0.96]"
                    }
                  >
                    <FileUp className="h-3.5 w-3.5" strokeWidth={1.5} aria-hidden="true" />
                    <span>Cách 2: Nhập file Word / PDF</span>
                  </button>
                </div>
              </CardHeader>

              <CardContent>
                {practiceInputMode === "manual" ? (
                  <form onSubmit={handleCreateManualQuestion} className="space-y-3 text-xs">
                    <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                      <div>
                        <label className="mb-1 block font-medium text-[#475569]">Dạng câu</label>
                        <Select value={qFormat} onChange={(e) => setQFormat(e.target.value as QuestionFormat2025)}>
                          <option value="multiple_choice">Phần I (4 chọn 1)</option>
                          <option value="true_false_4">Phần II (Đúng/Sai 4 ý)</option>
                          <option value="short_answer">Phần III (Trả lời ngắn)</option>
                        </Select>
                      </div>
                      <div>
                        <label className="mb-1 block font-medium text-[#475569]">Mức độ (4 mức)</label>
                        <Select value={difficulty} onChange={(e) => setDifficulty(e.target.value)}>
                          <option value="recognition">Nhận biết</option>
                          <option value="comprehension">Thông hiểu</option>
                          <option value="application">Vận dụng</option>
                          <option value="high_application">Vận dụng cao</option>
                        </Select>
                      </div>
                    </div>

                    <div>
                      <label className="mb-1 block font-medium text-[#475569]">Chuyên đề / Tên bài luyện tập</label>
                      <Input value={topic} onChange={(e) => setTopic(e.target.value)} />
                    </div>

                    <div>
                      <label className="mb-1 block font-medium text-[#475569]">Nội dung câu hỏi</label>
                      <Input placeholder="Nhập đề bài chi tiết..." value={stem} onChange={(e) => setStem(e.target.value)} />
                    </div>

                    {qFormat === "multiple_choice" ? (
                      <div className="space-y-2 rounded-md border border-[#E2E8F0] bg-[#FAFAFA] p-3">
                        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                          <Input placeholder="Phương án A" value={optA} onChange={(e) => setOptA(e.target.value)} />
                          <Input placeholder="Phương án B" value={optB} onChange={(e) => setOptB(e.target.value)} />
                          <Input placeholder="Phương án C" value={optC} onChange={(e) => setOptC(e.target.value)} />
                          <Input placeholder="Phương án D" value={optD} onChange={(e) => setOptD(e.target.value)} />
                        </div>
                        <div className="flex items-center gap-2">
                          <span className="text-[#475569]">Đáp án đúng:</span>
                          <Select value={mcCorrect} onChange={(e) => setMcCorrect(e.target.value)} className="w-24">
                            <option value="A">A</option>
                            <option value="B">B</option>
                            <option value="C">C</option>
                            <option value="D">D</option>
                          </Select>
                        </div>
                      </div>
                    ) : qFormat === "true_false_4" ? (
                      <div className="space-y-2 rounded-md border border-[#E2E8F0] bg-[#FAFAFA] p-3">
                        {(["a", "b", "c", "d"] as const).map((k) => (
                          <div key={k} className="flex items-center gap-2">
                            <span className="w-5 font-mono-num font-semibold text-[#1E3A8A]">{k})</span>
                            <Input
                              placeholder={`Nội dung ý ${k}`}
                              value={tfTexts[k]}
                              onChange={(e) => setTfTexts((prev) => ({ ...prev, [k]: e.target.value }))}
                            />
                            <Select
                              value={tfKeys[k] ? "true" : "false"}
                              onChange={(e) => setTfKeys((prev) => ({ ...prev, [k]: e.target.value === "true" }))}
                              className="w-24"
                            >
                              <option value="true">Đúng</option>
                              <option value="false">Sai</option>
                            </Select>
                          </div>
                        ))}
                      </div>
                    ) : (
                      <div className="rounded-md border border-[#E2E8F0] bg-[#FAFAFA] p-3">
                        <label className="mb-1 block font-medium text-[#475569]">
                          Đáp án chuẩn (tối đa 4 ký tự, VD: -2,5)
                        </label>
                        <Input
                          maxLength={4}
                          placeholder="VD: -2,5"
                          value={saAnswer}
                          onChange={(e) => setSaAnswer(e.target.value.slice(0, 4))}
                          className="w-40 font-mono-num"
                        />
                      </div>
                    )}

                    <div>
                      <label className="mb-1 block font-medium text-[#475569]">Lời giải chi tiết</label>
                      <Input
                        placeholder="Giải thích để học sinh xem ngay sau khi trả lời..."
                        value={explanation}
                        onChange={(e) => setExplanation(e.target.value)}
                      />
                    </div>

                    <Button type="submit" size="sm" disabled={saving}>
                      <Plus className="h-3.5 w-3.5" strokeWidth={1.5} />
                      <span>{saving ? "Đang lưu..." : "Lưu vào bài luyện tập"}</span>
                    </Button>
                  </form>
                ) : (
                  <div className="space-y-3 text-xs">
                    <div className="rounded-md border border-[#E2E8F0] bg-[#FAFAFA] p-3 leading-relaxed text-[#475569]">
                      <p className="font-semibold text-[#0F172A]">Định dạng tệp Word (.docx) hoặc PDF (.pdf):</p>
                      <p className="mt-1">
                        Mỗi câu bắt đầu bằng <span className="font-mono-num text-[#0F172A]">Câu 1 [Nhận biết]: ...</span>, các phương án{" "}
                        <span className="font-mono-num text-[#0F172A]">A. B. C. D.</span> (hoặc <span className="font-mono-num text-[#0F172A]">a) b) c) d)</span>) kèm{" "}
                        <span className="font-mono-num text-[#0F172A]">Đáp án: A</span> / <span className="font-mono-num text-[#0F172A]">Đáp án: a-Đ, b-S, c-Đ, d-S</span> và <span className="font-mono-num text-[#0F172A]">Lời giải: ...</span>.
                      </p>
                    </div>

                    <div>
                      <label className="mb-1 block font-medium text-[#475569]">Chọn tệp Word (.docx) hoặc PDF (.pdf)</label>
                      <input
                        type="file"
                        accept=".docx,.pdf"
                        onChange={(e) => setPracticeFile(e.target.files?.[0] ?? null)}
                        className="block w-full rounded-md border border-[#E2E8F0] bg-[#FFFFFF] px-3 py-2 text-xs text-[#0F172A]"
                      />
                    </div>

                    <div className="flex flex-wrap items-center gap-2">
                      <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        disabled={!practiceFile || saving}
                        onClick={handleParsePracticeFile}
                      >
                        <FileUp className="h-3.5 w-3.5" strokeWidth={1.5} />
                        <span>Đọc & Xem trước từ tệp</span>
                      </Button>
                      {parsedPreview.length > 0 ? (
                        <Button type="button" size="sm" disabled={saving} onClick={handleSaveParsedPractice}>
                          <Plus className="h-3.5 w-3.5" strokeWidth={1.5} />
                          <span>Lưu {parsedPreview.length} câu vào Chương/Bài học</span>
                        </Button>
                      ) : null}
                    </div>

                    {parseWarnings.length > 0 ? (
                      <div className="rounded-md border border-[#FDE68A] bg-[#FFFBEB] p-2.5 text-[#B45309]">
                        {parseWarnings.map((w, i) => (
                          <p key={i}>{w}</p>
                        ))}
                      </div>
                    ) : null}

                    {parsedPreview.length > 0 ? (
                      <div className="max-h-64 space-y-2 overflow-y-auto border-t border-[#E2E8F0] pt-3">
                        {parsedPreview.map((item, idx) => (
                          <div key={idx} className="rounded-md border border-[#E2E8F0] bg-[#FFFFFF] p-2.5">
                            <div className="flex flex-wrap items-center gap-1.5">
                              <span className="font-mono-num font-semibold text-[#1E3A8A]">Câu {idx + 1}</span>
                              <Badge variant="neutral">{item.question_format}</Badge>
                              <Badge variant="navy">{item.difficulty}</Badge>
                            </div>
                            <p className="mt-1 text-[#0F172A]">{item.stem}</p>
                          </div>
                        ))}
                      </div>
                    ) : null}
                  </div>
                )}
              </CardContent>
            </Card>

            {/* Right: Existing Questions filtered by selected Course / Chapter / Lesson */}
            <Card className="lg:col-span-6">
              <CardHeader className="flex flex-row items-center justify-between">
                <CardTitle>
                  Câu hỏi môn {selectedCourseId}
                  {selectedLessonId ? ` · Bài ${selectedLessonId}` : selectedModuleId ? ` · Chương ${selectedModuleId}` : ""}
                </CardTitle>
                <Badge variant="navy" className="font-mono-num">{bankItems.length} câu</Badge>
              </CardHeader>
              <CardContent className="max-h-[540px] space-y-2 overflow-y-auto">
                {bankItems.length === 0 ? (
                  <EmptyState title="Chưa có câu hỏi" description="Thêm câu hỏi bằng cách gõ tay hoặc nhập tệp Word/PDF bên trái." />
                ) : (
                  bankItems.map((q) => (
                    <div
                      key={q.question_id}
                      className="flex items-start justify-between gap-2 rounded-md border border-[#E2E8F0] bg-[#FAFAFA] p-3 text-xs"
                    >
                      <div className="min-w-0 flex-1 space-y-1">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <Badge variant="navy" className="font-mono-num">Lớp {q.grade_level}</Badge>
                          <Badge variant="neutral">{q.question_format}</Badge>
                          <Badge variant="neutral">{q.difficulty}</Badge>
                          {q.lesson_id ? (
                            <span className="font-mono-num text-[11px] text-[#047857]">{q.lesson_id}</span>
                          ) : q.module_id ? (
                            <span className="font-mono-num text-[11px] text-[#475569]">{q.module_id}</span>
                          ) : null}
                        </div>
                        <p className="text-[#0F172A]">{q.stem}</p>
                      </div>
                      <button
                        type="button"
                        aria-label="Xóa câu hỏi"
                        onClick={() => handleDeleteBankQuestion(q.question_id)}
                        className="rounded-md border border-[#E2E8F0] bg-[#FFFFFF] p-1.5 text-[#B91C1C] hover:bg-[#FEF2F2]"
                      >
                        <Trash2 className="h-3.5 w-3.5" strokeWidth={1.5} />
                      </button>
                    </div>
                  ))
                )}
              </CardContent>
            </Card>
          </div>
        ) : tab === "exams" ? (
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
            <Card className="lg:col-span-6">
              <CardHeader className="space-y-3">
                <CardTitle>Tạo & Phát hành Đề thi Luyện thi</CardTitle>
                <div className="flex items-center gap-2 text-xs">
                  <button
                    type="button"
                    onClick={() => setExamInputMode("manual")}
                    className={
                      examInputMode === "manual"
                        ? "inline-flex items-center gap-1.5 rounded-md border border-[#1E3A8A] bg-[#EFF6FF] px-3 py-1.5 font-medium text-[#1E3A8A]"
                        : "inline-flex items-center gap-1.5 rounded-md border border-[#E2E8F0] bg-[#FFFFFF] px-3 py-1.5 text-[#475569]"
                    }
                  >
                    <PenLine className="h-3.5 w-3.5" strokeWidth={1.5} />
                    <span>Cách 1: Chọn / Gõ từ ngân hàng</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => setExamInputMode("document")}
                    className={
                      examInputMode === "document"
                        ? "inline-flex items-center gap-1.5 rounded-md border border-[#1E3A8A] bg-[#EFF6FF] px-3 py-1.5 font-medium text-[#1E3A8A]"
                        : "inline-flex items-center gap-1.5 rounded-md border border-[#E2E8F0] bg-[#FFFFFF] px-3 py-1.5 text-[#475569]"
                    }
                  >
                    <FileUp className="h-3.5 w-3.5" strokeWidth={1.5} />
                    <span>Cách 2: Tải lên file Word / PDF</span>
                  </button>
                </div>
              </CardHeader>

              <CardContent>
                <form
                  onSubmit={examInputMode === "manual" ? handleCreateManualExam : handleUploadExamDocument}
                  className="space-y-3 text-xs"
                >
                  <div>
                    <label className="mb-1 block font-medium text-[#475569]">Tên đề thi (hiển thị ở mục Luyện thi)</label>
                    <Input
                      placeholder="VD: Kiểm tra Giữa kỳ I — Toán 10"
                      value={examTitle}
                      onChange={(e) => setExamTitle(e.target.value)}
                    />
                  </div>
                  <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
                    <div>
                      <label className="mb-1 block font-medium text-[#475569]">Loại kỳ thi</label>
                      <Select value={examType} onChange={(e) => setExamType(e.target.value as ExamType2025)}>
                        <option value="midterm">Giữa kỳ</option>
                        <option value="semester">Học kỳ</option>
                        {gradeLevel === "12" ? (
                          <option value="thpt_qg_2025">Thi thử THPT QG 2025</option>
                        ) : null}
                      </Select>
                    </div>
                    <div>
                      <label className="mb-1 block font-medium text-[#475569]">Thời lượng (phút)</label>
                      <Input
                        type="number"
                        min={15}
                        max={180}
                        value={durationMin}
                        onChange={(e) => setDurationMin(Number(e.target.value))}
                        className="font-mono-num"
                      />
                    </div>
                    <div>
                      <label className="mb-1 block font-medium text-[#475569]">Ngưỡng vi phạm</label>
                      <Input
                        type="number"
                        min={1}
                        max={10}
                        value={maxViolations}
                        onChange={(e) => setMaxViolations(Number(e.target.value))}
                        className="font-mono-num"
                      />
                    </div>
                  </div>

                  {examInputMode === "manual" ? (
                    <div className="space-y-2">
                      <p className="font-medium text-[#475569]">
                        Chọn câu hỏi đưa vào đề ({selectedQuestionIds.length === 0 ? "mặc định lấy toàn bộ câu hiện có" : `đã chọn ${selectedQuestionIds.length} câu`}):
                      </p>
                      <div className="max-h-52 space-y-1.5 overflow-y-auto rounded-md border border-[#E2E8F0] bg-[#FAFAFA] p-2.5">
                        {bankItems.map((q) => (
                          <label key={q.question_id} className="flex items-start gap-2 rounded-md bg-[#FFFFFF] p-2">
                            <input
                              type="checkbox"
                              checked={selectedQuestionIds.includes(q.question_id)}
                              onChange={() => toggleQuestionForExam(q.question_id)}
                              className="mt-0.5 accent-[#1E3A8A]"
                            />
                            <span className="flex-1 text-[#0F172A]">
                              <strong className="font-mono-num text-[#1E3A8A]">[{q.question_format}]</strong> {q.stem}
                            </span>
                          </label>
                        ))}
                      </div>
                      <Button type="submit" size="sm" disabled={saving}>
                        <FileCheck2 className="h-3.5 w-3.5" strokeWidth={1.5} />
                        <span>{saving ? "Đang tạo đề..." : "Tạo & Phát hành Đề"}</span>
                      </Button>
                    </div>
                  ) : (
                    <div className="space-y-3 rounded-md border border-[#E2E8F0] bg-[#FAFAFA] p-3">
                      <div>
                        <label className="mb-1 block font-medium text-[#475569]">
                          Tệp đề thi Word (.docx) hoặc PDF (.pdf)
                        </label>
                        <input
                          type="file"
                          accept=".docx,.pdf"
                          onChange={(e) => setExamFile(e.target.files?.[0] ?? null)}
                          className="block w-full rounded-md border border-[#E2E8F0] bg-[#FFFFFF] px-3 py-2 text-xs text-[#0F172A]"
                        />
                      </div>
                      <Button type="submit" size="sm" disabled={saving || !examFile}>
                        <FileUp className="h-3.5 w-3.5" strokeWidth={1.5} />
                        <span>{saving ? "Đang tạo từ tệp..." : "Phát hành Đề thi từ Tệp"}</span>
                      </Button>
                    </div>
                  )}
                </form>
              </CardContent>
            </Card>

            <Card className="lg:col-span-6">
              <CardHeader>
                <CardTitle>Đề thi đang quản lý ({managedExams.length})</CardTitle>
              </CardHeader>
              <CardContent className="max-h-[540px] space-y-2 overflow-y-auto">
                {managedExams.map((ex) => (
                  <div
                    key={ex.exam_id}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-[#E2E8F0] bg-[#FAFAFA] p-3 text-xs"
                  >
                    <div>
                      <p className="font-semibold text-[#0F172A]">{ex.title}</p>
                      <p className="font-mono-num text-[11px] text-[#64748B]">
                        Lớp {ex.grade_level} · {ex.exam_type} · {ex.duration_minutes}p · Max vi phạm: {ex.max_violations}
                      </p>
                    </div>
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={() => {
                        setSelectedExamId(ex.exam_id);
                        setTab("proctor");
                      }}
                    >
                      <ShieldAlert className="h-3.5 w-3.5" strokeWidth={1.5} />
                      <span className="font-mono-num">{ex.sessions_count} bài nộp</span>
                    </Button>
                  </div>
                ))}
              </CardContent>
            </Card>
          </div>
        ) : (
          <Card>
            <CardHeader className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <CardTitle>Nhật ký Giám sát & Chống gian lận</CardTitle>
                <p className="mt-1 text-xs text-[#64748B]">
                  Xem chi tiết điểm tất cả bài luyện tập và bài thi tại{" "}
                  <Link href="/instructor/grades" className="font-medium text-[#1E3A8A] underline">
                    Bảng điểm Học sinh
                  </Link>
                  .
                </p>
              </div>
              <Select
                aria-label="Chọn đề thi giám sát"
                value={selectedExamId}
                onChange={(e) => setSelectedExamId(e.target.value)}
                className="w-full sm:w-80"
              >
                {managedExams.map((ex) => (
                  <option key={ex.exam_id} value={ex.exam_id}>
                    {ex.title} ({ex.sessions_count})
                  </option>
                ))}
              </Select>
            </CardHeader>
            <CardContent>
              {proctorRows.length === 0 ? (
                <EmptyState
                  title="Chưa có thí sinh làm bài"
                  description="Chưa có phiên thi nào được ghi nhận cho đề thi đang chọn."
                />
              ) : (
                <div className="overflow-x-auto overscroll-x-contain rounded-md border border-[#E2E8F0]">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-[#E2E8F0] bg-[#F8FAFC] text-[#475569]">
                      <tr>
                        <th scope="col" className="whitespace-nowrap px-3 py-2.5 font-semibold sm:px-4">Mã HS</th>
                        <th scope="col" className="whitespace-nowrap px-3 py-2.5 font-semibold sm:px-4">Họ và tên</th>
                        <th scope="col" className="whitespace-nowrap px-3 py-2.5 font-semibold sm:px-4">Lớp</th>
                        <th scope="col" className="whitespace-nowrap px-3 py-2.5 font-semibold sm:px-4">Trạng thái</th>
                        <th scope="col" className="whitespace-nowrap px-3 py-2.5 font-semibold sm:px-4">Điểm</th>
                        <th scope="col" className="whitespace-nowrap px-3 py-2.5 font-semibold sm:px-4">Vi phạm</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#E2E8F0] bg-[#FFFFFF]">
                      {proctorRows.map((row) => (
                        <tr key={row.session_id} className="transition-colors hover:bg-[#F8FAFC]">
                          <td className="px-3 py-2.5 font-mono-num sm:px-4">{row.student_code}</td>
                          <td className="px-3 py-2.5 font-medium text-[#0F172A] sm:px-4">{row.full_name}</td>
                          <td className="px-3 py-2.5 font-mono-num sm:px-4">{row.class_name}</td>
                          <td className="px-3 py-2.5 sm:px-4">
                            <Badge
                              variant={
                                row.status === "auto_submitted_violation"
                                  ? "danger"
                                  : row.status === "auto_submitted_timeout"
                                    ? "warning"
                                    : row.status === "submitted"
                                      ? "success"
                                      : "navy"
                              }
                            >
                              {row.status}
                            </Badge>
                          </td>
                          <td className="px-3 py-2.5 font-mono-num font-semibold text-[#1E3A8A] sm:px-4">
                            {row.total_score !== null ? row.total_score.toFixed(2) : "—"}
                          </td>
                          <td className="px-3 py-2.5 font-mono-num sm:px-4">
                            <span className={row.violation_count > 0 ? "font-semibold text-[#B91C1C]" : "text-[#475569]"}>
                              {row.violation_count}
                            </span>
                            {row.violations.length > 0 ? (
                              <span className="ml-2 text-[11px] text-[#64748B]">
                                ({row.violations.map((v) => v.violation_type).join(", ")})
                              </span>
                            ) : null}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </CardContent>
          </Card>
        )}
      </div>
    </AppShell>
  );
}
