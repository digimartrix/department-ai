import { clearToken, getToken } from "@/lib/auth";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";
export const API_BASE_URL = API_BASE;
const DEFAULT_REQUEST_TIMEOUT_MS = 60_000;

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function parseApiErrorMessage(body: string, status: number): string {
  if (!body) return `Request failed: ${status}`;

  try {
    const parsed = JSON.parse(body);
    const detail = parsed?.detail;

    if (typeof detail === "string" && detail.trim()) {
      return detail;
    }

    if (Array.isArray(detail) && detail.length > 0) {
      const first = detail[0];
      if (typeof first?.msg === "string" && first.msg.trim()) {
        return first.msg;
      }
      if (typeof first?.message === "string" && first.message.trim()) {
        return first.message;
      }
    }
  } catch {
    // Ignore JSON parsing errors and keep plain-text fallback.
  }

  return body || `Request failed: ${status}`;
}

function getMethod(init?: RequestInit): string {
  return (init?.method || "GET").toUpperCase();
}

function isRetryable(method: string, path: string): boolean {
  return method === "GET" || path === "/me/login";
}

function networkFailureMessage(path: string): string {
  return `Network error while calling ${path}. Ensure backend is running at ${API_BASE} and CORS allows your frontend port.`;
}

export function normalizeBackendDownloadUrl(url: string): string {
  const trimmed = (url || "").trim();
  if (!trimmed) return trimmed;

  if (trimmed.startsWith("/")) {
    return `${API_BASE}${trimmed}`;
  }

  try {
    const parsed = new URL(trimmed);
    const backend = new URL(API_BASE);
    const localHosts = new Set(["localhost", "127.0.0.1", "::1"]);

    // If backend mistakenly returns localhost in production, align it to configured API base.
    if (localHosts.has(parsed.hostname.toLowerCase()) && !localHosts.has(backend.hostname.toLowerCase())) {
      parsed.protocol = backend.protocol;
      parsed.host = backend.host;
      return parsed.toString();
    }
    return parsed.toString();
  } catch {
    return trimmed;
  }
}

async function fetchWithTimeout(url: string, init?: RequestInit, timeoutMs = DEFAULT_REQUEST_TIMEOUT_MS): Promise<Response> {
  const externalSignal = init?.signal;
  if (externalSignal) {
    return fetch(url, {
      ...init,
      cache: "no-store",
    });
  }

  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), timeoutMs);
  try {
    return await fetch(url, {
      ...init,
      signal: controller.signal,
      cache: "no-store",
    });
  } finally {
    clearTimeout(timeoutId);
  }
}

async function apiRequest<T>(path: string, init?: RequestInit, auth = true, timeoutMs = DEFAULT_REQUEST_TIMEOUT_MS): Promise<T> {
  const headers = new Headers(init?.headers || {});
  const body = init?.body;
  const hasFormDataBody = typeof FormData !== "undefined" && body instanceof FormData;
  if (!hasFormDataBody) {
    headers.set("Content-Type", headers.get("Content-Type") || "application/json");
  }
  if (auth) {
    const token = getToken();
    if (token) headers.set("Authorization", `Bearer ${token}`);
  }

  const method = getMethod(init);
  let attempts = 0;
  const maxAttempts = isRetryable(method, path) ? 2 : 1;
  let lastError: unknown = null;

  while (attempts < maxAttempts) {
    attempts += 1;

    let res: Response;
    try {
      res = await fetchWithTimeout(`${API_BASE}${path}`, {
        ...init,
        headers,
      }, timeoutMs);
    } catch (err) {
      lastError = err;
      if (attempts < maxAttempts) {
        await sleep(250);
        continue;
      }
      if (err instanceof DOMException && err.name === "AbortError") {
        throw new Error(`Request timeout for ${path}. Backend is slow or unavailable.`);
      }
      throw new Error(networkFailureMessage(path));
    }

    if (!res.ok) {
      const responseBody = await res.text();
      if (res.status === 401 && auth) {
        clearToken();
      }

      const message =
        res.status === 401 && auth
          ? "Session expired. Please login again."
          : parseApiErrorMessage(responseBody, res.status);

      if (attempts < maxAttempts && res.status >= 500) {
        await sleep(250);
        continue;
      }
      throw new Error(message);
    }

    const contentType = res.headers.get("content-type") || "";
    if (contentType.includes("application/json")) {
      return (await res.json()) as T;
    }

    return (await res.text()) as unknown as T;
  }

  if (lastError instanceof Error) {
    throw lastError;
  }
  throw new Error(`Request failed for ${path}`);
}

