"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { errorOf, OFFLINE, request } from "./api";
import { count } from "./format";
import type { ApiError, Group } from "./types";

const RETRY_MS = 5000;

/**
 * A group order that follows the server's stream. `base` is the address of this person's calls.
 * `ended` says why there is nothing more to see: the link ran out, or the host removed them.
 */
export function useGroup(base: string, first: Group) {
  const [group, setGroup] = useState(first);
  const [live, setLive] = useState(false);
  const [ended, setEnded] = useState<ApiError | null>(null);
  const [round, setRound] = useState(0); // a higher one opens the stream again
  const [news, setNews] = useState("");
  const shown = useRef(first);

  const show = useCallback((next: Group) => {
    // An answer can arrive after the news of a later change.
    if (next.version < shown.current.version) return;
    const text = whatIsNew(shown.current, next);
    if (text) setNews(text);
    shown.current = next;
    setGroup(next);
  }, []);
  const reconnect = useCallback(() => setRound((n) => n + 1), []);

  useEffect(() => {
    const source = new EventSource(`${base}/events`);
    let timer: ReturnType<typeof setTimeout> | undefined;
    let gone = false;
    source.onopen = () => setLive(true);
    source.addEventListener("group", (e) => show(JSON.parse(e.data)));
    source.addEventListener("closed", (e) => {
      source.close();
      setLive(false);
      const why: ApiError = JSON.parse(e.data);
      if (why.code !== "NOTHING_TO_FOLLOW") setEnded(why);
    });
    source.onerror = () => {
      setLive(false);
      // After a refusal the browser does not try again by itself. Ask why, or wait a little.
      if (source.readyState !== EventSource.CLOSED) return;
      const plain = base.startsWith("/api/g/") ? `${base}/group` : base;
      request(plain)
        .then((response) => response.json())
        .then((next: Group) => !gone && show(next))
        .catch((error) => {
          const why = errorOf(error);
          const passing = why === OFFLINE || why.code === "BACKEND_UNREACHABLE";
          if (!gone && !passing) setEnded(why);
          return passing;
        })
        .then((again) => {
          if (!gone && again !== false) timer = setTimeout(reconnect, RETRY_MS);
        });
    };
    return () => {
      gone = true;
      clearTimeout(timer);
      source.close();
    };
  }, [base, round, show, reconnect]);

  return { group, show, live, ended, setEnded, reconnect, news };
}

/** What other people did, in words for screen readers. */
function whatIsNew(before: Group, now: Group): string {
  const lines: string[] = [];
  for (const member of now.members) {
    if (member.is_you) continue;
    const old = before.members.find((m) => m.id === member.id);
    if (!old) lines.push(`${member.name} joined.`);
    for (const item of member.items) {
      const had = old?.items.find((i) => i.dish_id === item.dish_id)?.quantity ?? 0;
      if (item.quantity > had) lines.push(`${member.name} added ${item.name}.`);
    }
    for (const item of old?.items ?? []) {
      const has = member.items.find((i) => i.dish_id === item.dish_id)?.quantity ?? 0;
      if (has < item.quantity) lines.push(`${member.name} took back ${item.name}.`);
    }
  }
  for (const member of before.members) {
    if (!now.members.some((m) => m.id === member.id)) lines.push(`${member.name} is out.`);
  }
  if (before.status === "open" && now.status === "ordered") lines.push("The order is placed.");
  return lines.join(" ");
}

/** The server's advice is also written for AI clients. These are the same steps on our pages. */
const ADVICE: Record<string, string> = {
  ALLERGEN_BLOCKED: "Please choose another dish.",
  DIET_BLOCKED: "Please choose another dish.",
  RESTAURANT_CLOSED: "Nothing can be ordered until it opens again.",
  CART_CHANGED: "Look at the new bill first.",
  CONFIRMATION_INVALID: "Look at the new bill first.",
  CONFIRMATION_EXPIRED: "Look at the new bill first.",
};
export function groupError(caught: unknown): ApiError {
  const error = errorOf(caught);
  return {
    ...error,
    message: inWords(error.message),
    suggestion: ADVICE[error.code] ?? error.suggestion,
  };
}

/** The data's one allergen code that is not a word. */
export const inWords = (text: string) => text.replaceAll("tree_nut", "tree nuts");

export const people = (group: Group) => count(group.members.length, "person", "people");
export const myself = (group: Group) => group.members.find((m) => m.is_you)!;
