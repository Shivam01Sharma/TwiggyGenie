"use client";

import { useEffect, useState } from "react";
import { errorOf, pageError } from "@/lib/api";
import { rupees, withCommas } from "@/lib/format";
import type { ApiError, FirstPreview, Order, Placed } from "@/lib/types";
import { Problem } from "./bits";
import { useGenie } from "./genie-provider";

/** A bill of the server. Its confirmation id stands for exactly these dishes, prices and address. */
export type Bill = Omit<FirstPreview, "stage" | "items"> & { confirmation_id: string };
type Asked = { id: string; until: string; second: boolean; reason: string | null };

/** Counts down to a moment. Without one it stands still at 0. */
export function useSecondsLeft(until: string | undefined): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!until) return;
    const tick = () => setNow(Date.now());
    const first = setTimeout(tick); // a new bill must not count from the last tick of the old one
    const timer = setInterval(tick, 1000);
    return () => {
      clearTimeout(first);
      clearInterval(timer);
    };
  }, [until]);
  return until ? Math.max(0, Math.ceil((Date.parse(until) - now) / 1000)) : 0;
}

/**
 * A bill and the yes to it, outside the chat. The server decides what a yes is worth: it refuses
 * an old bill, and asks a second time above ₹2,000 or the usual budget.
 */
export function useBill<B extends Bill>({
  load,
  place,
  onPlaced,
}: {
  load: () => Promise<B>;
  place: (confirmationId: string) => Promise<Placed>;
  onPlaced: (order: Order | null) => void;
}) {
  const [bill, setBill] = useState<B | null>(null);
  const [asked, setAsked] = useState<Asked | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const left = useSecondsLeft(asked?.until);

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try {
      await action();
    } catch (caught) {
      setError(pageError(errorOf(caught)));
      setAsked(null); // whatever was refused, the next yes needs a fresh bill
    } finally {
      setBusy(false);
    }
  }
  const preview = () =>
    run(async () => {
      const fresh = await load();
      setBill(fresh);
      setAsked({ id: fresh.confirmation_id, until: fresh.expires_at, second: false, reason: null });
    });
  const confirm = () =>
    run(async () => {
      const answer = await place(asked!.id);
      if (answer.status === "placed") return onPlaced(answer.order);
      setAsked({
        id: answer.confirmation_id!,
        until: answer.expires_at!,
        second: true,
        reason: answer.second_confirmation_reason,
      });
    });
  return { bill, asked, busy, error, left, preview, confirm, close: () => setBill(null) };
}

/** The paper with the lines, Confirm, and what to do when the bill no longer counts. */
export function BillPaper({
  state: { bill, asked, busy, error, left, preview, confirm },
  label,
  changed,
  only,
  order = "cart",
  placed = false,
  empty = false,
  back,
  onBack,
  children,
}: {
  state: ReturnType<typeof useBill<Bill>>;
  label: string;
  /** Said when the order changed after this bill, which then cannot be confirmed. */
  changed: string | null;
  /** Until when the bill counts, besides its time. */
  only: string;
  /** What is ordered: the cart, or the id of a group order. */
  order?: string;
  placed?: boolean;
  empty?: boolean;
  back: string;
  onBack: () => void;
  children: (second: boolean) => React.ReactNode;
}) {
  const { guest, askLogin } = useGenie();
  if (!bill) return null;
  const second = (asked?.second ?? false) && !placed;
  const open = asked !== null && !changed && left > 0;
  return (
    <div role="group" aria-label={second ? "Second confirmation" : label}>
      <div className="slot" />
      <div className="paper">
        <div key={bill.confirmation_id} className="bill-print">
          <div
            className={`bill grid gap-3 px-5 pt-6 pb-7 ${second ? "bill-second" : ""} ${placed ? "bill-hit" : ""}`}
          >
            <header>
              <h2 className="text-2xl">
                {second ? `Please check again: ${rupees(bill.total)}` : bill.restaurant.name}
              </h2>
              {second && (
                <p role="status" className="mt-1">
                  Nothing is ordered yet. {withCommas(asked?.reason ?? "")}
                </p>
              )}
            </header>
            {children(second)}
            <Problem error={error} />
            {placed ? (
              <p role="status" className="stamp stamp-hit my-2 mr-3 justify-self-end">
                Order placed
              </p>
            ) : open ? (
              <>
                <div className="flex flex-wrap gap-2">
                  <button
                    className={`btn grow-[3] ${second ? "bg-[#2a1b02] text-white hover:opacity-90" : "btn-saffron"}`}
                    disabled={busy}
                    onClick={guest ? () => askLogin(order) : confirm}
                  >
                    {second
                      ? `Yes, order for ${rupees(bill.total)}`
                      : `Confirm ${rupees(bill.total)}`}
                  </button>
                  <button
                    className={`btn grow ${second ? "border-[#2a1b02]" : "btn-quiet"}`}
                    disabled={busy}
                    onClick={onBack}
                  >
                    {back}
                  </button>
                </div>
                <p className={`text-base ${second ? "" : "text-soft"}`}>
                  Valid for {Math.floor(left / 60)}:{String(left % 60).padStart(2, "0")}, and only{" "}
                  {only}.
                  {!second &&
                    bill.requires_second_confirmation &&
                    ` You will be asked twice. ${withCommas(bill.second_confirmation_reason ?? "")}`}
                </p>
              </>
            ) : (
              <div className="grid justify-items-start gap-3">
                <p role="status" className={second ? "" : "text-soft"}>
                  {changed ?? (error ? "Nothing was ordered." : "This bill has expired.")}
                </p>
                <button
                  className="btn btn-quiet text-ink"
                  disabled={busy || empty}
                  onClick={preview}
                >
                  See the new bill
                </button>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
