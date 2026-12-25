"use client";

import { Logo } from "@/components/bits";

export default function ErrorPage({ retry }: { error: unknown; retry: () => void }) {
  return (
    <main className="mx-auto flex min-h-dvh max-w-md flex-col justify-center gap-4 p-6">
      <Logo />
      <h1 className="text-3xl">The kitchen is not answering</h1>
      <p className="text-soft">
        The server may be waking up, which can take about a minute. Your cart and orders are safe.
      </p>
      <button className="btn btn-main self-start" onClick={() => retry()}>
        Try again
      </button>
    </main>
  );
}
