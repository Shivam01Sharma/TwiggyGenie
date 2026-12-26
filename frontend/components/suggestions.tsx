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
  snack: "Snack ideas",
  dinner: "Dinner ideas",
  late: "Late-night ideas",
};

const WEATHER: Record<NonNullable<Found["weather"]>["kind"], [now: string, reason: string]> = {
  rain: ["and raining", "for the rain"],
  hot: ["and hot", "for the heat"],
  cold: ["and cold", "for the cold"],
  mild: ["", ""],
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

  return found && <Ideas found={found} onPick={onPick} />;
}

export function Ideas({ found, onPick }: { found: Found; onPick: (message: string) => void }) {
  if (!found.ideas.length) return null;
  return (
    <section aria-labelledby="ideas" className="reveal grid gap-3">
      <div>
        <h2 id="ideas" className="heading">
          {MEALS[found.meal]} in {found.city}
        </h2>
        <p className="text-soft">
          {found.weather &&
            `It is ${found.weather.temperature}°C ${WEATHER[found.weather.kind][0]}`.trimEnd() +
              ". "}
          On sale now, and checked against your diet and allergies.
        </p>
      </div>
      <ul className="grid gap-2 sm:grid-cols-3">
        {found.ideas.map(({ dish, cuisine, price_from, because }) => (
          <li key={dish}>
            <button
              className="btn btn-quiet h-full w-full justify-start gap-3 rounded-[18px] px-3 py-2 text-left"
              onClick={() => onPick(`Show me ${dish}`)}
            >
              <DishArt dish={dish} cuisine={cuisine} className="w-14 shrink-0" />
              <span className="min-w-0">
                <span className="block leading-tight">{dish}</span>
                <span className="font-normal text-soft">
                  from {rupees(price_from)}
                  {because === "weather" && found.weather && `, ${WEATHER[found.weather.kind][1]}`}
                </span>
              </span>
            </button>
          </li>
        ))}
      </ul>
      <Notices list={found.warnings} />
      {found.weather && (
        <p className="text-sm text-soft">
          Weather data by{" "}
          <a className="underline underline-offset-4" href="https://open-meteo.com/">
            Open-Meteo.com
          </a>
        </p>
      )}
    </section>
  );
}
