import { rupees } from "./format";

/** The filters of the Explore pages, as they stand in the address. "" means not set. */
export type Filters = {
  tab: "" | "dishes";
  q: string;
  cuisine: string;
  veg: "" | "1";
  price: string;
  rating: string;
  time: string;
  spice: string;
  open: "" | "1";
  sort: string;
};
export type FilterKey = keyof Filters;

export const CHOICES = {
  price: ["150", "200", "300", "400"],
  rating: ["3.5", "4", "4.5"],
  time: ["20", "30", "45"],
  spice: ["mild", "spicy"],
  sort: ["time", "price"],
} as const;
export type ChoiceKey = keyof typeof CHOICES;

const CHOICE_TEXT: Record<ChoiceKey, (value: string) => string> = {
  price: (v) => `Up to ${rupees(Number(v))}`,
  rating: (v) => `Rated ${v} or higher`,
  time: (v) => `Within ${v} min`,
  spice: (v) => (v === "mild" ? "Mild" : "Spicy"),
  sort: (v) => (v === "time" ? "Fastest first" : "Cheapest first"),
};
export const choiceText = (key: ChoiceKey, value: string) => CHOICE_TEXT[key](value);

/** Only values that the page itself offers. Anything else in an address counts as not set. */
export function readFilters(read: (key: string) => string | undefined): Filters {
  const one = (key: string) => (read(key) ?? "").trim().slice(0, 100);
  const from = (key: ChoiceKey) => {
    const value = one(key);
    return (CHOICES[key] as readonly string[]).includes(value) ? value : "";
  };
  return {
    tab: one("tab") === "dishes" ? "dishes" : "",
    q: one("q"),
    cuisine: one("cuisine"),
    veg: one("veg") === "1" ? "1" : "",
    price: from("price"),
    rating: from("rating"),
    time: from("time"),
    spice: from("spice"),
    open: one("open") === "1" ? "1" : "",
    sort: from("sort"),
  };
}

/** The address of these filters. A change of filters always starts on the first page. */
export function exploreHref(filters: Partial<Filters>, page = 1): string {
  const set = Object.entries(filters).filter(([, value]) => value);
  if (page > 1) set.push(["page", String(page)]);
  return set.length ? `/explore?${new URLSearchParams(set)}` : "/explore";
}

/** SPEC section 3: "spicy" is 3 or hotter, "mild" is 2 or milder. */
export const SPICY_FROM = 3;

/** The same filters in the words of the API. */
export function apiQuery(f: Filters): Record<string, string> {
  return {
    ...(f.q && { query: f.q }),
    ...(f.cuisine && { cuisine: f.cuisine }),
    ...(f.veg && { veg_only: "true" }),
    ...(f.price && { max_price: f.price }),
    ...(f.rating && { min_rating: f.rating }),
    ...(f.time && { max_eta_minutes: f.time }),
    ...(f.spice === "spicy" && { min_spice: String(SPICY_FROM) }),
    ...(f.spice === "mild" && { max_spice: String(SPICY_FROM - 1) }),
    ...(f.open && { open_now: "true" }),
    ...(f.sort && { sort: f.sort }),
  };
}

/** What is switched on now, in words. The tab and the sorting do not hide anything. */
export function activeFilters(f: Partial<Filters>): { key: FilterKey; text: string }[] {
  const on: { key: FilterKey; text: string }[] = [];
  if (f.q) on.push({ key: "q", text: `“${f.q}”` });
  if (f.cuisine) on.push({ key: "cuisine", text: f.cuisine });
  if (f.veg) on.push({ key: "veg", text: "Veg only" });
  if (f.open) on.push({ key: "open", text: "Open now" });
  for (const key of ["price", "rating", "time", "spice"] as const) {
    if (f[key]) on.push({ key, text: choiceText(key, f[key]) });
  }
  return on;
}
