"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { errorOf } from "@/lib/api";
import { isFinal } from "@/lib/format";
import type { ApiError } from "@/lib/types";
import { Art } from "./art/art";
import { Bowl, Problem } from "./bits";
import { useGenie } from "./genie-provider";
import { OrderCard, PastOrder } from "./order-card";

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
      <p className="flex items-center gap-3 text-soft">
        <Bowl busy className="w-11" /> Loading your orders…
      </p>
    ) : (
      <div className="grid justify-items-start gap-3">
        <Art name="scooter" className="w-40" />
        <p>No orders yet. Your first one will show up here.</p>
        <Link className="btn btn-main" href="/">
          Ask Genie
        </Link>
      </div>
    );
  }
  return (
    <ul className="grid gap-4 lg:grid-cols-2">
      {list.map((order) =>
        watched.includes(order.id) ? (
          <li key={order.id} className="min-w-0 lg:col-span-2">
            <OrderCard order={order} />
          </li>
        ) : (
          <li key={order.id} className="min-w-0">
            <PastOrder order={order} />
          </li>
        ),
      )}
    </ul>
  );
}
