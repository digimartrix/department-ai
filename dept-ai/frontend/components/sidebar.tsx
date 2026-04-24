"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import {
  BookOpen,
  Bot,
  Bug,
  Download,
  FileSpreadsheet,
  GraduationCap,
  MessageSquareText,
  ShieldCheck,
  UserCircle,
} from "lucide-react";

import { getMe, listChats, listClasses } from "@/lib/api";
import { cn } from "@/lib/utils";

const navItems = [
  { href: "/chat", label: "Chat", icon: MessageSquareText },
  { href: "/classes", label: "Classes", icon: GraduationCap },
  { href: "/import", label: "Import", icon: FileSpreadsheet },
  { href: "/export", label: "Export", icon: Download },
  { href: "/admin", label: "Admin", icon: ShieldCheck, hodOnly: true },
  { href: "/developer", label: "Developer", icon: Bug, developerOnly: true },
  { href: "/profile", label: "Profile", icon: UserCircle },
];

export function Sidebar() {
  const pathname = usePathname();
  const meQuery = useQuery({ queryKey: ["me"], queryFn: getMe, retry: false });
  const chatsQuery = useQuery({ queryKey: ["chat-sessions"], queryFn: () => listChats(), retry: false });
  const classesQuery = useQuery({ queryKey: ["classes"], queryFn: listClasses, retry: false });
  const visibleNavItems = navItems.filter(
    (item) => (!item.hodOnly || meQuery.data?.role === "HOD") && (!item.developerOnly || meQuery.data?.is_developer),
  );

  return (
    <aside className="hidden w-[320px] shrink-0 lg:flex lg:flex-col">
      <div className="m-4 flex h-[calc(100vh-2rem)] flex-col overflow-hidden rounded-3xl border border-slate-600/30 bg-[linear-gradient(180deg,#0a1b3f_0%,#102a57_58%,#0d1d3c_100%)] text-slate-100 shadow-[0_20px_60px_-30px_rgba(2,6,23,0.75)]">
        <div className="border-b border-slate-500/30 px-6 py-5">
          <div className="inline-flex items-center gap-2 rounded-full border border-cyan-300/30 bg-cyan-300/10 px-3 py-1 text-xs text-cyan-100">
            <Bot className="h-3.5 w-3.5" />
            Department Brain
          </div>
          <p className="mt-4 text-xs uppercase tracking-[0.28em] text-slate-300">CSE Department</p>
          <h1 className="mt-1 text-2xl font-semibold leading-tight">AI Control Desk</h1>
          <p className="mt-2 text-sm text-slate-300/90">Academic intelligence with strict role isolation.</p>
        </div>

        <nav className="space-y-1.5 px-4 py-4">
          {visibleNavItems.map((item) => {
            const Icon = item.icon;
            const active = pathname === item.href;
            return (
              <Link
                key={item.href}
                href={item.href}
                className={cn(
                  "flex items-center justify-between rounded-xl px-3 py-2.5 text-sm transition",
                  active
                    ? "bg-cyan-300/14 text-white shadow-[inset_0_0_0_1px_rgba(103,232,249,0.35)]"
                    : "text-slate-200 hover:bg-slate-100/10",
                )}
              >
                <span className="inline-flex items-center gap-3">
                  <Icon className="h-4 w-4" />
                  {item.label}
                </span>
                {active ? <span className="h-1.5 w-1.5 rounded-full bg-cyan-300" /> : null}
              </Link>
            );
          })}
        </nav>

        <div className="space-y-4 overflow-y-auto px-4 pb-5">
          <section className="rounded-2xl border border-slate-400/25 bg-slate-100/5 p-3">
            <h2 className="mb-2 inline-flex items-center gap-2 text-xs font-semibold uppercase tracking-[0.16em] text-slate-300">
              <BookOpen className="h-3.5 w-3.5" />
              Recent Chats
            </h2>
            <div className="space-y-1.5 text-sm">
              {chatsQuery.data?.slice(0, 6).map((chat) => (
                <Link
                  key={chat.id}
                  href={`/chat?session=${chat.id}`}
                  className="block truncate rounded-lg px-2 py-1.5 text-slate-200 transition hover:bg-slate-100/10"
                >
                  {chat.title}
                </Link>
              ))}
              {!chatsQuery.data?.length && <p className="px-2 text-slate-400">No chats yet</p>}
            </div>
          </section>

          <section className="rounded-2xl border border-slate-400/25 bg-slate-100/5 p-3">
            <h2 className="mb-2 text-xs font-semibold uppercase tracking-[0.16em] text-slate-300">Your Classes</h2>
            <div className="space-y-1.5 text-sm">
              {classesQuery.data?.slice(0, 6).map((clazz) => (
                <p key={clazz.id} className="truncate rounded-lg px-2 py-1.5 text-slate-200">
                  Year {clazz.year_of_study} - Section {clazz.section}
                </p>
              ))}
              {!classesQuery.data?.length && <p className="px-2 text-slate-400">No classes yet</p>}
            </div>
          </section>

          <section className="grid grid-cols-2 gap-2">
            <div className="rounded-xl border border-slate-400/25 bg-slate-100/5 p-2.5">
              <p className="text-[11px] uppercase tracking-[0.16em] text-slate-300">Chats</p>
              <p className="mt-1 text-xl font-semibold">{chatsQuery.data?.length ?? 0}</p>
            </div>
            <div className="rounded-xl border border-slate-400/25 bg-slate-100/5 p-2.5">
              <p className="text-[11px] uppercase tracking-[0.16em] text-slate-300">Classes</p>
              <p className="mt-1 text-xl font-semibold">{classesQuery.data?.length ?? 0}</p>
            </div>
          </section>
        </div>
      </div>
    </aside>
  );
}