export type User = {
  id: string;
  username: string;
  role: "HOD" | "TEACHER";
  is_active: boolean;
  created_at: string;
  is_developer?: boolean;
};

export type ChatSession = {
  id: string;
  user_id: string;
  class_id: string | null;
  title: string;
  created_at: string;
  updated_at: string;
};

export type ChatMessage = {
  id: string;
  session_id: string;
  role: "USER" | "ASSISTANT" | "TOOL";
  content: string;
  tool_output?: Record<string, unknown> | null;
  created_at: string;
};

export type ClassItem = {
  id: string;
  academic_year: string;
  year_of_study: number;
  section: string;
  label: string;
  student_count: number;
  created_by_user_id: string;
  created_at: string;
};

export type ClassStats = {
  classes: number;
  students: number;
  years: number;
  sections: number;
  academic_years: number;
};

export type BulkClassResult = {
  created_count: number;
  existing_count: number;
  created_classes: ClassItem[];
  existing_classes: ClassItem[];
};

export type ClassDeleteAllResult = {
  deleted_classes: number;
  message: string;
};

export type AdminStats = {
  teachers: number;
  students: number;
  classes: number;
};

export type TeacherItem = {
  id: string;
  user_id: string;
  emp_id: string;
  name: string;
  designation: string;
  phone: string | null;
  email: string | null;
  department: string;
  user: {
    id: string;
    username: string;
    role: "HOD" | "TEACHER";
    is_active: boolean;
    created_at: string;
  };
};

export type TeacherImportResult = {
  processed_rows: number;
  created_teachers: number;
  updated_teachers: number;
  passwords_reset: number;
  errors: Array<{ row: number; message: string }>;
};

export type ActionResult = {
  message: string;
};

export type StudentImportResult = {
  class_id: string;
  processed_rows: number;
  created_students: number;
  updated_students: number;
  enrollments_created: number;
  errors: Array<{ row: number; message: string }>;
};

export type AdminPurgeAction = "students" | "classes" | "teachers" | "chat" | "audit" | "all_non_hod";

export type AdminPurgeResult = {
  action: AdminPurgeAction;
  deleted: Record<string, number>;
  message: string;
};

export type RuntimeRequestEvent = {
  timestamp: string;
  method: string;
  path: string;
  status_code: number;
  duration_ms: number;
  is_slow: boolean;
  is_server_error: boolean;
};

export type DeveloperAuditEvent = {
  created_at: string;
  action: string;
  entity_type: string;
  entity_id: string;
  actor_user_id: string | null;
  details?: Record<string, unknown> | null;
};

export type DeveloperInsights = {
  generated_at: string;
  runtime_window_hours: number;
  slow_requests_window_count: number;
  server_errors_window_count: number;
  audit_events_24h: number;
  import_failures_24h: number;
  destructive_actions_24h: number;
  recent_slow_requests: RuntimeRequestEvent[];
  recent_server_errors: RuntimeRequestEvent[];
  recent_risky_audit_events: DeveloperAuditEvent[];
};

export async function login(username: string, password: string) {
  return apiRequest<{ access_token: string; token_type: string }>(
    "/me/login",
    {
      method: "POST",
      body: JSON.stringify({ username, password }),
    },
    false,
  );
}

export async function getMe() {
  return apiRequest<User>("/me");
}

export async function listChats(limit = 80) {
  return apiRequest<ChatSession[]>(`/chat/sessions?limit=${limit}`);
}

export async function createChat(title?: string, classId?: string) {
  return apiRequest<ChatSession>("/chat/sessions", {
    method: "POST",
    body: JSON.stringify({ title, class_id: classId ?? null }),
  });
}

export async function listMessages(sessionId: string) {
  return apiRequest<ChatMessage[]>(`/chat/sessions/${sessionId}/messages`);
}

export async function sendMessage(
  sessionId: string,
  message: string,
  scope?: { scopeYear?: number; scopeSection?: string },
) {
  return apiRequest<{
    assistant_message: ChatMessage;
    tool_output: Record<string, unknown>;
    memory_summary: string;
  }>(`/chat/sessions/${sessionId}/messages`, {
    method: "POST",
    body: JSON.stringify({
      message,
      scope_year: scope?.scopeYear ?? null,
      scope_section: scope?.scopeSection ?? null,
    }),
  }, true, 20_000);
}

export async function clearChatMessages(sessionId: string) {
  return apiRequest<ActionResult>(`/chat/sessions/${sessionId}/messages`, {
    method: "DELETE",
  });
}

