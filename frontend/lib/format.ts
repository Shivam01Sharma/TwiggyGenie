import type { Cart, Order, OrderStatus, SecondPreview } from "./types";

export const rupees = (amount: number) => `₹${amount.toLocaleString("en-IN")}`;
export const count = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;
export const itemCount = (items: { quantity: number }[]) =>
  items.reduce((sum, item) => sum + item.quantity, 0);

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
  ACCEPTED: "Restaurant accepted",
  PREPARING: "Being prepared",
  OUT_FOR_DELIVERY: "Out for delivery",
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
