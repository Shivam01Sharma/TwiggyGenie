"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { errorOf } from "@/lib/api";
import { day, isFinal, rupees, STATUS, time } from "@/lib/format";
import { ANSWERS, find } from "@/lib/help";
import type { ApiError } from "@/lib/types";
import { AskWith } from "./ask-about";
import { Problem } from "./bits";
import { useGenie } from "./genie-provider";
import { CancelButton } from "./order-card";
import { CardSkeletons } from "./page";
import { ReorderButton } from "./reorder";

/** `topic` is an answer that was chosen in the search: it is open and in view. */
export function Answers({ topic }: { topic: string | null }) {
  const [text, setText] = useState("");
  const shown = text.trim() ? find(ANSWERS, text) : ANSWERS;

  useEffect(() => {
    if (topic) document.getElementById(`help-${topic}`)?.scrollIntoView({ block: "center" });
  }, [topic]);
  return (
    <section aria-labelledby="answers" className="grid grid-cols-[minmax(0,1fr)] gap-4">
      <h2 id="answers" className="heading">
        Questions and answers
      </h2>
      <input
        type="search"
        className="field max-w-xl"
        aria-label="Search the answers"
        placeholder="Search, for example “cancel”"
        value={text}
        maxLength={100}
        autoComplete="off"
        onChange={(e) => setText(e.target.value)}
      />
      <p role="status" className={shown.length ? "sr-only" : ""}>
        {shown.length ? `${shown.length} answers` : "No answer matches. Try another word."}
      </p>
      <div className="grid gap-2">
        {shown.map(({ id, title, text: parts }) => (
          <details
            key={`${id} ${topic === id}`}
            id={`help-${id}`}
            open={topic === id}
            className="panel px-4 open:pb-4"
          >
            <summary className="flex min-h-12 items-center justify-between gap-3 py-2 text-lg font-semibold after:text-2xl after:leading-none after:text-leaf after:content-['+'] [[open]>&]:after:content-['−']">
              {title}
            </summary>
            <div className="grid max-w-prose gap-2">
              {parts.map((part) => (
                <p key={part}>{part}</p>
              ))}
            </div>
          </details>
        ))}
      </div>
    </section>
  );
}

const RECENT = 5;

/** The user's real orders, with what can be done about each one now. */
export function OrderProblem() {
  const { orders, loadOrders } = useGenie();
  const [state, setState] = useState<"loading" | "ready" | ApiError>("loading");
  const [chosen, setChosen] = useState<string | null>(null);
  const load = useCallback(
    () =>
      loadOrders(RECENT).then(
        () => setState("ready"),
        (error) => setState(errorOf(error)),
      ),
    [loadOrders],
  );
  useEffect(() => void load(), [load]);
  const list = Object.values(orders)
    .sort((a, b) => b.placed_at.localeCompare(a.placed_at))
    .slice(0, RECENT);
  const order = list.find((o) => o.id === chosen);
  return (
    <section aria-labelledby="problem" className="grid grid-cols-[minmax(0,1fr)] gap-4">
      <h2 id="problem" className="heading">
        Problem with an order
      </h2>
      {typeof state === "object" ? (
        <div className="grid justify-items-start gap-3">
          <Problem error={state} />
          <button className="btn btn-quiet" onClick={load}>
            Try again
          </button>
        </div>
      ) : !list.length ? (
        state === "loading" ? (
          <CardSkeletons count={2} label="Loading your orders…" />
        ) : (
          <p className="text-soft">You have no orders yet, so nothing can be wrong with one.</p>
        )
      ) : (
        <>
          <p className="text-soft">Which one? These are your latest orders.</p>
          <ul className="grid gap-2 md:grid-cols-2">
            {list.map((o) => (
              <li key={o.id}>
                <button
                  type="button"
                  aria-pressed={o.id === chosen}
                  className="panel flex h-full w-full items-start justify-between gap-3 p-3 text-left hover:border-leaf aria-pressed:border-leaf aria-pressed:bg-leaf-soft"
                  onClick={() => setChosen(o.id === chosen ? null : o.id)}
                >
                  <span className="min-w-0 wrap-anywhere">
                    <span className="block font-semibold">{o.restaurant_name}</span>
                    <span className="block text-soft">
                      {STATUS[o.status]}, {day(o.placed_at)}, {time(o.placed_at)}
                    </span>
                  </span>
                  <span className="font-semibold tabular-nums">{rupees(o.total)}</span>
                </button>
              </li>
            ))}
          </ul>
          {order && (
            <div className="card grid gap-3" aria-live="polite">
              <h3 className="text-xl wrap-anywhere">
                {order.restaurant_name}: {STATUS[order.status]}
              </h3>
              <p className="wrap-anywhere">
                {order.items.map((i) => `${i.quantity} × ${i.name}`).join(", ")}
              </p>
              <p className="text-soft">
                {order.can_cancel
                  ? "The kitchen has not started cooking, so you can still cancel."
                  : !isFinal(order)
                    ? "The kitchen has started, so this order can no longer be cancelled. You can follow it live."
                    : order.status === "CANCELLED"
                      ? "This order was cancelled. Nothing is coming."
                      : "This order was delivered. It cannot be cancelled or refunded: this is a demo, and nothing was paid."}
              </p>
              <div className="flex flex-wrap items-start gap-2">
                {!isFinal(order) && (
                  <Link className="btn btn-main" href="/orders">
                    Track it live
                  </Link>
                )}
                {order.can_cancel && <CancelButton key={order.id} id={order.id} />}
                <ReorderButton id={order.id} name={order.restaurant_name} />
                <AskWith
                  className="btn-quiet"
                  text={`About my order from ${order.restaurant_name}: `}
                >
                  Ask Genie about it
                </AskWith>
              </div>
            </div>
          )}
        </>
      )}
    </section>
  );
}
