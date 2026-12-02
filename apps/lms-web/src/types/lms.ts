export type CourseCategory = "Môn bắt buộc" | "Môn lựa chọn" | "Chuyên đề học tập";

export interface StudentCourseItem {
  enrollment_id: string;
  course_id: string;
  course_name: string;
  department: string;
  category: CourseCategory;
  course_version_id: string;
  version_label: string;
  effective_from: string;
  completed_mandatory: number;
  total_mandatory: number;
  completed_total: number;
  total_lessons: number;
  status: "active" | "completed" | "dropped";
}

export interface LessonTreeItem {
  lesson_id: string;
  module_id: string;
  title: string;
  lesson_type: "video" | "quiz" | "reading";
  order_index: number;
  is_mandatory: boolean;
  video: {
    video_id: string;
    duration_seconds: number;
    stream_url: string;
    checkpoints?: VideoCheckpointItem[];
  } | null;
  quiz: {
    quiz_id: string;
    title: string;
    time_limit_minutes: number;
    pass_percentage: number;
    max_attempts: number;
  } | null;
  progress_status: "not_started" | "in_progress" | "completed";
  watch_time_seconds: number;
}

export interface ModuleTreeItem {
  module_id: string;
  title: string;
  order_index: number;
  lessons: LessonTreeItem[];
}

export interface CourseVersionTreeResponse {
  course: {
    course_id: string;
    course_name: string;
    department: string;
  };
  version: {
    course_version_id: string;
    version_label: string;
    effective_from: string;
    is_active: boolean;
  };
  enrollment_id: string | null;
  modules: ModuleTreeItem[];
}

export interface QuizQuestionOption {
  option_id: string;
  content: string;
  order_index: number;
  is_correct: boolean | null;
}

export interface QuizQuestionItem {
  question_id: string;
  content: string;
  question_type: string;
  order_index: number;
  options: QuizQuestionOption[];
}

export interface QuizTakeResponse {
  quiz_id: string;
  lesson_id: string;
  title: string;
  time_limit_minutes: number;
  pass_percentage: number;
  max_attempts: number;
  attempts_used: number;
  questions: QuizQuestionItem[];
}

export interface InstructorCourseItem {
  course_id: string;
  course_name: string;
  department: string;
  is_published: boolean;
  versions: {
    course_version_id: string;
    version_label: string;
    effective_from: string;
    is_active: boolean;
  }[];
}

export interface InstructorStudentRosterItem {
  enrollment_id: string;
  student_code: string;
  full_name: string;
  class_name: string;
  cohort: string;
  major: string;
  course_id: string;
  course_name: string;
  course_version_id: string;
  completed_mandatory: number;
  total_mandatory: number;
  progress_pct: number | null;
  status: string;
}

export type GradeLevel = "10" | "11" | "12";
export type QuestionFormat2025 = "multiple_choice" | "true_false_4" | "short_answer";
export type ExamType2025 = "midterm" | "semester" | "thpt_qg_2025";

export interface Question2025Item {
  question_id: string;
  course_id?: string;
  grade_level?: GradeLevel | string;
  topic?: string;
  difficulty?: string;
  question_format: QuestionFormat2025;
  track_tag?: "common" | "cs_track" | "applied_track";
  stem: string;
  metadata: {
    options?: { key: string; text: string }[];
    statements?: { key: string; text: string }[];
    unit?: string;
    max_length?: number;
    placeholder?: string;
  };
  part_number?: number | null;
}

export interface PracticeFiltersResponse {
  suggested_grade: GradeLevel | null;
  total_wrong_questions: number;
  courses: {
    course_id: string;
    course_name: string;
    grade_level: string;
    question_count: number;
    wrong_count: number;
  }[];
  modules?: {
    module_id: string;
    title: string;
    course_id: string;
    question_count: number;
  }[];
  lessons?: {
    lesson_id: string;
    title: string;
    module_id: string;
    course_id: string;
    question_count: number;
  }[];
  topics: string[];
}

export interface PracticeCheckResponse {
  session_id: string;
  question_id: string;
  is_correct: boolean;
  partial_score: number;
  max_score: number;
  hits: number;
  correct_answer: unknown;
  explanation: string;
  correct_count: number;
  answered_count: number;
  total_questions: number;
}

export interface VideoCheckpointItem {
  checkpoint_id: string;
  video_id: string;
  question_id: string;
  trigger_seconds: number;
  is_required: boolean;
  retry_allowed: boolean;
  order_index: number;
  completed: boolean;
  last_is_correct: boolean | null;
  attempts_count: number;
  last_answer: unknown;
  question: Question2025Item;
  review: {
    is_correct: boolean;
    score_awarded: number;
    correct_answer: unknown;
    explanation: string;
  } | null;
}

export type GradebookCategory = "all" | "practice" | "mock_exam" | "lesson_quiz";

export interface InstructorGradebookSummary {
  total_records: number;
  practice_count: number;
  exam_count: number;
  avg_practice_score_10: number | null;
  avg_exam_score_10: number | null;
  violation_or_flagged_count: number;
}

export interface InstructorGradebookItem {
  record_id: string;
  category: Exclude<GradebookCategory, "all">;
  category_label: string;
  course_id: string;
  course_name: string;
  grade_level: string;
  title: string;
  student_code: string;
  full_name: string;
  class_name: string;
  score_10: number | null;
  max_score: number;
  correct_count: number | null;
  answered_count: number | null;
  total_questions: number | null;
  status: string;
  violation_count: number;
  timestamp: string;
}

export interface InstructorGradebookResponse {
  summary: InstructorGradebookSummary;
  items: InstructorGradebookItem[];
}
