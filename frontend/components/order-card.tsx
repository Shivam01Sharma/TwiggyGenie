"use client";

import Link from "next/link";
import { useState } from "react";
import { errorOf } from "@/lib/api";
import { day, isFinal, place, rupees, STATUS, time } from "@/lib/format";
import type { ApiError, Order, OrderStatus } from "@/lib/types";
import { Art } from "./art/art";
import { Problem } from "./bits";
import { useGenie } from "./genie-provider";
import { ReorderButton } from "./reorder";
import { ProgressLine, TrackingScene } from "./tracking-scene";

const SAYS: Record<OrderStatus, (kitchen: string) => string> = {
  PLACED: () => "Waiting for the kitchen to accept.",
  ACCEPTED: (kitchen) => `${kitchen} has your order.`,
  PREPARING: () => "The kitchen is cooking your food.",
  OUT_FOR_DELIVERY: () => "The scooter has left the kitchen.",
  DELIVERED: () => "Enjoy your meal!",
  CANCELLED: () => "Nothing is on its way.",
};
const dishes = (order: Order) => order.items.map((i) => `${i.quantity} × ${i.name}`).join(", ");

/** An order with its street scene. */
export function OrderCard({ order }: { order: Order }) {
  const cancelled = order.status === "CANCELLED";
  return (
    <article className="panel overflow-hidden" aria-label={`Order from ${order.restaurant_name}`}>
      <TrackingScene order={order} />
      <div className="grid gap-4 p-4 sm:p-5">
        <header className="flex flex-wrap items-start justify-between gap-3">
          <div role="status">
            <h2 key={order.status} className="step-in text-3xl">
              {cancelled ? "Order cancelled" : STATUS[order.status]}
            </h2>
            <p className="text-soft">
              {SAYS[order.status](order.restaurant_name)}
              {!isFinal(order) &&
                order.eta_minutes != null &&
                (order.eta_minutes > 0
                  ? ` About ${order.eta_minutes} min left.`
                  : " It should arrive any moment.")}
            </p>
          </div>
          {order.can_cancel && <CancelButton id={order.id} />}
          {isFinal(order) && <ReorderButton id={order.id} name={order.restaurant_name} />}
        </header>
        <ProgressLine order={order} time={time} />
        <div className="border-t-2 border-dashed border-line pt-3">
          <p className="flex justify-between gap-3">
            <span>{dishes(order)}</span>
            <span className="font-display text-xl font-semibold tabular-nums">
              {rupees(order.total)}
            </span>
          </p>
          <p className="text-base break-words text-soft">
            {order.restaurant_name} to {place(order.address)}.{" "}
            {day(order.placed_at)}, {time(order.placed_at)}
          </p>
        </div>
      </div>
    </article>
  );
}

/** The newest order with its scene. Any others are one line each, or they would fill the page. */
export function LiveOrders({ orders }: { orders: Order[] }) {
  const [newest, ...others] = [...orders].sort((a, b) => b.placed_at.localeCompare(a.placed_at));
  if (!newest) return null;
  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-3">
      <OrderCard order={newest} />
      {others.map((order) => (
        <Link
          key={order.id}
          href="/orders"
          className="panel flex min-h-14 flex-wrap items-center justify-between gap-x-4 px-4 py-2 hover:border-leaf sm:px-5"
        >
          <span className="font-semibold wrap-anywhere">{order.restaurant_name}</span>
          <span className="text-soft">
            {STATUS[order.status]}
            {order.eta_minutes ? `, about ${order.eta_minutes} min left` : ""}
          </span>
        </Link>
      ))}
    </div>
  );
}

/** A finished order in the history. */
export function PastOrder({ order }: { order: Order }) {
  const cancelled = order.status === "CANCELLED";
  return (
    <article className="panel flex h-full items-start gap-4 p-4">
      <Art name={cancelled ? "shut" : "house"} className="w-14 shrink-0 sm:w-24" />
      <div className="min-w-0 grow">
        <div className="flex items-baseline justify-between gap-3">
          <h2 className="min-w-0 text-xl wrap-anywhere">{order.restaurant_name}</h2>
          <p className="font-display text-xl font-semibold tabular-nums">{rupees(order.total)}</p>
        </div>
        <p className="break-words">{dishes(order)}</p>
        <p className="text-base text-soft">
          <span className={cancelled ? "text-alert" : "text-leaf"}>{STATUS[order.status]}</span>,{" "}
          {day(order.placed_at)}, {time(order.placed_at)}
        </p>
        <ReorderButton id={order.id} name={order.restaurant_name} className="btn-quiet mt-2" />
      </div>
    </article>
  );
}

export function CancelButton({ id }: { id: string }) {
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
