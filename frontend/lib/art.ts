/** Which picture stands for a dish. A dish without its own drawing gets its cuisine's picture. */

// Only true matches. "Masala Dosa" is the same rolled dosa; other dishes are not drawn yet.
const DISHES: Record<string, string> = {
  "mysore masala dosa": "dosa",
  "masala dosa": "dosa",
  "kadai paneer": "kadai",
  "chole bhature": "chole",
  "pani puri": "puri",
};
/** Things of the kitchen, never a dish: a picture of another dish would mislead. */
const CUISINES: Record<string, [art: string, background: string]> = {
  "North Indian": ["north", "#f3a27c"],
  "South Indian": ["south", "#f7c873"],
  Chinese: ["chinese", "#f0b3a0"],
  Biryani: ["biryani", "#f2cf8a"],
  "Street Food": ["street", "#e9d9a0"],
  Healthy: ["healthy", "#a9cfa0"],
  Desserts: ["desserts", "#f3c3cf"],
  Seafood: ["seafood", "#a8d5dc"],
};
const UNKNOWN: [string, string] = ["stove", "#e9d9a0"];

export function dishArt(dish: string, cuisine?: string): { art: string; background: string } {
  const plain = dish.replace(/\s*\((regular|large|combo|special)\)$/i, "").toLowerCase();
  const [fallback, background] = CUISINES[cuisine ?? ""] ?? UNKNOWN;
  return { art: DISHES[plain] ?? fallback, background };
}
