/**
 * Session token for the signed-in user. Stored in localStorage so the API client can send it.
 * Only the token is kept in the browser; passwords are never stored client-side.
 */
const TOKEN_KEY = "finsight_session";

export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string): void {
  window.localStorage.setItem(TOKEN_KEY, token);
}

export function clearToken(): void {
  window.localStorage.removeItem(TOKEN_KEY);
}
