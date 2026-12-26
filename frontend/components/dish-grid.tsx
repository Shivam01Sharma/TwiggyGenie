"use client";

import type { ExploreDish } from "@/lib/types";
import { Problem } from "./bits";
import { DishCard } from "./dish-card";
import { useAdd } from "./use-add";

export const GRID =
  "grid grid-cols-[minmax(0,1fr)] gap-3.5 sm:grid-cols-[repeat(auto-fill,minmax(15.5rem,1fr))] sm:gap-4";

/** Dishes of several restaurants. */
export function DishGrid({ dishes }: { dishes: ExploreDish[] }) {
  const adder = useAdd();
  return (
    <>
      <ul className={GRID}>
        {dishes.map((dish) => (
          <li key={dish.id} className="reveal">
            <DishCard
              dish={dish}
              adder={adder}
              shut={dish.restaurant.is_open ? null : "Closed now"}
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
