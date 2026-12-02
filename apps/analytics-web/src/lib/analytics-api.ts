export const ANALYTICS_API_BASE =
  process.env.NEXT_PUBLIC_ANALYTICS_API_URL?.replace(/\/$/, "") ?? "http://localhost:8001/api/v1";

export const LMS_API_BASE =
  process.env.NEXT_PUBLIC_LMS_API_URL?.replace(/\/$/, "") ?? "http://localhost:8000/api/v1";

export interface WatermarkMetadata {
  report_date_local: string | null;
  timezone: string;
  watermark_safe_date: string | null;
  reconciliation_window: {
    start_date: string | null;
    end_date: string | null;
    window_days: number;
  };
  pending_backfill_events?: number;
  pending_backfill_dates?: string[];
  built_at_utc: string | null;
}

export async function analyticsFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token =
    typeof window !== "undefined" ? window.localStorage.getItem("cla_analytics_token") : null;
  const headers = new Headers(init.headers);
  if (!headers.has("Content-Type") && init.body) {
    headers.set("Content-Type", "application/json");
  }
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const res = await fetch(`${ANALYTICS_API_BASE}${path}`, { ...init, headers });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    const error = new Error(err.detail || `HTTP ${res.status}`) as Error & { status?: number };
    error.status = res.status;
    throw error;
  }
  return (await res.json()) as T;
}
