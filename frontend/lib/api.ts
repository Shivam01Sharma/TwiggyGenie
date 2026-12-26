import type { nextPage } from "./app-request";
import type { ApiError } from "./types";

export class RequestFailed extends Error {
  constructor(
    public body: ApiError,
    public status: number,
  ) {
    super(body.message);
  }
}

export const OFFLINE: ApiError = {
  code: "OFFLINE",
  message: "Could not reach Twiggy Genie.",
  suggestion: "Check your connection and try again.",
};

export const errorOf = (error: unknown): ApiError =>
  error instanceof RequestFailed ? error.body : OFFLINE;

/** A same-origin call. Throws RequestFailed with the backend's own message. */
export async function request(
  path: string,
  { method = "GET", json, signal }: { method?: string; json?: unknown; signal?: AbortSignal } = {},
): Promise<Response> {
  const response = await fetch(path, {
    method,
    signal,
    headers: json === undefined ? undefined : { "Content-Type": "application/json" },
    body: json === undefined ? undefined : JSON.stringify(json),
  });
  if (response.ok) return response;
  if (response.status === 401 && path.startsWith("/api/backend/")) {
    // The approval page sends the user to the login itself, and then back to the waiting app.
    if (window.location.pathname === "/authorize") window.location.reload();
    else restartAt("/login?expired=1");
  }
  // The host in front of the app may answer with an error of its own shape.
  const body = await response.json().catch(() => null);
  throw new RequestFailed(typeof body?.message === "string" ? body : OFFLINE, response.status);
}

export async function call<T>(path: string, method = "GET", json?: unknown): Promise<T> {
  const response = await request(`/api/backend/${path}`, { method, json });
  return response.status === 204 ? (undefined as T) : response.json();
}

/** Server-sent events from a fetch response. Comment lines (pings) are skipped. */
export async function* readEvents(
  response: Response,
): AsyncGenerator<{ event: string; data: unknown }> {
  const reader = response.body!.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  while (true) {
    const { done, value } = await reader.read();
    if (done) return;
    buffer += value;
    const blocks = buffer.split("\n\n");
    buffer = blocks.pop()!;
    for (const block of blocks) {
      const lines = block.split("\n");
      const event = lines.find((l) => l.startsWith("event: "))?.slice(7);
      const data = lines.find((l) => l.startsWith("data: "))?.slice(6);
      if (event && data) yield { event, data: JSON.parse(data) };
    }
  }
}

/** A full page load on purpose: nothing of the previous session may stay in memory. */
export function restartAt(
  path: ReturnType<typeof nextPage> | "/login" | "/login?expired=1",
) {
  window.location.assign(path);
}
