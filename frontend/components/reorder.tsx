"use client";

import Link from "next/link";
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { errorOf, pageError } from "@/lib/api";
import { count, inWords, itemCount, rupees } from "@/lib/format";
import type { ApiError, Reordered } from "@/lib/types";
import { Notices, Problem } from "./bits";
import { useGenie } from "./genie-provider";

type Asked = { id: string; name: string };
type State = Asked & { step: "busy" | "full" | Reordered | ApiError };
type Reorder = { start: (order: Asked) => void; busy: string | null };
const Context = createContext<Reorder | null>(null);

/** One dialog for every "Order again" button. It fills the cart and never orders. */
export function ReorderProvider({ children }: { children: React.ReactNode }) {
  const { reorder } = useGenie();
  const [state, setState] = useState<State | null>(null);
  const fill = useCallback(
    async (order: Asked, replace: boolean) => {
      setState({ ...order, step: "busy" });
      try {
        const step = await reorder(order.id, replace);
        setState({ ...order, step });
      } catch (caught) {
        const error = errorOf(caught);
        setState({ ...order, step: error.code === "CART_NOT_EMPTY" ? "full" : pageError(error) });
      }
    },
    [reorder],
  );
  const start = useCallback((order: Asked) => void fill(order, false), [fill]);
  const busy = state?.step === "busy" ? state.id : null;
  const value = useMemo(() => ({ start, busy }), [start, busy]);
  return (
    <Context.Provider value={value}>
      {children}
      <ReorderDialog
        state={state?.step === "busy" ? null : state}
        onReplace={() => state && void fill(state, true)}
        onClose={() => setState((now) => (now?.step === "busy" ? now : null))}
      />
    </Context.Provider>
  );
}

export function ReorderButton({
  id,
  name,
  className = "btn-quiet",
}: Asked & { className?: string }) {
  const reorder = useContext(Context);
  return (
    <button
      type="button"
      className={`btn ${className}`}
      disabled={!reorder || reorder.busy != null}
      onClick={() => reorder?.start({ id, name })}
    >
      {reorder?.busy === id ? "Checking…" : "Order again"}
      <span className="sr-only"> from {name}</span>
    </button>
  );
}

function ReorderDialog({
  state,
  onReplace,
  onClose,
}: {
  state: State | null;
  onReplace: () => void;
  onClose: () => void;
}) {
  const { cart } = useGenie();
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    if (state) dialog.current?.showModal();
    else dialog.current?.close();
  }, [state]);
  const close = () => dialog.current?.close();
  const step = state?.step;
  return (
    <dialog
      ref={dialog}
      aria-labelledby="reorder-title"
      className="ask m-auto max-h-[85dvh] w-[min(28rem,calc(100%-2rem))] overflow-y-auto rounded-3xl bg-card p-6 text-ink"
      onClose={onClose}
    >
      {state && step === "full" && (
        <div className="grid gap-4">
          <h2 id="reorder-title" className="text-2xl">
            Empty your cart first?
          </h2>
          <p>
            Your cart has{" "}
            {cart?.items.length
              ? `${count(itemCount(cart.items), "item")} from ${cart.restaurant?.name}`
              : "dishes in it"}
            . Your old order from {state.name} would take their place.
          </p>
          <div className="flex flex-wrap gap-2">
            <button className="btn btn-quiet grow" autoFocus onClick={close}>
              Keep my cart
            </button>
            <button className="btn btn-saffron grow" onClick={onReplace}>
              Replace it
            </button>
          </div>
        </div>
      )}
      {state && typeof step === "object" && "cart" in step && (
        <Filled name={state.name} done={step} onClose={close} />
      )}
      {state && typeof step === "object" && "message" in step && (
        <div className="grid gap-4">
          <h2 id="reorder-title" className="text-2xl">
            This order cannot be repeated now
          </h2>
          <Problem error={step} />
          <button className="btn btn-main" autoFocus onClick={close}>
            Close
          </button>
        </div>
      )}
    </dialog>
  );
}

function Filled({ name, done, onClose }: { name: string; done: Reordered; onClose: () => void }) {
  const { cart, price_changes, left_out } = done;
  return (
    <div className="grid gap-4">
      <h2 id="reorder-title" className="text-2xl">
        It is in your cart
      </h2>
      <p>
        {count(itemCount(cart.items), "item")} from {name} for {rupees(cart.total)}. Nothing is
        ordered yet: look at the bill first, then say yes.
      </p>
      {price_changes.length > 0 && (
        <section aria-label="New prices" className="grid gap-1">
          <h3 className="text-lg">New prices since then</h3>
          <ul>
            {price_changes.map((p) => (
              <li key={p.dish_id}>
                {p.name}: now {rupees(p.price_now)}, it was {rupees(p.price_then)}
              </li>
            ))}
          </ul>
        </section>
      )}
      {left_out.length > 0 && (
        <section aria-label="Left out" className="grid gap-1.5">
          <h3 className="text-lg">Left out, not safe for you now</h3>
          <Notices
            list={left_out.flatMap((dish) =>
              dish.reasons.map((r) => ({ ...r, message: inWords(r.message) })),
            )}
          />
        </section>
      )}
      <div className="flex flex-wrap gap-2">
        <button className="btn btn-quiet grow" onClick={onClose}>
          Keep looking
        </button>
        <Link className="btn btn-main grow" href="/checkout" onClick={onClose}>
          See the bill
        </Link>
      </div>
    </div>
  );
}
