import type { Metadata } from "next";
import Link from "next/link";
import { Notices } from "@/components/bits";
import { DishCards } from "@/components/dish-cards";
import { EmptyState, PageHead } from "@/components/page";
import { rupees } from "@/lib/format";
import { foundDish } from "@/lib/found";
import { getMine, requireReady } from "@/lib/server";
import type { SearchResult } from "@/lib/types";

export const metadata: Metadata = { title: "Deals" };

const LIMITS = [100, 150, 200, 300];
const USUAL = 150;

/** The menus have no discounts, so none are claimed: these are the lowest prices of today. */
export default async function Deals({ searchParams }: PageProps<"/deals">) {
  await requireReady();
  const asked = Number((await searchParams).under);
  const under = LIMITS.includes(asked) ? asked : USUAL;
  const found = await getMine<SearchResult>(
    `restaurants?query=cheapest&max_price=${under}&limit=50`,
  );
  if (!found) throw new Error("GET /api/restaurants answered 404");
  const dishes = found.restaurants
    .flatMap((r) => r.dishes.map((dish) => foundDish(r, dish)))
    .sort((a, b) => a.price - b.price);
  return (
    <main className="wrap page">
      <PageHead
        art="ticket"
        title={`Good food under ${rupees(under)}`}
        intro={`The lowest menu prices in ${found.city} right now, for dishes that fit your diet and allergies.`}
      />
      <nav aria-label="Highest price">
        <ul className="flex flex-wrap gap-2">
          {LIMITS.map((limit) => (
            <li key={limit}>
              <Link
                className="btn btn-quiet aria-[current]:border-leaf aria-[current]:bg-leaf-soft aria-[current]:text-leaf"
                aria-current={limit === under ? "true" : undefined}
                href={`/deals?under=${limit}`}
              >
                Under {rupees(limit)}
              </Link>
            </li>
          ))}
        </ul>
      </nav>
      <Notices list={found.warnings} />
      {dishes.length ? (
        <DishCards key={under} first={12} found={{ avoid: [], dishes }} />
      ) : (
        <EmptyState art="plate" title={`Nothing under ${rupees(under)} right now`}>
          <p className="text-soft">Try a higher price, or see what is open.</p>
          <Link className="btn btn-main" href="/explore">
            Explore
          </Link>
        </EmptyState>
      )}
    </main>
  );
}
