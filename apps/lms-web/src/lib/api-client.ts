export const LMS_API_BASE =
  process.env.NEXT_PUBLIC_LMS_API_URL?.replace(/\/$/, "") ?? "http://localhost:8000/api/v1";

export async function apiFetch<T>(
  path: string,
  options: RequestInit & { token?: string | null } = {}
): Promise<T> {
  const token =
    options.token !== undefined
      ? options.token
      : typeof window !== "undefined"
        ? window.localStorage.getItem("cla_access_token") ||
          window.sessionStorage.getItem("cla_access_token")
        : null;

  const headers = new Headers(options.headers);
  if (!headers.has("Content-Type") && options.body && !(options.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const res = await fetch(`${LMS_API_BASE}${path}`, {
    ...options,
    headers,
  });

  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Yêu cầu thất bại (HTTP ${res.status})`);
  }

  if (res.status === 204) {
    return undefined as T;
  }
  return (await res.json()) as T;
}
