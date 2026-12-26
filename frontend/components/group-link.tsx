"use client";

import { useEffect, useState, useSyncExternalStore } from "react";
import { call } from "@/lib/api";
import { time } from "@/lib/format";
import { useStored } from "@/lib/stored";
import type { Group } from "@/lib/types";

const key = (groupId: string) => `group-link-${groupId}`;
const CHOICES = [
  [30, "30 minutes"],
  [60, "1 hour"],
  [180, "3 hours"],
] as const;

/** The server keeps only a hash, so the browser that made the link remembers it. */
export function keepLink(groupId: string, token: string) {
  try {
    localStorage.setItem(key(groupId), token);
  } catch {
    // Storage is blocked: the host can make a new link, which is shown at once.
  }
}

export function LinkMinutes() {
  return (
    <label className="grid gap-1">
      <span className="font-semibold">The link works for</span>
      <select className="field" name="minutes" defaultValue={60}>
        {CHOICES.map(([minutes, label]) => (
          <option key={minutes} value={minutes}>
            {label}
          </option>
        ))}
      </select>
    </label>
  );
}

const never = () => () => {};
const useOrigin = () =>
  useSyncExternalStore(
    never,
    () => window.location.origin,
    () => "",
  );
const useCanShare = () =>
  useSyncExternalStore(
    never,
    () => "share" in navigator,
    () => false,
  );

/** The host's link: share it, stop it, or replace it. */
export function GroupLinkBox({
  group,
  busy,
  run,
  onNewLink,
}: {
  group: Group;
  busy: boolean;
  /** Runs a change and shows its answer or error. */
  run: (action: () => Promise<Group>) => Promise<void>;
  /** The stream ends with the link, so it has to be opened again. */
  onNewLink: () => void;
}) {
  const [token, setToken] = useStored(key(group.id));
  const origin = useOrigin();
  const canShare = useCanShare();
  const [copied, setCopied] = useState("");
  const [asking, setAsking] = useState(false);
  useEffect(() => {
    if (!copied) return;
    const timer = setTimeout(() => setCopied(""), 2500);
    return () => clearTimeout(timer);
  }, [copied]);
  const open = group.link_status === "open";
  const url = token && origin ? `${origin}/g/${token}` : "";

  const replace = (minutes: number) =>
    run(async () => {
      const made = await call<{ group: Group; link_token: string }>(
        `groups/${group.id}/link`,
        "POST",
        { expires_in_minutes: minutes },
      );
      setToken(made.link_token);
      onNewLink();
      return made.group;
    });

  return (
    <section
      className="panel grid grid-cols-[minmax(0,1fr)] gap-3 p-4 sm:p-5"
      aria-labelledby="group-link"
    >
      <div>
        <h2 id="group-link" className="text-2xl">
          {open ? "Send this to your friends" : "The link is off"}
        </h2>
        <p className="text-soft">
          {open
            ? `Works until ${time(group.link_expires_at)}. They need no account.`
            : `${group.link_status === "expired" ? "Its time is over." : "You stopped it."} Friends can no longer look or change anything. You can still order.`}
        </p>
      </div>
      {open && url && (
        <>
          <input
            className="field font-mono text-sm"
            readOnly
            value={url}
            aria-label="Link for friends"
            onFocus={(e) => e.currentTarget.select()}
          />
          <div className="flex flex-wrap gap-2">
            {canShare && (
              <button
                className="btn btn-main grow"
                onClick={
                  () =>
                    void navigator
                      .share({
                        title: "Join my group order",
                        text: `Choose your dishes from ${group.restaurant.name}`,
                        url,
                      })
                      .catch(() => {}) // the share sheet was closed
                }
              >
                Share
              </button>
            )}
            <button
              className={`btn grow ${canShare ? "btn-quiet" : "btn-main"}`}
              onClick={() =>
                void navigator.clipboard.writeText(url).then(
                  () => setCopied("Copied"),
                  () => setCopied("Select and copy it"),
                )
              }
            >
              {copied || "Copy link"}
            </button>
          </div>
          <p role="status" className="sr-only">
            {copied}
          </p>
        </>
      )}
      {open && !url && (
        <p className="rounded-lg border-l-4 border-saffron bg-saffron-soft px-3 py-1.5 text-base">
          The link was made in another browser and is shown only there. A new link replaces it.
        </p>
      )}
      {asking ? (
        <div className="grid gap-2" role="group" aria-label="Stop the link">
          <p>Friends will be cut off at once. Their dishes stay.</p>
          <div className="flex flex-wrap gap-2">
            <button
              className="btn btn-alert"
              autoFocus
              disabled={busy}
              onClick={() => {
                setAsking(false);
                void run(() => call<Group>(`groups/${group.id}/link`, "DELETE"));
              }}
            >
              Yes, stop it
            </button>
            <button className="btn btn-quiet" onClick={() => setAsking(false)}>
              Keep it
            </button>
          </div>
        </div>
      ) : (
        <div className="flex flex-wrap gap-x-4">
          {open && (
            <button
              className="min-h-11 text-base text-soft underline underline-offset-4"
              disabled={busy}
              onClick={() => setAsking(true)}
            >
              Stop the link
            </button>
          )}
          {open ? (
            <button
              className="min-h-11 text-base text-soft underline underline-offset-4"
              disabled={busy}
              onClick={() => replace(60)}
            >
              Replace it with a new one
            </button>
          ) : (
            <button className="btn btn-main" disabled={busy} onClick={() => replace(60)}>
              Make a new link for 1 hour
            </button>
          )}
        </div>
      )}
    </section>
  );
}
