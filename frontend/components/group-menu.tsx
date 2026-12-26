"use client";

import { useEffect, useRef, useState } from "react";
import { dishArt } from "@/lib/art";
import { allergenName, count, rupees } from "@/lib/format";
import type { GroupMember, Menu, MenuDish } from "@/lib/types";
import { inWords } from "@/lib/use-group";
import { DishArt } from "./art/art";
import { Bowl, Spice, VegMark } from "./bits";

const MAX_QUANTITY = 50; // the API's own range; it checks again

/**
 * The restaurant's menu for one person. What they may not have is listed below with the reason;
 * the server refuses it in any case. `rules` changes when the menu has to be judged again.
 */
export function GroupMenu({
  load,
  rules,
  me,
  busy,
  shut,
  onSet,
}: {
  load: () => Promise<Menu>;
  rules: string;
  me: GroupMember;
  busy: boolean;
  shut: boolean;
  onSet: (dish: MenuDish, quantity: number) => void;
}) {
  const [menu, setMenu] = useState<Menu | null>(null);
  const [failed, setFailed] = useState(false);
  const [round, setRound] = useState(0);
  useEffect(() => {
    let gone = false;
    load().then(
      (value) => {
        if (gone) return;
        setMenu(value);
        setFailed(false);
      },
      () => !gone && setFailed(true),
    );
    return () => {
      gone = true;
    };
  }, [load, rules, round]);

  if (!menu) {
    return failed ? (
      <div className="grid justify-items-start gap-3">
        <p>The menu did not load.</p>
        <button className="btn btn-quiet" onClick={() => setRound(round + 1)}>
          Try again
        </button>
      </div>
    ) : (
      <p className="flex items-center gap-3 text-soft" role="status">
        <Bowl busy className="w-11" /> Loading the menu…
      </p>
    );
  }
  const mine = new Map(me.items.map((item) => [item.dish_id, item.quantity]));
  const best = [...menu.dishes].sort((a, b) => b.rating - a.rating);
  const fine = best.filter((d) => d.safe_for_you);
  const blocked = best.filter((d) => !d.safe_for_you);
  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-5">
      {!fine.length && <p>No dish of this kitchen fits the diet and allergies.</p>}
      <ul className="grid grid-cols-[minmax(0,1fr)] gap-3.5 sm:grid-cols-[repeat(auto-fill,minmax(19rem,1fr))]">
        {fine.map((dish) => (
          <Card
            key={dish.id}
            dish={dish}
            cuisine={menu.restaurant.cuisine}
            quantity={mine.get(dish.id) ?? 0}
            busy={busy}
            shut={shut}
            onSet={onSet}
          />
        ))}
      </ul>
      {blocked.length > 0 && (
        <details className="panel px-4 py-1">
          <summary className="min-h-11 py-2.5 font-semibold">
            {count(blocked.length, "dish is", "dishes are")} left out for safety or diet
          </summary>
          <ul className="grid gap-2 pb-3">
            {blocked.map((dish) => (
              <li key={dish.id} className="border-t border-line pt-2">
                <span className="mr-1.5 inline-block align-[-2px]">
                  <VegMark type={dish.veg_type} />
                </span>
                {dish.name}
                {dish.blocked_reasons.map((reason) => (
                  <span key={reason.message} className="block text-base text-soft">
                    {inWords(reason.message)}
                  </span>
                ))}
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}

function Card({
  dish,
  cuisine,
  quantity,
  busy,
  shut,
  onSet,
}: {
  dish: MenuDish;
  cuisine: string;
  quantity: number;
  busy: boolean;
  shut: boolean;
  onSet: (dish: MenuDish, quantity: number) => void;
}) {
  // Add turns into − and +. Keep keyboard users on the dish.
  const buttons = useRef<HTMLDivElement>(null);
  const pressed = useRef(false);
  useEffect(() => {
    if (!pressed.current || busy) return;
    pressed.current = false;
    if (document.activeElement === document.body) {
      buttons.current?.querySelector<HTMLElement>("button:last-child")?.focus();
    }
  }, [quantity, busy]);
  const set = (next: number) => {
    pressed.current = true;
    onSet(dish, next);
  };
  return (
    <li
      className={`dish flex overflow-hidden rounded-[18px] border bg-card ${quantity ? "border-leaf" : "border-line"}`}
    >
      <div
        className="dish-pic grid w-24 shrink-0 place-items-center overflow-hidden"
        style={{ background: dishArt(dish.name, cuisine).background }}
      >
        <DishArt dish={dish.name} cuisine={cuisine} className="w-24" />
      </div>
      <div className="flex min-w-0 grow flex-col gap-1 px-3.5 pt-3 pb-3">
        <h3 className="text-lg leading-tight wrap-anywhere">
          <span className="mr-1.5 inline-block align-[-2px]">
            <VegMark type={dish.veg_type} />
          </span>
          {dish.name}
        </h3>
        <Spice level={dish.spice_level} />
        <p className="text-base leading-snug text-soft">
          {dish.allergens.map(allergenName).join(", ") || "No listed allergens"}
        </p>
        <div ref={buttons} className="mt-auto flex items-center justify-between gap-2 pt-1">
          <span className="font-display text-[1.4rem] font-semibold tabular-nums">
            {rupees(dish.price)}
          </span>
          {quantity ? (
            <div className="flex items-center" role="group" aria-label={`Quantity of ${dish.name}`}>
              <button
                className="btn btn-quiet w-11 px-0 text-xl"
                aria-label={quantity === 1 ? `Remove ${dish.name}` : `One less ${dish.name}`}
                disabled={busy}
                onClick={() => set(quantity - 1)}
              >
                −
              </button>
              <span className="w-8 text-center font-semibold tabular-nums" aria-live="polite">
                {quantity}
              </span>
              <button
                className="btn btn-quiet w-11 px-0 text-xl"
                aria-label={`One more ${dish.name}`}
                disabled={busy || shut || quantity >= MAX_QUANTITY}
                onClick={() => set(quantity + 1)}
              >
                +
              </button>
            </div>
          ) : (
            <button
              className="btn btn-main"
              aria-label={`Add ${dish.name}`}
              disabled={busy || shut}
              onClick={() => set(1)}
            >
              Add
            </button>
          )}
        </div>
      </div>
    </li>
  );
}
