"use client";

import { useEffect, useId, useRef, useState } from "react";
import { pageError } from "@/lib/api";
import { count, itemCount } from "@/lib/format";
import { flyToCart } from "@/lib/motion";
import type { ApiError, Cart, FoundDish } from "@/lib/types";
import { Art } from "./art/art";
import { useGenie } from "./genie-provider";

type Asking = { dish: FoundDish; picture: SVGElement | null };

/**
 * Putting a dish into the cart from any list. Another kitchen's cart is only replaced after a yes,
 * also when only the server knows of the conflict. `dialog` has to be on the page for that.
 */
export function useAdd(avoid: string[] = []) {
  const { cart, addDish } = useGenie();
  const [adding, setAdding] = useState<string | null>(null);
  const [asking, setAsking] = useState<Asking | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const home = cart?.items.length ? cart.restaurant : null;
  const swaps = (dish: FoundDish) => home != null && home.id !== dish.restaurant.id;

  async function put({ dish, picture }: Asking, replace: boolean) {
    setError(null);
    setAdding(dish.id);
    const result = await addDish(dish, avoid, replace);
    setAdding(null);
    if (result === "conflict") setAsking({ dish, picture });
    else if (result !== "added") setError(pageError(result));
    else if (picture) void flyToCart(picture, dish.id);
  }
  function add(dish: FoundDish, picture: SVGElement | null) {
    if (swaps(dish)) setAsking({ dish, picture });
    else void put({ dish, picture }, false);
  }
  const dialog = (
    <SwapDialog
      dish={asking?.dish ?? null}
      cart={home && cart}
      onClose={() => setAsking(null)}
      onSwap={() => asking && void put(asking, true)}
    />
  );
  return { add, adding, swaps, error, dialog };
}

function SwapDialog({
  dish,
  cart,
  onClose,
  onSwap,
}: {
  dish: FoundDish | null;
  cart: Cart | null;
  onClose: () => void;
  onSwap: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const title = useId();
  useEffect(() => {
    if (dish) dialog.current?.showModal();
  }, [dish]);
  return (
    <dialog
      ref={dialog}
      aria-labelledby={title}
      className="ask m-auto w-[min(26rem,calc(100%-2rem))] rounded-3xl bg-card p-6 text-ink"
      onClose={onClose}
    >
      {dish && (
        <div className="grid gap-4">
          <Art name="shut" className="w-28" />
          <h2 id={title} className="text-2xl">
            Change kitchens?
          </h2>
          <p>
            One order comes from one kitchen. Your cart has{" "}
            {cart
              ? `${count(itemCount(cart.items), "item")} from ${cart.restaurant?.name}`
              : "items from another kitchen"}
            . Adding {dish.name} from {dish.restaurant.name} empties it first.
          </p>
          <div className="flex flex-wrap gap-2">
            <button
              className="btn btn-quiet grow"
              autoFocus
              onClick={() => dialog.current?.close()}
            >
              Keep my cart
            </button>
            <button
              className="btn btn-saffron grow"
              onClick={() => {
                onSwap();
                dialog.current?.close();
              }}
            >
              Change kitchens
            </button>
          </div>
        </div>
      )}
    </dialog>
  );
}
