"use client";

import { useEffect, useState } from "react";
import { call } from "@/lib/api";
import { place, rupees, withCommas } from "@/lib/format";
import type { ApiError, Group, GroupBill as Bill, Placed } from "@/lib/types";
import { groupError } from "@/lib/use-group";
import { Notices, Problem } from "./bits";

type Asked = { id: string; until: string; second: boolean; reason: string | null };

/**
 * The host's bill, person by person, and the yes. The server decides what a yes is worth: it
 * refuses an old bill, and asks a second time above ₹2,000 or the usual budget.
 */
export function GroupBill({ group, onPlaced }: { group: Group; onPlaced: () => void }) {
  const [bill, setBill] = useState<Bill | null>(null);
  const [asked, setAsked] = useState<Asked | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const left = useSecondsLeft(asked?.until);
  const path = `groups/${group.id}`;
  const empty = !group.members.some((m) => m.items.length);

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try {
      await action();
    } catch (caught) {
      setError(groupError(caught));
      setAsked(null); // whatever was refused, the next yes needs a fresh bill
    } finally {
      setBusy(false);
    }
  }
  const preview = () =>
    run(async () => {
      const fresh = await call<Bill>(`${path}/preview`, "POST");
      setBill(fresh);
      setAsked({ id: fresh.confirmation_id, until: fresh.expires_at, second: false, reason: null });
    });
  const confirm = () =>
    run(async () => {
      const answer = await call<Placed>(`${path}/orders`, "POST", { confirmation_id: asked!.id });
      if (answer.status === "placed") return onPlaced();
      setAsked({
        id: answer.confirmation_id!,
        until: answer.expires_at!,
        second: true,
        reason: answer.second_confirmation_reason,
      });
    });

  const changed = bill !== null && group.version > bill.version;
  const open = asked !== null && !changed && left > 0;
  if (!bill) {
    return (
      <div className="grid gap-3">
        <Problem error={error} />
        <button className="btn btn-main" disabled={busy || empty} onClick={preview}>
          {busy ? "Adding it up…" : "See the bill"}
        </button>
        <p className="text-base text-soft">
          {empty ? "There is a bill once somebody has added a dish." : "Nothing is ordered yet."}
        </p>
      </div>
    );
  }
  const second = asked?.second ?? false;
  return (
    <div role="group" aria-label={second ? "Second confirmation" : "Group bill"}>
      <div className="slot" />
      <div className="paper">
        <div key={bill.confirmation_id} className="bill-print">
          <div className={`bill grid gap-3 px-5 pt-6 pb-7 ${second ? "bill-second" : ""}`}>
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
            <Lines bill={bill} second={second} />
            <Problem error={error} />
            {open ? (
              <>
                <div className="flex flex-wrap gap-2">
                  <button
                    className={`btn grow-[3] ${second ? "bg-[#2a1b02] text-white hover:opacity-90" : "btn-saffron"}`}
                    disabled={busy}
                    onClick={confirm}
                  >
                    {second
                      ? `Yes, order for ${rupees(bill.total)}`
                      : `Confirm ${rupees(bill.total)}`}
                  </button>
                  <button
                    className={`btn grow ${second ? "border-[#2a1b02]" : "btn-quiet"}`}
                    disabled={busy}
                    onClick={() => setBill(null)}
                  >
                    Not yet
                  </button>
                </div>
                <p className={`text-base ${second ? "" : "text-soft"}`}>
                  Valid for {Math.floor(left / 60)}:{String(left % 60).padStart(2, "0")}, and only
                  while nobody changes anything.
                  {!second &&
                    bill.requires_second_confirmation &&
                    ` You will be asked twice. ${withCommas(bill.second_confirmation_reason ?? "")}`}
                </p>
              </>
            ) : (
              <div className="grid justify-items-start gap-3">
                <p role="status" className={second ? "" : "text-soft"}>
                  {changed
                    ? "The group changed after this bill. Nothing was ordered."
                    : error
                      ? "Nothing was ordered."
                      : "This bill has expired."}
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

function Lines({ bill, second }: { bill: Bill; second: boolean }) {
  const quiet = second ? "" : "text-soft";
  return (
    <>
      <dl className="grid gap-2 border-y-2 border-dashed border-current py-3 [&>div]:flex [&>div]:justify-between [&>div]:gap-4 [&_dd]:text-right">
        {bill.members.map((member) => (
          <div key={member.id}>
            <dt className="min-w-0">
              <span className="font-semibold wrap-anywhere">{member.name}</span>
              {member.items.map((item) => (
                <span key={item.dish_id} className={`block text-base ${quiet}`}>
                  {item.quantity} × {item.name}
                </span>
              ))}
            </dt>
            <dd className="tabular-nums">{rupees(member.share)}</dd>
          </div>
        ))}
        <div>
          <dt className="shrink-0">Deliver to</dt>
          <dd className="min-w-0 break-words">{place(bill.address)}</dd>
        </div>
        <div>
          <dt>Arrives in</dt>
          <dd>about {bill.eta_minutes} min</dd>
        </div>
        <div className="font-display text-2xl leading-tight font-semibold">
          <dt>Total</dt>
          <dd className="tabular-nums">{rupees(bill.total)}</dd>
        </div>
      </dl>
      <p className={`text-base ${quiet}`}>{bill.charges_note}</p>
      {!second && <Notices list={bill.warnings} />}
    </>
  );
}

function useSecondsLeft(until: string | undefined) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!until) return;
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, [until]);
  return until ? Math.max(0, Math.ceil((Date.parse(until) - now) / 1000)) : 0;
}
