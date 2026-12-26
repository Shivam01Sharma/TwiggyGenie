"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { call } from "@/lib/api";
import { day, isFinal, STATUS, time } from "@/lib/format";
import { useBounce } from "@/lib/motion";
import { useStored } from "@/lib/stored";
import { say } from "@/lib/toast";
import type { BellEntry, BellList, Order } from "@/lib/types";
import { useGenie } from "./genie-provider";
import { Icon } from "./icons";
import { ReorderButton } from "./reorder";

const ALERTS = "genie-alerts"; // "on" after the user switched browser notifications on
const canAlert = () => "Notification" in window && Notification.permission === "granted";

/** A system notification, only while the page is out of sight and only when switched on. */
function alertBrowser(order: Order) {
  if (!document.hidden || !canAlert()) return;
  try {
    const note = new Notification(STATUS[order.status], {
      body: `Your order from ${order.restaurant_name}`,
      tag: order.id, // the next status takes the place of the last one
    });
    note.onclick = () => {
      window.focus();
      note.close();
    };
  } catch {
    // Some phones allow this only for installed apps. The bell still has the news.
  }
}

/** Tells about every step of an order that this page has already seen in an earlier one. */
function useStatusNews(orders: Record<string, Order>, alerts: boolean) {
  const steps = useRef(new Map<string, number>());
  useEffect(() => {
    for (const order of Object.values(orders)) {
      const before = steps.current.get(order.id);
      const now = order.timeline.length;
      if (before !== undefined && now <= before) continue;
      steps.current.set(order.id, now);
      if (before === undefined) continue;
      say({
        title: STATUS[order.status],
        text: `Your order from ${order.restaurant_name}`,
        href: "/orders",
      });
      if (alerts) alertBrowser(order);
    }
  }, [orders, alerts]);
}

/** Loaded again whenever something can have changed, not on a timer: the database may sleep. */
function useBell() {
  const { orders, loadOrders } = useGenie();
  const [bell, setBell] = useState<BellList | null>(null);
  const path = usePathname();
  const known = useRef(orders);
  useEffect(() => {
    known.current = orders;
  }, [orders]);
  const take = useCallback(
    (next: BellList) => {
      setBell(next);
      // An order that was placed in another app or tab is followed from now on too.
      const news = next.notifications.some(
        (n) =>
          n.order_id &&
          !known.current[n.order_id] &&
          n.status !== "DELIVERED" &&
          n.status !== "CANCELLED",
      );
      if (news) void loadOrders(10).catch(() => {});
    },
    [loadOrders],
  );
  const load = useCallback(
    () => void call<BellList>("notifications").then(take, () => {}),
    [take],
  );
  const statuses = Object.values(orders)
    .map((o) => o.id + o.status)
    .sort()
    .join();
  useEffect(load, [load, path, statuses]);
  useEffect(() => {
    const seen = () => document.visibilityState === "visible" && load();
    document.addEventListener("visibilitychange", seen);
    return () => document.removeEventListener("visibilitychange", seen);
  }, [load]);
  const read = useCallback(
    (ids: string[] | null) =>
      void call<BellList>("notifications/read", "POST", { ids }).then(take, () => {}),
    [take],
  );
  return { bell, load, read };
}

