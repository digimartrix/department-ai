"use client";

import { useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  Bug,
  FileSpreadsheet,
  PencilLine,
  RotateCcw,
  ShieldCheck,
  Trash2,
  ToggleLeft,
  UserCog,
  UserPlus,
  Users,
} from "lucide-react";

import { AppShell } from "@/components/app-shell";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Table, TBody, TD, TH, THead, TR } from "@/components/ui/table";
import {
  AdminPurgeAction,
  TeacherImportResult,
  TeacherItem,
  adminPurge,
  createTeacher,
  deleteTeacher,
  getAdminStats,
  getMe,
  importTeachers,
  listDeveloperAccounts,
  listTeachers,
  resetTeacherPassword,
  updateTeacher,
  updateTeacherAccess,
} from "@/lib/api";
import { getToken } from "@/lib/auth";
import { cn } from "@/lib/utils";

type Panel = "create" | "bulk";

type TeacherEditForm = {
  emp_id: string;
  name: string;
  designation: string;
  phone: string;
  email: string;
  department: string;
};

const initialCreateForm = {
  username: "",
  password: "",
  emp_id: "",
  name: "",
  designation: "",
  phone: "",
  email: "",
};

const initialEditForm: TeacherEditForm = {
  emp_id: "",
  name: "",
  designation: "",
  phone: "",
  email: "",
  department: "CSE",
};

const purgeActionLabel: Record<AdminPurgeAction, string> = {
  students: "Delete all students data",
  classes: "Delete all classes data",
  teachers: "Delete all teachers data",
  chat: "Delete all chat sessions/messages",
  audit: "Delete all audit logs",
  all_non_hod: "Delete everything except HOD account",
};

