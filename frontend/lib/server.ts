import "server-only";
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

/** Requests that change something must come from our own pages. */
export function isForeign(request: Request): boolean {
  const site = request.headers.get("sec-fetch-site");
  if (site) return site !== "same-origin";
  const origin = request.headers.get("origin");
  return !origin || new URL(origin).host !== request.headers.get("host");
}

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

/** Public data for a page. Throws when the backend is down, so error.tsx can say so. */
export async function getPublic<T>(path: string): Promise<T> {
  const response = await fetch(`${BACKEND_URL}/api/${path}`, { cache: "no-store" });
  if (!response.ok) throw new Error(`GET /api/${path} answered ${response.status}`);
  return response.json();
}