export function Bell() {
  const { orders } = useGenie();
  const [alerts, setAlerts] = useStored(ALERTS);
  const { bell, load, read } = useBell();
  useStatusNews(orders, alerts === "on");
  const menu = useRef<HTMLDivElement>(null);
  const badge = useRef<HTMLSpanElement>(null);
  const [open, setOpen] = useState(false);
  const unread = bell?.unread ?? 0;
  useBounce(badge, unread);
  const close = () => menu.current?.hidePopover();
  const live = Object.values(orders).some((order) => !isFinal(order));
  return (
    <>
      <button
        type="button"
        popoverTarget="bell-menu"
        aria-expanded={open}
        aria-label={`Notifications, ${unread ? `${unread} unread` : "none unread"}`}
        className="lively relative grid size-11 place-items-center rounded-full hover:text-leaf aria-expanded:text-leaf"
      >
        <Icon name="bell" className="size-6.5" />
        {unread > 0 && (
          <span
            ref={badge}
            aria-hidden="true"
            className="absolute -top-0.5 -right-0.5 grid h-5.5 min-w-5.5 place-items-center rounded-full bg-saffron px-1 text-sm leading-none font-bold text-on-saffron tabular-nums"
          >
            {unread}
          </span>
        )}
      </button>
      <div
        ref={menu}
        id="bell-menu"
        popover="auto"
        role="region"
        aria-label="Notifications"
        onToggle={(e) => {
          setOpen(e.newState === "open");
          if (e.newState === "open") load();
        }}
        className="profile-menu max-h-[75dvh] w-96 max-w-[calc(100%-2rem)] overflow-y-auto overscroll-contain rounded-2xl border border-line bg-card p-2 text-ink shadow-lg"
      >
        {open && (
          <>
            <div className="flex min-h-11 items-center justify-between gap-2 px-2">
              <h2 className="text-xl">Notifications</h2>
              {unread > 0 && (
                <button
                  type="button"
                  className="min-h-11 px-1 font-semibold text-leaf underline underline-offset-4"
                  onClick={() => read(null)}
                >
                  Mark all as read
                </button>
              )}
            </div>
            {bell?.notifications.length ? (
              <ul>
                {bell.notifications.map((entry) => (
                  <Entry
                    key={entry.id}
                    entry={entry}
                    name={orders[entry.order_id ?? ""]?.restaurant_name}
                    onOpen={() => {
                      if (!entry.read) read([entry.id]);
                      close();
                    }}
                    onRead={() => read([entry.id])}
                  />
                ))}
              </ul>
            ) : (
              <p className="px-2 pb-3 text-soft">
                Nothing new. The steps of your orders will show up here, and favourite places that
                open again.
              </p>
            )}
            {bell && bell.open_now.length > 0 && (
              <div className="border-t border-line px-2 py-2.5">
                <h3 className="text-lg">Favourites open now</h3>
                <ul className="flex flex-wrap gap-x-4">
                  {bell.open_now.map(({ id, name }) => (
                    <li key={id}>
                      <Link
                        className="inline-flex min-h-11 items-center underline underline-offset-4"
                        href={`/restaurant/${id}`}
                        onClick={close}
                      >
                        {name}
                      </Link>
                    </li>
                  ))}
                </ul>
              </div>
            )}
            <Switch on={alerts === "on" && canAlert()} onChange={setAlerts} live={live} />
          </>
        )}
      </div>
    </>
  );
}

function Entry({
  entry: n,
  name,
  onOpen,
  onRead,
}: {
  entry: BellEntry;
  name?: string;
  onOpen: () => void;
  onRead: () => void;
}) {
  return (
    <li className={`mb-1 rounded-xl ${n.read ? "" : "bg-leaf-soft"}`}>
      <Link
        className="flex items-start gap-3 rounded-xl px-3 py-2 leading-snug hover:bg-well"
        href={n.kind === "order" ? "/orders" : `/restaurant/${n.restaurant_id}`}
        onClick={onOpen}
      >
        <Icon name={n.kind === "order" ? "orders" : "heart"} className="mt-0.5 size-6" />
        <span className="min-w-0 wrap-anywhere">
          <span className="block font-semibold">
            {!n.read && <span className="sr-only">Unread: </span>}
            {n.title}
          </span>
          <span className="block">{n.text}</span>
          <span className="block text-base text-soft">
            {day(n.at)}, {time(n.at)}
          </span>
        </span>
      </Link>
      {(n.can_reorder || !n.read) && (
        <div className="flex flex-wrap items-center gap-x-3 px-3 pb-2 pl-12">
          {n.can_reorder && n.order_id && (
            <ReorderButton id={n.order_id} name={name ?? "this restaurant"} />
          )}
          {!n.read && (
            <button
              type="button"
              className="min-h-11 font-semibold text-leaf underline underline-offset-4"
              onClick={onRead}
            >
              Mark as read
              <span className="sr-only">: {n.title}</span>
            </button>
          )}
        </div>
      )}
    </li>
  );
}

/** Asks the browser for permission only after a press on it. */
function Switch({
  on,
  live,
  onChange,
}: {
  on: boolean;
  live: boolean;
  onChange: (value: string) => void;
}) {
  const [refused, setRefused] = useState(false);
  if (!("Notification" in window)) return null;
  async function change() {
    if (on) return onChange("off");
    const answer = await Notification.requestPermission();
    setRefused(answer !== "granted");
    onChange(answer === "granted" ? "on" : "off");
  }
  return (
    <div className="border-t border-line px-2 pt-2 pb-1">
      <button
        type="button"
        role="switch"
        aria-checked={on}
        className="flex min-h-11 w-full items-center justify-between gap-3 text-left font-semibold"
        onClick={() => void change()}
      >
        Browser notifications
        <span
          aria-hidden="true"
          className={`rounded-lg border px-2 ${on ? "border-leaf bg-leaf text-on-leaf" : "border-field text-soft"}`}
        >
          {on ? "On" : "Off"}
        </span>
      </button>
      <p className="text-base text-soft">
        {refused
          ? "Your browser blocks them. Allow notifications for this site in its settings."
          : `They come while this site is open in another tab${live ? ", also for the order on its way" : ""}.`}
      </p>
    </div>
  );
}
