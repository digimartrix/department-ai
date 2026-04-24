"use client";

import type { ReactNode } from "react";
import Link from "next/link";
import { LogOut } from "lucide-react";
import { usePathname, useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";

import { Sidebar } from "@/components/sidebar";
import { Button } from "@/components/ui/button";
import { clearToken } from "@/lib/auth";
import { getMe } from "@/lib/api";
import { cn } from "@/lib/utils";

const mobileNavItems = [
  { href: "/chat", label: "Chat" },
  { href: "/classes", label: "Classes" },
  { href: "/import", label: "Import" },
  { href: "/export", label: "Export" },
  { href: "/admin", label: "Admin", hodOnly: true },
  { href: "/developer", label: "Developer", developerOnly: true },
  { href: "/profile", label: "Profile" },
];

export function AppShell({ title, children }: { title: string; children: ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const meQuery = useQuery({ queryKey: ["me"], queryFn: getMe, retry: false });
  const visibleMobileNavItems = mobileNavItems.filter(
    (item) => (!item.hodOnly || meQuery.data?.role === "HOD") && (!item.developerOnly || meQuery.data?.is_developer),
  );

  return (
    <div className="min-h-screen text-foreground">
      <div className="mx-auto flex min-h-screen w-full max-w-[1700px]">
        <Sidebar />

        <main className="flex min-h-screen flex-1 flex-col">
          <header className="sticky top-0 z-20 border-b border-slate-300/70 bg-white/80 px-3 py-3 backdrop-blur-md sm:px-4 lg:px-8">
            <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <div className="min-w-0">
                <p className="text-[11px] uppercase tracking-[0.22em] text-slate-500 sm:text-xs">CSE Workspace</p>
                <h2 className="truncate text-xl font-semibold tracking-tight sm:text-2xl">{title}</h2>
              </div>
              <Button
                variant="outline"
                size="sm"
                className="w-full border-slate-300 bg-white/70 hover:bg-slate-100 sm:w-auto"
                onClick={() => {
                  clearToken();
                  router.push("/login");
                }}
              >
                <LogOut className="h-4 w-4" /> Logout
              </Button>
            </div>

            <div className="mt-3 flex gap-2 overflow-x-auto pb-1 lg:hidden">
              {visibleMobileNavItems.map((item) => (
                <Link
                  key={item.href}
                  href={item.href}
                  className={cn(
                    "rounded-full border px-3 py-1.5 text-xs font-medium whitespace-nowrap",
                    pathname === item.href
                      ? "border-cyan-500 bg-cyan-500/10 text-cyan-700"
                      : "border-slate-300 bg-white/80 text-slate-600",
                  )}
                >
                  {item.label}
                </Link>
              ))}
            </div>
          </header>

          <div className="flex-1 p-4 lg:p-6">{children}</div>
        </main>
      </div>
    </div>
  );
}
