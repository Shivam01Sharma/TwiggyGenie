"use client";

import { useEffect, useState } from "react";
import { call } from "@/lib/api";
import { rupees } from "@/lib/format";
import type { Suggestions as Found } from "@/lib/types";
import { DishArt } from "./art/art";
import { Notices } from "./bits";

const MEALS: Record<Found["meal"], string> = {
  breakfast: "Breakfast ideas",
  lunch: "Lunch ideas",
  snack: "Snacks for now",
  dinner: "Dinner ideas",
  late: "Late-night ideas",
};

/** Dishes that suit this moment. An extra: without an answer from the server nothing is shown. */
export function Suggestions({ onPick }: { onPick: (message: string) => void }) {
  const [found, setFound] = useState<Found | null>(null);
  useEffect(() => {
    let gone = false;
    call<Found>("suggestions").then(
      (value) => !gone && setFound(value),
      () => {},
    );
    return () => {
      gone = true;
    };
  }, []);

  if (!found?.ideas.length) return null;
  return (
    <section aria-labelledby="ideas" className="grid gap-3">
      <div>
        <h3 id="ideas" className="text-2xl">
          {MEALS[found.meal]} in {found.city}
        </h3>
        <p className="text-soft">On sale now, and checked against your diet and allergies.</p>
      </div>
      <ul className="grid gap-2 sm:grid-cols-3">
        {found.ideas.map(({ dish, cuisine, price_from }) => (
          <li key={dish}>
            <button
              className="btn btn-quiet h-full w-full justify-start gap-3 rounded-[18px] px-3 py-2 text-left"
              onClick={() => onPick(`Show me ${dish}`)}
            >
              <DishArt dish={dish} cuisine={cuisine} className="w-14 shrink-0" />
              <span className="min-w-0">
                <span className="block leading-tight">{dish}</span>
                <span className="font-normal text-soft">from {rupees(price_from)}</span>
              </span>
            </button>
          </li>
        ))}
      </ul>
      <Notices list={found.warnings} />
    </section>
  );
}
