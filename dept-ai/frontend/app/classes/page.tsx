"use client";

import { useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Blocks, Grid2X2, Layers3, PencilLine, PlusCircle, Sparkles, Trash2, Upload } from "lucide-react";

import { AppShell } from "@/components/app-shell";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
  AdminStats,
  ClassItem,
  StudentImportResult,
  bulkGenerateClasses,
  createClass,
  deleteAllClasses,
  deleteClass,
  getMe,
  importStudents,
  listClasses,
  updateClass,
} from "@/lib/api";
import { getToken } from "@/lib/auth";
import { cn } from "@/lib/utils";

const YEAR_OPTIONS = [1, 2, 3, 4] as const;
const SECTION_OPTIONS = ["A", "B", "C", "D", "E", "F"] as const;

export default function ClassesPage() {
  const router = useRouter();
  const queryClient = useQueryClient();

  const [academicYear, setAcademicYear] = useState("2025-2026");
  const [yearOfStudy, setYearOfStudy] = useState<number>(2);
  const [section, setSection] = useState("A");
  const [error, setError] = useState<string | null>(null);
  const [info, setInfo] = useState<string | null>(null);

  const [bulkAcademicYear, setBulkAcademicYear] = useState("2025-2026");
  const [bulkYears, setBulkYears] = useState<number[]>([1, 2, 3, 4]);
  const [bulkSections, setBulkSections] = useState<string[]>(["A", "B", "C", "D"]);
  const [bulkError, setBulkError] = useState<string | null>(null);
  const [bulkInfo, setBulkInfo] = useState<string | null>(null);

  const [editingClassId, setEditingClassId] = useState<string | null>(null);
  const [editAcademicYear, setEditAcademicYear] = useState("");
  const [editYear, setEditYear] = useState<number>(1);
  const [editSection, setEditSection] = useState("A");
  const [classFiles, setClassFiles] = useState<Record<string, File | null>>({});
  const [classImportStatus, setClassImportStatus] = useState<Record<string, string>>({});
  const [classImportResults, setClassImportResults] = useState<Record<string, StudentImportResult>>({});
  const [activeImportClassId, setActiveImportClassId] = useState<string | null>(null);

  useEffect(() => {
    if (!getToken()) router.push("/login");
  }, [router]);

  const meQuery = useQuery({ queryKey: ["me"], queryFn: getMe, retry: false });
  const classesQuery = useQuery({ queryKey: ["classes"], queryFn: listClasses, retry: false });

  const classLookup = useMemo(() => {
    const map = new Map<string, ClassItem>();
    for (const clazz of classesQuery.data || []) {
      map.set(clazz.id, clazz);
    }
    return map;
  }, [classesQuery.data]);

  const patchAdminStats = (updater: (current: AdminStats) => AdminStats) => {
    queryClient.setQueryData<AdminStats>(["admin-stats"], (current) => (current ? updater(current) : current));
  };

  const patchClassesCache = (updater: (current: ClassItem[]) => ClassItem[]) => {
    queryClient.setQueryData<ClassItem[]>(["classes"], (current) => {
      return updater(current || []).slice().sort((a, b) => b.created_at.localeCompare(a.created_at));
    });
  };

  const refreshClassData = () => {
    queryClient.invalidateQueries({ queryKey: ["classes"] });
    queryClient.invalidateQueries({ queryKey: ["admin-stats"] });
  };

  const createMutation = useMutation({
    mutationFn: async () => {
      const normalizedAcademicYear = academicYear.trim();
      const normalizedSection = section.trim().toUpperCase();

      if (!normalizedAcademicYear) throw new Error("Academic year is required");
      if (!normalizedSection) throw new Error("Section is required");

      return createClass({
        academic_year: normalizedAcademicYear,
        year_of_study: yearOfStudy,
        section: normalizedSection,
      });
    },
    onSuccess: (clazz) => {
      setError(null);
      setInfo(`Class created: Year ${clazz.year_of_study}, Section ${clazz.section}`);
      patchClassesCache((current) => [clazz, ...current.filter((item) => item.id !== clazz.id)]);
      patchAdminStats((current) => ({ ...current, classes: Math.max(0, current.classes + 1) }));
    },
    onError: (err) => {
      setInfo(null);
      setError(err instanceof Error ? err.message : "Class creation failed");
    },
    onSettled: () => {
      refreshClassData();
    },
  });

  const bulkMutation = useMutation({
    mutationFn: async () => {
      const normalizedAcademicYear = bulkAcademicYear.trim();
      if (!normalizedAcademicYear) throw new Error("Academic year is required");
      if (!bulkYears.length) throw new Error("Select at least one year");
      if (!bulkSections.length) throw new Error("Select at least one section");

      return bulkGenerateClasses({
        academic_year: normalizedAcademicYear,
        years: [...bulkYears].sort((a, b) => a - b),
        sections: [...bulkSections].sort(),
        label_prefix: "",
      });
    },
    onSuccess: (result) => {
      setBulkError(null);
      setBulkInfo(`Created: ${result.created_count} | Already existed: ${result.existing_count}`);
      patchClassesCache((current) => {
        const next = [...current];
        for (const clazz of result.created_classes) {
          if (!next.some((item) => item.id === clazz.id)) {
            next.push(clazz);
          }
        }
        return next;
      });
      if (result.created_count > 0) {
        patchAdminStats((current) => ({ ...current, classes: Math.max(0, current.classes + result.created_count) }));
      }
    },
    onError: (err) => {
      setBulkInfo(null);
      setBulkError(err instanceof Error ? err.message : "Bulk generation failed");
    },
    onSettled: () => {
      refreshClassData();
    },
  });

  const updateMutation = useMutation({
    mutationFn: async () => {
      if (!editingClassId) throw new Error("No class selected for edit");

      const normalizedAcademicYear = editAcademicYear.trim();
      const normalizedSection = editSection.trim().toUpperCase();

      if (!normalizedAcademicYear) throw new Error("Academic year is required");
      if (!normalizedSection) throw new Error("Section is required");

      return updateClass(editingClassId, {
        academic_year: normalizedAcademicYear,
        year_of_study: editYear,
        section: normalizedSection,
      });
    },
    onSuccess: (clazz) => {
      setError(null);
      setInfo(`Class updated: Year ${clazz.year_of_study}, Section ${clazz.section}`);
      setEditingClassId(null);
      patchClassesCache((current) => current.map((item) => (item.id === clazz.id ? clazz : item)));
    },
    onError: (err) => {
      setInfo(null);
      setError(err instanceof Error ? err.message : "Class update failed");
    },
    onSettled: () => {
      refreshClassData();
    },
  });

  const deleteOneMutation = useMutation({
    mutationFn: async (classId: string) => deleteClass(classId),
    onSuccess: (_result, classId) => {
      setError(null);
      setInfo("Class deleted");
      patchClassesCache((current) => current.filter((item) => item.id !== classId));
      patchAdminStats((current) => ({ ...current, classes: Math.max(0, current.classes - 1) }));
      if (editingClassId) setEditingClassId(null);
    },
    onError: (err) => {
      setInfo(null);
      setError(err instanceof Error ? err.message : "Class delete failed");
    },
    onSettled: () => {
      refreshClassData();
    },
  });

  const deleteAllMutation = useMutation({
    mutationFn: async () => {
      const isHod = meQuery.data?.role === "HOD";
      return deleteAllClasses(isHod);
    },
    onSuccess: (result) => {
      setError(null);
      setInfo(`${result.deleted_classes} classes deleted`);
      setEditingClassId(null);
      const isHod = meQuery.data?.role === "HOD";
      const actorId = meQuery.data?.id;
      patchClassesCache((current) => {
        if (isHod) return [];
        if (!actorId) return current;
        return current.filter((item) => item.created_by_user_id !== actorId);
      });
      if (result.deleted_classes > 0) {
        patchAdminStats((current) => ({ ...current, classes: Math.max(0, current.classes - result.deleted_classes) }));
      }
    },
    onError: (err) => {
      setInfo(null);
      setError(err instanceof Error ? err.message : "Delete all classes failed");
    },
    onSettled: () => {
      refreshClassData();
    },
  });

  const classImportMutation = useMutation({
    mutationFn: async ({ classId, file }: { classId: string; file: File }) => {
      const clazz = classLookup.get(classId);
      if (!clazz) throw new Error("Class not found");
      return importStudents({
        academicYear: clazz.academic_year,
        yearOfStudy: String(clazz.year_of_study),
        section: clazz.section,
        classLabel: clazz.label,
        classId: clazz.id,
        file,
      });
    },
    onMutate: ({ classId }) => {
      setActiveImportClassId(classId);
      setClassImportStatus((prev) => ({ ...prev, [classId]: "" }));
      return { classId };
    },
    onSuccess: (result, { classId }) => {
      setClassImportStatus((prev) => ({
        ...prev,
        [classId]: `Imported rows: ${result.processed_rows} | Created: ${result.created_students} | Updated: ${result.updated_students} | Errors: ${result.errors.length}`,
      }));
      setClassImportResults((prev) => ({ ...prev, [classId]: result }));
      if (result.enrollments_created > 0) {
        patchClassesCache((current) =>
          current.map((item) =>
            item.id === classId ? { ...item, student_count: Math.max(0, (item.student_count || 0) + result.enrollments_created) } : item,
          ),
        );
      }
      if (result.created_students > 0) {
        patchAdminStats((current) => ({ ...current, students: Math.max(0, current.students + result.created_students) }));
      }
    },
    onError: (err, { classId }) => {
      const message = err instanceof Error ? err.message : "Student import failed";
      setClassImportStatus((prev) => ({ ...prev, [classId]: message }));
    },
    onSettled: (_result, _error, variables) => {
      setActiveImportClassId((current) => (current === variables.classId ? null : current));
      refreshClassData();
    },
  });

  const grouped = useMemo(() => {
    const map = new Map<
      number,
      { section: string; label: string; id: string; academic_year: string; student_count: number; created_by_user_id: string }[]
    >();
    for (const clazz of classesQuery.data || []) {
      const list = map.get(clazz.year_of_study) || [];
      list.push({
        section: clazz.section,
        label: clazz.label,
        id: clazz.id,
        academic_year: clazz.academic_year,
        student_count: clazz.student_count ?? 0,
        created_by_user_id: clazz.created_by_user_id,
      });
      map.set(clazz.year_of_study, list);
    }
    for (const [, list] of map) {
      list.sort((a, b) => a.section.localeCompare(b.section));
    }
    return Array.from(map.entries()).sort((a, b) => a[0] - b[0]);
  }, [classesQuery.data]);

  const summary = useMemo(() => {
    const classes = classesQuery.data || [];
    const distinctYears = new Set(classes.map((item) => item.year_of_study));
    const distinctSections = new Set(classes.map((item) => item.section));
    const distinctAcademicYears = new Set(classes.map((item) => item.academic_year));
    const totalStudents = classes.reduce((sum, item) => sum + (item.student_count ?? 0), 0);

    return {
      classes: classes.length,
      students: totalStudents,
      years: distinctYears.size,
      sections: distinctSections.size,
      academicYears: distinctAcademicYears.size,
    };
  }, [classesQuery.data]);

  const dashboardStats = summary;

  const bulkPreviewCount = useMemo(() => bulkYears.length * bulkSections.length, [bulkYears.length, bulkSections.length]);

  const toggleBulkYear = (year: number) => {
    setBulkYears((prev) => (prev.includes(year) ? prev.filter((item) => item !== year) : [...prev, year].sort((a, b) => a - b)));
  };

  const toggleBulkSection = (nextSection: string) => {
    setBulkSections((prev) =>
      prev.includes(nextSection)
        ? prev.filter((item) => item !== nextSection)
        : [...prev, nextSection].sort((a, b) => a.localeCompare(b)),
    );
  };

  const uploadStudentsForClass = (classId: string) => {
    const file = classFiles[classId];
    if (!file) {
      setClassImportStatus((prev) => ({ ...prev, [classId]: "Please select CSV/XLSX file for this class" }));
      return;
    }
    classImportMutation.mutate({ classId, file });
  };

  return (
    <AppShell title="Classes">
      <div className="panel-in space-y-6">
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
          <Card className="rounded-2xl border-slate-200 bg-white/88">
            <CardContent className="p-4">
              <p className="text-xs uppercase tracking-[0.15em] text-slate-500">Total Classes</p>
              <p className="mt-2 text-2xl font-semibold">{dashboardStats.classes}</p>
            </CardContent>
          </Card>
          <Card className="rounded-2xl border-slate-200 bg-white/88">
            <CardContent className="p-4">
              <p className="text-xs uppercase tracking-[0.15em] text-slate-500">Students</p>
              <p className="mt-2 text-2xl font-semibold">{dashboardStats.students}</p>
            </CardContent>
          </Card>
          <Card className="rounded-2xl border-slate-200 bg-white/88">
            <CardContent className="p-4">
              <p className="text-xs uppercase tracking-[0.15em] text-slate-500">Year Groups</p>
              <p className="mt-2 text-2xl font-semibold">{dashboardStats.years}</p>
            </CardContent>
          </Card>
          <Card className="rounded-2xl border-slate-200 bg-white/88">
            <CardContent className="p-4">
              <p className="text-xs uppercase tracking-[0.15em] text-slate-500">Sections</p>
              <p className="mt-2 text-2xl font-semibold">{dashboardStats.sections}</p>
            </CardContent>
          </Card>
          <Card className="rounded-2xl border-slate-200 bg-white/88">
            <CardContent className="p-4">
              <p className="text-xs uppercase tracking-[0.15em] text-slate-500">Academic Cycles</p>
              <p className="mt-2 text-2xl font-semibold">{dashboardStats.academicYears}</p>
            </CardContent>
          </Card>
        </div>

        <Card className="rounded-2xl border-red-200 bg-white/90">
          <CardHeader>
            <CardTitle className="inline-flex items-center gap-2 text-xl text-red-700">
              <Trash2 className="h-5 w-5" /> Class Cleanup
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            <p className="text-sm text-red-700">
              This deletes classes {meQuery.data?.role === "HOD" ? "for all users" : "you created"}. Use before recreating year structure.
            </p>
            <Button
              variant="destructive"
              onClick={() => {
                const target = meQuery.data?.role === "HOD" ? "all users" : "your account";
                if (!window.confirm(`Delete all classes for ${target}?`)) return;
                deleteAllMutation.mutate();
              }}
              disabled={deleteAllMutation.isPending}
              className="w-full rounded-xl sm:w-auto"
            >
              <Trash2 className="h-4 w-4" /> {deleteAllMutation.isPending ? "Deleting..." : "Delete All Classes"}
            </Button>
          </CardContent>
        </Card>

        <div className="grid gap-6 xl:grid-cols-[1.12fr_1fr]">
          <Card className="rounded-2xl border-slate-200 bg-white/90">
            <CardHeader>
              <CardTitle className="inline-flex items-center gap-2 text-xl">
                <Grid2X2 className="h-5 w-5 text-cyan-700" /> Generate Year/Section Structure
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="grid gap-3 md:grid-cols-2">
                <div className="space-y-1.5">
                  <p className="text-xs font-semibold uppercase tracking-[0.12em] text-slate-500">Academic Year</p>
                  <Input value={bulkAcademicYear} onChange={(e) => setBulkAcademicYear(e.target.value)} placeholder="2025-2026" />
                </div>
              </div>

              <div className="space-y-2 rounded-xl border border-slate-200 bg-slate-50 p-3">
                <p className="text-xs font-semibold uppercase tracking-[0.12em] text-slate-500">Select Years (1-4)</p>
                <div className="flex flex-wrap gap-2">
                  {YEAR_OPTIONS.map((year) => {
                    const active = bulkYears.includes(year);
                    return (
                      <button
                        key={year}
                        type="button"
                        onClick={() => toggleBulkYear(year)}
                        className={cn(
                          "rounded-full border px-3 py-1 text-xs font-medium transition",
                          active
                            ? "border-cyan-400 bg-cyan-50 text-cyan-700"
                            : "border-slate-300 bg-white text-slate-600 hover:border-slate-400",
                        )}
                      >
                        Year {year}
                      </button>
                    );
                  })}
                </div>
              </div>

              <div className="space-y-2 rounded-xl border border-slate-200 bg-slate-50 p-3">
                <p className="text-xs font-semibold uppercase tracking-[0.12em] text-slate-500">Select Sections</p>
                <div className="flex flex-wrap gap-2">
                  {SECTION_OPTIONS.map((sec) => {
                    const active = bulkSections.includes(sec);
                    return (
                      <button
                        key={sec}
                        type="button"
                        onClick={() => toggleBulkSection(sec)}
                        className={cn(
                          "rounded-full border px-3 py-1 text-xs font-medium transition",
                          active
                            ? "border-cyan-400 bg-cyan-50 text-cyan-700"
                            : "border-slate-300 bg-white text-slate-600 hover:border-slate-400",
                        )}
                      >
                        {sec}
                      </button>
                    );
                  })}
                </div>
              </div>

              <div className="rounded-xl border border-cyan-200 bg-cyan-50 px-3 py-2 text-sm text-cyan-800">
                Preview: up to <span className="font-semibold">{bulkPreviewCount}</span> class entries will be generated.
              </div>

              {bulkError && <p className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">{bulkError}</p>}
              {bulkInfo && <p className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-700">{bulkInfo}</p>}

              <Button
                onClick={() => bulkMutation.mutate()}
                disabled={bulkMutation.isPending || !bulkYears.length || !bulkSections.length}
                className="w-full rounded-xl sm:w-auto"
              >
                <Sparkles className="h-4 w-4" /> {bulkMutation.isPending ? "Generating..." : "Generate Classes"}
              </Button>
            </CardContent>
          </Card>

          <Card className="rounded-2xl border-slate-200 bg-white/90">
            <CardHeader>
              <CardTitle className="inline-flex items-center gap-2 text-xl">
                <PlusCircle className="h-5 w-5 text-cyan-700" /> Create Single Class
              </CardTitle>
              <p className="text-sm text-mutedForeground">No class label input required. Choose year and section only.</p>
            </CardHeader>
            <CardContent className="space-y-3">
              <div className="space-y-1.5">
                <p className="text-xs font-semibold uppercase tracking-[0.12em] text-slate-500">Academic Year</p>
                <Input value={academicYear} onChange={(e) => setAcademicYear(e.target.value)} placeholder="Academic Year" />
              </div>

              <div className="space-y-1.5">
                <p className="text-xs font-semibold uppercase tracking-[0.12em] text-slate-500">Year of Study</p>
                <select
                  className="h-10 w-full rounded-md border border-border bg-white px-3 text-sm"
                  value={String(yearOfStudy)}
                  onChange={(e) => setYearOfStudy(Number(e.target.value))}
                >
                  {YEAR_OPTIONS.map((year) => (
                    <option key={year} value={year}>
                      Year {year}
                    </option>
                  ))}
                </select>
              </div>

              <div className="space-y-1.5">
                <p className="text-xs font-semibold uppercase tracking-[0.12em] text-slate-500">Section</p>
                <select
                  className="h-10 w-full rounded-md border border-border bg-white px-3 text-sm"
                  value={section}
                  onChange={(e) => setSection(e.target.value)}
                >
                  {SECTION_OPTIONS.map((sec) => (
                    <option key={sec} value={sec}>
                      Section {sec}
                    </option>
                  ))}
                </select>
              </div>

              {error && <p className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>}
              {info && <p className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-700">{info}</p>}

              <Button
                onClick={() => createMutation.mutate()}
                disabled={createMutation.isPending}
                className="w-full rounded-xl sm:w-auto"
              >
                <Blocks className="h-4 w-4" /> {createMutation.isPending ? "Creating..." : "Create Class"}
              </Button>
            </CardContent>
          </Card>
        </div>

        <Card className="rounded-2xl border-slate-200 bg-white/90">
          <CardHeader>
            <CardTitle className="inline-flex items-center gap-2">
              <Layers3 className="h-5 w-5 text-cyan-700" /> Year and Section Matrix
            </CardTitle>
            <p className="text-sm text-mutedForeground">Use Edit to reassign year/section for any class. Class label is auto-managed.</p>
          </CardHeader>
          <CardContent className="space-y-4">
            {grouped.map(([year, items]) => (
              <div key={year} className="rounded-xl border border-slate-200 bg-slate-50 p-4">
                <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                  <p className="text-sm font-semibold">Year {year}</p>
                  <span className="rounded-full border border-slate-300 bg-white px-2 py-0.5 text-xs text-slate-600">
                    {items.length} sections
                  </span>
                </div>

                <div className="mt-3 grid gap-2 md:grid-cols-2 xl:grid-cols-3">
                  {items.map((clazz) => {
                    const editing = editingClassId === clazz.id;
                    const canManageClass = meQuery.data?.role === "HOD" || meQuery.data?.id === clazz.created_by_user_id;
                    const selectedFile = classFiles[clazz.id];
                    const importStatus = classImportStatus[clazz.id];
                    const importResult = classImportResults[clazz.id];
                    const importPending = classImportMutation.isPending && activeImportClassId === clazz.id;
                    return (
                      <div key={clazz.id} className="rounded-lg border border-slate-200 bg-white p-3">
                        {!editing && (
                          <>
                            <p className="text-sm font-semibold">Section {clazz.section}</p>
                            <p className="mt-1 text-xs text-slate-500">{clazz.academic_year}</p>
                            <p className="mt-1 text-xs font-medium text-slate-700">Students: {clazz.student_count}</p>
                            {canManageClass ? (
                              <div className="mt-3 flex flex-wrap gap-2">
                                <Button
                                  size="sm"
                                  variant="outline"
                                  onClick={() => {
                                    setEditingClassId(clazz.id);
                                    setEditAcademicYear(clazz.academic_year);
                                    setEditYear(year);
                                    setEditSection(clazz.section);
                                    setError(null);
                                    setInfo(null);
                                  }}
                                >
                                  <PencilLine className="h-3.5 w-3.5" /> Edit
                                </Button>
                                <Button
                                  size="sm"
                                  variant="outline"
                                  onClick={() => {
                                    if (!window.confirm("Delete this class?")) return;
                                    deleteOneMutation.mutate(clazz.id);
                                  }}
                                  disabled={deleteOneMutation.isPending}
                                >
                                  <Trash2 className="h-3.5 w-3.5" /> Delete
                                </Button>
                              </div>
                            ) : (
                              <p className="mt-3 text-xs text-slate-500">Shared class from HOD (view/import enabled).</p>
                            )}

                            <div className="mt-3 space-y-2 rounded-lg border border-slate-200 bg-slate-50 p-2.5">
                              <p className="text-[11px] font-semibold uppercase tracking-[0.1em] text-slate-600">
                                Add Students to Year {year} Section {clazz.section}
                              </p>
                              <Input
                                type="file"
                                accept=".csv,.xlsx"
                                onChange={(e) => {
                                  const file = e.target.files?.[0] || null;
                                  setClassFiles((prev) => ({ ...prev, [clazz.id]: file }));
                                  setClassImportStatus((prev) => ({ ...prev, [clazz.id]: "" }));
                                }}
                              />
                              {selectedFile && <p className="truncate text-xs text-slate-500">{selectedFile.name}</p>}
                              <Button
                                size="sm"
                                onClick={() => uploadStudentsForClass(clazz.id)}
                                disabled={importPending}
                                className="w-full"
                              >
                                <Upload className="h-3.5 w-3.5" /> {importPending ? "Importing..." : "Import Students"}
                              </Button>

                              {importStatus && (
                                <p
                                  className={cn(
                                    "rounded-md border px-2 py-1.5 text-xs",
                                    importResult
                                      ? importResult.errors.length
                                        ? "border-amber-200 bg-amber-50 text-amber-700"
                                        : "border-emerald-200 bg-emerald-50 text-emerald-700"
                                      : "border-red-200 bg-red-50 text-red-700",
                                  )}
                                >
                                  {importStatus}
                                </p>
                              )}

                              {importResult?.errors.length ? (
                                <div className="rounded-md border border-red-200 bg-red-50 px-2 py-1.5">
                                  <p className="text-[11px] font-semibold uppercase tracking-[0.1em] text-red-700">Import Errors</p>
                                  <div className="mt-1 space-y-0.5 text-xs text-red-700">
                                    {importResult.errors.slice(0, 3).map((rowError) => (
                                      <p key={`${clazz.id}-${rowError.row}-${rowError.message}`}>
                                        Row {rowError.row}: {rowError.message}
                                      </p>
                                    ))}
                                    {importResult.errors.length > 3 && (
                                      <p>+ {importResult.errors.length - 3} more errors</p>
                                    )}
                                  </div>
                                </div>
                              ) : null}
                            </div>
                          </>
                        )}

                        {editing && (
                          <div className="space-y-2">
                            <Input
                              value={editAcademicYear}
                              onChange={(e) => setEditAcademicYear(e.target.value)}
                              placeholder="Academic Year"
                            />
                            <select
                              className="h-10 w-full rounded-md border border-border bg-white px-3 text-sm"
                              value={String(editYear)}
                              onChange={(e) => setEditYear(Number(e.target.value))}
                            >
                              {YEAR_OPTIONS.map((optYear) => (
                                <option key={optYear} value={optYear}>
                                  Year {optYear}
                                </option>
                              ))}
                            </select>
                            <select
                              className="h-10 w-full rounded-md border border-border bg-white px-3 text-sm"
                              value={editSection}
                              onChange={(e) => setEditSection(e.target.value)}
                            >
                              {SECTION_OPTIONS.map((sec) => (
                                <option key={sec} value={sec}>
                                  Section {sec}
                                </option>
                              ))}
                            </select>
                            <div className="flex flex-wrap gap-2">
                              <Button
                                size="sm"
                                className="flex-1 sm:flex-none"
                                onClick={() => updateMutation.mutate()}
                                disabled={updateMutation.isPending}
                              >
                                Save
                              </Button>
                              <Button
                                size="sm"
                                variant="outline"
                                className="flex-1 sm:flex-none"
                                onClick={() => setEditingClassId(null)}
                              >
                                Cancel
                              </Button>
                            </div>
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
              </div>
            ))}

            {!grouped.length && <p className="text-sm text-mutedForeground">No classes available.</p>}
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}
