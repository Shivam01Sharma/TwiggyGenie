"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { call, errorOf, pageError } from "@/lib/api";
import { allergenName, inWords, withCommas } from "@/lib/format";
import { skipMotion } from "@/lib/motion";
import type { ApiError, Passport, PassportCheck } from "@/lib/types";
import { Problem } from "./bits";

type Asked = { id: string; avoid?: string[] };
type Desk = { show: (dish: Asked) => void; busy: string | null };
const Context = createContext<Desk | null>(null);

const STAMPS: Record<PassportCheck["status"], [word: string, look: string]> = {
  pass: ["Passed", "border-leaf text-leaf"],
  fail: ["Stopped", "border-alert text-alert"],
  unsure: ["Ask", "border-saffron text-ink"],
  not_set: ["Not set", "border-field text-soft"],
};
const DIETS: Record<string, string> = {
  veg: "Vegetarian",
  eggetarian: "Eggetarian",
  jain: "Jain",
  nonveg: "Eats everything",
};

/** One dialog for every "Why is this safe for me?" button. */
export function PassportProvider({ children }: { children: React.ReactNode }) {
  const [busy, setBusy] = useState<string | null>(null);
  const [shown, setShown] = useState<Passport | ApiError | null>(null);
  const show = useCallback(async ({ id, avoid = [] }: Asked) => {
    setBusy(id);
    const query = new URLSearchParams(avoid.map((a) => ["avoid", a]));
    setShown(await call<Passport>(`passport/${id}?${query}`).catch((e) => pageError(errorOf(e))));
    setBusy(null);
  }, []);
  const value = useMemo(() => ({ show, busy }), [show, busy]);
  return (
    <Context.Provider value={value}>
      {children}
      <PassportDialog shown={shown} onClose={() => setShown(null)} />
    </Context.Provider>
  );
}

export function PassportButton({
  id,
  name,
  safe = true,
  avoid,
}: Asked & { name: string; safe?: boolean }) {
  const desk = useContext(Context);
  if (!desk) return null; // a friend in a group order has other rules than the signed-in user
  return (
    <button
      type="button"
      className="min-h-11 justify-self-start text-left text-base font-semibold text-leaf underline decoration-1 underline-offset-4"
      aria-disabled={desk.busy != null}
      onClick={() => desk.busy == null && desk.show({ id, avoid })}
    >
      {desk.busy === id ? "Checking…" : `Why is this ${safe ? "" : "not "}safe for me?`}
      <span className="sr-only"> {name}</span>
    </button>
  );
}

function PassportDialog({
  shown,
  onClose,
}: {
  shown: Passport | ApiError | null;
  onClose: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    if (!shown) return;
    dialog.current?.showModal();
    // Not the button at the end: a long card would open scrolled down to it.
    dialog.current?.querySelector("h2")?.focus();
  }, [shown]);
  return (
    <dialog
      ref={dialog}
      aria-labelledby="passport-title"
      className="ask m-auto max-h-[85dvh] w-[min(30rem,calc(100%-2rem))] overflow-y-auto rounded-3xl bg-card text-ink"
      onClose={onClose}
      onPointerDown={(e) => skipMotion(e.currentTarget)}
    >
      {shown && (
        <>
          <div className="bg-[#1b4d37] px-6 py-4 text-[#fffdf8]">
            <h2 id="passport-title" tabIndex={-1} className="text-2xl outline-none">
              Safety passport
            </h2>
            {"checks" in shown && (
              <p className="wrap-anywhere">
                {shown.dish_name} from {shown.restaurant_name}
              </p>
            )}
          </div>
          <div className="grid gap-4 p-6 pt-4">
            {"checks" in shown ? <Checks passport={shown} /> : <Problem error={shown} />}
            <button className="btn btn-main" onClick={() => dialog.current?.close()}>
              Close
            </button>
          </div>
        </>
      )}
    </dialog>
  );
}

function Checks({ passport }: { passport: Passport }) {
  return (
    <>
      <p className="font-display text-xl font-semibold">{outcome(passport)}</p>
      <ul className="grid gap-3">
        {passport.checks.map((check, i) => {
          const [word, look] = STAMPS[check.status];
          return (
            <li
              key={check.kind + check.label}
              className="grid grid-cols-[6.5rem_minmax(0,1fr)] items-center gap-3 border-b border-line pb-3"
            >
              <span
                className={`visa ${look}`}
                // One after the other, but a long list is not a long wait.
                style={{ animationDelay: `${150 + Math.min(i, 7) * 140}ms` }}
              >
                {word}
              </span>
              <span>
                <span className="block font-semibold">{title(check)}</span>
                <span className="block text-base leading-snug text-soft">
                  {withCommas(inWords(check.text))}
                </span>
              </span>
            </li>
          );
        })}
      </ul>
      <p className="text-base">{passport.relies_on}</p>
    </>
  );
}

function outcome({ safe_for_you, checks }: Passport): string {
  if (!safe_for_you) return "This dish is not for you.";
  if (checks.some((c) => c.status === "fail")) return "It suits you, but you cannot order it now.";
  if (checks.some((c) => c.status === "unsure")) return "Nothing speaks against it, but read on.";
  if (checks.some((c) => c.status === "not_set")) return "What we could check has passed.";
  return "Every check has passed.";
}

function title({ kind, label }: PassportCheck): string {
  if (kind === "diet") return label ? `Your diet: ${DIETS[label] ?? label}` : "Your diet";
  if (kind === "allergy") {
    return !label ? "Your allergies" : label === "vegan" ? "Vegan" : `No ${allergenName(label).toLowerCase()}`;
  }
  return { open: "Open now", area: "Delivers to you", budget: "Your budget" }[kind];
}
