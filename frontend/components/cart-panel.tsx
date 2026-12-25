"use client";

import { allergenName, rupees } from "@/lib/format";
import { Allergens, Notices, Problem, Spice, VegMark } from "./bits";
import { useGenie } from "./genie-provider";
import { PREVIEW } from "./preview-card";

const MAX_QUANTITY = 50; // the API's own range; it checks again

export function CartPanel({ onReview }: { onReview?: () => void }) {
  const { cart, cartBusy, cartError, streaming, setQuantity, send } = useGenie();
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
        <p>Your cart is empty.</p>
        <p className="text-soft">Tell Genie what you want, and it appears here.</p>
      </div>
    );
  }
  const locked = cartBusy || streaming;
  return (
    <div className="grid gap-4">
      <p className="flex justify-between gap-2">
        <span className="font-semibold">{cart.restaurant?.name}</span>
        {cart.eta_minutes != null && (
          <span className="text-soft">about {cart.eta_minutes} min</span>
        )}
      </p>
      <Problem error={cartError} />
      <ul className="grid gap-4">
        {cart.items.map((item) => (
          <li key={item.dish_id} className="grid gap-2 border-b border-line pb-4">
            <div className="flex gap-2">
              <span className="pt-1">
                <VegMark type={item.veg_type} />
              </span>
              <span className="grow">{item.name}</span>
              <span className="tabular-nums">{rupees(item.line_total)}</span>
            </div>
            <div className="flex flex-wrap items-center gap-2 text-base text-soft">
              <Spice level={item.spice_level} />
              <Allergens labels={item.allergens} />
            </div>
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
      <p className="flex justify-between font-display text-2xl font-semibold">
        <span>Total</span>
        <span className="tabular-nums">{rupees(cart.total)}</span>
      </p>
      <button
        className="btn btn-main"
        disabled={locked}
        onClick={() => {
          onReview?.();
          send(PREVIEW);
        }}
      >
        Review order
      </button>
    </div>
  );
}
