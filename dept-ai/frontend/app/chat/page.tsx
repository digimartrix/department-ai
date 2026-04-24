"use client";

import { type FormEvent, useEffect, useMemo, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  BadgeCheck,
  Clock3,
  Eraser,
  MessageSquareText,
  Plus,
  Search,
  SendHorizontal,
  Sparkles,
  Trash2,
} from "lucide-react";

import { AppShell } from "@/components/app-shell";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
  ChatMessage,
  ChatSession,
  clearChatMessages,
  createChat,
  deleteChatSession,
  listClasses,
  listChats,
  listMessages,
  normalizeBackendDownloadUrl,
  sendMessage,
} from "@/lib/api";
import { getToken } from "@/lib/auth";
import { cn } from "@/lib/utils";

function formatTime(value: string | undefined): string {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  return date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

function formatDateTime(value: string | undefined): string {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  return date.toLocaleString([], {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function parseExportMessage(content: string): { url: string; expiresAt?: string } | null {
  const lines = content.split("\n").map((line) => line.trim()).filter(Boolean);
  if (!lines.length || !/^export link generated/i.test(lines[0])) return null;
  const url = lines.find((line) => /^https?:\/\//i.test(line));
  if (!url) return null;
  const expiresLine = lines.find((line) => /^expires at:/i.test(line));
  return {
    url: normalizeBackendDownloadUrl(url),
    expiresAt: expiresLine ? expiresLine.replace(/^expires at:\s*/i, "").trim() : undefined,
  };
}

const starterPrompts = [
  "count students",
  "list students",
  "list teachers",
  "details about student <name>",
  "details about teacher <name>",
  "top cgpa",
  "/export <class_id>",
];

export default function ChatPage() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const messagesEndRef = useRef<HTMLDivElement | null>(null);

  const [message, setMessage] = useState("");
  const [sessionSearch, setSessionSearch] = useState("");
  const [selectedSessionId, setSelectedSessionId] = useState<string | null>(null);
  const [chatInfo, setChatInfo] = useState<string | null>(null);
  const [chatError, setChatError] = useState<string | null>(null);
  const [scopeYear, setScopeYear] = useState<string>("");
  const [scopeSection, setScopeSection] = useState<string>("");
  const [mobilePane, setMobilePane] = useState<"chat" | "sessions">("chat");

  useEffect(() => {
    if (!getToken()) router.push("/login");
  }, [router]);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const sessionFromQuery = params.get("session");
    if (sessionFromQuery) {
      setSelectedSessionId(sessionFromQuery);
    }
  }, []);

  const sessionsQuery = useQuery({ queryKey: ["chat-sessions"], queryFn: () => listChats(), retry: false });
  const classesQuery = useQuery({ queryKey: ["classes"], queryFn: () => listClasses(), retry: false });

  const availableYears = useMemo(() => {
    const years = new Set<number>();
    for (const item of classesQuery.data || []) years.add(item.year_of_study);
    return Array.from(years).sort((a, b) => a - b);
  }, [classesQuery.data]);

  const availableSections = useMemo(() => {
    const rows = classesQuery.data || [];
    const filtered = scopeYear ? rows.filter((row) => row.year_of_study === Number(scopeYear)) : rows;
    const sections = new Set<string>();
    for (const item of filtered) sections.add(item.section.toUpperCase());
    return Array.from(sections).sort();
  }, [classesQuery.data, scopeYear]);

  useEffect(() => {
    if (scopeSection && !availableSections.includes(scopeSection.toUpperCase())) {
      setScopeSection("");
    }
  }, [availableSections, scopeSection]);

  useEffect(() => {
    if (!selectedSessionId && sessionsQuery.data?.length) {
      setSelectedSessionId(sessionsQuery.data[0].id);
    }
  }, [sessionsQuery.data, selectedSessionId]);

  const messagesQuery = useQuery({
    queryKey: ["chat-messages", selectedSessionId],
    queryFn: () => listMessages(selectedSessionId as string),
    enabled: Boolean(selectedSessionId),
  });

  const createSessionMutation = useMutation({
    mutationFn: () => createChat("New Chat"),
    onSuccess: (newSession) => {
      setChatError(null);
      setChatInfo("New chat created.");
      queryClient.setQueryData<ChatSession[]>(["chat-sessions"], (current) => {
        const existing = current || [];
        const withoutNew = existing.filter((session) => session.id !== newSession.id);
        return [newSession, ...withoutNew].sort((a, b) => b.updated_at.localeCompare(a.updated_at));
      });
      setSelectedSessionId(newSession.id);
    },
    onError: (err) => {
      setChatInfo(null);
      setChatError(err instanceof Error ? err.message : "Failed to create chat");
    },
  });

  const clearMessagesMutation = useMutation({
    mutationFn: (sessionId: string) => clearChatMessages(sessionId),
    onSuccess: (result, sessionId) => {
      setChatError(null);
      setChatInfo(result.message || "Messages cleared.");
      queryClient.setQueryData(["chat-messages", sessionId], []);
      queryClient.invalidateQueries({ queryKey: ["chat-sessions"] });
    },
    onError: (err) => {
      setChatInfo(null);
      setChatError(err instanceof Error ? err.message : "Failed to clear messages");
    },
  });

  const deleteSessionMutation = useMutation({
    mutationFn: (sessionId: string) => deleteChatSession(sessionId),
    onSuccess: (result, sessionId) => {
      setChatError(null);
      setChatInfo(result.message || "Chat deleted.");
      const current = queryClient.getQueryData<ChatSession[]>(["chat-sessions"]) || [];
      const next = current.filter((item) => item.id !== sessionId);
      queryClient.setQueryData<ChatSession[]>(["chat-sessions"], next);
      queryClient.removeQueries({ queryKey: ["chat-messages", sessionId] });
      if (selectedSessionId === sessionId) {
        setSelectedSessionId(next[0]?.id ?? null);
      }
      queryClient.invalidateQueries({ queryKey: ["chat-sessions"] });
    },
    onError: (err) => {
      setChatInfo(null);
      setChatError(err instanceof Error ? err.message : "Failed to delete chat");
    },
  });

  const sendMessageMutation = useMutation<
    Awaited<ReturnType<typeof sendMessage>>,
    Error,
    { sessionId: string; message: string; scopeYear?: number; scopeSection?: string },
    { previousMessages: ChatMessage[]; sessionId: string; originalMessage: string }
  >({
    mutationFn: (payload) =>
      sendMessage(payload.sessionId, payload.message, {
        scopeYear: payload.scopeYear,
        scopeSection: payload.scopeSection,
      }),
    onMutate: async (payload) => {
      setChatInfo(null);
      setChatError(null);
      const queryKey = ["chat-messages", payload.sessionId] as const;
      await queryClient.cancelQueries({ queryKey });
      const previousMessages = queryClient.getQueryData<ChatMessage[]>(queryKey) ?? [];
      const optimisticMessage: ChatMessage = {
        id: `optimistic-${Date.now()}`,
        session_id: payload.sessionId,
        role: "USER",
        content: payload.message,
        tool_output: null,
        created_at: new Date().toISOString(),
      };
      queryClient.setQueryData<ChatMessage[]>(queryKey, [...previousMessages, optimisticMessage]);
      setMessage("");
      return { previousMessages, sessionId: payload.sessionId, originalMessage: payload.message };
    },
    onSuccess: (_response, payload) => {
      queryClient.invalidateQueries({ queryKey: ["chat-messages", payload.sessionId] });
      queryClient.setQueryData<ChatSession[]>(["chat-sessions"], (current) => {
        if (!current) return current;
        return current
          .map((session) =>
            session.id === payload.sessionId ? { ...session, updated_at: new Date().toISOString() } : session,
          )
          .sort((a, b) => b.updated_at.localeCompare(a.updated_at));
      });
    },
    onError: (err, _payload, context) => {
      if (context) {
        queryClient.setQueryData<ChatMessage[]>(["chat-messages", context.sessionId], context.previousMessages);
        if (!message.trim()) {
          setMessage(context.originalMessage);
        }
      }
      setChatInfo(null);
      setChatError(err instanceof Error ? err.message : "Failed to send message");
    },
  });

  const sessionTitle = useMemo(() => {
    const match = sessionsQuery.data?.find((s) => s.id === selectedSessionId);
    return match?.title ?? "New Chat";
  }, [selectedSessionId, sessionsQuery.data]);

  const filteredSessions = useMemo(() => {
    const sessions = sessionsQuery.data || [];
    const query = sessionSearch.trim().toLowerCase();
    if (!query) return sessions;
    return sessions.filter((session) => session.title.toLowerCase().includes(query));
  }, [sessionSearch, sessionsQuery.data]);

  const activeScopeLabel = useMemo(() => {
    const parts: string[] = [];
    if (scopeYear) parts.push(`Year ${scopeYear}`);
    if (scopeSection) parts.push(`Section ${scopeSection.toUpperCase()}`);
    return parts.length ? parts.join(" • ") : "All classes";
  }, [scopeSection, scopeYear]);
  const hasMessages = (messagesQuery.data?.length ?? 0) > 0;

  useEffect(() => {
    if (!messagesEndRef.current) return;
    messagesEndRef.current.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messagesQuery.data?.length, selectedSessionId, sendMessageMutation.isPending]);

  async function handleSend(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmedMessage = message.trim();
    if (!trimmedMessage) return;

    let sessionId = selectedSessionId;
    if (!sessionId) {
      try {
        const created = await createSessionMutation.mutateAsync();
        sessionId = created.id;
        setSelectedSessionId(created.id);
      } catch (err) {
        setChatInfo(null);
        setChatError(err instanceof Error ? err.message : "Failed to create chat");
        return;
      }
    }

    sendMessageMutation.mutate({
      sessionId,
      message: trimmedMessage,
      scopeYear: scopeYear ? Number(scopeYear) : undefined,
      scopeSection: scopeSection || undefined,
    });
  }

  return (
    <AppShell title="Chat">
      <div className="panel-in mb-3 grid grid-cols-2 gap-2 xl:hidden">
        <Button
          type="button"
          variant={mobilePane === "chat" ? "default" : "outline"}
          className="h-9 rounded-xl"
          onClick={() => setMobilePane("chat")}
        >
          Conversation
        </Button>
        <Button
          type="button"
          variant={mobilePane === "sessions" ? "default" : "outline"}
          className="h-9 rounded-xl"
          onClick={() => setMobilePane("sessions")}
        >
          Sessions ({sessionsQuery.data?.length ?? 0})
        </Button>
      </div>
      <div className="panel-in grid gap-5 xl:grid-cols-[340px_minmax(0,1fr)]">
        <Card
          className={cn(
            "h-[calc(100dvh-8.5rem)] max-h-[calc(100dvh-8.5rem)] min-h-0 flex-col overflow-hidden rounded-3xl border border-slate-200/90 bg-white/90 shadow-[0_18px_45px_-38px_rgba(15,23,42,0.6)] backdrop-blur-sm xl:flex xl:h-[74vh] xl:max-h-[780px] xl:min-h-[600px]",
            mobilePane === "sessions" ? "flex" : "hidden xl:flex",
          )}
        >
          <CardHeader className="space-y-4 border-b border-slate-200/90 pb-4">
            <div className="flex items-center justify-between gap-2">
              <CardTitle className="text-xl font-semibold tracking-tight">Sessions</CardTitle>
              <Button
                size="sm"
                className="h-9 rounded-full px-4 shadow-[0_10px_26px_-18px_rgba(6,182,212,0.9)]"
                onClick={() => createSessionMutation.mutate()}
                disabled={createSessionMutation.isPending}
              >
                <Plus className="mr-1 h-4 w-4" /> New
              </Button>
            </div>
            <p className="text-sm text-mutedForeground">Track every class conversation, export, and audit request.</p>

            <div className="relative">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
              <Input
                value={sessionSearch}
                onChange={(event) => setSessionSearch(event.target.value)}
                placeholder="Search session titles"
                className="h-10 rounded-xl border-slate-200 bg-slate-50 pl-9 text-sm focus-visible:ring-cyan-500/40"
              />
            </div>

            <div className="rounded-xl border border-slate-200 bg-slate-50/80 px-3 py-2 text-xs text-slate-600">
              <span className="font-semibold text-slate-800">{sessionsQuery.data?.length ?? 0}</span> total sessions
              {sessionSearch.trim() && (
                <span>
                  {" "}
                  · <span className="font-semibold text-slate-800">{filteredSessions.length}</span> visible
                </span>
              )}
            </div>
          </CardHeader>

          <CardContent className="flex-1 space-y-2 overflow-y-auto p-3">
            {filteredSessions.map((session) => (
              <div
                key={session.id}
                className={cn(
                  "rounded-2xl border transition",
                  session.id === selectedSessionId
                    ? "border-cyan-500/60 bg-cyan-500/10 shadow-[inset_0_0_0_1px_rgba(6,182,212,0.35),0_14px_28px_-22px_rgba(6,182,212,0.9)]"
                    : "border-slate-200 bg-white hover:border-slate-300 hover:bg-slate-50/90",
                )}
              >
                <div className="flex items-start gap-2 px-3 pb-3 pt-3">
                  <button
                    type="button"
                    onClick={() => setSelectedSessionId(session.id)}
                    className="min-w-0 flex-1 text-left"
                  >
                    <p className="truncate text-base font-semibold text-slate-900">{session.title}</p>
                    <p className="mt-1 inline-flex items-center gap-1 text-xs text-slate-500">
                      <Clock3 className="h-3.5 w-3.5" /> {formatTime(session.updated_at) || "recent"}
                    </p>
                  </button>
                  <Button
                    size="sm"
                    variant="outline"
                    className="h-8 rounded-lg border-red-200 px-2 text-xs text-red-700 hover:bg-red-50"
                    onClick={() => {
                      if (!window.confirm(`Delete chat "${session.title}"?`)) return;
                      deleteSessionMutation.mutate(session.id);
                    }}
                    disabled={deleteSessionMutation.isPending}
                  >
                    <Trash2 className="h-3.5 w-3.5" /> Delete
                  </Button>
                </div>
              </div>
            ))}
            {sessionsQuery.isLoading && (
              <div className="rounded-xl border border-slate-200 bg-slate-50 p-4 text-sm text-slate-600">Loading sessions...</div>
            )}
            {!sessionsQuery.isLoading && !filteredSessions.length && (
              <div className="rounded-xl border border-dashed border-slate-300 bg-slate-50 p-4 text-sm text-mutedForeground">
                {sessionSearch.trim()
                  ? "No matching sessions."
                  : "No sessions yet. Create one to start querying student/class data."}
              </div>
            )}
          </CardContent>
        </Card>

        <Card
          className={cn(
            "h-[calc(100dvh-8.5rem)] max-h-[calc(100dvh-8.5rem)] min-h-0 flex-col overflow-hidden rounded-3xl border border-slate-200 bg-white/90 shadow-[0_18px_45px_-38px_rgba(15,23,42,0.6)] backdrop-blur-sm xl:flex xl:h-[74vh] xl:max-h-[780px] xl:min-h-[600px]",
            mobilePane === "chat" ? "flex" : "hidden xl:flex",
          )}
        >
          <CardHeader className="space-y-3 border-b border-slate-200/90 pb-4">
            <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <div className="min-w-0">
                <CardTitle className="truncate text-2xl font-semibold tracking-tight">{sessionTitle}</CardTitle>
                <p className="mt-1 text-sm text-mutedForeground">Database-grounded answers only. No fabricated data.</p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <span className="inline-flex items-center gap-1 rounded-full border border-emerald-300 bg-emerald-50 px-3 py-1 text-xs font-semibold text-emerald-700">
                  <Sparkles className="h-3.5 w-3.5" /> DB Grounded
                </span>
                <span className="inline-flex items-center gap-1 rounded-full border border-slate-300 bg-white px-3 py-1 text-xs font-medium text-slate-600">
                  <BadgeCheck className="h-3.5 w-3.5 text-cyan-600" /> {activeScopeLabel}
                </span>
                <label className="inline-flex items-center gap-2 text-xs text-slate-600">
                  Year
                  <select
                    value={scopeYear}
                    onChange={(event) => setScopeYear(event.target.value)}
                    className="h-8 rounded-lg border border-slate-300 bg-white px-2 text-xs"
                  >
                    <option value="">All</option>
                    {availableYears.map((year) => (
                      <option key={year} value={year}>
                        {year}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="inline-flex items-center gap-2 text-xs text-slate-600">
                  Section
                  <select
                    value={scopeSection}
                    onChange={(event) => setScopeSection(event.target.value)}
                    className="h-8 rounded-lg border border-slate-300 bg-white px-2 text-xs"
                  >
                    <option value="">All</option>
                    {availableSections.map((section) => (
                      <option key={section} value={section}>
                        {section}
                      </option>
                    ))}
                  </select>
                </label>
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  className="h-8 rounded-lg border-slate-300 px-2"
                  onClick={() => {
                    if (!selectedSessionId) return;
                    if (!window.confirm("Clear all messages in this chat?")) return;
                    clearMessagesMutation.mutate(selectedSessionId);
                  }}
                  disabled={!selectedSessionId || clearMessagesMutation.isPending}
                >
                  <Eraser className="h-3.5 w-3.5" /> Clear Messages
                </Button>
              </div>
            </div>
          </CardHeader>

          <CardContent className="flex min-h-0 flex-1 flex-col gap-4 p-4">
            {chatInfo && (
              <p className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-700">
                {chatInfo}
              </p>
            )}
            {chatError && (
              <p className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">{chatError}</p>
            )}

            <div className="relative flex-1 overflow-hidden rounded-2xl border border-slate-200 bg-[linear-gradient(180deg,#f8fbff_0%,#f1f6fc_100%)]">
              <div className="h-full overflow-y-auto px-4 py-5 md:px-5">
                <div className="mx-auto flex w-full max-w-3xl flex-col gap-3">
                  {hasMessages && (
                    <div className="text-center">
                      <span className="inline-flex rounded-full border border-slate-200 bg-white px-3 py-1 text-[11px] font-medium tracking-wide text-slate-500">
                        Conversation started
                      </span>
                    </div>
                  )}
                  {messagesQuery.data?.map((msg) => {
                    const exportPayload = msg.role !== "USER" ? parseExportMessage(msg.content) : null;
                    return (
                      <div
                        key={msg.id}
                        className={cn(
                          "message-in flex",
                          msg.role === "USER" ? "justify-end" : "justify-start",
                        )}
                      >
                      <div
                        className={cn(
                          "max-w-[94%] px-4 py-3 text-[15px] leading-7 md:max-w-[80%]",
                          msg.role === "USER"
                            ? "rounded-2xl rounded-br-md bg-cyan-500 text-white shadow-[0_16px_28px_-20px_rgba(6,182,212,0.95)]"
                            : "rounded-2xl rounded-bl-md border border-slate-200 bg-white text-slate-800",
                        )}
                      >
                        <div className="mb-1 flex items-center justify-between gap-3">
                          <p className={cn("text-[11px] font-semibold uppercase tracking-[0.14em]", msg.role === "USER" ? "text-cyan-100" : "text-slate-500")}>
                            {msg.role === "USER" ? "You" : "Assistant"}
                          </p>
                          <p className={cn("text-[11px] font-medium", msg.role === "USER" ? "text-cyan-100/90" : "text-slate-400")}>
                            {formatDateTime(msg.created_at)}
                          </p>
                        </div>
                        {exportPayload ? (
                          <div className="space-y-2">
                            <p className="text-sm font-medium">Export link generated.</p>
                            <a
                              href={exportPayload.url}
                              target="_blank"
                              rel="noreferrer"
                              className={cn(
                                "inline-flex items-center rounded-lg border px-3 py-1.5 text-xs font-semibold",
                                msg.role === "USER"
                                  ? "border-cyan-200 bg-cyan-100 text-cyan-800"
                                  : "border-cyan-200 bg-cyan-50 text-cyan-700",
                              )}
                            >
                              Download CSV
                            </a>
                            {exportPayload.expiresAt && (
                              <p className={cn("text-xs", msg.role === "USER" ? "text-cyan-100/90" : "text-slate-500")}>
                                Expires: {exportPayload.expiresAt}
                              </p>
                            )}
                          </div>
                        ) : (
                          <p className="whitespace-pre-wrap break-words [overflow-wrap:anywhere]">{msg.content}</p>
                        )}
                      </div>
                    </div>
                    );
                  })}

                {sendMessageMutation.isPending && (
                  <div className="message-in flex justify-start">
                    <div className="max-w-[94%] rounded-2xl rounded-bl-md border border-slate-200 bg-white px-4 py-3 text-sm text-slate-700 md:max-w-[80%]">
                      <p className="mb-1 text-[11px] font-semibold uppercase tracking-[0.14em] text-slate-500">Assistant</p>
                      Thinking...
                    </div>
                  </div>
                )}

                {!messagesQuery.data?.length && (
                  <div className="rounded-2xl border border-dashed border-slate-300 bg-white/75 p-6">
                    <p className="inline-flex items-center gap-2 text-sm font-semibold text-slate-700">
                      <MessageSquareText className="h-4 w-4" /> Start a database-grounded conversation
                    </p>
                    <p className="mt-2 text-sm text-slate-500">
                      Ask in natural language. Scope is preselected by Year/Section controls above.
                    </p>
                    <div className="mt-4 flex flex-wrap gap-2.5">
                      {starterPrompts.map((cmd) => (
                        <button
                          key={cmd}
                          type="button"
                          onClick={() => setMessage(cmd)}
                          className="rounded-full border border-slate-300 bg-white px-3 py-1 text-xs font-semibold text-slate-700 hover:border-cyan-400 hover:text-cyan-700"
                        >
                          {cmd}
                        </button>
                      ))}
                    </div>
                  </div>
                )}
                  <div ref={messagesEndRef} />
                </div>
              </div>
            </div>

            <form
              className="rounded-2xl border border-slate-200 bg-white p-3 shadow-[0_18px_28px_-24px_rgba(15,23,42,0.75)]"
              onSubmit={handleSend}
            >
              <textarea
                value={message}
                onChange={(event) => setMessage(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === "Enter" && !event.shiftKey) {
                    event.preventDefault();
                    if (!message.trim()) return;
                    const form = event.currentTarget.form;
                    form?.requestSubmit();
                  }
                }}
                rows={2}
                placeholder="Ask about students, teachers, or classes. Example: list students in year 3 section B"
                className="w-full resize-none border-0 bg-transparent text-sm leading-6 text-slate-800 placeholder:text-slate-400 focus:outline-none"
              />
              <div className="mt-2 flex items-center justify-between gap-2 border-t border-slate-200 pt-3">
                <p className="text-xs text-slate-500">Press Enter to send, Shift+Enter for a new line.</p>
                <Button
                  type="submit"
                  disabled={createSessionMutation.isPending || sendMessageMutation.isPending || !message.trim()}
                  className="h-10 rounded-xl px-4"
                >
                  <SendHorizontal className="mr-1 h-4 w-4" /> Send
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}
