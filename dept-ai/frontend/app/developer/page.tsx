"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, Bug, DatabaseZap, RefreshCw, ShieldAlert, TimerReset } from "lucide-react";

import { AppShell } from "@/components/app-shell";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  clearDeveloperInsights,
  getDeveloperInsights,
  getMe,
} from "@/lib/api";
import { getToken } from "@/lib/auth";

function formatDateTime(value: string): string {
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return value;
  return parsed.toLocaleString();
}

export default function DeveloperPage() {
  const router = useRouter();
  const queryClient = useQueryClient();

  useEffect(() => {
    if (!getToken()) router.push("/login");
  }, [router]);

  const meQuery = useQuery({ queryKey: ["me"], queryFn: getMe, retry: false });
  const insightsQuery = useQuery({
    queryKey: ["developer-insights"],
    queryFn: getDeveloperInsights,
    retry: false,
    enabled: meQuery.data?.is_developer === true,
    refetchInterval: 15_000,
  });

  const clearMutation = useMutation({
    mutationFn: clearDeveloperInsights,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["developer-insights"] });
    },
  });

  if (meQuery.data && !meQuery.data.is_developer) {
    return (
      <AppShell title="Developer">
        <Card>
          <CardContent className="p-6 text-sm">Only configured developer accounts can access this page.</CardContent>
        </Card>
      </AppShell>
    );
  }

  return (
    <AppShell title="Developer">
      <div className="panel-in space-y-6">
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          <Card className="rounded-2xl border-slate-200 bg-white/85">
            <CardContent className="p-4">
              <p className="text-xs uppercase tracking-[0.15em] text-slate-500">Slow Requests (24h)</p>
              <p className="mt-2 text-2xl font-semibold">{insightsQuery.data?.slow_requests_window_count ?? 0}</p>
            </CardContent>
          </Card>
          <Card className="rounded-2xl border-slate-200 bg-white/85">
            <CardContent className="p-4">
              <p className="text-xs uppercase tracking-[0.15em] text-slate-500">Server Errors (24h)</p>
              <p className="mt-2 text-2xl font-semibold">{insightsQuery.data?.server_errors_window_count ?? 0}</p>
            </CardContent>
          </Card>
          <Card className="rounded-2xl border-slate-200 bg-white/85">
            <CardContent className="p-4">
              <p className="text-xs uppercase tracking-[0.15em] text-slate-500">Import Failures (24h)</p>
              <p className="mt-2 text-2xl font-semibold">{insightsQuery.data?.import_failures_24h ?? 0}</p>
            </CardContent>
          </Card>
          <Card className="rounded-2xl border-slate-200 bg-white/85">
            <CardContent className="p-4">
              <p className="text-xs uppercase tracking-[0.15em] text-slate-500">Destructive Actions (24h)</p>
              <p className="mt-2 text-2xl font-semibold">{insightsQuery.data?.destructive_actions_24h ?? 0}</p>
            </CardContent>
          </Card>
        </div>

        <Card className="rounded-2xl border-slate-200 bg-white/90">
          <CardHeader>
            <CardTitle className="inline-flex items-center gap-2 text-xl">
              <Bug className="h-5 w-5 text-cyan-700" /> Runtime Diagnostics
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            <div className="flex flex-wrap items-center gap-2 text-sm text-slate-600">
              <span className="inline-flex items-center gap-1 rounded-full border border-slate-200 bg-slate-50 px-3 py-1">
                <TimerReset className="h-4 w-4" />
                Window: {insightsQuery.data?.runtime_window_hours ?? 24}h
              </span>
              <span className="inline-flex items-center gap-1 rounded-full border border-slate-200 bg-slate-50 px-3 py-1">
                <DatabaseZap className="h-4 w-4" />
                Audit events: {insightsQuery.data?.audit_events_24h ?? 0}
              </span>
            </div>
            <div className="flex flex-wrap gap-2">
              <Button
                variant="outline"
                onClick={() => insightsQuery.refetch()}
                disabled={insightsQuery.isFetching}
                className="rounded-xl"
              >
                <RefreshCw className="h-4 w-4" /> {insightsQuery.isFetching ? "Refreshing..." : "Refresh"}
              </Button>
              <Button
                variant="outline"
                onClick={() => clearMutation.mutate()}
                disabled={clearMutation.isPending}
                className="rounded-xl border-amber-300 text-amber-700 hover:bg-amber-50"
              >
                <AlertTriangle className="h-4 w-4" /> {clearMutation.isPending ? "Clearing..." : "Clear Runtime Log"}
              </Button>
            </div>
            <p className="text-xs text-slate-500">
              Generated at {insightsQuery.data ? formatDateTime(insightsQuery.data.generated_at) : "-"}
            </p>
          </CardContent>
        </Card>

        <div className="grid gap-6 xl:grid-cols-2">
          <Card className="rounded-2xl border-slate-200 bg-white/90">
            <CardHeader>
              <CardTitle className="text-lg">Recent Slow Requests</CardTitle>
            </CardHeader>
            <CardContent className="space-y-2 text-sm">
              {(insightsQuery.data?.recent_slow_requests || []).map((event, idx) => (
                <div key={`${event.timestamp}-${idx}`} className="rounded-xl border border-slate-200 bg-slate-50 p-3">
                  <p className="font-medium">
                    {event.method} {event.path}
                  </p>
                  <p className="text-slate-600">
                    {event.status_code} • {event.duration_ms.toFixed(2)} ms • {formatDateTime(event.timestamp)}
                  </p>
                </div>
              ))}
              {!insightsQuery.data?.recent_slow_requests?.length && (
                <p className="rounded-xl border border-dashed border-slate-300 bg-slate-50 p-3 text-slate-500">
                  No slow requests recorded in the current window.
                </p>
              )}
            </CardContent>
          </Card>

          <Card className="rounded-2xl border-slate-200 bg-white/90">
            <CardHeader>
              <CardTitle className="text-lg">Recent Server Errors (5xx)</CardTitle>
            </CardHeader>
            <CardContent className="space-y-2 text-sm">
              {(insightsQuery.data?.recent_server_errors || []).map((event, idx) => (
                <div key={`${event.timestamp}-${idx}`} className="rounded-xl border border-red-200 bg-red-50/60 p-3">
                  <p className="font-medium">
                    {event.method} {event.path}
                  </p>
                  <p className="text-slate-700">
                    {event.status_code} • {event.duration_ms.toFixed(2)} ms • {formatDateTime(event.timestamp)}
                  </p>
                </div>
              ))}
              {!insightsQuery.data?.recent_server_errors?.length && (
                <p className="rounded-xl border border-dashed border-slate-300 bg-slate-50 p-3 text-slate-500">
                  No server errors recorded in the current window.
                </p>
              )}
            </CardContent>
          </Card>
        </div>

        <Card className="rounded-2xl border-slate-200 bg-white/90">
          <CardHeader>
            <CardTitle className="inline-flex items-center gap-2 text-lg">
              <ShieldAlert className="h-5 w-5 text-red-600" /> Risky Audit Events
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-2 text-sm">
            {(insightsQuery.data?.recent_risky_audit_events || []).map((event, idx) => (
              <div key={`${event.created_at}-${idx}`} className="rounded-xl border border-slate-200 bg-slate-50 p-3">
                <p className="font-medium">
                  {event.action} • {event.entity_type}:{event.entity_id}
                </p>
                <p className="text-slate-600">
                  Actor: {event.actor_user_id || "system"} • {formatDateTime(event.created_at)}
                </p>
                {event.details && (
                  <pre className="mt-2 overflow-x-auto rounded-lg border border-slate-200 bg-white p-2 text-xs text-slate-700">
                    {JSON.stringify(event.details, null, 2)}
                  </pre>
                )}
              </div>
            ))}
            {!insightsQuery.data?.recent_risky_audit_events?.length && (
              <p className="rounded-xl border border-dashed border-slate-300 bg-slate-50 p-3 text-slate-500">
                No risky audit events in the last 24 hours.
              </p>
            )}
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}
