import { enqueueAction, notifyQueueListeners, readQueue, writeQueue } from "./queue";
import type {
  LessonCompletedPayload,
  LessonOpenedPayload,
  QueuedTelemetryAction,
  TelemetryEnvelope,
  TelemetryEventType,
  TelemetryPayload,
  VideoProgressPayload,
} from "./types";

const API_BASE =
  process.env.NEXT_PUBLIC_LMS_API_URL?.replace(/\/$/, "") ?? "http://localhost:8000/api/v1";

export interface TelemetryContext {
  enrollmentId: string;
  studentId: string;
  courseId: string;
  versionId: string;
  lessonId: string;
}

export interface QuizSubmissionAnswer {
  question_id: string;
  selected_option_id: string;
  selected_label: string;
}

export function generateUuidV4(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  return "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, (c) => {
    const r = (Math.random() * 16) | 0;
    const v = c === "x" ? r : (r & 0x3) | 0x8;
    return v.toString(16);
  });
}

export function createEventId(): string {
  return `evt-${generateUuidV4()}`;
}

export function detectDeviceType(): "desktop" | "mobile" | "tablet" {
  if (typeof window === "undefined") return "desktop";
  const w = window.innerWidth;
  if (w < 640) return "mobile";
  if (w < 1024) return "tablet";
  return "desktop";
}

export function buildEnvelope<T extends TelemetryPayload>(
  ctx: TelemetryContext,
  eventType: TelemetryEventType,
  payload: T,
  eventId: string = createEventId(),
  eventTime: string = new Date().toISOString()
): TelemetryEnvelope<T> {
  return {
    eventId,
    schemaVersion: "1.0.0",
    enrollmentId: ctx.enrollmentId,
    studentId: ctx.studentId,
    courseId: ctx.courseId,
    versionId: ctx.versionId,
    lessonId: ctx.lessonId,
    eventType,
    eventTime,
    payload,
  };
}

function getAuthToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem("cla_access_token");
}

