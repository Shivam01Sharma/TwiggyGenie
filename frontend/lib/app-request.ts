// An app that waits for the user's yes, while they log in, sign up or set up their profile.
// Only its id travels in our addresses, never an address to go to: that could lead anywhere.

type Approval = `/authorize?request=${string}`;

export const appRequest = (value: string | string[] | undefined): string | undefined =>
  typeof value === "string" && /^[0-9a-f]{32}$/.test(value) ? value : undefined;

/** What a guest wanted to order when the login came first: the cart, or a group order by its id. */
export const orderRequest = (value: string | string[] | undefined): string | undefined =>
  value === "cart" ? value : appRequest(value);

export type Next = "/" | "/checkout" | "/checkout?cart=kept" | "/group" | `/group/${string}` | Approval;

/** Where to go on after a login: to the waiting app's question, the waiting bill, or home. */
export function nextPage(app: string | undefined, order?: string): Next {
  if (app) return `/authorize?request=${app}`;
  if (order === "cart") return "/checkout";
  return order ? `/group/${order}` : "/";
}

/** The same after a login to an account that exists. A group order belongs to the guest visit. */
export function nextAfterLogin(app?: string, order?: string, cartMoved?: boolean | null): Next {
  if (app || !order) return nextPage(app);
  if (order !== "cart") return "/group";
  return cartMoved === false ? "/checkout?cart=kept" : "/checkout";
}

export const withApp = (path: string, app: string | undefined, order?: string) =>
  app ? `${path}?app=${app}` : order ? `${path}?order=${order}` : path;
