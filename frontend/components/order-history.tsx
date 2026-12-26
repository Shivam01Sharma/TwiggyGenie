"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { errorOf } from "@/lib/api";
import { isFinal } from "@/lib/format";
import type { ApiError } from "@/lib/types";
import { Art } from "./art/art";
import { Problem } from "./bits";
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
  return (
    <ul className="grid gap-4 lg:grid-cols-2">
      {list.map((order) =>
        watched.includes(order.id) ? (
          <li key={order.id} className="min-w-0 lg:col-span-2">
            <OrderCard order={order} />
          </li>
        ) : (
          <li key={order.id} className="reveal min-w-0">
            <PastOrder order={order} />
          </li>
        ),
      )}
    </ul>
  );
}
