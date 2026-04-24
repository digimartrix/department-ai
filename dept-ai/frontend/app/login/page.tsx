"use client";

import { useState } from "react";
import type { FormEvent } from "react";
import { useRouter } from "next/navigation";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { login, seedHod } from "@/lib/api";
import { setToken } from "@/lib/auth";

export default function LoginPage() {
  const router = useRouter();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [creatingHod, setCreatingHod] = useState(false);

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);

    try {
      const data = await login(username.trim(), password);
      setToken(data.access_token);
      router.push("/chat");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Login failed");
    }
  };

  const onSeedHod = async () => {
    setError(null);
    setCreatingHod(true);
    try {
      const normalizedUsername = username.trim();
      await seedHod({ username: normalizedUsername, password });
      const data = await login(normalizedUsername, password);
      setToken(data.access_token);
      router.push("/chat");
    } catch (err) {
      setError(err instanceof Error ? err.message : "HOD seed failed");
    } finally {
      setCreatingHod(false);
    }
  };

  return (
    <main className="flex min-h-screen items-center justify-center bg-[linear-gradient(145deg,#cffafe_0%,#ecfeff_35%,#eff6ff_100%)] p-4 sm:p-6">
      <Card className="w-full max-w-md rounded-2xl border-slate-200 bg-white/95 shadow-[0_24px_50px_-30px_rgba(15,23,42,0.45)]">
        <CardHeader>
          <CardTitle>Sign in to CSE AI</CardTitle>
        </CardHeader>
        <CardContent>
          <form onSubmit={onSubmit} className="space-y-4">
            <Input placeholder="Username" value={username} onChange={(e) => setUsername(e.target.value)} required />
            <Input
              type="password"
              placeholder="Password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
            />

            {error && <p className="text-sm text-red-600">{error}</p>}

            <div className="flex flex-col gap-3 sm:flex-row">
              <Button type="submit" className="flex-1">
                Login
              </Button>
              <Button type="button" variant="outline" className="flex-1" disabled={creatingHod} onClick={onSeedHod}>
                Seed HOD
              </Button>
            </div>
          </form>
          <p className="mt-3 text-xs text-mutedForeground">
            Use Seed HOD only once for first-time setup when no HOD exists.
          </p>
        </CardContent>
      </Card>
    </main>
  );
}
