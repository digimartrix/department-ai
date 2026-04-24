"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";

import { AppShell } from "@/components/app-shell";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { getMe } from "@/lib/api";
import { getToken } from "@/lib/auth";

export default function ProfilePage() {
  const router = useRouter();

  useEffect(() => {
    if (!getToken()) router.push("/login");
  }, [router]);

  const meQuery = useQuery({ queryKey: ["me"], queryFn: getMe, retry: false });

  return (
    <AppShell title="Profile">
      <Card className="max-w-2xl">
        <CardHeader>
          <CardTitle>Account</CardTitle>
        </CardHeader>
        <CardContent className="space-y-2 text-sm">
          <p>
            <span className="font-medium">Username:</span> {meQuery.data?.username ?? "-"}
          </p>
          <p>
            <span className="font-medium">Role:</span> {meQuery.data?.role ?? "-"}
          </p>
          <p>
            <span className="font-medium">Status:</span> {meQuery.data?.is_active ? "Active" : "Disabled"}
          </p>
          <p>
            <span className="font-medium">User ID:</span> {meQuery.data?.id ?? "-"}
          </p>
        </CardContent>
      </Card>
    </AppShell>
  );
}
