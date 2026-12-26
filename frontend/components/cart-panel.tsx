"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useRef } from "react";
import { allergenName, itemCount, rupees } from "@/lib/format";
import { useBounce } from "@/lib/motion";
import type { Cart } from "@/lib/types";
import { useAskGenie } from "@/lib/use-ask";
import { DishArt } from "./art/art";
import { Allergens, Notices, Problem, Spice, VegMark } from "./bits";
import { useGenie } from "./genie-provider";
import { CountingTotal } from "./motion";
import { PREVIEW } from "./preview-card";
import { Stepper } from "./stepper";

/** `onReview` closes the sheet. `bill` is off where the bill is already beside the cart. */
export function CartPanel({ onReview, bill = true }: { onReview?: () => void; bill?: boolean }) {
  const { cart, cartBusy, cartError, streaming, setQuantity } = useGenie();
  const ask = useAskGenie();
  const chatting = usePathname() === "/genie";
  if (!cart) {
    return cartError ? (
      <Problem error={cartError} />
    ) : (
      <p className="text-soft">Loading your cart…</p>
    );
  }
  if (!cart.items.length) {
    return (
      <div className="grid gap-2">
        <Problem error={cartError} />
        <p className="text-soft">Empty for now. Tap Add on a dish, or ask Genie.</p>
      </div>
    );
  }
  const locked = cartBusy || streaming;
  const over = cart.warnings.some((w) => w.code === "OVER_MAX_TOTAL");
  const say = (text: string) => {
    onReview?.();
    ask(text); // the bill and its confirmation are in the chat
  };
  return (
    <div className="grid gap-4">
      <p className="font-semibold">{cart.restaurant?.name}</p>
      <Problem error={cartError} />
      <ul className="grid gap-4">
        {cart.items.map((item) => (
          <li
            key={item.dish_id}
            className="grid grid-cols-[64px_minmax(0,1fr)] gap-x-3 border-b border-line pb-4"
          >
            <span data-lands={item.dish_id} className="self-center">
              <DishArt dish={item.name} cuisine={cart.restaurant?.cuisine} className="w-16" />
            </span>
            <div className="grid gap-1">
              <div className="flex gap-2">
                <span className="grow leading-snug font-semibold">
                  <span className="mr-1.5 inline-block align-[-2px]">
                    <VegMark type={item.veg_type} />
                  </span>
                  {item.name}
                </span>
                <span className="tabular-nums">{rupees(item.line_total)}</span>
              </div>
              <div className="flex flex-wrap items-center gap-2 text-base text-soft">
                <Spice level={item.spice_level} />
                <Allergens labels={item.allergens} />
              </div>
            </div>
            <div className="col-span-2 mt-2 grid gap-2">
              <Notices list={item.blocked_reasons} />
              <div className="flex items-center">
                <Stepper
                  name={item.name}
                  quantity={item.quantity}
                  busy={locked}
                  onSet={(next) => setQuantity(item.dish_id, next)}
                />
                <button
                  className="btn ml-auto text-soft underline underline-offset-4"
                  disabled={locked}
                  aria-label={`Remove all ${item.name}`}
                  onClick={() => setQuantity(item.dish_id, 0)}
                >
                  Remove
                </button>
              </div>
            </div>
          </li>
        ))}
      </ul>
      {(cart.max_total != null || cart.avoid_allergens.length > 0) && (
        <p className="text-base text-soft">
          For this order:{" "}
          {[
            cart.max_total != null && `up to ${rupees(cart.max_total)}`,
            cart.avoid_allergens.length > 0 &&
              `no ${cart.avoid_allergens.map(allergenName).join(", ")}`,
          ]
            .filter(Boolean)
            .join(", ")}
        </p>
      )}
      <Notices list={cart.warnings} />
      <p className="flex items-baseline justify-between gap-2">
        <span>Total{cart.eta_minutes != null && `, about ${cart.eta_minutes} min`}</span>
        <span className="font-display text-2xl font-semibold">
          <CountingTotal value={cart.total} />
        </span>
      </p>
      {over ? (
        <button
          className="btn btn-quiet"
          disabled={locked}
          onClick={() => say(`Raise my limit to ${rupees(cart.total)}, then preview my order`)}
        >
          Raise my limit to {rupees(cart.total)}
        </button>
      ) : chatting ? (
        <button className="btn btn-main" disabled={locked} onClick={() => say(PREVIEW)}>
          Preview my order
        </button>
      ) : (
        bill && (
          <Link className="btn btn-main" href="/checkout" onClick={onReview}>
            See the bill
          </Link>
        )
      )}
    </div>
  );
}

/** The cart in one line. The sheet has the details. */
export function CartLine({ cart, onOpen }: { cart: Cart; onOpen: () => void }) {
  const [first] = cart.items;
  const items = itemCount(cart.items);
  const number = useRef<HTMLSpanElement>(null);
  useBounce(number, items);
  return (
    <button
      className="flex min-h-11 min-w-0 grow items-center gap-2 rounded-xl px-1 text-left"
      onClick={onOpen}
    >
      <span className="sr-only">Open the cart:</span>
      <span data-lands="any" className="shrink-0">
        <DishArt dish={first.name} cuisine={cart.restaurant?.cuisine} className="w-12" />
      </span>
      <span className="min-w-0 leading-tight">
        <span className="block truncate text-base">
          <span ref={number} className="inline-block font-semibold tabular-nums">
            {items}
          </span>{" "}
          {cart.items.length === 1 ? `× ${first.name}` : items === 1 ? "item" : "items"}
        </span>
        <span className="font-display text-xl font-semibold">
          <CountingTotal value={cart.total} />
        </span>
      </span>
    </button>
  );
}

/** The cart on a phone in the chat, above the message box. */
export function CartBar({ onOpen }: { onOpen: () => void }) {
  const { cart, cartBusy, streaming, send } = useGenie();
  if (!cart?.items.length) return null;
  const blocked = cart.warnings.some((w) => w.code === "OVER_MAX_TOTAL");
  return (
    <div
      data-cart
      className="flex items-center gap-2 rounded-2xl border border-line bg-card p-1.5 lg:hidden"
    >
      <CartLine cart={cart} onOpen={onOpen} />
      {blocked ? (
        <button className="btn btn-saffron shrink-0" onClick={onOpen}>
          Over limit
        </button>
      ) : (
        <button
          className="btn btn-main shrink-0"
          disabled={cartBusy || streaming}
          onClick={() => send(PREVIEW)}
        >
          Preview
        </button>
      )}
    </div>
  );
}
