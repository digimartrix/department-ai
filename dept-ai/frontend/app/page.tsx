import Link from "next/link";

export default function HomePage() {
  return (
    <main className="flex min-h-screen items-center justify-center bg-[linear-gradient(135deg,#ecfeff_0%,#f8fafc_60%,#eff6ff_100%)] p-4 sm:p-6">
      <div className="w-full max-w-lg rounded-2xl border border-border bg-white/95 p-6 shadow-surface sm:p-8">
        <h1 className="text-2xl font-bold sm:text-3xl">CSE Department AI Chatbot</h1>
        <p className="mt-3 text-mutedForeground">Secure student intelligence platform for HOD and Teachers.</p>
        <div className="mt-8">
          <Link href="/login" className="inline-block rounded-md bg-primary px-5 py-3 text-sm font-semibold text-primaryForeground">
            Continue to Login
          </Link>
        </div>
      </div>
    </main>
  );
}
