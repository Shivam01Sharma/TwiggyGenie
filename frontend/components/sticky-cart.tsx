"use client";

import { pageError } from "@/lib/api";
import { Problem } from "./bits";
import { openCart } from "./cart-button";
import { CartLine } from "./cart-panel";
import { useGenie } from "./genie-provider";

/** At the bottom of the screen while looking around, above the menu of a phone. */
export function StickyCart() {
  const { cart, cartError } = useGenie();
  if (!cart?.items.length) return null;
  return (
    <div
      data-cart
      role="region"
      aria-label="Your cart"
      className="cart-dock sticky z-10 mx-auto grid w-full grid-cols-[minmax(0,1fr)] max-w-xl gap-1.5 rounded-2xl border border-leaf bg-card p-1.5"
    >
      <Problem error={cartError && pageError(cartError)} />
      <div className="flex items-center gap-2">
        <CartLine cart={cart} onOpen={openCart} />
        <button className="btn btn-main shrink-0" onClick={openCart}>
          View cart
        </button>
      </div>
    </div>
  );
}
