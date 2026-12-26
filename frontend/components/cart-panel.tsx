"use client";

import { allergenName, count, itemCount, rupees } from "@/lib/format";
import { useAskGenie } from "@/lib/use-ask";
import { DishArt } from "./art/art";
import { Allergens, Notices, Problem, Spice, VegMark } from "./bits";
import { useGenie } from "./genie-provider";
import { CountingTotal } from "./motion";
import { PREVIEW } from "./preview-card";

const MAX_QUANTITY = 50; // the API's own range; it checks again

export function CartPanel({ onReview }: { onReview?: () => void }) {
  const { cart, cartBusy, cartError, streaming, setQuantity } = useGenie();
  const ask = useAskGenie();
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
              <div
                className="flex items-center gap-1"
                role="group"
                aria-label={`Quantity of ${item.name}`}
              >
                <button
                  className="btn btn-quiet w-11 px-0 text-xl"
                  disabled={locked}
                  aria-label={item.quantity === 1 ? `Remove ${item.name}` : `One less ${item.name}`}
                  onClick={() => setQuantity(item.dish_id, item.quantity - 1)}
                >
                  −
                </button>
                <span className="w-10 text-center font-semibold tabular-nums" aria-live="polite">
                  {item.quantity}
                </span>
                <button
                  className="btn btn-quiet w-11 px-0 text-xl"
                  disabled={locked || item.quantity >= MAX_QUANTITY}
                  aria-label={`One more ${item.name}`}
                  onClick={() => setQuantity(item.dish_id, item.quantity + 1)}
                >
                  +
                </button>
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
      ) : (
        <button className="btn btn-main" disabled={locked} onClick={() => say(PREVIEW)}>
          Preview my order
        </button>
      )}
    </div>
  );
}

/** The cart on a phone: one row above the message box. The sheet has the details. */
export function CartBar({ onOpen }: { onOpen: () => void }) {
  const { cart, cartBusy, streaming, send } = useGenie();
  if (!cart?.items.length) return null;
  const [first] = cart.items;
  const items = itemCount(cart.items);
  const blocked = cart.warnings.some((w) => w.code === "OVER_MAX_TOTAL");
  return (
    <div
      data-cart
      className="flex items-center gap-2 rounded-2xl border border-line bg-card p-1.5 lg:hidden"
    >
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
            {cart.items.length === 1 ? `${items} × ${first.name}` : count(items, "item")}
          </span>
          <span className="font-display text-xl font-semibold">
            <CountingTotal value={cart.total} />
          </span>
        </span>
      </button>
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
