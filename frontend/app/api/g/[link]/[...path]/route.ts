import { cookies } from "next/headers";
import type { NextRequest } from "next/server";
import {
  FORBIDDEN,
  friendCookie,
  friendFetch,
  isForeign,
  passOn,
  UNREACHABLE,
  visitorHeaders,
} from "@/lib/server";

const DAY = 24 * 60 * 60;
/** All that a friend can do. There is nothing here to see a bill or to order. */
const ALLOWED = [
  /^GET (group|menu|events)$/,
  /^PUT me$/,
  /^POST (join|items)$/,
  /^DELETE items\/[\w-]+$/,
];

/** A friend's calls. Their session stays in an httpOnly cookie, like the host's. */
async function forward(request: NextRequest, ctx: RouteContext<"/api/g/[link]/[...path]">) {
  const { method } = request;
  const { link, path: parts } = await ctx.params;
  const path = parts.join("/");
  if (!ALLOWED.some((rule) => rule.test(`${method} ${path}`))) {
    return Response.json({ code: "NOT_FOUND", message: "Not found." }, { status: 404 });
  }
  if (method !== "GET" && isForeign(request)) return Response.json(FORBIDDEN, { status: 403 });
  const jar = await cookies();
  const joining = path === "join";
  const secret = joining ? link : (jar.get(friendCookie(link))?.value ?? "none");

  const upstream = await friendFetch(path, encodeURIComponent(secret), {
    method,
    headers: { "Content-Type": "application/json", ...visitorHeaders(request) },
    body: method === "POST" || method === "PUT" ? await request.text() : undefined,
    signal: request.signal,
  }).catch(() => null);
  if (!upstream) return Response.json(UNREACHABLE, { status: 502 });
  if (!joining || !upstream.ok) return passOn(upstream);

  const { token, group } = await upstream.json();
  jar.set(friendCookie(link), token, {
    httpOnly: true,
    secure: process.env.NODE_ENV === "production",
    sameSite: "lax",
    path: "/",
    maxAge: DAY,
  });
  return Response.json(group);
}

export { forward as DELETE, forward as GET, forward as POST, forward as PUT };
