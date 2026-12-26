"use client";

import { useEffect, useRef } from "react";
import { usePathname } from "next/navigation";
import { count, itemCount } from "@/lib/format";
import { calm } from "@/lib/motion";
import { CartPanel } from "./cart-panel";
import { useGenie } from "./genie-provider";
import { Icon } from "./icons";

const SHEET = "cart-sheet";
export const CART_ASIDE = "cart-aside";

/** Shows the cart: the one that is already beside the chat, or else the sheet. */
export function openCart() {
  const aside = document.getElementById(CART_ASIDE);
  if (aside?.checkVisibility()) {
    const first = aside.querySelector<HTMLElement>("button:not(:disabled)");
    // The ring is wanted after a mouse click too: it shows where to edit.
    (first ?? aside).focus({ focusVisible: true } as FocusOptions);
  } else (document.getElementById(SHEET) as HTMLDialogElement | null)?.showModal();
}

export function CartButton() {
  const { cart } = useGenie();
  const items = cart ? itemCount(cart.items) : 0;
  const badge = useRef<HTMLSpanElement>(null);
  const before = useRef(items);
  useEffect(() => {
    if (items > before.current && !calm()) {
      badge.current?.animate([{ transform: "scale(1.5)" }, { transform: "none" }], 260);
    }
    before.current = items;
  }, [items]);
  return (
    <button
      type="button"
      className="lively relative grid size-11 place-items-center rounded-full hover:text-leaf"
      aria-label={`Cart, ${items ? count(items, "item") : "empty"}`}
      onClick={openCart}
    >
      <span data-lands="any">
        <Icon name="cart" className="size-7" />
      </span>
      {items > 0 && (
        <span
          ref={badge}
          aria-hidden="true"
          className="absolute -top-0.5 -right-0.5 grid h-5.5 min-w-5.5 place-items-center rounded-full bg-saffron px-1 text-sm leading-none font-bold text-on-saffron tabular-nums"
        >
          {items > 99 ? "99+" : items}
        </span>
      )}
    </button>
  );
}

/** The cart over any page: from below on a phone, from the side on a larger screen. */
export function CartSheet() {
  const sheet = useRef<HTMLDialogElement>(null);
  const close = () => sheet.current?.close();
  const path = usePathname();
  useEffect(() => sheet.current?.close(), [path]);
  return (
    <dialog
      ref={sheet}
      id={SHEET}
      aria-labelledby={`${SHEET}-title`}
      className="sheet sheet-side overflow-y-auto overscroll-contain bg-card p-5 pb-[max(1.25rem,env(safe-area-inset-bottom))] text-ink"
      onClick={(e) => e.target === e.currentTarget && close()}
    >
      <div className="mb-4 flex items-center justify-between">
        <h2 id={`${SHEET}-title`} className="text-2xl">
          Your cart
        </h2>
        <button className="btn btn-quiet" onClick={close}>
          Close
        </button>
      </div>
      <CartPanel onReview={close} />
    </dialog>
  );
}
