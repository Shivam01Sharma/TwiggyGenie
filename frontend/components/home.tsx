"use client";

import { useRouter } from "next/navigation";
import { inWords, isFinal, rupees } from "@/lib/format";
import type { OrderAgain } from "@/lib/types";
import { Art } from "./art/art";
import { STARTERS } from "./chat";
import { useGenie } from "./genie-provider";
import { OrderCard } from "./order-card";
import { ReorderButton } from "./reorder";

/** A wish typed here waits in the message box of the chat, where it can still be changed. */
export function AskGenie({ greeting }: { greeting: string }) {
  const router = useRouter();
  const { prepare } = useGenie();
  const open = (text: string) => {
    prepare(text.trim());
    router.push("/genie");
  };
  return (
    <section className="grid items-center gap-6 md:grid-cols-[minmax(0,1fr)_auto]">
      <div className="grid gap-4">
        <h1 className="title wrap-anywhere">{greeting}</h1>
        <form
          className="grid max-w-2xl gap-1.5"
          onSubmit={(e) => {
            e.preventDefault();
            open(String(new FormData(e.currentTarget).get("wish")));
          }}
        >
          <label htmlFor="wish" className="text-lg">
            What do you feel like?
          </label>
          <span className="flex gap-2">
            <input
              id="wish"
              className="field"
              name="wish"
              placeholder="Dish, mood or budget"
              required
              maxLength={2000}
              autoComplete="off"
            />
            <button className="btn btn-main min-h-12 shrink-0">Ask Genie</button>
          </span>
        </form>
        <ul className="flex flex-wrap gap-2">
          {STARTERS.map((text) => (
            <li key={text}>
              <button
                className="btn btn-quiet rounded-[18px] rounded-bl-[4px] text-left"
                onClick={() => open(text)}
              >
                {text}
              </button>
            </li>
          ))}
        </ul>
      </div>
      <Art name="stove" className="hidden w-56 md:block lg:w-72" />
    </section>
  );
}

/** Orders that are being cooked or delivered now. */
export function UnderWay() {
  const { orders } = useGenie();
  const active = Object.values(orders).filter((order) => !isFinal(order));
  if (!active.length) return null;
  return (
    <section aria-labelledby="under-way" className="grid grid-cols-[minmax(0,1fr)] gap-4">
      <h2 id="under-way" className="heading">
        On its way
      </h2>
      {active.map((order) => (
        <OrderCard key={order.id} order={order} />
      ))}
    </section>
  );
}

/** An old order with what it costs today, or why it cannot be had. */
export function AgainCard({ order: o }: { order: OrderAgain }) {
  return (
    <article className="panel flex h-full flex-col gap-2 p-4">
      <div className="flex items-start justify-between gap-3">
        <h3 className="text-xl leading-tight wrap-anywhere">{o.restaurant_name}</h3>
        {o.can_order_now && (
          <p className="font-display text-xl font-semibold tabular-nums">{rupees(o.total_now)}</p>
        )}
      </div>
      <p className="wrap-anywhere">{o.items.map((i) => `${i.quantity} × ${i.name}`).join(", ")}</p>
      {o.times_ordered > 1 && <p className="text-soft">Ordered {o.times_ordered} times</p>}
      {o.can_order_now && !o.problems.length && o.total_now !== o.total_then && (
        <p className="text-soft">It was {rupees(o.total_then)} last time</p>
      )}
      {o.problems.map((text) => (
        <p key={text} className="text-base text-alert">
          {o.can_order_now && "Left out: "}
          {inWords(text)}
        </p>
      ))}
      {o.can_order_now && (
        <div className="mt-auto pt-1">
          <ReorderButton id={o.order_id} name={o.restaurant_name} className="btn-main" />
        </div>
      )}
    </article>
  );
}
