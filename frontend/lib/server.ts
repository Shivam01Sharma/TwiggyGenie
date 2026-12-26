import "server-only";
import { createHash } from "node:crypto";
import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { cache } from "react";
import type { Me } from "./types";

export const SESSION_COOKIE = "tg_session";
export const BACKEND_URL = (process.env.BACKEND_URL || "http://127.0.0.1:8000").replace(/\/+$/, "");
export const MCP_URL = process.env.PUBLIC_MCP_URL || `${BACKEND_URL}/mcp`;

export const UNREACHABLE = {
  code: "BACKEND_UNREACHABLE",
  message: "The kitchen is not answering.",
  suggestion: "It may be waking up. Try again in a minute.",
};

/** The /mcp address that apps can connect to by link, or null while the backend has that off. */
export async function linkAddress(): Promise<string | null> {
  const response = await fetch(`${BACKEND_URL}/.well-known/oauth-protected-resource/mcp`, {
    cache: "no-store",
  }).catch(() => null);
  return response?.ok ? (await response.json()).resource : null;
}

/** The backend's answer, streams included, for the browser. */
export function passOn(upstream: Response): Response {
  const headers = new Headers({
    "Content-Type": upstream.headers.get("content-type") ?? "application/json",
    "Cache-Control": "no-store, no-transform", // no-transform: compression would delay events
    "X-Accel-Buffering": "no",
  });
  const retryAfter = upstream.headers.get("retry-after");
  if (retryAfter) headers.set("Retry-After", retryAfter);
  return new Response(upstream.body, { status: upstream.status, headers });
}

/** Requests that change something must come from our own pages. */
export function isForeign(request: Request): boolean {
  const site = request.headers.get("sec-fetch-site");
  if (site) return site !== "same-origin";
  const origin = request.headers.get("origin");
  return !origin || new URL(origin).host !== request.headers.get("host");
}

/** A friend's session of one group order. Each link has its own, so two groups do not mix. */
export const friendCookie = (link: string) =>
  `tg_friend_${createHash("sha256").update(link).digest("hex").slice(0, 16)}`;

/** Calls the backend for a friend. The secret goes into a header, never into an address. */
export const friendFetch = (path: string, secret: string, init: RequestInit = {}) =>
  fetch(`${BACKEND_URL}/api/friend/${path}`, {
    ...init,
    headers: { ...init.headers, Authorization: `Bearer ${secret}` },
    cache: "no-store",
  });

export const FORBIDDEN = { code: "FORBIDDEN", message: "This request is not allowed." };

/** Tells the backend who the visitor is, so that visitors do not share one login limit. */
export function visitorHeaders(request: Request): Record<string, string> {
  const secret = process.env.WEB_PROXY_SECRET;
  const header = process.env.CLIENT_IP_HEADER;
  const ip = header && request.headers.get(header);
  return secret && ip ? { "X-Web-Proxy-Secret": secret, "X-Web-Client-IP": ip } : {};
}

/**
 * The signed-in user, or null. Asked once per request. Throws when the backend is down, so
 * error.tsx can say so.
 */
export const getMe = cache(async (): Promise<Me | null> => {
  const token = (await cookies()).get(SESSION_COOKIE)?.value;
  if (!token) return null;
  const response = await fetch(`${BACKEND_URL}/api/me`, {
    headers: { Authorization: `Bearer ${token}` },
    cache: "no-store",
  });
  if (response.status === 401) return null;
  if (!response.ok) throw new Error(`GET /api/me answered ${response.status}`);
  return response.json();
});

export async function requireMe(): Promise<Me> {
  return (await getMe()) ?? redirect("/login");
}

/** Ordering needs an address and a diet, so they are asked for once. */
export const needsSetup = ({ profile }: Me) =>
  !profile.city || !profile.address_text || !profile.diet;

/** For the pages of the app: a signed-in user who has finished the setup. */
export async function requireReady(): Promise<Me> {
  const me = await requireMe();
  if (needsSetup(me)) redirect("/onboarding");
  return me;
}

/** The signed-in user's own data for a page, or null when there is no such thing. */
export async function getMine<T>(path: string): Promise<T | null> {
  const token = (await cookies()).get(SESSION_COOKIE)?.value;
  const response = await fetch(`${BACKEND_URL}/api/${path}`, {
    headers: { Authorization: `Bearer ${token}` },
    cache: "no-store",
  });
  if (response.status === 404) return null;
  if (!response.ok) throw new Error(`GET /api/${path} answered ${response.status}`);
  return response.json();
}

/** Public data for a page. Throws when the backend is down, so error.tsx can say so. */
export async function getPublic<T>(path: string): Promise<T> {
  const response = await fetch(`${BACKEND_URL}/api/${path}`, { cache: "no-store" });
  if (!response.ok) throw new Error(`GET /api/${path} answered ${response.status}`);
  return response.json();
}
