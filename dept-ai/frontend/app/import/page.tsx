"use client";

import { useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, FileSpreadsheet, Info, Layers3 } from "lucide-react";

import { AppShell } from "@/components/app-shell";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { AdminStats, ClassItem, StudentImportResult, importStudents, listClasses } from "@/lib/api";
import { getToken } from "@/lib/auth";
import { cn } from "@/lib/utils";

export default function ImportPage() {
  const router = useRouter();
  const queryClient = useQueryClient();

  const [selectedClassId, setSelectedClassId] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [error, setError] = useState<string | null>(null);

  const [result, setResult] = useState<StudentImportResult | null>(null);

  useEffect(() => {
    if (!getToken()) router.push("/login");
  }, [router]);

  const classesQuery = useQuery({
    queryKey: ["classes"],
    queryFn: listClasses,
    retry: false,
  });

  const selectedClass = useMemo(
    () => (classesQuery.data || []).find((clazz) => clazz.id === selectedClassId) || null,
    [classesQuery.data, selectedClassId],
  );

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

  const submitMutation = useMutation({
    mutationFn: async () => {
      if (!file) throw new Error("Please select CSV/XLSX file");
      if (!selectedClass) throw new Error("No class selected. Create a class first in the Classes page.");

      return importStudents({
        academicYear: selectedClass.academic_year,
        yearOfStudy: String(selectedClass.year_of_study),
        section: selectedClass.section,
        classLabel: selectedClass.label,
        file,
      });
    },
    onSuccess: (data) => {
      setError(null);
      setResult(data);
      if (selectedClass && data.enrollments_created > 0) {
        queryClient.setQueryData<ClassItem[]>(["classes"], (current) => {
          return (current || [])
            .map((item) =>
              item.id === selectedClass.id
                ? { ...item, student_count: Math.max(0, (item.student_count || 0) + data.enrollments_created) }
                : item,
            )
            .slice()
            .sort((a, b) => b.created_at.localeCompare(a.created_at));
        });
      }
      if (data.created_students > 0) {
        queryClient.setQueryData<AdminStats>(["admin-stats"], (current) =>
          current ? { ...current, students: Math.max(0, current.students + data.created_students) } : current,
        );
      }
      if (data.processed_rows === 0) {
        setError("No rows were detected from the file. Check whether the sheet has data rows below the header.");
      }
    },
    onError: (err) => {
      setError(err instanceof Error ? err.message : "Import failed");
    },
  });

  const completionState = useMemo(() => {
    if (!result) return null;
    if (result.errors.length > 0) return "partial";
    return "clean";
  }, [result]);

  return (
    <AppShell title="Import Students">
      <div className="panel-in grid gap-6 xl:grid-cols-[1.15fr_1fr]">
        <div className="space-y-6">
          <Card className="rounded-2xl border-slate-200 bg-white/90">
            <CardHeader>
              <CardTitle className="inline-flex items-center gap-2">
                <Layers3 className="h-5 w-5 text-cyan-700" /> Step 1: Select Class From Classes Page
              </CardTitle>
              <p className="text-sm text-mutedForeground">
                Select the class you already created in Classes. Import will use the same year/section metadata automatically.
              </p>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="space-y-1.5">
                <p className="text-xs font-semibold uppercase tracking-[0.12em] text-slate-500">Class</p>
                <select
                  className="h-10 w-full rounded-md border border-border bg-white px-3 text-sm"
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
                <div className="grid gap-3 rounded-xl border border-slate-200 bg-slate-50 p-3 text-sm sm:grid-cols-2">
                  <div>
                    <p className="text-xs uppercase tracking-[0.1em] text-slate-500">Academic Year</p>
                    <p className="mt-1 font-medium text-slate-700">{selectedClass.academic_year}</p>
                  </div>
                  <div>
                    <p className="text-xs uppercase tracking-[0.1em] text-slate-500">Year</p>
                    <p className="mt-1 font-medium text-slate-700">Year {selectedClass.year_of_study}</p>
                  </div>
                  <div>
                    <p className="text-xs uppercase tracking-[0.1em] text-slate-500">Section</p>
                    <p className="mt-1 font-medium text-slate-700">Section {selectedClass.section}</p>
                  </div>
                </div>
              )}

              {!classesQuery.data?.length && (
                <div className="rounded-xl border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-800">
                  No classes found. Create class entries first in the Classes page, then return here to import students.
                </div>
              )}
            </CardContent>
          </Card>

          <Card className="rounded-2xl border-slate-200 bg-white/90">
            <CardHeader>
              <CardTitle className="inline-flex items-center gap-2">
                <FileSpreadsheet className="h-5 w-5 text-cyan-700" /> Step 2: Upload Student Sheet
              </CardTitle>
              <p className="text-sm text-mutedForeground">
                Column names are auto-mapped from your sheet. You do not need to manually rename columns in the UI.
              </p>
            </CardHeader>
            <CardContent className="space-y-4">
              <Input
                type="file"
                accept=".csv,.xlsx"
                onChange={(e) => setFile(e.target.files?.[0] || null)}
                disabled={!selectedClass}
              />

              {file && (
                <div className="rounded-xl border border-slate-200 bg-slate-50 p-3 text-sm">
                  <p className="font-medium text-slate-700">Selected file</p>
                  <p className="mt-1 text-slate-600">{file.name}</p>
                </div>
              )}

              <div className="rounded-xl border border-slate-200 bg-slate-50 p-3 text-xs text-slate-600">
                <p className="inline-flex items-center gap-2 font-semibold text-slate-700">
                  <Info className="h-3.5 w-3.5" /> Auto-column mapping enabled
                </p>
                <p className="mt-1">
                  The importer accepts common names like <span className="font-semibold">Register number, Roll No, Name, Mail ID, Mobile number</span>.
                </p>
              </div>

              {error && <p className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>}

              <Button
                onClick={() => submitMutation.mutate()}
                disabled={submitMutation.isPending || !file || !selectedClass}
                className="w-full rounded-xl sm:w-auto"
              >
                {submitMutation.isPending ? "Importing..." : "Step 3: Import Students"}
              </Button>
            </CardContent>
          </Card>
        </div>

        <Card className="rounded-2xl border-slate-200 bg-white/90">
          <CardHeader>
            <CardTitle>Latest Import Report</CardTitle>
            <p className="text-sm text-mutedForeground">Track created, updated and failed rows for the current upload.</p>
          </CardHeader>
          <CardContent className="space-y-4">
            {!result && (
              <p className="text-sm text-mutedForeground">
                No import executed yet. Select a class, upload a file, and run import.
              </p>
            )}

            {result && (
              <>
                <div
                  className={cn(
                    "rounded-xl border p-3 text-sm",
                    completionState === "clean"
                      ? "border-emerald-200 bg-emerald-50/70"
                      : "border-amber-200 bg-amber-50/80",
                  )}
                >
                  <p className="inline-flex items-center gap-2 font-semibold">
                    <CheckCircle2 className="h-4 w-4" />
                    {completionState === "clean" ? "Import completed successfully" : "Import completed with issues"}
                  </p>
                </div>

                <div className="grid gap-3 sm:grid-cols-2">
                  <div className="rounded-xl border border-slate-200 bg-slate-50 p-3">
                    <p className="text-xs uppercase tracking-[0.1em] text-slate-500">Processed Rows</p>
                    <p className="mt-1 text-2xl font-semibold">{result.processed_rows}</p>
                  </div>
                  <div className="rounded-xl border border-slate-200 bg-slate-50 p-3">
                    <p className="text-xs uppercase tracking-[0.1em] text-slate-500">Errors</p>
                    <p className="mt-1 text-2xl font-semibold text-red-600">{result.errors.length}</p>
                  </div>
                  <div className="rounded-xl border border-slate-200 bg-slate-50 p-3">
                    <p className="text-xs uppercase tracking-[0.1em] text-slate-500">Created Students</p>
                    <p className="mt-1 text-2xl font-semibold">{result.created_students}</p>
                  </div>
                  <div className="rounded-xl border border-slate-200 bg-slate-50 p-3">
                    <p className="text-xs uppercase tracking-[0.1em] text-slate-500">Updated Students</p>
                    <p className="mt-1 text-2xl font-semibold">{result.updated_students}</p>
                  </div>
                </div>

                <div className="rounded-xl border border-slate-200 bg-white p-3">
                  <p className="text-xs uppercase tracking-[0.1em] text-slate-500">Enrollments Created</p>
                  <p className="mt-1 text-xl font-semibold">{result.enrollments_created}</p>
                </div>

                {result.errors.length > 0 && (
                  <div className="rounded-xl border border-red-200 bg-red-50/70 p-3">
                    <p className="text-sm font-semibold text-red-700">Row-level errors</p>
                    <div className="mt-2 max-h-72 space-y-1 overflow-y-auto text-sm text-red-700">
                      {result.errors.map((err) => (
                        <p key={`${err.row}-${err.message}`}>
                          Row {err.row}: {err.message}
                        </p>
                      ))}
                    </div>
                  </div>
                )}
              </>
            )}
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}
