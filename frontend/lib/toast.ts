import { useSyncExternalStore } from "react";

/** A short message over the page. It goes by itself. */
export type Toast = { id: number; title: string; text: string; href?: string };

const STAY_MS = 7000;
const MOST = 2;
const NONE: Toast[] = [];
let toasts = NONE;
let last = 0;
const listeners = new Set<() => void>();

function set(next: Toast[]) {
  toasts = next;
  listeners.forEach((tell) => tell());
}
export const dropToast = (id: number) => set(toasts.filter((t) => t.id !== id));

export function say(toast: Omit<Toast, "id">) {
  const id = ++last;
  set([...toasts, { ...toast, id }].slice(-MOST));
  setTimeout(() => dropToast(id), STAY_MS);
}

export const useToasts = () =>
  useSyncExternalStore(
    (tell) => {
      listeners.add(tell);
      return () => void listeners.delete(tell);
    },
    () => toasts,
    () => NONE,
  );
