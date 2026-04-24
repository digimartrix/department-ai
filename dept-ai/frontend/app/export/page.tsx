"use client";

import { useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { CheckCircle2, Download, Link2 } from "lucide-react";

import { AppShell } from "@/components/app-shell";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { exportClassToken, listClasses, normalizeBackendDownloadUrl } from "@/lib/api";
import { getToken } from "@/lib/auth";

function friendlyErrorText(error: string): string {
  try {
    const parsed = JSON.parse(error);
    const detail = parsed?.detail;

    if (Array.isArray(detail) && detail.length > 0) {
      if (detail.some((item) => item?.type === "uuid_parsing")) {
        return "Invalid class selection. Please choose a class from the list before generating export.";
      }

      if (typeof detail[0]?.msg === "string") {
        return detail[0].msg;
      }
    }

    if (typeof detail === "string") {
      return detail;
    }
  } catch {
    // Keep the original string when response is not JSON.
  }

  return error;
}

export default function ExportPage() {
  const router = useRouter();

  const [selectedClassId, setSelectedClassId] = useState("");
  const [downloadUrl, setDownloadUrl] = useState<string | null>(null);
  const [expiresAt, setExpiresAt] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [isGenerating, setIsGenerating] = useState(false);

  const classesQuery = useQuery({ queryKey: ["classes"], queryFn: listClasses, retry: false });

  useEffect(() => {
    if (!getToken()) router.push("/login");
  }, [router]);

  useEffect(() => {
    if (!classesQuery.data?.length) {
      setSelectedClassId("");
      return;
    }

    const stillValid = classesQuery.data.some((clazz) => clazz.id === selectedClassId);
    if (!stillValid) {
      setSelectedClassId(classesQuery.data[0].id);
    }
  }, [classesQuery.data, selectedClassId]);

  const selectedClass = useMemo(
    () => (classesQuery.data || []).find((clazz) => clazz.id === selectedClassId) || null,
    [classesQuery.data, selectedClassId],
  );

  const generate = async () => {
    setError(null);
    setDownloadUrl(null);
    setExpiresAt(null);

    if (!selectedClass) {
      setError("Choose a class before generating export.");
      return;
    }

    try {
      setIsGenerating(true);
      const res = await exportClassToken(selectedClass.id);
      setDownloadUrl(normalizeBackendDownloadUrl(res.download_url));
      setExpiresAt(res.expires_at);
    } catch (err) {
      const raw = err instanceof Error ? err.message : "Export failed";
      setError(friendlyErrorText(raw));
    } finally {
      setIsGenerating(false);
    }
  };

  return (
    <AppShell title="Export CSV">
      <div className="panel-in grid gap-6 xl:grid-cols-[1.2fr_1fr]">
        <Card className="rounded-2xl border-slate-200 bg-white/90">
          <CardHeader>
            <CardTitle>Generate Secure Export Link</CardTitle>
            <p className="text-sm text-mutedForeground">
              Select a class and generate a time-limited CSV download URL. Export always follows role-based access control.
            </p>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="space-y-1.5">
              <p className="text-xs font-semibold uppercase tracking-[0.14em] text-slate-500">Choose Class</p>
              <select
                className="h-11 w-full rounded-md border border-border bg-white px-3 text-sm"
                value={selectedClassId}
                onChange={(e) => setSelectedClassId(e.target.value)}
                disabled={!classesQuery.data?.length}
              >
                {(classesQuery.data || []).map((clazz) => (
                  <option key={clazz.id} value={clazz.id}>
                    Year {clazz.year_of_study} - Section {clazz.section} ({clazz.academic_year})
                  </option>
                ))}
              </select>
            </div>

            {selectedClass && (
              <div className="rounded-xl border border-slate-200 bg-slate-50 p-3 text-sm">
                <p className="font-semibold text-slate-800">Year {selectedClass.year_of_study} - Section {selectedClass.section}</p>
                <p className="mt-1 text-xs text-slate-500">Academic Year: {selectedClass.academic_year}</p>
                <p className="mt-1 text-xs text-slate-500">Students: {selectedClass.student_count ?? 0}</p>
              </div>
            )}

            {!classesQuery.data?.length && (
              <p className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-800">
                No classes found. Create classes in the Classes page first.
              </p>
            )}

            <Button onClick={generate} disabled={!selectedClass || isGenerating} className="w-full rounded-xl sm:w-auto">
              <Download className="h-4 w-4" /> {isGenerating ? "Generating..." : "Generate Export Link"}
            </Button>

            {error && <p className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>}

            {downloadUrl && (
              <div className="rounded-xl border border-emerald-200 bg-emerald-50/70 p-4 text-sm">
                <p className="inline-flex items-center gap-2 font-semibold text-emerald-800">
                  <CheckCircle2 className="h-4 w-4" /> Export link ready
                </p>
                <a className="mt-2 block break-all text-cyan-700 underline" href={downloadUrl} target="_blank" rel="noreferrer">
                  <span className="inline-flex items-center gap-1">
                    <Link2 className="h-3.5 w-3.5" /> {downloadUrl}
                  </span>
                </a>
                {expiresAt && (
                  <p className="mt-2 text-xs text-emerald-700">
                    Expires: {new Date(expiresAt).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" })}
                  </p>
                )}
              </div>
            )}
          </CardContent>
        </Card>

        <Card className="rounded-2xl border-slate-200 bg-white/90">
          <CardHeader>
            <CardTitle>Available Classes</CardTitle>
            <p className="text-sm text-mutedForeground">Click any class to select it instantly.</p>
          </CardHeader>
          <CardContent className="max-h-[65vh] space-y-2 overflow-y-auto pr-1 text-sm">
            {(classesQuery.data || []).map((clazz) => (
              <button
                key={clazz.id}
                className={`w-full rounded-xl border px-3 py-3 text-left transition ${
                  selectedClassId === clazz.id
                    ? "border-cyan-400 bg-cyan-50"
                    : "border-border bg-white hover:border-slate-300 hover:bg-slate-50"
                }`}
                onClick={() => setSelectedClassId(clazz.id)}
              >
                <p className="font-medium">
                  Year {clazz.year_of_study} - Section {clazz.section}
                </p>
                <p className="text-xs text-slate-500">{clazz.academic_year}</p>
                <p className="mt-1 text-xs text-slate-500">Students: {clazz.student_count ?? 0}</p>
              </button>
            ))}
            {!classesQuery.data?.length && <p className="text-mutedForeground">No classes available.</p>}
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}
