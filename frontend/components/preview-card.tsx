"use client";

import { useEffect, useState } from "react";
import { place, rupees, withCommas } from "@/lib/format";
import type { FirstPreview, Preview } from "@/lib/types";
import { Allergens, Notices, Spice, VegMark } from "./bits";
import { useGenie } from "./genie-provider";

/** What the buttons say in the chat. */
export const CONFIRM = "yes";
export const PREVIEW = "Preview my order";

/** What the backend made of this bill, read from the answer that followed it. */
export type Outcome = "placed" | "asked-again" | "waiting" | null;

/** The reason without the total, which the bill already shows in large type. */
const whyTwice = (reason: string | null | undefined) =>
  reason
    ? `Genie asks twice because ${withCommas(reason).replace(/^The total ₹[\d,]+ is/, "this is")}`
    : "Genie asks twice for this order.";

function useSecondsLeft(until: string, active: boolean) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!active) return;
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, [active]);
  return Math.max(0, Math.ceil((Date.parse(until) - now) / 1000));
}

/**
 * Confirm only says "yes" in the chat. Whether that places the order is decided by the backend;
 * `latest` just keeps old cards from offering a button that would be refused.
 */
export function PreviewCard({
  preview,
  details,
  latest,
  outcome,
  fresh,
  onEdit,
}: {
  preview: Preview;
  /** The first bill of the same order: the second one carries only a total. */
  details: FirstPreview | null;
  latest: boolean;
  outcome: Outcome;
  /** Written while the user was watching, so it is printed. Not after a reload. */
  fresh: boolean;
  onEdit: () => void;
}) {
  const { chat, cartBusy, send } = useGenie();
  const left = useSecondsLeft(preview.expires_at, latest);
  const [before] = useState(outcome);
  const second = preview.stage === 2;
  const open = latest && !chat.previewStale && left > 0;
  const placed = outcome === "placed";
  const hit = placed && before !== "placed";
  const closedText =
    outcome === "waiting"
      ? "Sent to the kitchen, waiting for its answer…"
      : outcome === "asked-again"
        ? "One more check below."
        : !latest
          ? "This bill is closed."
          : chat.previewStale
            ? "Your cart or details changed after this bill."
            : "This bill has expired.";

  return (
    <div
      role="group"
      data-second={second && !placed ? "" : undefined}
      className="max-w-[27.5rem]"
      aria-label={second ? "Second confirmation" : "Order preview"}
    >
      <div className="slot" />
      <div className="paper">
        <div className={fresh ? "bill-print" : ""}>
          <div
            className={`bill grid gap-3 px-5 pt-6 pb-7 ${second ? "bill-second" : ""} ${hit ? "bill-hit" : ""}`}
          >
            <header>
              <h2 className="text-2xl">
                {second ? `Please check again: ${rupees(preview.total)}` : preview.restaurant.name}
              </h2>
              {second && !placed && (
                <p className="mt-1">
                  Nothing is ordered yet. {whyTwice(preview.second_confirmation_reason)}
                </p>
              )}
            </header>
            {details && <Lines bill={details} second={second} />}
            {placed ? (
              <p
                role="status"
                className={`stamp my-2 mr-3 justify-self-end ${hit ? "stamp-hit" : ""}`}
              >
                Order placed
              </p>
            ) : open ? (
              <>
                <div className="flex flex-wrap gap-2">
                  <button
                    className={`btn grow-[3] ${second ? "bg-[#2a1b02] text-white hover:opacity-90" : "btn-saffron"}`}
                    disabled={cartBusy}
                    onClick={() => send(CONFIRM)}
                  >
                    {second
                      ? `Yes, order for ${rupees(preview.total)}`
                      : `Confirm ${rupees(preview.total)}`}
                  </button>
                  <button
                    className={`btn grow ${second ? "border-[#2a1b02]" : "btn-quiet"}`}
                    onClick={onEdit}
                  >
                    Edit
                  </button>
                </div>
                <p className={`text-base ${second ? "" : "text-soft"}`}>
                  Valid for {Math.floor(left / 60)}:{String(left % 60).padStart(2, "0")}
                  {!second && preview.requires_second_confirmation
                    ? `. ${whyTwice(preview.second_confirmation_reason)}`
                    : ""}
                </p>
              </>
            ) : (
              <div className="flex flex-wrap items-center gap-3">
                <p className={second ? "" : "text-soft"}>{closedText}</p>
                {latest && (
                  <button className="btn btn-quiet text-ink" onClick={() => send(PREVIEW)}>
                    Preview again
                  </button>
                )}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

function Lines({ bill, second }: { bill: FirstPreview; second: boolean }) {
  const quiet = second ? "" : "text-soft";
  return (
    <>
      <dl className="grid gap-2 border-y-2 border-dashed border-current py-3 [&>div]:flex [&>div]:justify-between [&>div]:gap-4 [&_dd]:text-right">
        {second && (
          <div>
            <dt>From</dt>
            <dd>{bill.restaurant.name}</dd>
          </div>
        )}
        {bill.items.map((item) => (
          <div key={item.dish_id}>
            <dt>
              {!second && (
                <span className="mr-1.5 inline-block align-[-2px]">
                  <VegMark type={item.veg_type} />
                </span>
              )}
              {item.quantity} × {item.name}
              {!second && (
                <span className="mt-0.5 flex flex-wrap items-center gap-2">
                  <Spice level={item.spice_level} />
                  <Allergens labels={item.allergens} />
                </span>
              )}
            </dt>
            <dd className="tabular-nums">{rupees(item.line_total)}</dd>
          </div>
        ))}
        <div>
          <dt className="shrink-0">Deliver to</dt>
          <dd className="min-w-0 break-words">
            {place(bill.address)}
          </dd>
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
