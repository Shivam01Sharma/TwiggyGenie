import type { Cart, Order, OrderStatus, SecondPreview, ToolStep } from "./types";

export const rupees = (amount: number) => `₹${amount.toLocaleString("en-IN")}`;
/** Amounts inside a text of the server or the model, written like all others: ₹3087 is ₹3,087. */
export const withCommas = (text: string) =>
  text.replace(/₹(\d{4,})(?!\d)/g, (_, amount) => rupees(Number(amount)));
/** Codes of the data that are not words. */
export const inWords = (text: string) =>
  text
    .replaceAll("tree_nut", "tree nuts")
    .replace(/\bnonveg\b/g, "non-veg")
    .replace(/ is egg;/g, " contains egg;");
export const count = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;
export const itemCount = (items: { quantity: number }[]) =>
  items.reduce((sum, item) => sum + item.quantity, 0);

/** A mean spice level, 0 to 5, in a word. */
export const spiceWord = (level: number) =>
  level < 1 ? "Very mild" : level < 2 ? "Mild" : level < 3 ? "Medium" : level < 4 ? "Spicy" : "Very spicy";

/** A guest's address is "City Centre, Pune": do not name the city twice. */
export const place = ({ address_text, city }: { address_text: string; city: string }) =>
  address_text.trim().toLowerCase().endsWith(city.toLowerCase())
    ? address_text
    : `${address_text}, ${city}`;

/** "₹80 below the usual price in Pune", or nothing when the dish is not cheaper. */
export const below = (saving: number, city: string) =>
  saving > 0 ? `${rupees(saving)} below the usual price in ${city}` : undefined;

export const time = (iso: string) =>
  new Date(iso).toLocaleTimeString("en-IN", { hour: "numeric", minute: "2-digit" });
export const day = (iso: string) =>
  new Date(iso).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });

export const ALLERGENS: Record<string, string> = {
  gluten: "Gluten",
  dairy: "Dairy",
  egg: "Egg",
  peanut: "Peanut",
  tree_nut: "Tree nuts",
  soy: "Soy",
  fish: "Fish",
  shellfish: "Shellfish",
};
export const allergenName = (label: string) => ALLERGENS[label] ?? label;

export const STATUS: Record<OrderStatus, string> = {
  PLACED: "Order placed",
  ACCEPTED: "Accepted",
  PREPARING: "Cooking now",
  OUT_FOR_DELIVERY: "On its way",
  DELIVERED: "Delivered",
  CANCELLED: "Cancelled",
};
export const STEPS: OrderStatus[] = [
  "PLACED",
  "ACCEPTED",
  "PREPARING",
  "OUT_FOR_DELIVERY",
  "DELIVERED",
];
export const isFinal = (order: Order) =>
  order.status === "DELIVERED" || order.status === "CANCELLED";

// --- Tool trace in plain words ---

const LABELS: Record<string, [doing: string, done: string]> = {
  search_restaurants: ["Searching restaurants", "Searched restaurants"],
  get_menu: ["Reading a menu", "Read a menu"],
  add_to_cart: ["Updating the cart", "Updated the cart"],
  view_cart: ["Checking the cart", "Checked the cart"],
  preview_order: ["Preparing the order preview", "Prepared the order preview"],
  place_order: ["Placing the order", "Asked to place the order"],
  track_order: ["Checking the order", "Checked the order"],
  cancel_order: ["Cancelling the order", "Asked to cancel the order"],
};
export const toolLabel = (name: string, running: boolean) =>
  LABELS[name]?.[running ? 0 : 1] ?? name;

const INPUTS: Record<string, (value: unknown) => string> = {
  query: (v) => `looking for “${v}”`,
  cuisine: (v) => `${v} cuisine`,
  veg_only: () => "veg only",
  max_price: (v) => `dishes up to ${rupees(Number(v))}`,
  min_rating: (v) => `rated ${v} or higher`,
  max_eta_minutes: (v) => `within ${v} min`,
  min_spice: (v) => `spice ${v} or hotter`,
  max_spice: (v) => `spice ${v} or milder`,
  exclude_allergens: (v) => `without ${(v as string[]).map(allergenName).join(", ")}`,
  avoid_allergens: (v) => `avoiding ${(v as string[]).map(allergenName).join(", ")}`,
  include_closed: () => "closed places too",
  only_safe: () => "only dishes you can eat",
  restaurant_id: (v) => `restaurant ${v}`,
  dish_id: (v) => `dish ${v}`,
  quantity: (v) => `quantity ${v}`,
  replace_cart: () => "replacing the old cart",
  max_total: (v) => `order limit ${rupees(Number(v))}`,
  order_id: () => "your order",
};
/** Readable inputs. Internal ones (ids to confirm, result limits) are left out. */
export function toolInputs(args: Record<string, unknown>): string[] {
  return Object.entries(args)
    .filter(([key, v]) => key in INPUTS && v != null && v !== false && v !== "")
    .filter(([, v]) => !Array.isArray(v) || v.length > 0)
    .map(([key, v]) => INPUTS[key](v));
}

