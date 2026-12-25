"use client";

import { useState } from "react";
import { errorOf } from "@/lib/api";
import { day, isFinal, rupees, STATUS, STEPS, time } from "@/lib/format";
import type { ApiError, Order } from "@/lib/types";
import { Problem } from "./bits";
import { useGenie } from "./genie-provider";

export function OrderCard({ order }: { order: Order }) {
  const cancelled = order.status === "CANCELLED";
  const reached = new Map(order.timeline.map((e) => [e.status, e.at]));
  const steps = cancelled ? order.timeline.map((e) => e.status) : STEPS;
  return (
    <article className="panel grid max-w-lg gap-4 p-4 sm:p-5">
      <header className="flex items-start justify-between gap-3">
        <div>
          <h2 className="text-xl">{order.restaurant_name}</h2>
          <p className="text-base text-soft">
            {day(order.placed_at)}, {time(order.placed_at)}
          </p>
        </div>
        <p className="shrink-0 text-right">
          <span className="block font-display text-xl font-semibold tabular-nums">
            {rupees(order.total)}
          </span>
          {!isFinal(order) && order.eta_minutes != null && (
            <span className="text-base text-soft">
              {order.eta_minutes > 0 ? `${order.eta_minutes} min left` : "any moment"}
            </span>
          )}
        </p>
      </header>
      <p>{order.items.map((i) => `${i.quantity} × ${i.name}`).join(", ")}</p>
      <p className="sr-only" role="status">
        {STATUS[order.status]}
      </p>
      <ol aria-label="Order progress">
        {steps.map((step, i) => {
          const at = reached.get(step);
          const now = step === order.status;
          return (
            <li
              key={step}
              className="relative flex gap-3 pb-3 last:pb-0"
              aria-current={now ? "step" : undefined}
            >
              {i < steps.length - 1 && (
                <span
                  aria-hidden="true"
                  className={`absolute top-5 -bottom-1 left-[7px] w-0.5 ${reached.has(steps[i + 1]) ? "bg-leaf" : "bg-line"}`}
                />
              )}
              <span
                aria-hidden="true"
                className={`mt-1 size-4 shrink-0 rounded-full border-2 ${
                  step === "CANCELLED"
                    ? "border-alert bg-alert"
                    : now && !isFinal(order)
                      ? "border-leaf bg-saffron"
                      : at
                        ? "border-leaf bg-leaf"
                        : "border-line bg-card"
                }`}
              />
              <span className={`grow ${now ? "font-semibold" : at ? "" : "text-soft"}`}>
                {STATUS[step]}
              </span>
              {at && <span className="text-base text-soft tabular-nums">{time(at)}</span>}
            </li>
          );
        })}
      </ol>
      {order.can_cancel && <CancelButton id={order.id} />}
    </article>
  );
}

function CancelButton({ id }: { id: string }) {
  const { cancelOrder } = useGenie();
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);

  async function cancel() {
    setBusy(true);
    try {
      await cancelOrder(id);
    } catch (caught) {
      setError(errorOf(caught));
      setAsking(false);
      setBusy(false);
    }
  }
  return (
    <div className="grid gap-2">
      <Problem error={error} />
      {asking ? (
        <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Cancel order">
          <button className="btn btn-alert" autoFocus disabled={busy} onClick={cancel}>
            {busy ? "Cancelling…" : "Yes, cancel it"}
          </button>
          <button className="btn btn-quiet" disabled={busy} onClick={() => setAsking(false)}>
            Keep it
          </button>
        </div>
      ) : (
        <button className="btn btn-quiet justify-self-start" onClick={() => setAsking(true)}>
          Cancel order
        </button>
      )}
    </div>
  );
}