export async function deleteChatSession(sessionId: string) {
  return apiRequest<ActionResult>(`/chat/sessions/${sessionId}`, {
    method: "DELETE",
  });
}

export async function listClasses() {
  return apiRequest<ClassItem[]>("/classes");
}

export async function getClassStats() {
  return apiRequest<ClassStats>("/classes/stats");
}

export async function createClass(payload: {
  academic_year: string;
  year_of_study: number;
  section: string;
  label?: string;
}) {
  return apiRequest<ClassItem>("/classes", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function updateClass(
  classId: string,
  payload: Partial<{
    academic_year: string;
    year_of_study: number;
    section: string;
  }>,
) {
  return apiRequest<ClassItem>(`/classes/${classId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export async function deleteClass(classId: string) {
  return apiRequest<ActionResult>(`/classes/${classId}`, {
    method: "DELETE",
  });
}

export async function deleteAllClasses(allUsers = false) {
  const query = allUsers ? "?all_users=true" : "";
  return apiRequest<ClassDeleteAllResult>(`/classes${query}`, {
    method: "DELETE",
  });
}

export async function bulkGenerateClasses(payload: {
  academic_year: string;
  years: number[];
  sections: string[];
  label_prefix: string;
}) {
  return apiRequest<BulkClassResult>("/classes/bulk-generate", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function importStudents(payload: {
  academicYear: string;
  yearOfStudy: string;
  section: string;
  classLabel: string;
  classId?: string;
  file: File;
}) {
  const form = new FormData();
  form.set("academic_year", payload.academicYear);
  form.set("year_of_study", payload.yearOfStudy);
  form.set("section", payload.section);
  form.set("class_label", payload.classLabel);
  if (payload.classId) {
    form.set("class_id", payload.classId);
  }
  form.set("file", payload.file);
  return apiRequest<StudentImportResult>(
    "/import-export/import/students",
    {
      method: "POST",
      body: form,
    },
    true,
  );
}

export async function exportClassToken(classId: string) {
  return apiRequest<{ download_url: string; expires_at: string }>(`/import-export/export/${classId}/token`);
}

export async function listTeachers() {
  return apiRequest<TeacherItem[]>("/teachers");
}

export async function listDeveloperAccounts() {
  return apiRequest<TeacherItem[]>("/teachers/developers");
}

export async function createTeacher(payload: {
  username: string;
  password: string;
  emp_id: string;
  name: string;
  designation: string;
  phone?: string;
  email?: string;
  department?: string;
}) {
  return apiRequest<TeacherItem>("/teachers", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function updateTeacher(
  teacherId: string,
  payload: Partial<{
    emp_id: string;
    name: string;
    designation: string;
    phone: string | null;
    email: string | null;
    department: string;
  }>,
) {
  return apiRequest<TeacherItem>(`/teachers/${teacherId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export async function resetTeacherPassword(teacherId: string, newPassword: string) {
  return apiRequest<ActionResult>(`/teachers/${teacherId}/reset-password`, {
    method: "POST",
    body: JSON.stringify({ new_password: newPassword }),
  });
}

export async function updateTeacherAccess(teacherId: string, isActive: boolean) {
  return apiRequest<ActionResult>(`/teachers/${teacherId}/access`, {
    method: "POST",
    body: JSON.stringify({ is_active: isActive }),
  });
}

export async function deleteTeacher(teacherId: string) {
  return apiRequest<ActionResult>(`/teachers/${teacherId}`, {
    method: "DELETE",
  });
}

export async function importTeachers(file: File) {
  const form = new FormData();
  form.set("file", file);
  return apiRequest<TeacherImportResult>(
    "/teachers/import",
    {
      method: "POST",
      body: form,
    },
    true,
  );
}

export async function getAdminStats() {
  return apiRequest<AdminStats>("/admin/stats");
}

export async function seedHod(payload: { username: string; password: string }) {
  return apiRequest<{ message: string }>("/admin/seed-hod", {
    method: "POST",
    body: JSON.stringify(payload),
  }, false);
}

export async function adminPurge(payload: { action: AdminPurgeAction; confirm_text: string }) {
  return apiRequest<AdminPurgeResult>("/admin/purge", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function getDeveloperInsights() {
  return apiRequest<DeveloperInsights>("/admin/developer-insights");
}

export async function clearDeveloperInsights() {
  return apiRequest<ActionResult>("/admin/developer-insights/clear", {
    method: "POST",
    body: JSON.stringify({}),
  });
}
