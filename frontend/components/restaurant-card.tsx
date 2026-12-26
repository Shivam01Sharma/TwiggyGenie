import Link from "next/link";
import { dishArt } from "@/lib/art";
import { count, rupees } from "@/lib/format";
import type { ExploreRestaurant } from "@/lib/types";
import { DishArt } from "./art/art";
import { Rating } from "./bits";

export function PriceBand({ band }: { band: number }) {
  return (
    <span role="img" aria-label={`Price level ${band} of 3`}>
      {"₹".repeat(band)}
      <span className="opacity-40">{"₹".repeat(Math.max(0, 3 - band))}</span>
    </span>
  );
}

export function RestaurantCard({
  restaurant: r,
  filtered,
}: {
  restaurant: ExploreRestaurant;
  filtered: boolean;
}) {
  return (
    <Link
      href={`/restaurant/${r.id}`}
      className="dish lift flex h-full overflow-hidden rounded-[20px] border border-line bg-card hover:border-leaf sm:flex-col"
    >
      <span
        className={`dish-pic relative grid w-28 shrink-0 place-items-center overflow-hidden sm:h-36 sm:w-full ${r.is_open ? "" : "shut-pic"}`}
        style={{ background: dishArt("", r.cuisine).background }}
      >
        <DishArt dish="" cuisine={r.cuisine} className="w-26 sm:w-38" />
        {!r.is_open && (
          <span className="absolute top-2 left-2 rounded-lg bg-[#26332b] px-2 text-base font-semibold text-white">
            Closed
          </span>
        )}
      </span>
      <span className="grid min-w-0 grow content-start gap-0.5 px-4 py-3">
        <span className="flex items-start justify-between gap-2">
          <h2 className="text-xl leading-tight wrap-anywhere">{r.name}</h2>
          <Rating value={r.rating} className="shrink-0" />
        </span>
        <span className="text-soft">
          {r.cuisine} · <PriceBand band={r.price_band} />
        </span>
        <span>
          From {r.eta_minutes} min · from {rupees(r.price_from)}
        </span>
        {r.safe_dish_count === 0 ? (
          <span className="text-base text-alert">No dish here fits your diet and allergies</span>
        ) : (
          <span className="text-base text-soft">
            {count(r.safe_dish_count, "dish", "dishes")} for you
            {filtered && " with these filters"}
          </span>
        )}
      </span>
    </Link>
  );
}
