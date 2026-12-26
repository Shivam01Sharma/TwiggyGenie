import { type Filters, SPICY_FROM } from "./explore";
import type { MenuDish } from "./types";

/**
 * The kind of a dish is its name without the size: "Masala Dosa (Large)" is a Masala Dosa. The
 * data has no other categories, so a menu is grouped by nothing else.
 */
export const kindOf = (name: string) => name.replace(/(\s*\([^)]*\))+$/, "");

export type Group = { kind: string; id: string; dishes: MenuDish[] };

/** In the order of the menu. Inside a group, what the user can have comes first. */
export function groupMenu(dishes: MenuDish[], sort: string): Group[] {
  const groups = new Map<string, MenuDish[]>();
  for (const dish of dishes) {
    const kind = kindOf(dish.name);
    groups.set(kind, [...(groups.get(kind) ?? []), dish]);
  }
  const by = (a: MenuDish, b: MenuDish) =>
    Number(b.safe_for_you) - Number(a.safe_for_you) ||
    (sort === "price" && a.price - b.price) ||
    (sort === "time" && (a.eta_minutes ?? 0) - (b.eta_minutes ?? 0)) ||
    b.rating - a.rating ||
    a.id.localeCompare(b.id);
  return [...groups].map(([kind, list]) => ({
    kind,
    id: `menu-${kind.toLowerCase().replace(/\W+/g, "-")}`,
    dishes: list.sort(by),
  }));
}

/** Narrows a menu that is already on the page. It only hides; what is safe was decided before. */
export function narrow(dishes: MenuDish[], f: Filters): MenuDish[] {
  const typed = f.q.toLowerCase().split(/\s+/).filter(Boolean);
  return dishes.filter((d) => {
    const words = d.name.toLowerCase().split(/\W+/);
    return (
      typed.every((t) => words.some((w) => w.startsWith(t))) &&
      (!f.veg || d.veg_type === "veg") &&
      (!f.price || d.price <= Number(f.price)) &&
      (!f.rating || d.rating >= Number(f.rating)) &&
      (!f.time || (d.eta_minutes !== null && d.eta_minutes <= Number(f.time))) &&
      (f.spice !== "spicy" || d.spice_level >= SPICY_FROM) &&
      (f.spice !== "mild" || d.spice_level < SPICY_FROM)
    );
  });
}
