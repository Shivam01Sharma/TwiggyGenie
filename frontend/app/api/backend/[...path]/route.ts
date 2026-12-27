import { cookies } from "next/headers";
import type { NextRequest } from "next/server";
import {
  BACKEND_URL,
  FORBIDDEN,
  isForeign,
  passOn,
  SESSION_COOKIE,
  UNREACHABLE,
  visitorHeaders,
} from "@/lib/server";

// Only what the pages use. The backend decides what a confirmation is worth, so an order by hand
// passes the same checks as one through Genie: one id for one bill, and a second yes when needed.
const ALLOWED = [
  /^GET (me|cart|orders|tokens|suggestions)$/,
  /^GET orders\/[\w-]+(\/events)?$/,
  /^PUT profile$/,
  /^POST (chat|tokens|cart\/items|recovery-code)$/,
  /^POST orders(\/preview)?$/,
  /^POST orders\/[\w-]+\/cancel$/,
  /^DELETE (tokens|cart\/items)\/[\w-]+$/,
  /^POST orders\/[\w-]+\/reorder$/,
  /^GET explore\/(restaurants|dishes)$/,
  /^GET wish$/,
  /^GET passport\/[\w-]+$/,
  /^POST feasts(\/cart)?$/,
  /^GET favourites(\/ids)?$/,
  /^(PUT|DELETE) favourites\/(dishes|restaurants)\/[\w-]+$/,
  /^GET notifications$/,
  /^POST notifications\/read$/,
  // An app that asks to connect, and the apps that are connected.
  /^POST oauth\/requests\/[\w-]+$/,
  /^GET apps$/,
  /^DELETE apps\/[\w-]+$/,
  /^GET (restaurants|groups)$/,
  /^POST groups$/,
  /^(GET|DELETE) groups\/[\w-]+$/,
  /^GET groups\/[\w-]+\/(menu|events)$/,
  /^POST groups\/[\w-]+\/(link|items|preview|orders)$/,
  /^DELETE groups\/[\w-]+\/(link|members\/[\w-]+|items\/[\w-]+\/[\w-]+)$/,
];

async function forward(request: NextRequest, ctx: RouteContext<"/api/backend/[...path]">) {
  const { method } = request;
  const path = (await ctx.params).path.join("/");
  if (!ALLOWED.some((rule) => rule.test(`${method} ${path}`))) {
    return Response.json({ code: "NOT_FOUND", message: "Not found." }, { status: 404 });
  }
  if (method !== "GET" && isForeign(request)) return Response.json(FORBIDDEN, { status: 403 });
  const token = (await cookies()).get(SESSION_COOKIE)?.value;
  if (!token) {
    return Response.json({ code: "UNAUTHORIZED", message: "Please log in." }, { status: 401 });
  }

  const url = `${BACKEND_URL}/api/${path}${request.nextUrl.search}`;
  const init: RequestInit = {
    method,
    headers: {
      Authorization: `Bearer ${token}`,
      "Content-Type": "application/json",
      ...visitorHeaders(request),
    },
    body: method === "POST" || method === "PUT" ? await request.text() : undefined,
    cache: "no-store",
    // Pressing Stop must reach the backend: a preview nobody saw may not be approved later.
    signal: request.signal,
  };
  let upstream = await fetch(url, init).catch(() => null);
  // Reading again is harmless, so one lost connection is not shown. Anything else could act twice.
  if (!upstream && method === "GET" && !request.signal.aborted) {
    upstream = await fetch(url, init).catch(() => null);
  }
  if (!upstream) return Response.json(UNREACHABLE, { status: 502 });

  return passOn(upstream);
}

export { forward as DELETE, forward as GET, forward as POST, forward as PUT };
