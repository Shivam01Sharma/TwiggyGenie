import Link from "next/link";
import { dishArt } from "@/lib/art";
import { count, rupees } from "@/lib/format";
import type { ExploreRestaurant, FavouriteRestaurant } from "@/lib/types";
import { DishArt } from "./art/art";
import { Rating } from "./bits";
import { Heart } from "./heart";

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
  filtered = false,
  heading: Heading = "h2",
}: {
  restaurant: ExploreRestaurant | FavouriteRestaurant;
  filtered?: boolean;
  heading?: "h2" | "h3";
}) {
  const away = "problems" in r && r.problems.some((p) => p.code === "OUT_OF_AREA");
  return (
    <div className="dish lift relative h-full">
    <Link
      href={`/restaurant/${r.id}`}
      className="flex h-full overflow-hidden rounded-[20px] border border-line bg-card hover:border-leaf sm:flex-col"
    >
      <span
        className={`dish-pic relative grid w-28 shrink-0 place-items-center overflow-hidden sm:h-36 sm:w-full ${r.is_open ? "" : "shut-pic"}`}
        style={{ background: dishArt("", r.cuisine).background }}
      >
        <DishArt dish="" cuisine={r.cuisine} className="w-26 sm:w-38" />
        {!r.is_open && (
          <span className="absolute bottom-2 left-2 rounded-lg sm:top-2 sm:bottom-auto bg-[#26332b] px-2 text-base font-semibold text-white">
            Closed
          </span>
        )}
      </span>
      <span className="grid min-w-0 grow content-start gap-0.5 px-4 py-3">
        <span className="flex items-start justify-between gap-2">
          <Heading className="text-xl leading-tight wrap-anywhere">{r.name}</Heading>
          <Rating value={r.rating} className="shrink-0" />
        </span>
        <span className="text-soft">
          {r.cuisine} · <PriceBand band={r.price_band} />
        </span>
        {away ? (
          <span>In {r.city}, too far away</span>
        ) : (
          r.eta_minutes != null &&
          r.price_from != null && (
            <span>
              From {r.eta_minutes} min · from {rupees(r.price_from)}
            </span>
          )
        )}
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
      <Heart
        kind="restaurants"
        id={r.id}
        name={r.name}
        className="top-1 left-1 sm:top-1.5 sm:right-1.5 sm:left-auto"
      />
    </div>
  );
}
