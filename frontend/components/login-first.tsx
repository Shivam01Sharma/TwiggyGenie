"use client";

import Link from "next/link";
import { useEffect, useId, useRef } from "react";
import { withApp } from "@/lib/app-request";
import { Art } from "./art/art";

/** Shown when a guest presses Confirm. The backend refuses an order of a guest in any case. */
export function LoginFirst({ order, onClose }: { order: string | null; onClose: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const title = useId();
  useEffect(() => {
    if (order) dialog.current?.showModal();
  }, [order]);
  const group = order !== "cart";
  return (
    <dialog
      ref={dialog}
      aria-labelledby={title}
      className="ask m-auto w-[min(26rem,calc(100%-2rem))] rounded-3xl bg-card p-6 text-ink"
      onClose={onClose}
    >
      {order && (
        <div className="grid gap-4">
          <Art name="ticket" className="-mb-2 -ml-5 w-24" />
          <h2 id={title} className="text-2xl">
            Log in to place your order
          </h2>
          <p className="text-soft">
            {group
              ? "Nothing is ordered yet. Create an account to keep this group order. With a login to another account it stays behind."
              : "Nothing is ordered yet. Your cart comes with you, and you confirm the bill after that."}
          </p>
          <div className="grid gap-2">
            {/* A new account keeps the group order, so there it comes first. */}
            <Link
              className={`btn ${group ? "btn-quiet order-2" : "btn-main"}`}
              href={withApp("/login", undefined, order)}
            >
              Log in
            </Link>
            <Link
              className={`btn ${group ? "btn-main order-1" : "btn-quiet"}`}
              href={withApp("/signup", undefined, order)}
            >
              Create an account
            </Link>
            <button className="btn order-3 text-leaf" onClick={() => dialog.current?.close()}>
              Not now
            </button>
          </div>
        </div>
      )}
    </dialog>
  );
}
