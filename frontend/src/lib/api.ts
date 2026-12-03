import { clearToken, getToken } from "@/lib/auth";
const API_HOST = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
const BASE_URL = `${API_HOST}/api/v1`;

/**
 * Custom error class for API errors with status code and message.
 */
export class ApiError extends Error {
  public readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

/**
 * Turn a FastAPI error body into a readable message.
 * `detail` is a string for HTTPException and a list of validation errors for 422.
 */
function messageFromBody(body: unknown, fallback: string): string {
  if (typeof body !== "object" || body === null) return fallback;
  const { detail, message } = body as { detail?: unknown; message?: unknown };
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((item) => (typeof item?.msg === "string" ? item.msg : "Invalid value"))
      .join("; ");
  }
  if (typeof message === "string") return message;
  return fallback;
}

/**
 * Low-level fetch wrapper with JSON handling and error management.
 * Paths include the API prefix, e.g. "/api/v1/cards".
 */
export async function apiFetch<T>(path: string, options: RequestInit = {}): Promise<T> {
  const isFormData = typeof FormData !== "undefined" && options.body instanceof FormData;
  const headers: Record<string, string> = {};

  if (!isFormData) {
    headers["Content-Type"] = "application/json";
  }

  if (options.headers) {
    Object.assign(headers, options.headers);
  }

  const token = getToken();
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }

  const response = await fetch(`${BASE_URL}${path}`, {
    ...options,
    headers,
  });

  if (!response.ok) {
    // Session expired or revoked: sign out and go to the login page (not for login itself).
    if (response.status === 401 && !path.startsWith("/auth/") && typeof window !== "undefined") {
      clearToken();
      window.location.href = "/login";
    }
    let message = `Request failed with status ${response.status}`;
    try {
      message = messageFromBody(await response.json(), message);
    } catch {
      // Response body is not JSON; keep the default message
    }
    throw new ApiError(response.status, message);
  }

  // Handle 204 No Content
  if (response.status === 204) {
    return undefined as T;
  }

  return response.json() as Promise<T>;
}

/**
 * Typed API client with convenience methods for each HTTP verb.
 */
export const api = {
  get<T>(path: string): Promise<T> {
    return apiFetch<T>(path, { method: "GET" });
  },

  post<T>(path: string, body?: unknown): Promise<T> {
    const isFormData = typeof FormData !== "undefined" && body instanceof FormData;
    return apiFetch<T>(path, {
      method: "POST",
      body: isFormData ? (body as BodyInit) : (body === undefined ? undefined : JSON.stringify(body)),
    });
  },

  patch<T>(path: string, body: unknown): Promise<T> {
    return apiFetch<T>(path, { method: "PATCH", body: JSON.stringify(body) });
  },

  put<T>(path: string, body?: unknown): Promise<T> {
    return apiFetch<T>(path, {
      method: "PUT",
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  },

  delete<T>(path: string): Promise<T> {
    return apiFetch<T>(path, { method: "DELETE" });
  },
};
