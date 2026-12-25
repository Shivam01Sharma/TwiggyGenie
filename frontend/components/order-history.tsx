"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { errorOf } from "@/lib/api";
import type { ApiError } from "@/lib/types";
import { Problem } from "./bits";
import { useGenie } from "./genie-provider";
import { OrderCard } from "./order-card";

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

  if (typeof state === "object") {
    return (
      <div className="grid justify-items-start gap-3">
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
      <p className="text-soft">Loading your orders…</p>
    ) : (
      <div className="grid justify-items-start gap-3">
        <p>No orders yet. Your first one will show up here.</p>
        <Link className="btn btn-main" href="/">
          Ask Genie
        </Link>
      </div>
    );
  }
  return (
    <ul className="grid items-start gap-4 lg:grid-cols-2">
      {list.map((order) => (
        <li key={order.id}>
          <OrderCard order={order} />
        </li>
      ))}
    </ul>
  );
}
