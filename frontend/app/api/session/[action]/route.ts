import { cookies } from "next/headers";
import {
  BACKEND_URL,
  FORBIDDEN,
  isForeign,
  SESSION_COOKIE,
  UNREACHABLE,
  visitorHeaders,
} from "@/lib/server";

/**
 * Signs in, up or out, starts a guest visit or resets a password. The token goes into an httpOnly
 * cookie and never into the response. A new recovery code does, because the user must save it.
 */
export async function POST(request: Request, ctx: RouteContext<"/api/session/[action]">) {
  const { action } = await ctx.params;
  if (isForeign(request)) return Response.json(FORBIDDEN, { status: 403 });
  const jar = await cookies();

  if (action === "logout") {
    const token = jar.get(SESSION_COOKIE)?.value;
    jar.delete(SESSION_COOKIE);
    if (token) {
      await fetch(`${BACKEND_URL}/api/auth/logout`, {
        method: "POST",
        headers: { Authorization: `Bearer ${token}` },
      }).catch(() => null);
    }
    return Response.json({ ok: true });
  }
  if (!["login", "signup", "guest", "reset"].includes(action)) {
    return Response.json({ code: "NOT_FOUND", message: "Not found." }, { status: 404 });
  }

  // A guest who logs in or signs up takes the cart along, so the backend has to know the visit.
  const visit = ["login", "signup"].includes(action) && jar.get(SESSION_COOKIE)?.value;
  const upstream = await fetch(`${BACKEND_URL}/api/auth/${action}`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...visitorHeaders(request),
      ...(visit && { Authorization: `Bearer ${visit}` }),
    },
    body: await request.text(),
    cache: "no-store",
  }).catch(() => null);
  const body = await upstream?.json().catch(() => null);
  if (!upstream || !body) return Response.json(UNREACHABLE, { status: 502 });
  if (!upstream.ok) return Response.json(body, { status: upstream.status });

  jar.set(SESSION_COOKIE, body.token, {
    httpOnly: true,
    secure: process.env.NODE_ENV === "production",
    sameSite: "lax",
    path: "/",
    expires: new Date(body.expires_at),
  });
  return Response.json({
    ok: true,
    recovery_code: body.recovery_code,
    cart_moved: body.cart_moved,
  });
}
