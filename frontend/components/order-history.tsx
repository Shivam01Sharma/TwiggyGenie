"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { errorOf } from "@/lib/api";
import { count, isFinal } from "@/lib/format";
import type { ApiError, Order } from "@/lib/types";
import { Art } from "./art/art";
import { Problem } from "./bits";
import { Toggle } from "./filters";
import { useGenie } from "./genie-provider";
import { OrderCard, PastOrder } from "./order-card";
import { CardSkeletons, EmptyState } from "./page";

const LIMIT = 100; // the most the API returns

export function OrderHistory() {
  const { orders, loadOrders } = useGenie();
  const [state, setState] = useState<"loading" | "ready" | ApiError>("loading");
  const load = useCallback(
    () =>
      loadOrders(LIMIT).then(
        () => setState("ready"),
        (error) => setState(errorOf(error)),
      ),
    [loadOrders],
  );
  useEffect(() => void load(), [load]);
  // Orders that were under way when they were first shown keep their scene to the end.
  const [watched, setWatched] = useState<string[]>([]);
  const started = Object.values(orders).filter((o) => !isFinal(o) && !watched.includes(o.id));
  if (started.length) setWatched([...watched, ...started.map((o) => o.id)]);

  if (typeof state === "object") {
    return (
      <div className="grid justify-items-start gap-3">
        <Art name="shut" className="w-36" />
        <Problem error={state} />
        <button className="btn btn-quiet" onClick={load}>
          Try again
        </button>
      </div>
    );
  }
  const list = Object.values(orders).sort((a, b) => b.placed_at.localeCompare(a.placed_at));
  if (!list.length) {
    return state === "loading" ? (
      <CardSkeletons label="Loading your orders…" />
    ) : (
      <EmptyState art="plate" title="No orders yet">
        <p className="text-soft">Your first one will show up here.</p>
        <Link className="btn btn-main" href="/genie">
          Ask Genie
        </Link>
      </EmptyState>
    );
  }
  const live = list.filter((order) => watched.includes(order.id));
  return (
    <>
      {live.map((order) => (
        <OrderCard key={order.id} order={order} />
      ))}
      <PastOrders orders={list.filter((order) => !watched.includes(order.id))} />
    </>
  );
}

const SHOW = [
  ["", "All"],
  ["DELIVERED", "Delivered"],
  ["CANCELLED", "Cancelled"],
] as const;

function PastOrders({ orders }: { orders: Order[] }) {
  const [status, setStatus] = useState("");
  const [place, setPlace] = useState("");
  if (!orders.length) return null;
  const places = [...new Map(orders.map((o) => [o.restaurant_id, o.restaurant_name]))].sort(
    (a, b) => a[1].localeCompare(b[1]),
  );
  const shown = orders.filter(
    (o) => (!status || o.status === status) && (!place || o.restaurant_id === place),
  );
  return (
    <section aria-labelledby="past" className="grid grid-cols-[minmax(0,1fr)] gap-4">
      <h2 id="past" className="heading">
        Past orders
      </h2>
      <div role="group" aria-label="Filter past orders" className="flex flex-wrap gap-2">
        {SHOW.map(([value, label]) => (
          <Toggle key={label} on={status === value} onChange={() => setStatus(value)}>
            {label}
          </Toggle>
        ))}
        {places.length > 1 && (
          <select
            aria-label="Restaurant"
            className="btn btn-quiet field-sizing-content max-w-full min-w-0 px-3"
            value={place}
            onChange={(e) => setPlace(e.target.value)}
          >
            <option value="">All restaurants</option>
            {places.map(([id, name]) => (
              <option key={id} value={id}>
                {name}
              </option>
            ))}
          </select>
        )}
      </div>
      <p role="status" className="text-soft">
        {shown.length ? count(shown.length, "order") : "No past order matches."}
      </p>
      <ul className="grid gap-4 lg:grid-cols-2">
        {shown.map((order) => (
          <li key={order.id} className="reveal min-w-0">
            <PastOrder order={order} />
          </li>
        ))}
      </ul>
    </section>
  );
}
