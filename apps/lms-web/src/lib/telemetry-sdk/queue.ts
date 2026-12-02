import type { QueuedTelemetryAction } from "./types";

const STORAGE_KEY = "cla_telemetry_offline_queue_v1";

type QueueListener = (pendingCount: number, isOnline: boolean) => void;
const listeners = new Set<QueueListener>();

export function readQueue(): QueuedTelemetryAction[] {
  if (typeof window === "undefined") return [];
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? (parsed as QueuedTelemetryAction[]) : [];
  } catch {
    return [];
  }
}

export function writeQueue(items: QueuedTelemetryAction[]): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(items));
  } catch {
    // Ignore storage quota errors cleanly
  }
  notifyQueueListeners();
}

export function enqueueAction(action: QueuedTelemetryAction): void {
  const current = readQueue();
  current.push(action);
  writeQueue(current);
}

export function notifyQueueListeners(): void {
  if (typeof window === "undefined") return;
  const count = readQueue().length;
  const online = typeof navigator !== "undefined" ? navigator.onLine : true;
  listeners.forEach((cb) => cb(count, online));
}

export function subscribeQueueStatus(listener: QueueListener): () => void {
  listeners.add(listener);
  if (typeof window !== "undefined") {
    const count = readQueue().length;
    const online = typeof navigator !== "undefined" ? navigator.onLine : true;
    listener(count, online);
  }
  return () => {
    listeners.delete(listener);
  };
}
