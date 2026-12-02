export type TelemetryEventType =
  | "lesson_opened"
  | "lesson_completed"
  | "video_progress"
  | "question_answered"
  | "assessment_submitted";

export interface LessonOpenedPayload {
  device: "desktop" | "mobile" | "tablet";
  referrer: "course_outline" | "next_button" | "direct_link";
}

export interface LessonCompletedPayload {
  completionTrigger: "scroll_bottom" | "video_finished" | "quiz_passed";
}

export interface VideoProgressPayload {
  videoId: string;
  sessionId: string;
  positionFromSeconds: number;
  positionToSeconds: number;
  playedSeconds: number;
}

export interface QuestionAnsweredPayload {
  attemptId: string;
  questionId: string;
  selectedAnswer: string;
  isCorrect: boolean;
}

export interface AssessmentSubmittedPayload {
  attemptId: string;
  score: number;
  maxScore: number;
  timeSpentSeconds: number;
}

export type TelemetryPayload =
  | LessonOpenedPayload
  | LessonCompletedPayload
  | VideoProgressPayload
  | QuestionAnsweredPayload
  | AssessmentSubmittedPayload;

export interface TelemetryEnvelope<T extends TelemetryPayload = TelemetryPayload> {
  eventId: string;
  schemaVersion: "1.0.0";
  enrollmentId: string;
  studentId: string;
  courseId: string;
  versionId: string;
  lessonId: string | null;
  eventType: TelemetryEventType;
  eventTime: string;
  payload: T;
}

export interface QueuedTelemetryAction {
  queueId: string;
  endpoint: string;
  method: "POST";
  body: Record<string, unknown>;
  envelopes: TelemetryEnvelope[];
  enqueuedAt: string;
}
