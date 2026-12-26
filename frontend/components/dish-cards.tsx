"use client";

import { useRef, useState } from "react";
import { dishArt } from "@/lib/art";
import { allergenName, count, rupees } from "@/lib/format";
import type { Found, FoundDish } from "@/lib/types";
import { DishArt } from "./art/art";
import { Problem, Spice, VegMark } from "./bits";
import { useGenie } from "./genie-provider";
import { PassportButton } from "./passport";
import { useAdd } from "./use-add";

const FIRST = 3;

/** Dishes the reply talks about come first. The order of the search decides the rest. */
function byMention(dishes: FoundDish[], text: string): FoundDish[] {
  const says = (name: string) =>
    new RegExp(`(?<!\\w)${name.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}(?!\\w)`, "i").test(text);
  const score = (d: FoundDish) => (says(d.name) ? 2 + Number(says(d.restaurant.name)) : 0);
  return [...dishes].sort((a, b) => score(b) - score(a));
}

export function DishCards({
  found,
  text = "",
  fresh = false,
  first = FIRST,
  heading: Heading = "h2",
}: {
  found: Found;
  text?: string;
  fresh?: boolean;
  /** How many are shown before "Show more". */
  first?: number;
  heading?: "h2" | "h3";
}) {
  const { cart, cartBusy, streaming } = useGenie();
  const [all, setAll] = useState(false);
  const { add, adding, swaps, error, dialog } = useAdd(found.avoid);
  const pictures = useRef(new Map<string, HTMLElement>());

  const sorted = byMention(found.dishes, text);
  const dishes = all ? sorted : sorted.slice(0, first);
  const inCart = new Set(cart?.items.map((i) => i.dish_id));

  return (
    <div data-options className="grid gap-3">
      <ul className="grid gap-3.5 sm:grid-cols-[repeat(auto-fit,minmax(11.5rem,1fr))]">
        {dishes.map((dish, i) => {
          const added = inCart.has(dish.id);
          const swap = swaps(dish);
          return (
            <li
              key={dish.id}
              className={`dish flex overflow-hidden rounded-[18px] border border-line bg-card sm:max-w-72 sm:flex-col ${fresh ? "deal" : ""}`}
              style={{ animationDelay: `${(i % FIRST) * 130}ms` }}
            >
              <div
                ref={(el) => {
                  if (el) pictures.current.set(dish.id, el);
                  return () => void pictures.current.delete(dish.id);
                }}
                className="dish-pic grid w-28 shrink-0 place-items-center overflow-hidden sm:h-34 sm:w-full"
                style={{ background: dishArt(dish.name, dish.restaurant.cuisine).background }}
              >
                <DishArt
                  dish={dish.name}
                  cuisine={dish.restaurant.cuisine}
                  className="w-26 sm:w-36"
                />
              </div>
              <div className="flex min-w-0 grow flex-col gap-1 px-3.5 pt-3 pb-3.5">
                <Heading className="text-lg leading-tight break-words">
                  <span className="mr-1.5 inline-block align-[-2px]">
                    <VegMark type={dish.veg_type} />
                  </span>
                  {dish.name}
                </Heading>
                <p className="text-base leading-snug text-soft">
                  {dish.restaurant.name}
                  {dish.eta_minutes != null && `, ${dish.eta_minutes}\u00a0min`}
                </p>
                <Spice level={dish.spice_level} />
                <p className="mb-1 text-base leading-snug text-soft">
                  {dish.allergens.map(allergenName).join(", ") || "No listed allergens"}
                </p>
                <PassportButton id={dish.id} name={dish.name} avoid={found.avoid} />
                <div className="mt-auto flex items-center justify-between gap-2">
                  <span className="font-display text-[1.4rem] font-semibold tabular-nums">
                    {rupees(dish.price)}
                  </span>
                  <button
                    className={`btn ${added ? "bg-leaf-soft text-leaf opacity-100!" : "btn-main"}`}
                    disabled={added || cartBusy || streaming}
                    aria-label={
                      added
                        ? `Added: ${dish.name} is in your cart`
                        : `${swap ? "Swap to" : "Add"} ${dish.name} from ${dish.restaurant.name}`
                    }
                    onClick={() =>
                      add(dish, pictures.current.get(dish.id)?.querySelector("svg") ?? null)
                    }
                  >
                    {added && (
                      <svg viewBox="0 0 18 18" className="size-4" aria-hidden="true">
                        <path d="M3 9l4 5 8-10" fill="none" stroke="currentColor" strokeWidth="3" />
                      </svg>
                    )}
                    {added ? "Added" : adding === dish.id ? "Adding…" : swap ? "Swap" : "Add"}
                  </button>
                </div>
              </div>
            </li>
          );
        })}
      </ul>
      <Problem error={error} />
      {!all && sorted.length > first && (
        <button className="btn btn-quiet justify-self-start" onClick={() => setAll(true)}>
          Show {count(sorted.length - first, "more dish", "more dishes")}
        </button>
      )}
      {dialog}
    </div>
  );
}
