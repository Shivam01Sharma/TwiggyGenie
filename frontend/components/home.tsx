"use client";

import { isFinal } from "@/lib/format";
import type { Suggestions } from "@/lib/types";
import { useAskGenie } from "@/lib/use-ask";
import { Art } from "./art/art";
import { STARTERS } from "./chat";
import { useGenie } from "./genie-provider";
import { OrderCard } from "./order-card";
import { Ideas } from "./suggestions";

/** A wish typed here is sent at once, and the answer appears in the chat. */
export function AskGenie({ name }: { name: string | null }) {
  const ask = useAskGenie();
  const { streaming } = useGenie();
  return (
    <section className="grid items-center gap-6 md:grid-cols-[minmax(0,1fr)_auto]">
      <div className="grid gap-4">
        <h1 className="title wrap-anywhere">
          {name ? `${name}, what are you hungry for?` : "What are you hungry for?"}
        </h1>
        <form
          className="flex max-w-2xl gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            ask(String(new FormData(e.currentTarget).get("wish")));
          }}
        >
          <input
            className="field"
            name="wish"
            aria-label="Message to Genie"
            placeholder="A dish, a mood, a budget or a time"
            required
            maxLength={2000}
            autoComplete="off"
          />
          <button className="btn btn-main min-h-12 shrink-0" disabled={streaming}>
            Ask Genie
          </button>
        </form>
        <ul className="flex flex-wrap gap-2">
          {STARTERS.map((text) => (
            <li key={text}>
              <button
                className="btn btn-quiet rounded-[18px] rounded-bl-[4px] text-left"
                disabled={streaming}
                onClick={() => ask(text)}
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

export function HomeIdeas({ found }: { found: Suggestions }) {
  const ask = useAskGenie();
  return <Ideas found={found} onPick={ask} />;
}
