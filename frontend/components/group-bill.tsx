"use client";

import { call } from "@/lib/api";
import { place, rupees } from "@/lib/format";
import type { Group, GroupBill as Bill, Placed } from "@/lib/types";
import { BillPaper, useBill } from "./bill";
import { Notices, Problem } from "./bits";

/** The host's bill, person by person, and the yes. */
export function GroupBill({ group, onPlaced }: { group: Group; onPlaced: () => void }) {
  const path = `groups/${group.id}`;
  const state = useBill<Bill>({
    load: () => call<Bill>(`${path}/preview`, "POST"),
    place: (id) => call<Placed>(`${path}/orders`, "POST", { confirmation_id: id }),
    onPlaced,
  });
  const { bill, busy, error } = state;
  const empty = !group.members.some((m) => m.items.length);
  if (!bill) {
    return (
      <div className="grid gap-3">
        <Problem error={error} />
        <button className="btn btn-main" disabled={busy || empty} onClick={state.preview}>
          {busy ? "Adding it up…" : "See the bill"}
        </button>
        <p className="text-base text-soft">
          {empty ? "There is a bill once somebody has added a dish." : "Nothing is ordered yet."}
        </p>
      </div>
    );
  }
  return (
    <BillPaper
      state={state}
      label="Group bill"
      order={group.id}
      changed={
        group.version > bill.version
          ? "The group changed after this bill. Nothing was ordered."
          : null
      }
      only="while nobody changes anything"
      empty={empty}
      back="Not yet"
      onBack={state.close}
    >
      {(second) => <Lines bill={bill} second={second} />}
    </BillPaper>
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