async function postActionWithOfflineFallback<TResponse = unknown>(
  endpoint: string,
  body: Record<string, unknown>,
  envelopes: TelemetryEnvelope[]
): Promise<{ synced: boolean; data?: TResponse }> {
  const token = getAuthToken();
  const isOnline = typeof navigator === "undefined" ? true : navigator.onLine;

  if (!isOnline || !token) {
    enqueueAction({
      queueId: generateUuidV4(),
      endpoint,
      method: "POST",
      body,
      envelopes,
      enqueuedAt: new Date().toISOString(),
    });
    return { synced: false };
  }

  try {
    const res = await fetch(`${API_BASE}${endpoint}`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${token}`,
      },
      body: JSON.stringify(body),
    });
    if (!res.ok) {
      if (res.status >= 500) {
        throw new Error(`Server error ${res.status}`);
      }
      const errJson = await res.json().catch(() => ({}));
      throw new Error(errJson.detail || `HTTP ${res.status}`);
    }
    const data = (await res.json()) as TResponse;
    return { synced: true, data };
  } catch (err) {
    // Only queue on network/5xx errors; rethrow 4xx business validation errors
    if (err instanceof TypeError || (err instanceof Error && err.message.startsWith("Server error"))) {
      enqueueAction({
        queueId: generateUuidV4(),
        endpoint,
        method: "POST",
        body,
        envelopes,
        enqueuedAt: new Date().toISOString(),
      });
      return { synced: false };
    }
    throw err;
  }
}

export async function flushOfflineQueue(): Promise<{ flushed: number; remaining: number }> {
  const token = getAuthToken();
  const queue = readQueue();
  if (!token || queue.length === 0) {
    notifyQueueListeners();
    return { flushed: 0, remaining: queue.length };
  }
  if (typeof navigator !== "undefined" && !navigator.onLine) {
    notifyQueueListeners();
    return { flushed: 0, remaining: queue.length };
  }

  const remaining: QueuedTelemetryAction[] = [];
  let flushed = 0;

  for (let i = 0; i < queue.length; i++) {
    const item = queue[i];
    try {
      const res = await fetch(`${API_BASE}${item.endpoint}`, {
        method: item.method,
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify(item.body),
      });
      if (res.ok || (res.status >= 400 && res.status < 500)) {
        // 2xx synced (or 4xx permanent reject so it does not block queue)
        flushed += 1;
      } else {
        remaining.push(...queue.slice(i));
        break;
      }
    } catch {
      remaining.push(...queue.slice(i));
      break;
    }
  }

  writeQueue(remaining);
  return { flushed, remaining: remaining.length };
}

let autoSyncInitialized = false;
export function initTelemetryAutoSync(): void {
  if (typeof window === "undefined" || autoSyncInitialized) return;
  autoSyncInitialized = true;
  window.addEventListener("online", () => {
    void flushOfflineQueue();
  });
  window.addEventListener("offline", () => {
    notifyQueueListeners();
  });
}

export async function trackLessonOpened(
  ctx: TelemetryContext,
  referrer: LessonOpenedPayload["referrer"] = "course_outline"
) {
  const eventId = createEventId();
  const eventTime = new Date().toISOString();
  const payload: LessonOpenedPayload = {
    device: detectDeviceType(),
    referrer,
  };
  const envelope = buildEnvelope(ctx, "lesson_opened", payload, eventId, eventTime);
  return postActionWithOfflineFallback(
    `/learning/lessons/${encodeURIComponent(ctx.lessonId)}/open`,
    {
      event_id: eventId,
      enrollment_id: ctx.enrollmentId,
      device: payload.device,
      referrer: payload.referrer,
      client_timestamp: eventTime,
    },
    [envelope]
  );
}

export async function trackVideoProgress(
  ctx: TelemetryContext,
  videoPayload: VideoProgressPayload
) {
  const eventId = createEventId();
  const eventTime = new Date().toISOString();
  const envelope = buildEnvelope(ctx, "video_progress", videoPayload, eventId, eventTime);
  return postActionWithOfflineFallback(
    `/learning/lessons/${encodeURIComponent(ctx.lessonId)}/video-progress`,
    {
      event_id: eventId,
      enrollment_id: ctx.enrollmentId,
      session_id: videoPayload.sessionId,
      position_from_seconds: Number(videoPayload.positionFromSeconds.toFixed(2)),
      position_to_seconds: Number(videoPayload.positionToSeconds.toFixed(2)),
      played_seconds: Number(videoPayload.playedSeconds.toFixed(2)),
      client_timestamp: eventTime,
    },
    [envelope]
  );
}

export async function trackLessonCompleted(
  ctx: TelemetryContext,
  completionTrigger: LessonCompletedPayload["completionTrigger"]
) {
  const eventId = createEventId();
  const eventTime = new Date().toISOString();
  const payload: LessonCompletedPayload = { completionTrigger };
  const envelope = buildEnvelope(ctx, "lesson_completed", payload, eventId, eventTime);
  return postActionWithOfflineFallback(
    `/learning/lessons/${encodeURIComponent(ctx.lessonId)}/complete`,
    {
      event_id: eventId,
      enrollment_id: ctx.enrollmentId,
      completion_trigger: completionTrigger,
      client_timestamp: eventTime,
    },
    [envelope]
  );
}

/**
 * Emit batch of `question_answered` + `assessment_submitted` ONLY when the student
 * explicitly clicks "Nộp bài" (prevents ERR_EVENT_CONFLICT when changing answers).
 */
export async function submitQuizWithTelemetry<TResponse = unknown>(
  ctx: TelemetryContext,
  quizId: string,
  startedAtIso: string,
  answers: QuizSubmissionAnswer[]
): Promise<{ synced: boolean; data?: TResponse }> {
  const submitEventId = createEventId();
  const submitTime = new Date().toISOString();
  const draftAttemptRef = `draft-${generateUuidV4()}`;

  const answerItems = answers.map((ans) => ({
    question_id: ans.question_id,
    selected_option_id: ans.selected_option_id,
    event_id: createEventId(),
    selected_label: ans.selected_label,
  }));

  const qaEnvelopes: TelemetryEnvelope[] = answerItems.map((item) =>
    buildEnvelope(
      ctx,
      "question_answered",
      {
        attemptId: draftAttemptRef,
        questionId: item.question_id,
        selectedAnswer: item.selected_label,
        isCorrect: false,
      },
      item.event_id,
      submitTime
    )
  );

  const submitEnvelope = buildEnvelope(
    ctx,
    "assessment_submitted",
    {
      attemptId: draftAttemptRef,
      score: 0,
      maxScore: 10,
      timeSpentSeconds: Math.max(
        0,
        Math.floor((Date.parse(submitTime) - Date.parse(startedAtIso)) / 1000)
      ),
    },
    submitEventId,
    submitTime
  );

  return postActionWithOfflineFallback<TResponse>(
    `/learning/quizzes/${encodeURIComponent(quizId)}/submit`,
    {
      event_id: submitEventId,
      enrollment_id: ctx.enrollmentId,
      started_at: startedAtIso,
      client_timestamp: submitTime,
      answers: answerItems.map((a) => ({
        question_id: a.question_id,
        selected_option_id: a.selected_option_id,
        event_id: a.event_id,
      })),
    },
    [...qaEnvelopes, submitEnvelope]
  );
}
