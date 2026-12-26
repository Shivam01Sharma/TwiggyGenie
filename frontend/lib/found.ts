import type { FoundDish, Restaurant } from "./types";

/** Only what a dish card needs, because the chat keeps these in the browser. */
export const foundDish = (
  { id, name, cuisine }: Pick<Restaurant, "id" | "name" | "cuisine">,
  dish: Omit<FoundDish, "restaurant">,
): FoundDish => ({
  id: dish.id,
  name: dish.name,
  price: dish.price,
  veg_type: dish.veg_type,
  spice_level: dish.spice_level,
  allergens: dish.allergens,
  eta_minutes: dish.eta_minutes,
  restaurant: { id, name, cuisine },
});
