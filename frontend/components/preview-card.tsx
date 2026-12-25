"use client";

import { useEffect, useState } from "react";
import { itemCount, rupees } from "@/lib/format";
import type { FirstPreview, Preview, SecondPreview } from "@/lib/types";
import { Allergens, Notices, Spice, VegMark } from "./bits";
import { useGenie } from "./genie-provider";

/** What the buttons say in the chat. */
export const CONFIRM = "yes";
export const PREVIEW = "Preview my order";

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
  latest,
  onEdit,
}: {
  preview: Preview;
  latest: boolean;
  onEdit: () => void;
}) {
  const { chat, cartBusy, send } = useGenie();
  const left = useSecondsLeft(preview.expires_at, latest);
  const second = preview.stage === 2;
  const open = latest && !chat.previewStale && left > 0;
  const closedText = !latest
    ? "This preview is closed."
    : chat.previewStale
      ? "Your cart or details changed after this preview."
      : "This preview has expired.";

  return (
    <div
      role="group"
      className="ticket max-w-lg pb-3"
      aria-label={second ? "Second confirmation" : "Order preview"}
    >
      {second ? <SecondBody preview={preview} /> : <FirstBody preview={preview} />}
      <div className="grid gap-3 px-4 py-4 sm:px-5">
        {open ? (
          <>
            <div className="flex flex-wrap gap-2">
              <button
                className={`btn grow ${second ? "btn-saffron" : "btn-main"}`}
                disabled={cartBusy}
                onClick={() => send(CONFIRM)}
              >
                {second
                  ? `Yes, order for ${rupees(preview.total)}`
                  : `Confirm ${rupees(preview.total)}`}
              </button>
              <button className="btn btn-quiet" onClick={onEdit}>
                Edit
              </button>
            </div>
            <p className="text-base text-soft">
              Valid for {Math.floor(left / 60)}:{String(left % 60).padStart(2, "0")}
              {!second && preview.requires_second_confirmation
                ? ". Genie will ask once more, because this is a large order."
                : ""}
            </p>
          </>
        ) : (
          <div className="flex flex-wrap items-center gap-3">
            <p className="text-soft">{closedText}</p>
            {latest && (
              <button className="btn btn-quiet" onClick={() => send(PREVIEW)}>
                Preview again
              </button>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

function FirstBody({ preview }: { preview: FirstPreview }) {
  return (
    <div className="grid gap-4 px-4 pt-4 sm:px-5">
      <header className="flex items-baseline justify-between gap-3">
        <h2 className="text-xl">{preview.restaurant.name}</h2>
        <span className="shrink-0 text-soft">about {preview.eta_minutes} min</span>
      </header>
      <ul className="grid gap-3">
        {preview.items.map((item) => (
          <li key={item.dish_id} className="grid grid-cols-[auto_1fr_auto] gap-x-2 gap-y-1">
            <span className="pt-1">
              <VegMark type={item.veg_type} />
            </span>
            <span>
              {item.quantity} × {item.name}
            </span>
            <span className="tabular-nums">{rupees(item.line_total)}</span>
            <span className="col-start-2 flex flex-wrap gap-2 text-base text-soft">
              <Spice level={item.spice_level} />
              <Allergens labels={item.allergens} />
            </span>
          </li>
        ))}
      </ul>
      <dl className="grid gap-2 border-t-2 border-dashed border-line pt-3">
        <div className="flex justify-between font-display text-xl font-semibold">
          <dt>Total</dt>
          <dd className="tabular-nums">{rupees(preview.total)}</dd>
        </div>
        <div>
          <dt className="text-base text-soft">Deliver to</dt>
          <dd className="break-words">
            {preview.address.address_text}, {preview.address.city}
          </dd>
        </div>
      </dl>
      <p className="text-base text-soft">{preview.charges_note}</p>
      <Notices list={preview.warnings} />
    </div>
  );
}

function SecondBody({ preview }: { preview: SecondPreview }) {
  const { cart } = useGenie();
  return (
    <div>
      <header className="bg-saffron px-4 py-3 text-on-saffron sm:px-5">
        <p className="font-semibold">Second confirmation</p>
        <h2 className="text-2xl">This is a large order: {rupees(preview.total)}</h2>
      </header>
      <p className="px-4 pt-4 sm:px-5">
        Nothing is ordered yet.
        {cart?.restaurant &&
          ` You are about to order ${itemCount(cart.items)} items from ${cart.restaurant.name}.`}{" "}
        Please check it once more.
      </p>
    </div>
  );
}
