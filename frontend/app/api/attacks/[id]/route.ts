import { BACKEND_URL, FORBIDDEN, isForeign, UNREACHABLE, visitorHeaders } from "@/lib/server";

/** Runs one fixed attack. Only its id is passed on, so a visitor cannot send anything else. */
export async function POST(request: Request, ctx: RouteContext<"/api/attacks/[id]">) {
  if (isForeign(request)) return Response.json(FORBIDDEN, { status: 403 });
  const { id } = await ctx.params;
  const upstream = await fetch(`${BACKEND_URL}/api/attacks/${encodeURIComponent(id)}`, {
    method: "POST",
    headers: visitorHeaders(request),
    cache: "no-store",
  }).catch(() => null);
  const body = await upstream?.json().catch(() => null);
  if (!upstream || !body) return Response.json(UNREACHABLE, { status: 502 });
  return Response.json(body, { status: upstream.status });
}
