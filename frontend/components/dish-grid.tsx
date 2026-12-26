"use client";

import type { ExploreDish, Notice } from "@/lib/types";
import { Problem } from "./bits";
import { DishCard } from "./dish-card";
import { useAdd } from "./use-add";

export const GRID =
  "grid grid-cols-[minmax(0,1fr)] gap-3.5 sm:grid-cols-[repeat(auto-fill,minmax(15.5rem,1fr))] sm:gap-4";

const shutBecause = ({ restaurant, problems }: ExploreDish & { problems?: Notice[] }) => {
  if (!restaurant.is_open) return "Closed now";
  return problems?.some((p) => p.code === "OUT_OF_AREA") ? "Too far away" : null;
};

/** Dishes of several restaurants. `notes` are extra lines by dish id. */
export function DishGrid({
  dishes,
  notes = {},
  heading,
}: {
  dishes: (ExploreDish & { problems?: Notice[] })[];
  notes?: Record<string, string>;
  heading?: "h2" | "h3";
}) {
  const adder = useAdd();
  return (
    <>
      <ul className={GRID}>
        {dishes.map((dish) => (
          <li key={dish.id} className="reveal">
            <DishCard
              dish={dish}
              adder={adder}
              shut={shutBecause(dish)}
              note={notes[dish.id]}
              heading={heading}
              kitchen
            />
          </li>
        ))}
      </ul>
      <Problem error={adder.error} />
      {adder.dialog}
    </>
  );
}
