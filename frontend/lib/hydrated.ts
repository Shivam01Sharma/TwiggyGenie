import { useSyncExternalStore } from "react";

const never = () => () => {};

/**
 * False while React takes over the server's HTML, then true. Parts of a page arrive later than the
 * cart, and a part that already shows the cart would not match the HTML that was sent for it.
 */
export const useHydrated = () =>
  useSyncExternalStore(
    never,
    () => true,
    () => false,
  );