export default function AdminPage() {
  const router = useRouter();
  const queryClient = useQueryClient();

  const [panel, setPanel] = useState<Panel>("create");
  const [teacherSearch, setTeacherSearch] = useState("");

  const [createForm, setCreateForm] = useState(initialCreateForm);
  const [createError, setCreateError] = useState<string | null>(null);

  const [teacherSheet, setTeacherSheet] = useState<File | null>(null);
  const [teacherImportResult, setTeacherImportResult] = useState<TeacherImportResult | null>(null);
  const [teacherImportError, setTeacherImportError] = useState<string | null>(null);

  const [selectedTeacherId, setSelectedTeacherId] = useState<string | null>(null);
  const [editForm, setEditForm] = useState<TeacherEditForm>(initialEditForm);
  const [editError, setEditError] = useState<string | null>(null);
  const [editInfo, setEditInfo] = useState<string | null>(null);
  const [actionInfo, setActionInfo] = useState<string | null>(null);

  const [purgeAction, setPurgeAction] = useState<AdminPurgeAction>("students");
  const [purgeConfirm, setPurgeConfirm] = useState("");
  const [purgeError, setPurgeError] = useState<string | null>(null);
  const [purgeResult, setPurgeResult] = useState<{ action: string; deleted: Record<string, number> } | null>(null);

  useEffect(() => {
    if (!getToken()) router.push("/login");
  }, [router]);

  const meQuery = useQuery({ queryKey: ["me"], queryFn: getMe, retry: false });
  const statsQuery = useQuery({
    queryKey: ["admin-stats"],
    queryFn: getAdminStats,
    retry: false,
    enabled: meQuery.data?.role === "HOD",
  });
  const teachersQuery = useQuery({
    queryKey: ["teachers"],
    queryFn: listTeachers,
    retry: false,
    enabled: meQuery.data?.role === "HOD",
  });
  const developersQuery = useQuery({
    queryKey: ["developer-accounts"],
    queryFn: listDeveloperAccounts,
    retry: false,
    enabled: meQuery.data?.role === "HOD",
  });

  const selectedTeacher = useMemo(
    () => (teachersQuery.data || []).find((teacher) => teacher.id === selectedTeacherId) || null,
    [teachersQuery.data, selectedTeacherId],
  );

  useEffect(() => {
    if (!selectedTeacher) {
      setEditForm(initialEditForm);
      return;
    }

    setEditForm({
      emp_id: selectedTeacher.emp_id,
      name: selectedTeacher.name,
      designation: selectedTeacher.designation,
      phone: selectedTeacher.phone || "",
      email: selectedTeacher.email || "",
      department: selectedTeacher.department,
    });
    setEditError(null);
  }, [selectedTeacher]);

  const filteredTeachers = useMemo(() => {
    const term = teacherSearch.trim().toLowerCase();
    if (!term) return teachersQuery.data || [];

    return (teachersQuery.data || []).filter((teacher) => {
      return [teacher.name, teacher.emp_id, teacher.designation, teacher.user?.username, teacher.email || ""].some((value) =>
        value.toLowerCase().includes(term),
      );
    });
  }, [teachersQuery.data, teacherSearch]);

  const createTeacherMutation = useMutation({
    mutationFn: () => createTeacher({ ...createForm, department: "CSE" }),
    onSuccess: () => {
      setCreateError(null);
      setCreateForm(initialCreateForm);
      setActionInfo("Teacher account created.");
      queryClient.invalidateQueries({ queryKey: ["teachers"] });
      queryClient.invalidateQueries({ queryKey: ["developer-accounts"] });
      queryClient.invalidateQueries({ queryKey: ["admin-stats"] });
    },
    onError: (err) => {
      setCreateError(err instanceof Error ? err.message : "Failed to create teacher");
    },
  });

  const teacherImportMutation = useMutation({
    mutationFn: async () => {
      if (!teacherSheet) throw new Error("Please choose a teacher CSV/XLSX file first");
      return importTeachers(teacherSheet);
    },
    onSuccess: (data) => {
      setTeacherImportError(null);
      setTeacherImportResult(data);
      setActionInfo("Teacher sheet processed.");
      queryClient.invalidateQueries({ queryKey: ["teachers"] });
      queryClient.invalidateQueries({ queryKey: ["developer-accounts"] });
      queryClient.invalidateQueries({ queryKey: ["admin-stats"] });
    },
    onError: (err) => {
      setTeacherImportError(err instanceof Error ? err.message : "Teacher import failed");
    },
  });

  const editTeacherMutation = useMutation({
    mutationFn: (payload: { teacherId: string; form: TeacherEditForm }) =>
      updateTeacher(payload.teacherId, {
        emp_id: payload.form.emp_id.trim(),
        name: payload.form.name.trim(),
        designation: payload.form.designation.trim(),
        phone: payload.form.phone.trim() || null,
        email: payload.form.email.trim() || null,
        department: payload.form.department.trim() || "CSE",
      }),
    onSuccess: () => {
      setEditError(null);
      setEditInfo("Teacher profile updated.");
      queryClient.invalidateQueries({ queryKey: ["teachers"] });
    },
    onError: (err) => {
      setEditError(err instanceof Error ? err.message : "Failed to update teacher");
    },
  });

  const accessMutation = useMutation({
    mutationFn: (payload: { teacherId: string; isActive: boolean }) => updateTeacherAccess(payload.teacherId, payload.isActive),
    onSuccess: (_, payload) => {
      setActionInfo(payload.isActive ? "Teacher access enabled." : "Teacher access disabled.");
      queryClient.invalidateQueries({ queryKey: ["teachers"] });
    },
    onError: (err) => {
      setActionInfo(err instanceof Error ? err.message : "Failed to update access");
    },
  });

  const resetPasswordMutation = useMutation({
    mutationFn: (payload: { teacherId: string; password: string }) => resetTeacherPassword(payload.teacherId, payload.password),
    onSuccess: () => {
      setActionInfo("Teacher password reset successfully.");
    },
    onError: (err) => {
      setActionInfo(err instanceof Error ? err.message : "Password reset failed");
    },
  });

  const deleteTeacherMutation = useMutation({
    mutationFn: (teacherId: string) => deleteTeacher(teacherId),
    onSuccess: (result, teacherId) => {
      setActionInfo(result.message || "Teacher account deleted.");
      if (selectedTeacherId === teacherId) {
        setSelectedTeacherId(null);
        setEditError(null);
        setEditInfo(null);
      }
      queryClient.invalidateQueries({ queryKey: ["teachers"] });
      queryClient.invalidateQueries({ queryKey: ["developer-accounts"] });
      queryClient.invalidateQueries({ queryKey: ["classes"] });
      queryClient.invalidateQueries({ queryKey: ["admin-stats"] });
      queryClient.invalidateQueries({ queryKey: ["chat-sessions"] });
    },
    onError: (err) => {
      setActionInfo(err instanceof Error ? err.message : "Failed to delete teacher");
    },
  });

  const purgeMutation = useMutation({
    mutationFn: () =>
      adminPurge({
        action: purgeAction,
        confirm_text: purgeConfirm,
      }),
    onSuccess: (result) => {
      setPurgeError(null);
      setPurgeResult({ action: result.action, deleted: result.deleted });
      setPurgeConfirm("");
      setActionInfo("Purge action completed.");
      queryClient.invalidateQueries({ queryKey: ["teachers"] });
      queryClient.invalidateQueries({ queryKey: ["developer-accounts"] });
      queryClient.invalidateQueries({ queryKey: ["classes"] });
      queryClient.invalidateQueries({ queryKey: ["admin-stats"] });
      queryClient.invalidateQueries({ queryKey: ["chat-sessions"] });
    },
    onError: (err) => {
      setPurgeError(err instanceof Error ? err.message : "Purge failed");
    },
  });

  const runPasswordReset = (teacher: TeacherItem) => {
    const nextPassword = window.prompt(`Set a new password for ${teacher.name} (${teacher.user.username})`, "");
    if (!nextPassword) return;
    if (nextPassword.trim().length < 8) {
      setActionInfo("Password must be at least 8 characters.");
      return;
    }

    resetPasswordMutation.mutate({
      teacherId: teacher.id,
      password: nextPassword.trim(),
    });
  };

  if (meQuery.data && meQuery.data.role !== "HOD") {
    return (
      <AppShell title="Admin">
        <Card>
          <CardContent className="p-6 text-sm">Only HOD can access admin controls.</CardContent>
        </Card>
      </AppShell>
    );
  }

  return (
    <AppShell title="Admin">
      <div className="panel-in space-y-6">
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          <Card className="rounded-2xl border-slate-200 bg-white/85">
            <CardContent className="p-4">
              <p className="text-xs uppercase tracking-[0.15em] text-slate-500">Teachers</p>
              <p className="mt-2 text-2xl font-semibold">{statsQuery.data?.teachers ?? 0}</p>
            </CardContent>
          </Card>
          <Card className="rounded-2xl border-slate-200 bg-white/85">
            <CardContent className="p-4">
              <p className="text-xs uppercase tracking-[0.15em] text-slate-500">Students</p>
              <p className="mt-2 text-2xl font-semibold">{statsQuery.data?.students ?? 0}</p>
            </CardContent>
          </Card>
          <Card className="rounded-2xl border-slate-200 bg-white/85">
            <CardContent className="p-4">
              <p className="text-xs uppercase tracking-[0.15em] text-slate-500">Classes</p>
              <p className="mt-2 text-2xl font-semibold">{statsQuery.data?.classes ?? 0}</p>
            </CardContent>
          </Card>
          <Card className="rounded-2xl border-slate-200 bg-white/85">
            <CardContent className="p-4">
              <p className="text-xs uppercase tracking-[0.15em] text-slate-500">Role</p>
              <p className="mt-2 inline-flex items-center gap-2 rounded-full border border-emerald-200 bg-emerald-50 px-3 py-1 text-sm font-semibold text-emerald-700">
                <ShieldCheck className="h-4 w-4" /> HOD
              </p>
            </CardContent>
          </Card>
        </div>

        {actionInfo && (
          <div className="rounded-2xl border border-cyan-200 bg-cyan-50 px-4 py-3 text-sm text-cyan-800">{actionInfo}</div>
        )}

        <div className="grid gap-6 2xl:grid-cols-[1.05fr_1.25fr]">
          <div className="space-y-6">
            <Card className="rounded-2xl border-slate-200 bg-white/90">
              <CardHeader>
                <CardTitle className="text-xl">Teacher Onboarding</CardTitle>
                <div className="mt-2 grid grid-cols-2 gap-2">
                  {[
                    { id: "create", label: "Create Account", icon: UserPlus },
                    { id: "bulk", label: "Bulk Upload", icon: FileSpreadsheet },
                  ].map((item) => {
                    const Icon = item.icon;
                    const active = panel === item.id;
                    return (
                      <button
                        key={item.id}
                        type="button"
                        onClick={() => setPanel(item.id as Panel)}
                        className={cn(
                          "inline-flex items-center justify-center gap-2 rounded-xl border px-3 py-2 text-xs font-medium transition sm:text-sm",
                          active
                            ? "border-cyan-400 bg-cyan-50 text-cyan-700"
                            : "border-slate-200 bg-white text-slate-600 hover:border-slate-300",
                        )}
                      >
                        <Icon className="h-4 w-4" /> {item.label}
                      </button>
                    );
                  })}
                </div>
              </CardHeader>

              <CardContent>
                {panel === "create" && (
                  <div className="space-y-4">
                    <div className="grid gap-3 md:grid-cols-2">
                      <div className="space-y-1.5">
                        <p className="text-xs font-semibold uppercase tracking-[0.12em] text-slate-500">Username</p>
                        <Input
                          placeholder="teacher_username"
                          value={createForm.username}
                          onChange={(e) => setCreateForm({ ...createForm, username: e.target.value })}
                        />
                      </div>
                      <div className="space-y-1.5">
                        <p className="text-xs font-semibold uppercase tracking-[0.12em] text-slate-500">Temporary Password</p>
                        <Input
                          type="password"
                          placeholder="Minimum 8 characters"
                          value={createForm.password}
                          onChange={(e) => setCreateForm({ ...createForm, password: e.target.value })}
                        />
                      </div>
                      <div className="space-y-1.5">
                        <p className="text-xs font-semibold uppercase tracking-[0.12em] text-slate-500">Employee ID</p>
                        <Input
                          placeholder="EMP123"
                          value={createForm.emp_id}
                          onChange={(e) => setCreateForm({ ...createForm, emp_id: e.target.value })}
                        />
                      </div>
                      <div className="space-y-1.5">
                        <p className="text-xs font-semibold uppercase tracking-[0.12em] text-slate-500">Full Name</p>
                        <Input
                          placeholder="Teacher name"
                          value={createForm.name}
                          onChange={(e) => setCreateForm({ ...createForm, name: e.target.value })}
                        />
                      </div>
                      <div className="space-y-1.5">
                        <p className="text-xs font-semibold uppercase tracking-[0.12em] text-slate-500">Designation</p>
                        <Input
                          placeholder="Professor / AP"
                          value={createForm.designation}
                          onChange={(e) => setCreateForm({ ...createForm, designation: e.target.value })}
                        />
                      </div>
                      <div className="space-y-1.5">
                        <p className="text-xs font-semibold uppercase tracking-[0.12em] text-slate-500">Phone</p>
                        <Input
                          placeholder="Phone number"
                          value={createForm.phone}
                          onChange={(e) => setCreateForm({ ...createForm, phone: e.target.value })}
                        />
                      </div>
                      <div className="space-y-1.5 md:col-span-2">
                        <p className="text-xs font-semibold uppercase tracking-[0.12em] text-slate-500">Email</p>
                        <Input
                          placeholder="teacher@college.edu"
                          value={createForm.email}
                          onChange={(e) => setCreateForm({ ...createForm, email: e.target.value })}
                        />
                      </div>
                    </div>

                    {createError && <p className="text-sm text-red-600">{createError}</p>}
                    <p className="text-xs text-slate-500">
                      For bulk-created teacher accounts without a password column, default password is
                      <span className="font-semibold"> Teacher@123</span> (configurable via
                      <span className="font-semibold"> TEACHER_DEFAULT_PASSWORD</span> in backend <code>.env</code>).
                    </p>

                    <Button
                      onClick={() => createTeacherMutation.mutate()}
                      disabled={createTeacherMutation.isPending}
                      className="w-full rounded-xl sm:w-auto"
                    >
                      <UserPlus className="h-4 w-4" /> Create Teacher Account
                    </Button>
                  </div>
                )}

                {panel === "bulk" && (
                  <div className="space-y-4">
                    <Input type="file" accept=".csv,.xlsx" onChange={(e) => setTeacherSheet(e.target.files?.[0] || null)} />
                    <div className="rounded-xl border border-slate-200 bg-slate-50 p-3 text-xs text-slate-600">
                      Upload your existing teacher sheet directly. The importer auto-maps common headers like
                      <span className="font-semibold"> First Nme, Last Name, Salvation, Mail ID, Mobile number</span>
                      and auto-generates missing account fields when needed.
                    </div>
                    {teacherImportError && <p className="text-sm text-red-600">{teacherImportError}</p>}
                    <Button
                      onClick={() => teacherImportMutation.mutate()}
                      disabled={teacherImportMutation.isPending}
                      className="w-full rounded-xl sm:w-auto"
                    >
                      <FileSpreadsheet className="h-4 w-4" /> Upload Teacher Sheet
                    </Button>

                    {teacherImportResult && (
                      <div className="rounded-xl border border-slate-200 bg-white p-4 text-sm">
                        <div className="grid gap-2 sm:grid-cols-2">
                          <p>Processed: {teacherImportResult.processed_rows}</p>
                          <p>Created: {teacherImportResult.created_teachers}</p>
                          <p>Updated: {teacherImportResult.updated_teachers}</p>
                          <p>Passwords reset: {teacherImportResult.passwords_reset}</p>
                        </div>
                        <p className="mt-2">Errors: {teacherImportResult.errors.length}</p>
                        {teacherImportResult.errors.length > 0 && (
                          <div className="mt-2 max-h-40 overflow-y-auto rounded-md border border-red-100 bg-red-50 p-2 text-red-700">
                            {teacherImportResult.errors.slice(0, 30).map((err) => (
                              <p key={`${err.row}-${err.message}`}>
                                Row {err.row}: {err.message}
                              </p>
                            ))}
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                )}
              </CardContent>
            </Card>

            <Card className="rounded-2xl border-red-200 bg-white/90">
              <CardHeader>
                <CardTitle className="inline-flex items-center gap-2 text-xl text-red-700">
                  <AlertTriangle className="h-5 w-5" /> Danger Zone
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-3">
                <p className="text-sm text-red-700">
                  These actions permanently delete data. Type <span className="font-semibold">DELETE</span> to proceed.
                </p>

                <select
                  className="h-10 w-full rounded-md border border-red-200 bg-white px-3 text-sm"
                  value={purgeAction}
                  onChange={(e) => setPurgeAction(e.target.value as AdminPurgeAction)}
                >
                  {(Object.keys(purgeActionLabel) as AdminPurgeAction[]).map((action) => (
                    <option key={action} value={action}>
                      {purgeActionLabel[action]}
                    </option>
                  ))}
                </select>

                <Input placeholder="Type DELETE to confirm" value={purgeConfirm} onChange={(e) => setPurgeConfirm(e.target.value)} />

                {purgeError && <p className="text-sm text-red-600">{purgeError}</p>}
                {purgeResult && (
                  <div className="rounded-md border border-red-200 bg-red-50/70 p-3 text-sm">
                    <p className="font-medium text-red-700">Action: {purgeResult.action}</p>
                    <div className="mt-2 grid gap-1 text-xs text-slate-700 sm:grid-cols-2">
                      {Object.entries(purgeResult.deleted).map(([key, value]) => (
                        <p key={key}>
                          {key}: {value}
                        </p>
                      ))}
                    </div>
                  </div>
                )}

                <Button
                  variant="destructive"
                  onClick={() => purgeMutation.mutate()}
                  disabled={purgeMutation.isPending || purgeConfirm.trim().toUpperCase() !== "DELETE"}
                  className="w-full rounded-xl sm:w-auto"
                >
                  Delete Selected Data
                </Button>
              </CardContent>
            </Card>
          </div>

          <div className="space-y-6">
            <Card className="rounded-2xl border-slate-200 bg-white/90">
              <CardHeader>
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <CardTitle className="inline-flex items-center gap-2 text-xl">
                    <Users className="h-5 w-5 text-cyan-700" /> Teacher Directory
                  </CardTitle>
                  <span className="inline-flex items-center gap-2 rounded-full border border-slate-200 bg-slate-50 px-3 py-1 text-xs font-medium text-slate-600">
                    {filteredTeachers.length} visible
                  </span>
                </div>
                <Input
                  placeholder="Search by name, emp id, username, email"
                  value={teacherSearch}
                  onChange={(e) => setTeacherSearch(e.target.value)}
                />
              </CardHeader>
              <CardContent>
                <div className="space-y-3 2xl:hidden">
                  {filteredTeachers.map((teacher) => (
                    <div key={teacher.id} className="rounded-xl border border-slate-200 bg-slate-50 p-3">
                      <div className="flex flex-wrap items-start justify-between gap-2">
                        <div>
                          <p className="font-semibold text-slate-800">{teacher.name}</p>
                          <p className="text-xs text-slate-500">{teacher.designation}</p>
                        </div>
                        <span
                          className={cn(
                            "rounded-full px-2 py-0.5 text-[11px] font-semibold",
                            teacher.user.is_active ? "bg-emerald-100 text-emerald-700" : "bg-red-100 text-red-700",
                          )}
                        >
                          {teacher.user.is_active ? "ACTIVE" : "DISABLED"}
                        </span>
                      </div>

                      <div className="mt-3 grid gap-2 text-xs text-slate-600 sm:grid-cols-2">
                        <p>
                          <span className="font-semibold text-slate-700">EMP ID:</span> {teacher.emp_id}
                        </p>
                        <p>
                          <span className="font-semibold text-slate-700">Username:</span> {teacher.user.username}
                        </p>
                        <p>
                          <span className="font-semibold text-slate-700">Department:</span> {teacher.department}
                        </p>
                        <p className="truncate">
                          <span className="font-semibold text-slate-700">Email:</span> {teacher.email || "no email"}
                        </p>
                      </div>

                      <div className="mt-3 flex flex-wrap gap-2">
                        <Button
                          size="sm"
                          variant="outline"
                          className="h-8 rounded-lg px-3"
                          onClick={() => {
                            setSelectedTeacherId(teacher.id);
                            setEditInfo(null);
                            setEditError(null);
                          }}
                        >
                          <PencilLine className="h-3.5 w-3.5" /> Edit
                        </Button>
                        <Button
                          size="sm"
                          variant="outline"
                          className="h-8 rounded-lg px-3"
                          onClick={() => accessMutation.mutate({ teacherId: teacher.id, isActive: !teacher.user.is_active })}
                          disabled={accessMutation.isPending}
                        >
                          <ToggleLeft className="h-3.5 w-3.5" />
                          {teacher.user.is_active ? "Disable" : "Enable"}
                        </Button>
                        <Button
                          size="sm"
                          variant="outline"
                          className="h-8 rounded-lg px-3"
                          onClick={() => runPasswordReset(teacher)}
                          disabled={resetPasswordMutation.isPending}
                        >
                          <RotateCcw className="h-3.5 w-3.5" /> Reset
                        </Button>
                        <Button
                          size="sm"
                          variant="outline"
                          className="h-8 rounded-lg border-red-200 px-3 text-red-700 hover:bg-red-50"
                          onClick={() => {
                            if (
                              !window.confirm(
                                `Delete teacher account for ${teacher.name}? This will also delete classes and enrollments created by this teacher.`,
                              )
                            ) {
                              return;
                            }
                            deleteTeacherMutation.mutate(teacher.id);
                          }}
                          disabled={deleteTeacherMutation.isPending}
                        >
                          <Trash2 className="h-3.5 w-3.5" /> Delete
                        </Button>
                      </div>
                    </div>
                  ))}

                  {!filteredTeachers.length && (
                    <p className="rounded-xl border border-dashed border-slate-300 bg-slate-50 p-3 text-sm text-mutedForeground">
                      No teachers found for this filter.
                    </p>
                  )}
                </div>

                <div className="hidden 2xl:block">
                  <Table>
                    <THead>
                      <TR>
                        <TH>Name</TH>
                        <TH>Identity</TH>
                        <TH>Role</TH>
                        <TH>Status</TH>
                        <TH className="text-right">Actions</TH>
                      </TR>
                    </THead>
                    <TBody>
                      {filteredTeachers.map((teacher) => (
                        <TR key={teacher.id}>
                          <TD>
                            <p className="font-semibold text-slate-800">{teacher.name}</p>
                            <p className="text-xs text-slate-500">{teacher.designation}</p>
                          </TD>
                          <TD>
                            <p className="text-sm">{teacher.emp_id}</p>
                            <p className="text-xs text-slate-500">{teacher.user.username}</p>
                          </TD>
                          <TD>
                            <p className="text-sm">{teacher.department}</p>
                            <p className="text-xs text-slate-500">{teacher.email || "no email"}</p>
                          </TD>
                          <TD>
                            <span
                              className={cn(
                                "rounded-full px-2 py-0.5 text-[11px] font-semibold",
                                teacher.user.is_active ? "bg-emerald-100 text-emerald-700" : "bg-red-100 text-red-700",
                              )}
                            >
                              {teacher.user.is_active ? "ACTIVE" : "DISABLED"}
                            </span>
                          </TD>
                          <TD className="text-right">
                            <div className="flex justify-end gap-1.5">
                              <Button
                                size="sm"
                                variant="outline"
                                className="h-8 rounded-lg px-2"
                                onClick={() => {
                                  setSelectedTeacherId(teacher.id);
                                  setEditInfo(null);
                                  setEditError(null);
                                }}
                              >
                                <PencilLine className="h-3.5 w-3.5" /> Edit
                              </Button>
                              <Button
                                size="sm"
                                variant="outline"
                                className="h-8 rounded-lg px-2"
                                onClick={() => accessMutation.mutate({ teacherId: teacher.id, isActive: !teacher.user.is_active })}
                                disabled={accessMutation.isPending}
                              >
                                <ToggleLeft className="h-3.5 w-3.5" />
                                {teacher.user.is_active ? "Disable" : "Enable"}
                              </Button>
                              <Button
                                size="sm"
                                variant="outline"
                                className="h-8 rounded-lg px-2"
                                onClick={() => runPasswordReset(teacher)}
                                disabled={resetPasswordMutation.isPending}
                              >
                                <RotateCcw className="h-3.5 w-3.5" /> Reset
                              </Button>
                              <Button
                                size="sm"
                                variant="outline"
                                className="h-8 rounded-lg border-red-200 px-2 text-red-700 hover:bg-red-50"
                                onClick={() => {
                                  if (
                                    !window.confirm(
                                      `Delete teacher account for ${teacher.name}? This will also delete classes and enrollments created by this teacher.`,
                                    )
                                  ) {
                                    return;
                                  }
                                  deleteTeacherMutation.mutate(teacher.id);
                                }}
                                disabled={deleteTeacherMutation.isPending}
                              >
                                <Trash2 className="h-3.5 w-3.5" /> Delete
                              </Button>
                            </div>
                          </TD>
                        </TR>
                      ))}
                      {!filteredTeachers.length && (
                        <TR>
                          <TD colSpan={5} className="text-sm text-mutedForeground">
                            No teachers found for this filter.
                          </TD>
                        </TR>
                      )}
                    </TBody>
                  </Table>
                </div>
              </CardContent>
            </Card>

            <Card className="rounded-2xl border-slate-200 bg-white/90">
              <CardHeader>
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <CardTitle className="inline-flex items-center gap-2 text-xl">
                    <Bug className="h-5 w-5 text-fuchsia-700" /> Developer Accounts
                  </CardTitle>
                  <span className="inline-flex items-center gap-2 rounded-full border border-fuchsia-200 bg-fuchsia-50 px-3 py-1 text-xs font-medium text-fuchsia-700">
                    Separate from teacher count
                  </span>
                </div>
              </CardHeader>
              <CardContent className="space-y-3">
                <div className="space-y-2 2xl:hidden">
                  {(developersQuery.data || []).map((developer) => (
                    <div key={developer.id} className="rounded-xl border border-fuchsia-200 bg-fuchsia-50/35 p-3">
                      <div className="flex flex-wrap items-start justify-between gap-2">
                        <div>
                          <p className="font-semibold text-slate-800">{developer.name}</p>
                          <p className="text-xs text-slate-500">{developer.designation}</p>
                        </div>
                        <span
                          className={cn(
                            "rounded-full px-2 py-0.5 text-[11px] font-semibold",
                            developer.user.is_active ? "bg-emerald-100 text-emerald-700" : "bg-red-100 text-red-700",
                          )}
                        >
                          {developer.user.is_active ? "ACTIVE" : "DISABLED"}
                        </span>
                      </div>
                      <div className="mt-2 grid gap-1 text-xs text-slate-600 sm:grid-cols-2">
                        <p>
                          <span className="font-semibold text-slate-700">EMP ID:</span> {developer.emp_id}
                        </p>
                        <p>
                          <span className="font-semibold text-slate-700">Username:</span> {developer.user.username}
                        </p>
                        <p>
                          <span className="font-semibold text-slate-700">Department:</span> {developer.department}
                        </p>
                        <p className="truncate">
                          <span className="font-semibold text-slate-700">Email:</span> {developer.email || "no email"}
                        </p>
                      </div>
                    </div>
                  ))}
                </div>

                <div className="hidden 2xl:block">
                  <Table>
                    <THead>
                      <TR>
                        <TH>Name</TH>
                        <TH>Identity</TH>
                        <TH>Department</TH>
                        <TH>Status</TH>
                      </TR>
                    </THead>
                    <TBody>
                      {(developersQuery.data || []).map((developer) => (
                        <TR key={developer.id}>
                          <TD>
                            <p className="font-semibold text-slate-800">{developer.name}</p>
                            <p className="text-xs text-slate-500">{developer.designation}</p>
                          </TD>
                          <TD>
                            <p className="text-sm">{developer.emp_id}</p>
                            <p className="text-xs text-slate-500">{developer.user.username}</p>
                          </TD>
                          <TD>
                            <p className="text-sm">{developer.department}</p>
                            <p className="text-xs text-slate-500">{developer.email || "no email"}</p>
                          </TD>
                          <TD>
                            <span
                              className={cn(
                                "rounded-full px-2 py-0.5 text-[11px] font-semibold",
                                developer.user.is_active ? "bg-emerald-100 text-emerald-700" : "bg-red-100 text-red-700",
                              )}
                            >
                              {developer.user.is_active ? "ACTIVE" : "DISABLED"}
                            </span>
                          </TD>
                        </TR>
                      ))}
                    </TBody>
                  </Table>
                </div>

                {!developersQuery.data?.length && (
                  <p className="rounded-xl border border-dashed border-slate-300 bg-slate-50 p-3 text-sm text-mutedForeground">
                    No developer accounts configured.
                  </p>
                )}
              </CardContent>
            </Card>

            <Card className="rounded-2xl border-slate-200 bg-white/90">
              <CardHeader>
                <CardTitle className="inline-flex items-center gap-2 text-xl">
                  <UserCog className="h-5 w-5 text-cyan-700" /> Edit Teacher Profile
                </CardTitle>
              </CardHeader>
              <CardContent>
                {!selectedTeacher && <p className="text-sm text-mutedForeground">Select a teacher from the directory to edit details.</p>}

                {selectedTeacher && (
                  <div className="space-y-4">
                    <div className="grid gap-3 md:grid-cols-2">
                      <div className="space-y-1.5">
                        <p className="text-xs font-semibold uppercase tracking-[0.12em] text-slate-500">Employee ID</p>
                        <Input value={editForm.emp_id} onChange={(e) => setEditForm({ ...editForm, emp_id: e.target.value })} />
                      </div>
                      <div className="space-y-1.5">
                        <p className="text-xs font-semibold uppercase tracking-[0.12em] text-slate-500">Name</p>
                        <Input value={editForm.name} onChange={(e) => setEditForm({ ...editForm, name: e.target.value })} />
                      </div>
                      <div className="space-y-1.5">
                        <p className="text-xs font-semibold uppercase tracking-[0.12em] text-slate-500">Designation</p>
                        <Input
                          value={editForm.designation}
                          onChange={(e) => setEditForm({ ...editForm, designation: e.target.value })}
                        />
                      </div>
                      <div className="space-y-1.5">
                        <p className="text-xs font-semibold uppercase tracking-[0.12em] text-slate-500">Department</p>
                        <Input
                          value={editForm.department}
                          onChange={(e) => setEditForm({ ...editForm, department: e.target.value })}
                        />
                      </div>
                      <div className="space-y-1.5">
                        <p className="text-xs font-semibold uppercase tracking-[0.12em] text-slate-500">Phone</p>
                        <Input value={editForm.phone} onChange={(e) => setEditForm({ ...editForm, phone: e.target.value })} />
                      </div>
                      <div className="space-y-1.5">
                        <p className="text-xs font-semibold uppercase tracking-[0.12em] text-slate-500">Email</p>
                        <Input value={editForm.email} onChange={(e) => setEditForm({ ...editForm, email: e.target.value })} />
                      </div>
                    </div>

                    {editError && <p className="text-sm text-red-600">{editError}</p>}
                    {editInfo && <p className="text-sm text-emerald-700">{editInfo}</p>}

                    <div className="flex flex-wrap gap-2">
                      <Button
                        onClick={() => {
                          if (!selectedTeacherId) return;
                          editTeacherMutation.mutate({ teacherId: selectedTeacherId, form: editForm });
                        }}
                        disabled={editTeacherMutation.isPending}
                        className="rounded-xl"
                      >
                        Save Changes
                      </Button>
                      <Button
                        variant="outline"
                        className="rounded-xl"
                        onClick={() => {
                          setSelectedTeacherId(null);
                          setEditInfo(null);
                          setEditError(null);
                        }}
                      >
                        Clear Selection
                      </Button>
                    </div>
                  </div>
                )}
              </CardContent>
            </Card>
          </div>
        </div>
      </div>
    </AppShell>
  );
}
