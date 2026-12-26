"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { call, errorOf, request, restartAt } from "@/lib/api";
import { useHydrated } from "@/lib/hydrated";
import type { nextPage } from "@/lib/app-request";
import type { ApiError } from "@/lib/types";
import { Problem } from "./bits";
import { Copy } from "./token-manager";

function Code({ code }: { code: string }) {
  return (
    <div className="grid gap-3 rounded-2xl bg-saffron-soft p-4">
      <p>
        <strong>Save this recovery code now.</strong> It is shown only once. If you forget your
        password, you need it to set a new one.
      </p>
      <div className="flex flex-wrap items-center gap-3">
        <code className="min-w-0 rounded-lg bg-card px-3 py-2 font-mono text-base break-all">
          {code}
        </code>
        <Copy text={code} what="recovery code" />
      </div>
    </div>
  );
}

/** Shown in place of the form after a signup or a reset. */
export function SaveCode({
  code,
  title,
  next = "/",
}: {
  code: string;
  title: string;
  next?: ReturnType<typeof nextPage>;
}) {
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => heading.current?.focus(), []);
  return (
    <div className="grid gap-4">
      <h1 ref={heading} tabIndex={-1} className="text-3xl outline-none!">
        {title}
      </h1>
      <Code code={code} />
      <button className="btn btn-main" onClick={() => restartAt(next)}>
        I have saved it, continue
      </button>
    </div>
  );
}

export function ResetForm() {
  const [busy, setBusy] = useState(false);
  const ready = useHydrated();
  const [error, setError] = useState<ApiError | null>(null);
  const [code, setCode] = useState<string | null>(null);

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    setBusy(true);
    setError(null);
    try {
      const response = await request("/api/session/reset", {
        method: "POST",
        json: {
          email: data.get("email"),
          recovery_code: data.get("recovery_code"),
          password: data.get("password"),
        },
      });
      setCode((await response.json()).recovery_code);
    } catch (caught) {
      setError(errorOf(caught));
      setBusy(false);
    }
  }

  if (code) return <SaveCode code={code} title="Your password is changed" />;
  return (
    <form onSubmit={submit} className="grid gap-4">
      <div className="grid gap-2">
        <h1 className="text-3xl">Set a new password</h1>
        <p className="text-soft">
          Use the recovery code you saved when you signed up. Every device and connected app will be
          logged out.
        </p>
      </div>
      <label className="grid gap-1">
        <span className="font-semibold">Email</span>
        <input className="field" name="email" type="email" autoComplete="email" required />
      </label>
      <label className="grid gap-1">
        <span className="font-semibold">Recovery code</span>
        <input
          className="field font-mono"
          name="recovery_code"
          autoComplete="off"
          autoCapitalize="characters"
          spellCheck={false}
          maxLength={100}
          placeholder="XXXX-XXXX-XXXX-XXXX-XXXX"
          required
        />
      </label>
      <label className="grid gap-1">
        <span className="font-semibold">New password</span>
        <input
          className="field"
          name="password"
          type="password"
          autoComplete="new-password"
          minLength={8}
          maxLength={128}
          required
          aria-describedby="password-hint"
        />
        <span id="password-hint" className="text-base text-soft">
          At least 8 characters
        </span>
      </label>
      <Problem error={error} />
      <button className="btn btn-main" disabled={busy || !ready}>
        {busy ? "Changing password…" : "Change password"}
      </button>
      <p className="text-soft">
        No code? If you are still logged in on another device, make one there under Profile.
      </p>
      <Link
        className="-mt-3 w-fit py-2.5 font-semibold text-leaf underline underline-offset-4"
        href="/login"
      >
        Back to log in
      </Link>
    </form>
  );
}

/** In the profile: for accounts without a code, or when the old one is lost. */
export function NewCode() {
  const [busy, setBusy] = useState(false);
  const ready = useHydrated();
  const [error, setError] = useState<ApiError | null>(null);
  const [code, setCode] = useState<string | null>(null);

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    setBusy(true);
    setError(null);
    try {
      const made = await call<{ recovery_code: string }>("recovery-code", "POST", {
        password: new FormData(form).get("password"),
      });
      setCode(made.recovery_code);
      form.reset();
    } catch (caught) {
      setError(errorOf(caught));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card grid gap-4">
      <div className="grid gap-1">
        <h2 className="text-2xl">Recovery code</h2>
        <p className="text-soft">
          It lets you set a new password if you forget yours. A new code replaces the old one.
        </p>
      </div>
      <form onSubmit={submit} className="flex flex-wrap items-end gap-3">
        <label className="grid grow gap-1">
          <span className="font-semibold">Your password</span>
          <input
            className="field"
            name="password"
            type="password"
            autoComplete="current-password"
            maxLength={128}
            required
          />
        </label>
        <button className="btn btn-quiet min-h-12" disabled={busy || !ready}>
          {busy ? "Making a code…" : "Make a new code"}
        </button>
      </form>
      <Problem error={error} />
      <div role="status">{code && <Code code={code} />}</div>
    </section>
  );
}
