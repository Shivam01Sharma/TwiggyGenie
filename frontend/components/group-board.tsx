"use client";

import { useState } from "react";
import { rupees } from "@/lib/format";
import type { Group, GroupItem, GroupMember } from "@/lib/types";
import { inWords } from "@/lib/use-group";
import { Notices, VegMark } from "./bits";
import { CountingTotal } from "./motion";

type Actions = {
  busy: boolean;
  /** Undefined where this person may not take a dish away. */
  onTakeBack?: (member: GroupMember, item: GroupItem) => void;
  onRemovePerson?: (member: GroupMember) => void;
};

/** Who added what, and what each person's dishes cost. */
export function GroupBoard({ group, ...actions }: { group: Group } & Actions) {
  const open = group.status === "open";
  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-4">
      <ul className="grid grid-cols-[minmax(0,1fr)] gap-4">
        {group.members.map((member) => (
          <Person key={member.id} member={member} open={open} {...actions} />
        ))}
      </ul>
      <p className="flex items-baseline justify-between gap-2 border-t-2 border-dashed border-line pt-3">
        <span>Everybody together</span>
        <span className="font-display text-2xl font-semibold">
          <CountingTotal value={group.total} />
        </span>
      </p>
      <p className="-mt-3 text-base text-soft">
        Dish prices only. No delivery fee or tax is charged.
      </p>
    </div>
  );
}

function Person({
  member,
  open,
  busy,
  onTakeBack,
  onRemovePerson,
}: { member: GroupMember; open: boolean } & Actions) {
  const [asking, setAsking] = useState(false);
  const removable = open && onRemovePerson && !member.is_host;
  const role = [member.is_you && "you", member.is_host && "host"].filter(Boolean).join(", ");
  return (
    <li className="grid grid-cols-[2.5rem_minmax(0,1fr)] gap-x-3 gap-y-1">
      <span
        aria-hidden="true"
        className={`grid size-10 place-items-center rounded-full font-display text-xl leading-none font-semibold ${member.is_you ? "bg-leaf text-on-leaf" : "bg-leaf-soft text-leaf"}`}
      >
        {[...member.name][0].toUpperCase()}
      </span>
      <div className="flex min-h-10 items-center gap-2">
        <h3 className="min-w-0 grow text-xl wrap-anywhere">
          {member.name}
          {role && <span className="font-sans text-base font-normal text-soft"> ({role})</span>}
        </h3>
        <span className="font-display text-xl font-semibold tabular-nums">
          <span className="sr-only">Share: </span>
          {rupees(member.share)}
        </span>
      </div>
      <div className="col-start-2 grid grid-cols-[minmax(0,1fr)] gap-1">
        {!member.items.length && (
          <p className="text-base text-soft">{open ? "Still choosing" : "No dishes"}</p>
        )}
        <ul className="grid grid-cols-[minmax(0,1fr)] gap-1">
          {member.items.map((item) => (
            <li key={item.dish_id} className="step-in grid grid-cols-[minmax(0,1fr)] gap-1">
              <div className="flex items-center gap-2">
                <span className="min-w-0 grow">
                  <span className="mr-1.5 inline-block align-[-2px]">
                    <VegMark type={item.veg_type} />
                  </span>
                  {item.quantity} × {item.name}
                </span>
                <span className="text-soft tabular-nums">{rupees(item.line_total)}</span>
                {open && onTakeBack && (
                  <button
                    className="btn -my-1 -mr-2 w-11 shrink-0 px-0 text-soft"
                    disabled={busy}
                    aria-label={`Remove ${item.name}${member.is_you ? "" : ` of ${member.name}`}`}
                    onClick={() => onTakeBack(member, item)}
                  >
                    <svg viewBox="0 0 18 18" className="size-4" aria-hidden="true">
                      <path d="M4 4l10 10M14 4L4 14" stroke="currentColor" strokeWidth="2.5" />
                    </svg>
                  </button>
                )}
              </div>
              {item.blocked && (
                <Notices
                  list={
                    item.blocked_reasons.length
                      ? item.blocked_reasons.map((r) => ({ ...r, message: inWords(r.message) }))
                      : [{ code: "BLOCKED", message: "This dish has to go before the order." }]
                  }
                />
              )}
            </li>
          ))}
        </ul>
        {removable &&
          (asking ? (
            <div
              className="flex flex-wrap items-center gap-2 py-1"
              role="group"
              aria-label={`Remove ${member.name}`}
            >
              <button
                className="btn btn-alert"
                autoFocus
                disabled={busy}
                onClick={() => onRemovePerson(member)}
              >
                Yes, remove {member.name}
              </button>
              <button className="btn btn-quiet" onClick={() => setAsking(false)}>
                Keep
              </button>
            </div>
          ) : (
            <button
              className="min-h-11 justify-self-start text-base text-soft underline underline-offset-4"
              disabled={busy}
              onClick={() => setAsking(true)}
            >
              Remove {member.name} from the group
            </button>
          ))}
      </div>
    </li>
  );
}
