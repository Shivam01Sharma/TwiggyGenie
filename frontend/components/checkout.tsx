"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { call } from "@/lib/api";
import { calm } from "@/lib/motion";
import type { FirstPreview } from "@/lib/types";
import { type Bill, BillPaper, useBill } from "./bill";
import { Problem } from "./bits";
import { CART_ASIDE, openCart } from "./cart-button";
import { CartPanel } from "./cart-panel";
import { useGenie } from "./genie-provider";
import { CardSkeletons, EmptyState, PageHead } from "./page";
import { BillLines } from "./preview-card";

const STAMP_MS = 1500;
type HandBill = Bill & Pick<FirstPreview, "items"> & { cartVersion: number };

/** The bill of an order by hand. It is for the same cart that Genie uses. */
export function Checkout({ cartKept }: { cartKept: boolean }) {
  const { cart, cartError, streaming, placeOrder } = useGenie();
  const router = useRouter();
  const [placed, setPlaced] = useState(false);
  const version = cart?.version ?? 0;
  const state = useBill<HandBill>({
    load: async () => ({
      ...(await call<Bill & Pick<FirstPreview, "items">>("orders/preview", "POST")),
      cartVersion: version,
    }),
    place: placeOrder,
    onPlaced: useCallback(() => setPlaced(true), []),
  });
  const { bill, busy, error, preview } = state;
  const ready = Boolean(cart?.items.length);

  // Whoever comes here wants the bill, so it is asked for once by itself.
  const asked = useRef(false);
  useEffect(() => {
    if (!ready || asked.current) return;
    asked.current = true;
    void preview();
  });

  // The stamp lands first. Then the order is followed live, and Back skips the spent bill.
  useEffect(() => {
    if (!placed) return;
    const timer = setTimeout(() => router.replace("/orders"), calm() ? 600 : STAMP_MS);
    return () => clearTimeout(timer);
  }, [placed, router]);

  if (!cart) {
    return (
      <>
        <PageHead title="Your bill" />
        {cartError ? <Problem error={cartError} /> : <CardSkeletons label="Loading your cart…" />}
      </>
    );
  }
  if (!ready && !placed) {
    return (
      <>
        <PageHead title="Your bill" />
        {cartKept && <CartKept />}
        <EmptyState art="plate" title="Your cart is empty">
          <p className="text-soft">Add a dish, and its bill will be here.</p>
          <Link className="btn btn-main" href="/explore">
            Find a dish
          </Link>
        </EmptyState>
      </>
    );
  }
  return (
    <>
      <PageHead
        title="Your bill"
        intro="Nothing is ordered until you confirm. The bill is checked against your diet and allergies again."
      />
      {cartKept && !placed && <CartKept />}
      <div className="grid grid-cols-[minmax(0,1fr)] items-start gap-8 lg:grid-cols-[minmax(0,1fr)_27.5rem] lg:gap-14">
        <section
          id={CART_ASIDE}
          tabIndex={-1}
          data-cart
          aria-labelledby="checkout-cart"
          className="card max-lg:hidden"
          inert={placed || undefined}
        >
          <h2 id="checkout-cart" className="mb-4 text-2xl">
            Your cart
          </h2>
          {placed ? <p className="text-soft">On its way to the kitchen.</p> : <CartPanel bill={false} />}
        </section>
        <div className="w-full max-w-[27.5rem] max-lg:mx-auto">
          {bill ? (
            <BillPaper
              state={state}
              label="Your bill"
              changed={
                !placed && version !== bill.cartVersion
                  ? "Your cart changed after this bill. Nothing was ordered."
                  : null
              }
              only="for this cart"
              placed={placed}
              empty={!ready || streaming}
              back="Edit cart"
              onBack={openCart}
            >
              {(second) => <BillLines bill={bill} second={second} />}
            </BillPaper>
          ) : error ? (
            <div className="grid justify-items-start gap-3">
              <Problem error={error} />
              <div className="flex flex-wrap gap-2">
                <button className="btn btn-main" disabled={busy} onClick={preview}>
                  Try again
                </button>
                <button className="btn btn-quiet lg:hidden" onClick={openCart}>
                  Edit cart
                </button>
              </div>
            </div>
          ) : (
            <CardSkeletons count={1} label="Adding it up…" />
          )}
        </div>
      </div>
      <p role="status" className="sr-only">
        {placed ? "Order placed. Opening the live tracking." : ""}
      </p>
    </>
  );
}

/** After a login that could not bring the cart of the guest visit along. */
function CartKept() {
  return (
    <p className="rounded-2xl bg-saffron-soft p-4">
      The cart from your guest visit was not added: your account already has a cart, or its city or
      food rules do not fit those dishes.
    </p>
  );
}
