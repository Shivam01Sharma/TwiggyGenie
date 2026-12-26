import type { Suggestions as Found } from "./types";

/** Words for the hour and the weather. */
export const MEALS: Record<Found["meal"], string> = {
  breakfast: "Breakfast ideas",
  lunch: "Lunch ideas",
  snack: "Snack ideas",
  dinner: "Dinner ideas",
  late: "Late-night ideas",
};

export const WEATHER: Record<NonNullable<Found["weather"]>["kind"], [now: string, reason: string]> = {
  rain: ["and raining", "for the rain"],
  hot: ["and hot", "for the heat"],
  cold: ["and cold", "for the cold"],
  mild: ["", ""],
};
