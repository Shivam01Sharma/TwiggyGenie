"use client";

import Link from "next/link";
import { dropToast, useToasts } from "@/lib/toast";
import { Bowl } from "./bits";
import { Icon } from "./icons";

/** Under the header. The box is always there, so that a screen reader reads what appears in it. */
export function Toasts() {
  const toasts = useToasts();
  return (
    <div role="status" className="toasts">
      {toasts.map(({ id, title, text, href }) => (
        <div
          key={id}
          className="toast flex items-center gap-3 rounded-2xl border border-leaf bg-card py-2 pr-1 pl-3 shadow-lg"
        >
          <Bowl busy className="w-9 shrink-0" />
          <p className="min-w-0 grow leading-snug wrap-anywhere">
            <span className="block font-semibold">{title}</span>
            <span className="text-soft">{text}</span>
          </p>
          {href && (
            <Link className="btn shrink-0 px-2 text-leaf" href={href} onClick={() => dropToast(id)}>
              Look
            </Link>
          )}
          <button
            type="button"
            className="btn w-11 shrink-0 px-0"
            aria-label="Close message"
            onClick={() => dropToast(id)}
          >
            <Icon name="close" className="size-5" />
          </button>
        </div>
      ))}
    </div>
  );
}
