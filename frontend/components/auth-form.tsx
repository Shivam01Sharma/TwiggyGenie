"use client";

import Link from "next/link";
import { useState } from "react";
import { nextAfterLogin, nextPage, withApp } from "@/lib/app-request";
import { errorOf, request, restartAt } from "@/lib/api";
import { useHydrated } from "@/lib/hydrated";
import type { ApiError } from "@/lib/types";
import { useSlow } from "@/lib/motion";
import { Bowl, Problem } from "./bits";
import { SaveCode } from "./recovery";

export function AuthForm({
  mode,
  expired,
  app,
  order,
}: {
  mode: "login" | "signup";
  expired?: boolean;
  /** The request of an app that waits for this login. */
  app?: string;
  /** What a guest was about to order. */
  order?: string;
}) {
  const [busy, setBusy] = useState(false);
  const ready = useHydrated();
  const [error, setError] = useState<ApiError | null>(null);
  const [code, setCode] = useState<string | null>(null);
  const signup = mode === "signup";
  const slow = useSlow(busy, 4000);

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const name = String(data.get("name") ?? "").trim();
    setBusy(true);
    setError(null);
    try {
      const response = await request(`/api/session/${mode}`, {
        method: "POST",
        json: {
          email: data.get("email"),
          password: data.get("password"),
          ...(name && { name }),
        },
      });
      const { recovery_code, cart_moved } = await response.json();
      if (recovery_code) setCode(recovery_code);
      else restartAt(nextAfterLogin(app, order, cart_moved));
    } catch (caught) {
      setError(errorOf(caught));
      setBusy(false);
    }
  }

  if (code) return <SaveCode code={code} title="Your account is ready" next={nextPage(app, order)} />;
  return (
    <form onSubmit={submit} className="grid gap-4">
      <h1 className="text-3xl">{signup ? "Create your account" : "Welcome back"}</h1>
      {app && <p className="text-soft">An app wants to connect. You decide on the next page.</p>}
      {order && (
        <p className="rounded-2xl bg-saffron-soft p-3">
          {signup
            ? "One step before your order. Everything you picked stays, with your city and food rules."
            : order === "cart"
              ? "One step before your order. Your cart comes with you."
              : "Your group order stays with the guest visit. Create an account to keep it."}
        </p>
      )}
      {expired && !error && (
        <p className="text-soft">Your session has ended. Please log in again.</p>
      )}
      {signup && (
        <label className="grid gap-1">
          <span className="font-semibold">Name</span>
          <input
            className="field"
            name="name"
            autoComplete="name"
            maxLength={100}
            pattern=".*\S.*"
            title="Your name"
            required
          />
        </label>
      )}
      <label className="grid gap-1">
        <span className="font-semibold">Email</span>
        <input className="field" name="email" type="email" autoComplete="email" required />
      </label>
      <label className="grid gap-1">
        <span className="font-semibold">Password</span>
        <input
          className="field"
          name="password"
          type="password"
          autoComplete={signup ? "new-password" : "current-password"}
          minLength={signup ? 8 : undefined}
          maxLength={128}
          required
          aria-describedby={signup ? "password-hint" : undefined}
        />
        {signup && (
          <span id="password-hint" className="text-base text-soft">
            At least 8 characters
          </span>
        )}
      </label>
      {!signup && (
        <Link
          className="-my-2 w-fit py-2.5 font-semibold text-leaf underline underline-offset-4"
          href="/reset"
        >
          Forgot your password?
        </Link>
      )}
      <Problem error={error} />
      <button className="btn btn-main" disabled={busy || !ready}>
        {signup ? (busy ? "Creating account…" : "Create account") : busy ? "Logging in…" : "Log in"}
      </button>
      <div role="status">
        {slow && (
          <p className="flex items-center gap-3 rounded-2xl bg-saffron-soft p-3">
            <Bowl busy className="w-10 shrink-0" />
            The server is waking up. This can take about a minute.
          </p>
        )}
      </div>
      <p className="text-soft">
        {signup ? "Already have an account? " : "New here? "}
        <Link
          className="inline-block py-2.5 font-semibold text-leaf underline underline-offset-4"
          href={withApp(signup ? "/login" : "/signup", app, order)}
        >
          {signup ? "Log in" : "Create an account"}
        </Link>
      </p>
      {/* An app can only be connected to an account, and only an account can order. */}
      {!app && !order && (
        <Link className="btn btn-quiet" href="/guest">
          Try without an account
        </Link>
      )}
    </form>
  );
}
