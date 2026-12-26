import type { Metadata } from "next";
import Link from "next/link";
import { Notices } from "@/components/bits";
import { DishGrid } from "@/components/dish-grid";
import { EmptyState, PageHead } from "@/components/page";
import { RestaurantCard } from "@/components/restaurant-card";
import { Section } from "@/components/section";
import { StickyCart } from "@/components/sticky-cart";
import { getMine, requireReady } from "@/lib/server";
import type { Favourites } from "@/lib/types";

export const metadata: Metadata = { title: "Favourites" };

export default async function FavouritesPage() {
  await requireReady();
  const found = await getMine<Favourites>("favourites");
  if (!found) throw new Error("GET /api/favourites answered 404");
  const { dishes, restaurants } = found;
  return (
    <main className="wrap page gap-10!">
      <PageHead
        title="Your favourites"
        intro="Checked again just now against your diet, your allergies and what is open. Only you can see them."
      />
      {dishes.length + restaurants.length === 0 ? (
        <EmptyState art="plate" title="No favourites yet">
          <p className="max-w-prose text-soft">
            Press the heart on a dish or a restaurant, and you will find it here.
          </p>
          <Link className="btn btn-main" href="/explore">
            Explore
          </Link>
        </EmptyState>
      ) : (
        <Notices list={found.warnings} />
      )}
      {dishes.length > 0 && (
        <Section id="dishes" title="Dishes">
          <DishGrid dishes={dishes} heading="h3" />
        </Section>
      )}
      {restaurants.length > 0 && (
        <Section id="restaurants" title="Restaurants">
          <ul className="grid grid-cols-[minmax(0,1fr)] gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
            {restaurants.map((r) => (
              <li key={r.id} className="reveal">
                <RestaurantCard restaurant={r} heading="h3" />
              </li>
            ))}
          </ul>
        </Section>
      )}
      <StickyCart />
    </main>
  );
}
