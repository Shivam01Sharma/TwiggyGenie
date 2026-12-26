"use client";

import Link from "next/link";
import { useCallback, useState } from "react";
import { call } from "@/lib/api";
import type { ApiError, Group, Menu } from "@/lib/types";
import { groupError, myself, people, useGroup } from "@/lib/use-group";
import { Art } from "./art/art";
import { Notices, Problem } from "./bits";
import { useGenie } from "./genie-provider";
import { GroupBill } from "./group-bill";
import { GroupBoard } from "./group-board";
import { GroupLinkBox } from "./group-link";
import { GroupMenu } from "./group-menu";
import { OrderCard } from "./order-card";

/** The host's page of one group order. */
export function HostRoom({ first }: { first: Group }) {
  const path = `groups/${first.id}`;
  const { group, show, live, reconnect, news } = useGroup(`/api/backend/${path}`, first);
  const { orders, loadOrders } = useGenie();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const [closing, setClosing] = useState(false);
  const load = useCallback(() => call<Menu>(`${path}/menu`), [path]);
  const me = myself(group);
  const open = group.status === "open";
  const order = group.order_id ? orders[group.order_id] : undefined;

  const run = useCallback(
    async (action: () => Promise<Group>) => {
      setBusy(true);
      setError(null);
      try {
        show(await action());
      } catch (caught) {
        setError(groupError(caught));
      } finally {
        setBusy(false);
      }
    },
    [show],
  );

  return (
    <div className="mx-auto grid max-w-6xl grid-cols-[minmax(0,1fr)] gap-6">
      <p className="sr-only" aria-live="polite">
        {news}
      </p>
      <header className="grid gap-1">
        <h1 className="text-4xl">
          {open ? "Order together from" : "Group order from"} {group.restaurant.name}
        </h1>
        <p className="text-soft">
          {people(group)}
          {open && live && ". New dishes appear here by themselves."}
          {group.status === "closed" && ". You closed it without an order."}
        </p>
      </header>
      {order && <OrderCard order={order} />}
      <Problem error={error} />
      <Notices list={group.warnings} />
      <div className="grid grid-cols-[minmax(0,1fr)] items-start gap-6 lg:grid-cols-[minmax(0,1fr)_24rem]">
        <aside className="grid grid-cols-[minmax(0,1fr)] gap-6 lg:order-2">
          {open && <GroupLinkBox group={group} busy={busy} run={run} onNewLink={reconnect} />}
          <section className="panel p-4 sm:p-5" aria-labelledby="who-has-what">
            <h2 id="who-has-what" className="mb-3 text-2xl">
              Who has what
            </h2>
            <GroupBoard
              group={group}
              busy={busy}
              onTakeBack={(member, item) =>
                run(() => call<Group>(`${path}/items/${member.id}/${item.dish_id}`, "DELETE"))
              }
              onRemovePerson={(member) =>
                run(() => call<Group>(`${path}/members/${member.id}`, "DELETE"))
              }
            />
          </section>
          {open && (
            <GroupBill
              group={group}
              onPlaced={() => {
                void loadOrders(3); // follows the new order
                void run(() => call<Group>(path)).then(() =>
                  document.querySelector("main")?.scrollTo(0, 0),
                );
              }}
            />
          )}
        </aside>
        {open ? (
          <section className="grid grid-cols-[minmax(0,1fr)] gap-4" aria-labelledby="own-dishes">
            <div>
              <h2 id="own-dishes" className="text-2xl">
                Add your own dishes
              </h2>
              <p className="text-soft">
                Your allergies apply to everybody&apos;s dishes, your diet only to yours.
              </p>
            </div>
            <GroupMenu
              load={load}
              rules={String(group.restaurant.is_open)}
              me={me}
              busy={busy}
              shut={!group.restaurant.is_open}
              onSet={(dish, quantity) =>
                run(() =>
                  call<Group>(`${path}/items`, "POST", {
                    dish_id: dish.id,
                    quantity,
                    mode: "set",
                  }),
                )
              }
            />
            <div className="border-t border-line pt-3">
              {closing ? (
                <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Close">
                  <button
                    className="btn btn-alert"
                    autoFocus
                    disabled={busy}
                    onClick={() => run(() => call<Group>(path, "DELETE"))}
                  >
                    Yes, close without ordering
                  </button>
                  <button className="btn btn-quiet" onClick={() => setClosing(false)}>
                    Keep it open
                  </button>
                </div>
              ) : (
                <button
                  className="min-h-11 text-base text-soft underline underline-offset-4"
                  onClick={() => setClosing(true)}
                >
                  Close this group order
                </button>
              )}
            </div>
          </section>
        ) : (
          <div className="grid justify-items-start gap-3">
            <Art name={group.status === "ordered" ? "house" : "shut"} className="w-32" />
            <Link className="btn btn-main" href="/group">
              Start another group order
            </Link>
          </div>
        )}
      </div>
    </div>
  );
}
