"use client";

import { useState } from "react";
import { call, errorOf, request } from "@/lib/api";
import type { ApiError, AppRequest } from "@/lib/types";
import { Art } from "./art/art";
import { Logo, Problem } from "./bits";

const CAN = [
  "Search restaurants and menus in your city",
  "See and change your cart",
  "Place, track and cancel orders with your account",
  "See the delivery address and order details that come with them",
];
const CANNOT = [
  "Order a dish that breaks your diet or allergy rules",
  "Change your profile, address or password",
];

function List({ title, items }: { title: string; items: string[] }) {
  return (
    <div className="grid gap-2">
      <h2 className="text-xl">{title}</h2>
      <ul className="grid list-disc gap-1 pl-5 marker:text-soft">
        {items.map((item) => (
          <li key={item}>{item}</li>
        ))}
      </ul>
    </div>
  );
}

/** The user decides whether an app may order for them. */
export function Approval({
  id,
  asked,
  account,
}: {
  id: string;
  asked: AppRequest;
  account: string;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try {
      await action(); // leaves this page, so the buttons stay off
    } catch (caught) {
      setError(errorOf(caught));
      setBusy(false);
    }
  }
  const reply = (allow: boolean) =>
    run(async () => {
      const path = `oauth/requests/${id}`;
      const { redirect_to } = await call<{ redirect_to: string }>(path, "POST", { allow });
      window.location.assign(redirect_to);
    });
  const switchAccount = () =>
    run(async () => {
      await request("/api/session/logout", { method: "POST" });
      window.location.reload();
    });

  return (
    <main className="mx-auto grid min-h-dvh max-w-lg content-center gap-6 px-4 py-6 sm:py-10">
      <Logo />
      <div className="grid gap-2">
        <Art name="key" className="w-28" />
        <h1 className="text-3xl wrap-anywhere">Let “{asked.app}” order for you?</h1>
        <p className="text-soft wrap-anywhere">
          Logged in as {account}.{" "}
          <button
            type="button"
            className="min-h-11 font-semibold text-leaf underline underline-offset-4"
            disabled={busy}
            onClick={switchAccount}
          >
            Use another account
          </button>
        </p>
      </div>
      <section className="panel grid gap-5 p-4 sm:p-6">
        <List title="It can" items={CAN} />
        <List title="It cannot" items={CANNOT} />
      </section>
      <div className="grid gap-1 rounded-lg border-l-4 border-saffron bg-saffron-soft px-3 py-2">
        <p className="wrap-anywhere">
          {asked.on_this_computer ? (
            <>
              This connects an app on <strong>this device</strong> ({asked.returns_to}).
            </>
          ) : (
            <>
              This connects <strong>{asked.returns_to}</strong>.
            </>
          )}{" "}
          The app chose its own name, so check that you started this yourself just now.
        </p>
      </div>
      <Problem error={error} />
      <div className="grid grid-cols-2 gap-3">
        <button className="btn btn-quiet min-h-12" disabled={busy} onClick={() => reply(false)}>
          Cancel
        </button>
        <button className="btn btn-main min-h-12" disabled={busy} onClick={() => reply(true)}>
          {busy ? "One moment…" : "Allow"}
        </button>
      </div>
      <p className="text-base text-soft">You can disconnect it any time under Connect.</p>
    </main>
  );
}
