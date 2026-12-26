// An app that waits for the user's yes, while they log in, sign up or set up their profile.
// Only its id travels in our addresses, never an address to go to: that could lead anywhere.

type Approval = `/authorize?request=${string}`;

export const appRequest = (value: string | string[] | undefined): string | undefined =>
  typeof value === "string" && /^[0-9a-f]{32}$/.test(value) ? value : undefined;

/** Where to go on after a login: to the waiting app's question, or to the chat. */
export const nextPage = (app: string | undefined): "/" | Approval =>
  app ? `/authorize?request=${app}` : "/";

export const withApp = (path: string, app: string | undefined) =>
  app ? `${path}?app=${app}` : path;
