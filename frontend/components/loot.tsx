import Link from "next/link";
import { dishArt } from "@/lib/art";
import { below, rupees } from "@/lib/format";
import { getMine } from "@/lib/server";
import type { DealDish, Deals } from "@/lib/types";
import { DishArt } from "./art/art";
import { Icon } from "./icons";

/** The two halves of Explore. */
export function ExploreSwitch({ deals = false }: { deals?: boolean }) {
  const item =
    "lively flex min-h-11 sm:px-4 items-center justify-center gap-2 rounded-xl px-2 whitespace-nowrap font-semibold text-soft hover:text-ink aria-[current]:bg-card aria-[current]:text-leaf aria-[current]:shadow-sm";
  return (
    <nav aria-label="Explore" className="w-full rounded-2xl bg-well p-1 sm:w-fit">
      <ul className="grid grid-cols-2 gap-1">
        <li>
          <Link href="/explore" className={item} aria-current={deals ? undefined : "page"}>
            <Icon name="explore" /> All food
          </Link>
        </li>
        <li>
          <Link href="/explore/deals" className={item} aria-current={deals ? "page" : undefined}>
            <Icon name="deals" /> Loot deals
          </Link>
        </li>
      </ul>
    </nav>
  );
}

/** A big ticket to the deals, with the largest real savings. Nothing without a deal. */
export async function LootTicket() {
  const found = await getMine<Deals>("deals").catch(() => null);
  // One of each kind: "Noodles" and "Noodles (Combo)" look the same.
  const kind = (dish: DealDish) => dishArt(dish.name, dish.restaurant.cuisine).art;
  const best = (found?.deals ?? [])
    .filter((dish, i, all) => all.findIndex((other) => kind(other) === kind(dish)) === i)
    .slice(0, 3);
  if (!found || !best.length) return null;
  return (
    <section aria-labelledby="loot" className="loot">
      <div className="grid gap-1">
        <h2 id="loot" className="loot-word">
          <span className="sr-only">Loot!</span>
          {[..."LOOT!"].map((letter, i) => (
            <span key={i} aria-hidden="true" style={{ animationDelay: `${i * 0.12}s` }}>
              {letter}
            </span>
          ))}
        </h2>
        <p className="max-w-[24em] text-lg leading-snug font-semibold">
          Same dish, smaller price. No coupons, no tricks.
        </p>
        <Link
          href="/explore/deals"
          className="btn lively mt-3 justify-self-start bg-[#2a1b02] text-white hover:opacity-90"
        >
          <Icon name="deals" />
          Grab the loot
        </Link>
      </div>
      <ul className="loot-dishes">
        {best.map((dish, i) => (
          <li key={dish.id} style={{ animationDelay: `${0.25 + i * 0.14}s` }}>
            <span
              className="grid size-16 shrink-0 place-items-center rounded-xl"
              style={{ background: dishArt(dish.name, dish.restaurant.cuisine).background }}
            >
              <DishArt dish={dish.name} cuisine={dish.restaurant.cuisine} className="w-14" />
            </span>
            <span className="min-w-0">
              <span className="block leading-tight font-semibold wrap-anywhere">
                {dish.name}, {rupees(dish.price)}
              </span>
              <span className="block text-base leading-tight">{below(dish.saving, found.city)}</span>
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}
