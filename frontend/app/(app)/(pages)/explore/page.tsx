import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";
import { Notices } from "@/components/bits";
import { DishGrid } from "@/components/dish-grid";
import { FeastPlanner } from "@/components/feast";
import { ExploreShell } from "@/components/explore-shell";
import { ExploreSwitch, LootTicket } from "@/components/loot";
import { EmptyState, PageHead, Skeleton } from "@/components/page";
import { PageLinks } from "@/components/page-links";
import { RestaurantCard } from "@/components/restaurant-card";
import { StickyCart } from "@/components/sticky-cart";
import { activeFilters, apiQuery, exploreHref, readFilters } from "@/lib/explore";
import { getMine, requireReady } from "@/lib/server";
import type { ExploreDishes, ExploreRestaurants } from "@/lib/types";

export const metadata: Metadata = { title: "Explore" };

const PAGE_SIZE = 24;

/** Everything in the user's city. The filters are in the address, see lib/explore.ts. */
export default async function Explore({ searchParams }: PageProps<"/explore">) {
  await requireReady();
  const asked = await searchParams;
  const filters = readFilters((key) => (typeof asked[key] === "string" ? asked[key] : undefined));
  const search = new URLSearchParams(apiQuery(filters));
  const page = Math.min(Math.max(Math.floor(Number(asked.page)) || 1, 1), 10_000);
  if (filters.tab === "dishes") {
    search.set("page", String(page));
    search.set("limit", String(PAGE_SIZE));
  }
  const found = await getMine<ExploreRestaurants | ExploreDishes>(
    `explore/${filters.tab || "restaurants"}?${search}`,
  );
  if (!found) throw new Error("GET /api/explore answered 404");
  const filtered = activeFilters(filters).length > 0;
  const fixed = Object.values(found.searched_as);
  return (
    <main className="wrap page">
      <ExploreSwitch />
      <PageHead
        title={`Explore ${found.city}`}
        intro="Every restaurant and every dish in your city. Order by hand, or let Genie choose."
      />
      {/* Whoever is searching wants the list, not the ticket. */}
      {!filtered && page === 1 && (
        <Suspense fallback={<Skeleton className="h-80 md:h-68" />}>
          <LootTicket />
        </Suspense>
      )}
      <FeastPlanner opened={asked.feast === "1"} />
      <ExploreShell filters={filters} counts={found.counts} cuisines={found.available_cuisines}>
        <Notices list={found.warnings} />
        {fixed.length > 0 && <p>Showing results for “{fixed.join(" ")}”.</p>}
        {"dishes" in found && found.dishes.length > 0 ? (
          <>
            <p className="text-soft" role="status">
              {found.pages > 1 && `Page ${found.page} of ${found.pages}. `}
              Dishes that you cannot order now come last.
            </p>
            <DishGrid dishes={found.dishes} />
            <PageLinks
              page={found.page}
              pages={found.pages}
              href={(n) => `${exploreHref(filters, n)}#lists`}
            />
          </>
        ) : "restaurants" in found && found.restaurants.length > 0 ? (
          <ul className="grid grid-cols-[minmax(0,1fr)] gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
            {found.restaurants.map((r) => (
              <li key={r.id} className="reveal">
                <RestaurantCard restaurant={r} filtered={filtered} />
              </li>
            ))}
          </ul>
        ) : (
          <EmptyState art="plate" title="Nothing found">
            <p className="max-w-prose text-soft" role="status">
              Nothing in {found.city} matches all of this.
            </p>
            <Link className="btn btn-main" href={exploreHref({ tab: filters.tab })}>
              See everything
            </Link>
          </EmptyState>
        )}
      </ExploreShell>
      <StickyCart />
    </main>
  );
}
