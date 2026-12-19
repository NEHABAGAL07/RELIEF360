export const API_BASE = import.meta.env.VITE_API_BASE_URL || '';

export class ApiError extends Error {
  status: number;
  errorCode?: string;

  constructor(message: string, status: number, errorCode?: string) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.errorCode = errorCode;
  }
}

export async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: {
      'Content-Type': 'application/json',
      ...(init?.headers || {}),
    },
    ...init,
  });
  if (!res.ok) {
    const text = await res.text();
    let message =
      text ||
      (res.status >= 500
        ? 'Cannot reach the backend. Start it on port 8001, then refresh.'
        : `HTTP ${res.status}`);
    let errorCode: string | undefined;
    if (text) {
      try {
        const parsed = JSON.parse(text) as {
          detail?: unknown;
          message?: unknown;
          error_code?: unknown;
        };
        if (typeof parsed.error_code === 'string') {
          errorCode = parsed.error_code;
        }
        if (typeof parsed.detail === 'string' && parsed.detail.trim()) {
          message = parsed.detail;
        } else if (typeof parsed.message === 'string' && parsed.message.trim()) {
          message = parsed.message;
        }
      } catch {
        // Keep plain text response
      }
    }
    throw new ApiError(message, res.status, errorCode);
  }
  return res.json() as Promise<T>;
}
