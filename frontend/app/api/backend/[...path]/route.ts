import { cookies } from "next/headers";
import type { NextRequest } from "next/server";
import { BACKEND_URL, FORBIDDEN, isForeign, SESSION_COOKIE, UNREACHABLE, visitorHeaders } from "@/lib/server";

// Only what the pages use. Previewing and placing are missing on purpose: the web app orders
// through the chat, where the confirmation gate is.
const ALLOWED = [
  /^GET (me|cart|orders|tokens|suggestions)$/,
  /^GET orders\/[\w-]+(\/events)?$/,
  /^PUT profile$/,
  /^POST (chat|tokens|cart\/items|recovery-code)$/,
  /^POST orders\/[\w-]+\/cancel$/,
  /^DELETE (tokens|cart\/items)\/[\w-]+$/,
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

  const upstream = await fetch(`${BACKEND_URL}/api/${path}${request.nextUrl.search}`, {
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
  }).catch(() => null);
  if (!upstream) return Response.json(UNREACHABLE, { status: 502 });

  const headers = new Headers({
    "Content-Type": upstream.headers.get("content-type") ?? "application/json",
    "Cache-Control": "no-store, no-transform", // no-transform: compression would delay events
    "X-Accel-Buffering": "no",
  });
  const retryAfter = upstream.headers.get("retry-after");
  if (retryAfter) headers.set("Retry-After", retryAfter);
  return new Response(upstream.body, { status: upstream.status, headers });
}

export { forward as DELETE, forward as GET, forward as POST, forward as PUT };
