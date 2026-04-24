export const TOKEN_KEY = "dept_ai_token";

export function getToken(): string | null {
  if (typeof window === "undefined") return null;

  // Use per-tab storage so multiple roles can stay logged in across different tabs.
  const inSession = window.sessionStorage.getItem(TOKEN_KEY);
  if (inSession) return inSession;

  // One-time migration path from previous localStorage behavior.
  const legacy = window.localStorage.getItem(TOKEN_KEY);
  if (!legacy) return null;
  window.sessionStorage.setItem(TOKEN_KEY, legacy);
  window.localStorage.removeItem(TOKEN_KEY);
  return legacy;
}

export function setToken(token: string): void {
  if (typeof window === "undefined") return;
  window.sessionStorage.setItem(TOKEN_KEY, token);
  // Ensure old shared token does not keep overriding tabs.
  window.localStorage.removeItem(TOKEN_KEY);
}

export function clearToken(): void {
  if (typeof window === "undefined") return;
  window.sessionStorage.removeItem(TOKEN_KEY);
  window.localStorage.removeItem(TOKEN_KEY);
}