/** What a finished step tells the user. Every number comes from the step's input or result. */
export function toolFacts({ name, args }: ToolStep, result: unknown): string[] {
  if (name === "search_restaurants") {
    const { city, total_matches } = result as { city: string; total_matches: number };
    const places = count(total_matches, args.include_closed ? "kitchen" : "open kitchen");
    const wanted = args.query ? ` for “${args.query}”` : "";
    if (!total_matches) return [`Found nothing${wanted} in ${city}`];
    const kind = args.veg_only ? "vegetarian dishes" : "dishes";
    const limits = [
      args.max_price && `up to ${rupees(Number(args.max_price))}`,
      args.max_eta_minutes && `within ${args.max_eta_minutes} minutes`,
      args.min_spice && `at spice ${args.min_spice} or hotter`,
      args.max_spice && `at spice ${args.max_spice} or milder`,
      args.min_rating && `from kitchens rated ${args.min_rating} or higher`,
    ].filter(Boolean);
    const avoid = (args.exclude_allergens as string[] | undefined) ?? [];
    return [
      `Found ${places}${wanted} in ${city}`,
      ...(avoid.length
        ? [`Left out dishes with ${avoid.map((a) => allergenName(a).toLowerCase()).join(", ")}`]
        : []),
      ...(limits.length || args.veg_only ? [`Kept ${[kind, ...limits].join(" ")}`] : []),
    ];
  }
  if (name === "get_menu") {
    const { restaurant, dishes } = result as { restaurant: { name: string }; dishes: unknown[] };
    return [`Read ${count(dishes.length, "dish", "dishes")} at ${restaurant.name}`];
  }
  if (name === "add_to_cart") {
    const { items, total } = result as Cart;
    return [
      items.length
        ? `Cart now has ${count(itemCount(items), "item")} for ${rupees(total)}`
        : "Emptied the cart",
    ];
  }
  if (name === "preview_order") {
    const { items } = result as { items: { quantity: number }[] };
    return [`Checked ${count(itemCount(items), "item")} against your diet and allergies`];
  }
  return [];
}

export function toolSummary(name: string, result: unknown): string {
  switch (name) {
    case "search_restaurants": {
      const { restaurants, total_matches } = result as {
        restaurants: { name: string }[];
        total_matches: number;
      };
      if (!restaurants.length) return "No match";
      const names = restaurants.slice(0, 3).map((r) => r.name);
      return `${count(total_matches, "restaurant")} found, including ${names.join(", ")}`;
    }
    case "get_menu": {
      const { restaurant, dishes } = result as {
        restaurant: { name: string };
        dishes: unknown[];
      };
      return `${count(dishes.length, "dish", "dishes")} at ${restaurant.name}`;
    }
    case "add_to_cart":
    case "view_cart": {
      const { items, total } = result as Cart;
      return items.length
        ? `Cart: ${items.map((i) => `${i.quantity} × ${i.name}`).join(", ")}, ${rupees(total)}`
        : "The cart is empty";
    }
    case "preview_order": {
      const { total, eta_minutes } = result as { total: number; eta_minutes: number };
      return `Total ${rupees(total)}, about ${eta_minutes} min`;
    }
    case "place_order":
      return (result as SecondPreview & { status: string }).status === "placed"
        ? "Order placed"
        : "Needs a second confirmation";
    case "track_order":
    case "cancel_order":
      return STATUS[(result as Order).status];
    default:
      return "Done";
  }
}

/** The name to greet somebody with: "Asha Rao" is Asha, but "A. Rao" stays whole. */
export function firstName(name: string | null): string | null {
  const [first] = name?.trim().split(/\s+/) ?? [];
  return first ? (first.endsWith(".") ? name!.trim() : first) : null;
}
